"""设计台模板在主工具里的运行时：从项目截图/标题/描述跑设计台的定向编辑生成流水线。

与 core/designer/task_worker.py 的区别：task_worker 服务设计台自己的「试生成」，
输入来自草稿资产目录（asset_dir 下的 ref_p*/screenshot_p* 文件）；这里服务主工具的
正式生产，输入来自 product 字典（项目截图路径、每页标题、项目描述），且只产出
图片列表，不涉及任务/草稿的状态机——落盘/manifest 由调用方
core.collage_adapter.run_designer_template_variant() 负责。

标题文案：项目页填了该页标题就用项目标题；留空且模板页来源是「AI 生成」才由 AI 补写。
主题色与模特主题同时算，标题风格整套只算一次。背景按页具体化。
各页并行：屏内换女模特与标题文案同时进行，底图与标题艺术字同时进行。
画面外模特按页上的每一条占名额，女或男都可以，本套已用过的尽量不重复。
"""
from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

from core.designer import generator, layout_render, page_config
from core.designer.prompt_text import as_prompt_text

logger = logging.getLogger(__name__)

# 与 core/collage_adapter.py 的 DEMO_ROOT 保持一致（不直接 import collage_adapter，
# 避免 collage_adapter -> runtime -> collage_adapter 的循环引用）。
_DEMO_ROOT = Path(__file__).resolve().parents[2] / "demo" / "collage_poster"
_PAGE_WORKERS = 5


def page_needs_source_screenshot(page: dict) -> bool:
    """这一页是否占用主工具的一个素材位。

    布局贴图必须有截图。其余页看 has_screenshot，缺省为需要。
    不展示截图的页（例如封面）不占素材位。
    连页只有第一页占素材位，后面的页用同一份配置。
    """
    if not isinstance(page, dict):
        return False
    group = page.get("spread")
    if isinstance(group, dict) and group.get("id") and int(group.get("index") or 0) != 0:
        return False
    if page.get("render_mode") == "layout_decorate":
        return True
    return page.get("has_screenshot", True) is not False


def _resolve_product_pages(product: dict, source_pages: tuple[int, ...]) -> list[dict]:
    """按 source_pages 的顺序取出项目里对应的页面（含截图路径/标题）。"""
    pages_by_index = {
        p.get("index"): p for p in (product.get("pages") or []) if isinstance(p, dict)
    }
    resolved = []
    for idx in source_pages:
        page = pages_by_index.get(idx)
        if page is None or not page.get("screenshot") or not Path(page["screenshot"]).is_file():
            raise ValueError(f"source_pages 包含不可用页面: {idx}")
        resolved.append(page)
    return resolved


def run_designer_template(
    product: dict,
    template: dict,
    source_pages: tuple[int, ...],
    options: dict,
    *,
    page_position: int | None = None,
) -> list[Image.Image]:
    """按 template["pages"] 的固定顺序逐页定向编辑，返回成品图列表（已含标题合成，
    不含发布/落盘）。

    source_pages 只覆盖需要截图的页，按这些页在 template["pages"] 里的顺序一一对应，
    不按 index 对齐。不展示截图的页不占素材位。
    page_position 从 1 计。给出时只跑这一页，截图仍按整套顺序对上；标题风格和模特重新抽。
    """
    template_pages = template.get("pages") or []
    if len(source_pages) != sum(1 for page in template_pages if page_needs_source_screenshot(page)):
        raise ValueError("source_pages 数量必须等于模板需要截图的页数")
    selected = None
    if page_position is not None:
        try:
            selected = int(page_position)
        except (TypeError, ValueError):
            raise ValueError("页码无效") from None
        if selected < 1 or selected > len(template_pages):
            raise ValueError(f"页码超出模板: {selected}")

    resolved_shots = _resolve_product_pages(product, source_pages)
    incoming_paths = [page["screenshot"] for page in resolved_shots]
    product_pages = []
    ordinals = []
    ordinal = 0
    for page in template_pages:
        if page_needs_source_screenshot(page):
            product_pages.append(resolved_shots[ordinal])
            ordinals.append(ordinal)
            ordinal += 1
        else:
            product_pages.append({})
            ordinals.append(-1)
    fan_screenshots = _load_product_screenshots(product_pages)
    product_doc = str(
        product.get("description") or product.get("intro") or product.get("name") or ""
    ).strip()

    def _theme_colors() -> dict:
        shot_page = next((page for page in product_pages if page.get("screenshot")), None)
        if shot_page is None:
            return {}
        try:
            with Image.open(shot_page["screenshot"]) as first_shot:
                first_shot.load()
                return generator.extract_theme_colors(first_shot.convert("RGBA"))
        except Exception as e:
            logger.warning(
                f"模板 {template.get('id')} 主题色提取失败（降级不覆盖背景配色）："
                f"{type(e).__name__}: {e}"
            )
            return {}

    with ThreadPoolExecutor(max_workers=2) as pool:
        colors_future = pool.submit(_theme_colors)
        theme_future = pool.submit(generator.resolve_model_theme, product_doc)
        theme_colors = colors_future.result()
        model_theme = theme_future.result()

    used_model_paths: list[str] = []

    # ── 标题风格：整套只随机一次，避免多页各自 random 导致风格不统一 ──
    # style_source="ai_mimic_reference" 的页不查本地风格库（每页各自照自己的参考图
    # 现场仿），不参与「整套只算一次」的预扫描。
    resolved_random_title_style = None
    style_pages = template_pages if selected is None else [template_pages[selected - 1]]
    needs_random_style = any(_page_needs_random_title_style(page) for page in style_pages)
    if needs_random_style:
        resolved_random_title_style = generator.pick_random_title_style()

    from core.designer.spread import spread_of

    selected_positions = None
    if selected is not None:
        target = template_pages[selected - 1]
        group = spread_of(target)
        if group:
            selected_positions = {
                index for index, page in enumerate(template_pages)
                if (spread_of(page) or {}).get("id") == group.get("id")
            }
        else:
            selected_positions = {selected - 1}

    prepared = []
    for index, (tpl_page, product_page, page_ordinal) in enumerate(
        zip(template_pages, product_pages, ordinals),
    ):
        count = page_config.resolve_screenshot_count(tpl_page)
        ai_multi = (
            page_ordinal >= 0
            and tpl_page.get("render_mode") not in ("layout_decorate", "fan")
            and tpl_page.get("has_screenshot", True) is not False
            and count > 1
        )
        chosen_paths = (
            page_config.select_page_screenshots(
                incoming_paths, page_ordinal, count, use_count=ai_multi,
            )
            if page_ordinal >= 0
            else []
        )
        if selected_positions is not None and index not in selected_positions:
            continue
        follower = bool(
            spread_of(tpl_page) and int((spread_of(tpl_page) or {}).get("index") or 0) != 0
        )
        if follower:
            chosen_paths = []
        # 连页只按第一页的配置占截图和模特。后面的页不再另占一份。
        screen_model_paths = [] if follower else [
            _reserve(used_model_paths, "female") for _path in chosen_paths
        ]
        outer_paths: list[tuple[str, str]] = []
        if not follower:
            for slot in page_config.resolve_models(tpl_page, legacy_flag="has_person"):
                path = _reserve(used_model_paths, slot["gender"])
                if path:
                    outer_paths.append((path, slot["gender"]))
        prepared.append({
            "index": index,
            "tpl_page": tpl_page,
            "product_page": product_page,
            "screen_model_paths": screen_model_paths,
            "outer_paths": outer_paths,
            "chosen_paths": chosen_paths,
        })

    units = []
    cursor = 0
    while cursor < len(prepared):
        group = spread_of(prepared[cursor]["tpl_page"])
        group_id = (group or {}).get("id")
        if not group_id:
            units.append(prepared[cursor:cursor + 1])
            cursor += 1
            continue
        bunch = []
        while cursor < len(prepared) and (spread_of(prepared[cursor]["tpl_page"]) or {}).get("id") == group_id:
            bunch.append(prepared[cursor])
            cursor += 1
        bunch.sort(key=lambda item: int((spread_of(item["tpl_page"]) or {}).get("index") or 0))
        units.append(bunch)

    def _one(unit):
        if len(unit) > 1:
            return _run_spread_unit(
                unit, product_doc, theme_colors, model_theme, resolved_random_title_style,
            )
        item = unit[0]
        return [_run_page(
            item["tpl_page"], item["product_page"], product_doc, theme_colors, model_theme,
            item["screen_model_paths"], item["outer_paths"], resolved_random_title_style,
            fan_screenshots, item["chosen_paths"],
        )]

    workers = min(_PAGE_WORKERS, len(units)) or 1
    with ThreadPoolExecutor(max_workers=workers) as pool:
        images = []
        for group_images in pool.map(_one, units):
            images.extend(group_images)
        return images


def _run_spread_unit(unit, product_doc, theme_colors, model_theme, resolved_random_title_style):
    """正式出图的一组：截图序号已按整套算好，这里只画一次宽图。"""
    from core.designer.spread import generate_spread_slices

    item = unit[0]
    tpl_page = item["tpl_page"]
    title_cfg = tpl_page.get("title") or {}
    ai_prompt = as_prompt_text(tpl_page.get("ai_prompt") or "").strip()
    bg_prompt = ""
    if not ai_prompt:
        bg_prompt = generator.materialize_background_prompt(
            as_prompt_text(tpl_page.get("bg_prompt", "")),
            product_doc,
            theme_colors,
        )
    shots = []
    for path, model_path in zip(item["chosen_paths"], item["screen_model_paths"]):
        with Image.open(path) as shot:
            shot.load()
            image = shot.convert("RGBA")
        if model_path:
            with Image.open(model_path) as model_ref:
                model_ref.load()
                model_rgba = model_ref.convert("RGBA")
            image = generator.replace_screenshot_model(
                image, model_rgba, product_doc, model_theme,
            )
        shots.append(image)
    model_images = []
    model_labels = []
    for path, gender in item["outer_paths"]:
        with Image.open(path) as opened:
            opened.load()
            model_images.append(opened.convert("RGBA"))
        model_labels.append("man" if gender == "male" else "woman")
    title_mode = title_cfg.get("mode", "separate")
    title_text = str(title_cfg.get("main_title") or "")
    ref_rel = tpl_page.get("ref_image", "")
    with Image.open(_DEMO_ROOT / ref_rel) as ref_img:
        ref_img.load()
        slice_ref = ref_img.convert("RGBA")
    titles = []
    if title_mode != "ai_integrated" and title_text:
        placements = page_config.resolve_placements(
            title_cfg, placements_key="placements", x_key="x", y_key="y",
        )
        style = title_cfg.get("style") or "random"
        if style == "random" and resolved_random_title_style:
            style = resolved_random_title_style
        for placement in placements:
            size = page_config.placement_size(placement.get("scale", 1))
            if title_cfg.get("style_source", "library") == "ai_mimic_reference":
                image = generator.generate_title_image(
                    title_text, reference_image=slice_ref, out_size=size,
                )
            else:
                image = generator.generate_title_image(title_text, style, out_size=size)
            if image is not None:
                titles.append({"image": image, "x": placement.get("x", 0), "y": placement.get("y", 0)})
    panel = {
        "ai_prompt": ai_prompt,
        "bg_prompt": bg_prompt,
        "lock_text": as_prompt_text(tpl_page.get("prompt", "")) if tpl_page.get("lock_layout") else "",
        "title_mode": title_mode,
        "title_text": title_text,
        "screenshots": [f"screenshot-{n}.png" for n in range(1, len(shots) + 1)],
        "screenshot_images": shots,
        "models": model_labels,
        "model_images": model_images,
        "titles": titles,
    }
    group = tpl_page.get("spread") or {}
    with Image.open(_DEMO_ROOT / str(group.get("ref") or "")) as ref_img:
        ref_img.load()
        reference = ref_img.convert("RGBA")
    slices, _prompt = generate_spread_slices(
        reference, panel, count=len(unit), quality_gate=False,
    )
    return slices


def _load_product_screenshots(product_pages: list[dict]) -> list:
    shots = []
    for page in product_pages:
        path = page.get("screenshot")
        if not path:
            continue
        with Image.open(path) as img:
            img.load()
            shots.append(img.convert("RGBA"))
    return shots


def _reserve(used: list[str], gender: str) -> str | None:
    path = generator.pick_model_image(used, gender)
    if path:
        used.append(path)
    return path


def _title_miss_note(failures) -> str:
    """多处没贴上时用「；」连接，序号从 1 计。"""
    return "；".join(f"第 {int(index)} 处标题没有贴上" for index in failures)


def _page_needs_random_title_style(page: dict) -> bool:
    """AI 直出不贴艺术字，不参与随机风格。"""
    title = page.get("title") or {}
    if title.get("style_source", "library") == "ai_mimic_reference":
        return False
    if (title.get("style") or "random") != "random":
        return False
    return title.get("mode", "separate") != "ai_integrated"


def _run_page(
    tpl_page: dict,
    product_page: dict,
    product_doc: str,
    theme_colors: dict,
    model_theme: str,
    screen_model_paths: list[str | None],
    outer_paths: list[tuple[str, str]],
    resolved_random_title_style: str | None,
    fan_screenshots: list | None = None,
    chosen_paths: list[str] | None = None,
) -> Image.Image:
    """跑单页：读参考图 + 项目截图/模特 → 定向编辑出图 → 视需要合成标题。"""
    page_prompt = as_prompt_text(tpl_page.get("prompt", ""))
    has_screenshot = tpl_page.get("has_screenshot", True)
    title_cfg = tpl_page.get("title") or {}
    title_mode = title_cfg.get("mode", "separate")
    # 发布时总会写入 titles。没标落点就是空数组，按无槽处理，才能用项目标题或现场生成文案。
    title_slots: list[dict] = []
    if "titles" in title_cfg:
        _slotted, title_slots = page_config.resolve_title_slots(
            title_cfg,
            placements_key="placements",
            x_key="x",
            y_key="y",
            mode_key="text_source",
        )
    use_slots = bool(title_slots)
    placements = page_config.resolve_placements(
        title_cfg, placements_key="placements", x_key="x", y_key="y",
    )
    layout_mode = tpl_page.get("render_mode") in ("layout_decorate", "fan")
    fan_mode = tpl_page.get("render_mode") == "fan"

    ref_rel = tpl_page.get("ref_image", "")
    ref_path = _DEMO_ROOT / ref_rel
    if not ref_path.is_file():
        raise ValueError(f"模板参考图不存在: {ref_rel}")
    with Image.open(ref_path) as ref_img:
        ref_img.load()
        ref_rgba = ref_img.convert("RGBA")

    screenshots: list[Image.Image] = []
    for path in chosen_paths or []:
        with Image.open(path) as shot:
            shot.load()
            screenshots.append(shot.convert("RGBA"))
    if not screenshots and (has_screenshot or layout_mode) and not fan_mode:
        raise ValueError("页面需要展示截图，但项目未提供该页截图")
    screenshot = screenshots[0] if screenshots else None

    def _replace_one(shot: Image.Image, model_path: str | None) -> Image.Image:
        if not model_path:
            return shot
        with Image.open(model_path) as model_ref:
            model_ref.load()
            model_rgba = model_ref.convert("RGBA")
        model_rgba.info["picked_path"] = model_path
        return generator.replace_screenshot_model(
            shot, model_rgba, product_doc, model_theme,
        )

    def _copy():
        # 项目页标题非空就整句使用，不拆开，也不读模板 title.main_title。
        # titles 有落点时第 1 条用这句，其余条由 AI 各写一句。空数组走下面的无槽路径。
        project_title = str(product_page.get("title") or "").strip()
        if use_slots:
            mode = "ai" if title_cfg.get("text_source") == "ai" else "manual"
            plan = page_config.plan_title_copies(
                title_slots, slotted=True, mode=mode, published=True, external=project_title,
            )
            texts, _failed, _written = page_config.collect_title_texts(
                plan,
                lambda avoid: generator.generate_slogan(
                    page_prompt, product_doc, avoid=avoid, single_line=True,
                ),
            )
            lines = [{**slot, "text": text} for slot, text in zip(title_slots, texts)]
            return "\n".join(text for text in texts if text), [], lines
        if project_title:
            return project_title, [], None
        if title_cfg.get("text_source", "manual") != "ai":
            return "", [], None
        if title_mode == "ai_integrated":
            blocks = generator.generate_title_copy(ref_rgba, product_doc)
            return generator.format_title_copy(blocks), blocks, None
        return generator.generate_slogan(page_prompt, product_doc), [], None

    def _screen():
        paths = list(screen_model_paths or [])
        return [
            _replace_one(shot, paths[index] if index < len(paths) else None)
            for index, shot in enumerate(screenshots)
        ]

    # 已发布的旧模板没有 ai_prompt。缺字段或只有空白时，整图继续用背景 Prompt。
    ai_prompt = as_prompt_text(tpl_page.get("ai_prompt") or "").strip()

    def _bg_prompt():
        if ai_prompt and not layout_mode:
            return ""
        return generator.materialize_background_prompt(
            as_prompt_text(tpl_page.get("bg_prompt", "")),
            product_doc,
            theme_colors,
        )

    with ThreadPoolExecutor(max_workers=3) as pool:
        copy_future = pool.submit(_copy)
        screen_future = pool.submit(_screen)
        bg_future = pool.submit(_bg_prompt)
        page_slogan, title_blocks, title_lines = copy_future.result()
        screenshots = screen_future.result()
        screenshot = screenshots[0] if screenshots else None
        page_bg = bg_future.result()

    model_images = []
    model_genders = []
    for path, gender in outer_paths:
        with Image.open(path) as opened:
            opened.load()
            image = opened.convert("RGBA")
        image.info["picked_path"] = path
        model_images.append(image)
        model_genders.append(gender)
    # 抽到几个人就传几个人，不再只看模板上的 has_person。
    has_model = bool(outer_paths)
    model_img = model_images[0] if model_images else None
    model_gender = model_genders[0] if model_genders else "female"
    if layout_mode:
        title_style = title_cfg.get("style") or "random"
        if title_style == "random" and resolved_random_title_style:
            title_style = resolved_random_title_style
        rendered = layout_render.render_layout_page(
            bg_prompt=page_bg,
            screenshot=screenshot,
            reference_image=ref_rgba,
            slogan=page_slogan,
            title_style_source=title_cfg.get("style_source", "library"),
            title_style=title_style,
            title_mode=title_mode,
            title_x=int(title_cfg.get("x", 0)),
            title_y=int(title_cfg.get("y", 0)),
            title_placements=placements,
            title_lines=title_lines,
            model_image=model_img if has_model else None,
            model_gender=model_gender if has_model else "female",
            model_images=model_images,
            model_genders=model_genders,
            model_theme=model_theme if has_model else "",
            layout_id=tpl_page.get("layout_id") or "",
            frame_style_id=tpl_page.get("frame_style_id") or "auto",
            decorate_mode=tpl_page.get("decorate_mode") or "edit",
            decor_theme=product_doc,
            page_prompt=page_prompt,
            decor_prompt=as_prompt_text(tpl_page.get("decor_prompt") or ""),
            fan=fan_mode,
            screenshots=[screenshot] if fan_mode and screenshot is not None else (fan_screenshots or []),
        )
        if rendered["title_status"] == layout_render.TITLE_SKIPPED_FAILED:
            logger.warning(f"模板页 {tpl_page.get('index')} 标题生成失败，仅输出底图")
        elif (
            rendered["title_status"] == layout_render.TITLE_PASTED
            and rendered.get("title_failures")
        ):
            # 至少一处贴上仍算出图成功，只把没贴上的序号写进说明。
            logger.warning(_title_miss_note(rendered["title_failures"]))
        return rendered["image"]

    final_prompt = generator.build_generation_prompt(
        page_prompt=page_prompt,
        bg_prompt=page_bg,
        has_model=has_model,
        has_screenshot=has_screenshot,
        screenshot_provided=bool(screenshots),
        product_doc=product_doc,
        slogan="" if title_blocks else page_slogan,
        title_mode=title_mode,
        title_blocks=title_blocks,
        model_theme=model_theme if has_model else "",
        model_gender=model_gender if has_model else "female",
        model_genders=model_genders,
        layout_lock=page_prompt if tpl_page.get("lock_layout") else "",
        ai_prompt=ai_prompt,
        screenshot_count=len(screenshots),
    )

    def _store():
        return generator.generate_store_image(
            reference_image=ref_rgba,
            screenshot=screenshot,
            screenshots=screenshots,
            prompt=final_prompt,
            model_image=model_img,
            model_images=model_images,
        )

    def _one_title(placement: dict):
        # 每一处都拿自己的文案；旧模板没有 titles 时仍是整句。换行仍由出标题自己拆。
        size = page_config.placement_size(placement["scale"])
        line = placement.get("text") if title_lines is not None else page_slogan
        line = str(line or "").strip()
        if title_cfg.get("style_source", "library") == "ai_mimic_reference":
            return generator.generate_title_image(
                line, reference_image=ref_rgba, out_size=size,
            )
        title_style = title_cfg.get("style") or "random"
        if title_style == "random" and resolved_random_title_style:
            title_style = resolved_random_title_style
        return generator.generate_title_image(line, title_style, out_size=size)

    def _titles():
        if title_mode == "ai_integrated":
            return []
        if title_lines is not None:
            images = []
            for line in title_lines:
                if not str(line.get("text") or "").strip():
                    images.append("")
                    continue
                images.append(_one_title(line))
            return images
        if not page_slogan or not placements:
            return []
        return [_one_title(placement) for placement in placements]

    with ThreadPoolExecutor(max_workers=2) as pool:
        store_future = pool.submit(_store)
        title_future = pool.submit(_titles)
        store_img = store_future.result()
        title_images = title_future.result()

    pasted = False
    failures: list[int] = []
    paste_at = title_lines if title_lines is not None else placements
    for index, (placement, title_img) in enumerate(zip(paste_at, title_images), start=1):
        if title_img == "" or (
            title_lines is not None and not str(placement.get("text") or "").strip()
        ):
            continue
        if not title_img:
            failures.append(index)
            continue
        store_img = generator.compose_final(
            store_img, title_img, int(placement["x"]), int(placement["y"]),
        )
        pasted = True
    if not pasted and title_mode != "ai_integrated" and page_slogan and placements:
        logger.warning(f"模板页 {tpl_page.get('index')} 标题生成失败，仅输出底图")
    elif failures:
        logger.warning(_title_miss_note(failures))

    return store_img
