import json
import logging
import tempfile
import time
from datetime import datetime
from pathlib import Path
from PIL import Image
from google.genai import types
import config
import text_overlay
from .prompt_builder import (
    resolve_palette_index,
    palette_label,
    PERSON_MODE_REPLACE,
    PERSON_MODE_OVERLAY,
    _BLOCKED_REASONS,
    _pick_style_panel,
    _pick_model_ref,
    _gender_for_index,
    _build_background_contents,
    build_background_prompt,
    _loosest_safety_settings,
    _model_refs,
)
from .image_utils import (
    THEME_STICKER_TYPES,
    _finalize_composite,
    _has_white_block_artifact,
    _normalize_sticker_type,
    resolve_person_mode,
    should_force_corner_model,
)
from .vertex_client import (
    _ai_generate_corner_model,
    _extract_image,
    _diagnose_no_image,
    _is_input_image_person_block,
    _append_generation_log,
)
from .openai_image_client import (
    _openai_generate_corner_model,
)
from .photo_locator import (
    locate_largest_embedded_photo,
    replace_photo_in_box,
)
from .model_backend import get_model_backend
from .cache_manager import (
    get_bg_cache,
    save_bg_cache,
)
from .overrides import apply_page_override, resolve_model_override

logger = logging.getLogger(__name__)

_THEME_CACHE = {}

def _get_ai_theme(product: dict, client) -> dict | None:
    product_id = product.get("id") or ""
    product_name = product.get("name", product_id).split("--")[0].strip()
    product_type = product.get("type") or "App"
    product_intro = product.get("intro") or product.get("name", product_id)
    
    key = (product_name, product_type, product_intro)
    if key in _THEME_CACHE:
        return _THEME_CACHE[key]
        
    pages = product.get("pages") or []
    pages_list = []
    for pg in pages:
        p_idx = pg.get("index")
        p_name = pg.get("page") or ""
        p_title = pg.get("title") or ""
        pages_list.append(f"- Page {p_idx} ({p_name}): title is '{p_title}'")
    pages_info = "\n".join(pages_list)

    logger.info(f"正在调用 LLM (gemini-3.5-flash, low thinking) 分析产品主题: {product_name} ({product_type})...")
    allowed_ids = ", ".join(THEME_STICKER_TYPES)

    prompt = f"""
We have a product:
Name: "{product_name}"
Type: "{product_type}"
Description & Capabilities: "{product_intro}"
Screenshots & Page Titles:
{pages_info}

Please generate a JSON object with the following fields:
1. "theme_palette": A descriptive prompt fragment detailing a beautiful, vibrant background palette description (including 2-3 matching colors or gradient style) that matches the product name, type, and capabilities.
2. "theme_backflow": A descriptive prompt fragment detailing the lighting, overlays matching the product theme.
3. "theme_decorations": A descriptive prompt fragment detailing 3-4 specific cute, glossy 3D emoji icons for the BACKGROUND image generator, placed around the central phone mockup (upper-left, upper-right, left/right middle). Do NOT mention compact mirrors, lip gloss balls, or round droplet orbs.
4. "theme_stickers": EXACTLY 2 sticker type IDs for code-rendered glossy 3D emoji overlays placed OUTSIDE the phone screen (never on the screen). Read "Description & Capabilities" carefully and pick the two MOST representative icons. Allowed values ONLY: {allowed_ids}. Examples: beauty/lip color app -> ["lipstick","star"]; rainy mood diary -> ["cloud","heart"]; wardrobe diary -> ["hanger","star"]; coffee ritual app -> ["coffee","heart"]; desk ergonomics journal -> ["note","star"]. Prefer two different types when possible; use "star" as the second accent if unsure.

Ensure the output is valid JSON matching this schema:
{{
  "theme_palette": "string",
  "theme_backflow": "string",
  "theme_decorations": "string",
  "theme_stickers": ["string", "string"]
}}
Do not include any other markdown formatting outside the json block, return raw JSON.
"""
    try:
        resp = client.models.generate_content(
            model="gemini-3.5-flash",
            contents=prompt,
            config=types.GenerateContentConfig(
                thinking_config=types.ThinkingConfig(thinking_level="low"),
                response_mime_type="application/json",
                response_schema=dict(
                    type="OBJECT",
                    properties=dict(
                        theme_palette=dict(type="STRING"),
                        theme_backflow=dict(type="STRING"),
                        theme_decorations=dict(type="STRING"),
                        theme_stickers=dict(
                            type="ARRAY",
                            items=dict(
                                type="STRING",
                                enum=list(THEME_STICKER_TYPES),
                            ),
                        ),
                    ),
                    required=[
                        "theme_palette",
                        "theme_backflow",
                        "theme_decorations",
                        "theme_stickers",
                    ],
                )
            )
        )
        data = json.loads(resp.text)
        raw_stickers = data.get("theme_stickers") or []
        normalized: list[str] = []
        for item in raw_stickers:
            t = _normalize_sticker_type(str(item))
            if t and t not in normalized:
                normalized.append(t)
        data["theme_stickers"] = normalized[:2] if normalized else ["star", "star"]
        logger.info(f"LLM 主题分析成功: palette={data.get('theme_palette', '')[:60]}... stickers={data['theme_stickers']}")
        _THEME_CACHE[key] = data
        return data
    except Exception as e:
        logger.warning(f"调用 LLM 分析主题失败，将回退使用本地预设规则: {e}")
        return None


def generate_single(product: dict, page: dict, variant: int = 0,
                    aspect_ratio: str = "9:16", max_retries: int = 2,
                    model: str | None = None, tag: str | None = None,
                    batch_stamp: str | None = None,
                    palette_index: int | None = None,
                    color_family: str | None = None,
                    layout_id: str | None = None,
                    background_source: str | None = None,
                    overrides: dict | None = None,
                    text_style_id: str | None = None,
                    model_spec_id: str | None = None,
                    bg_prompt_id: str | None = None,
                    model_backend_id: str | None = None) -> dict:
    """
    生成单张商店图。返回:
        {"ok":True, "path": "...", "filename": "...", "prompt": "..."}
      或
        {"ok":False, "error": "...", "prompt": "..."}
    """
    client = config.get_client()
    model_id = config.resolve_model(model)
    person_gen = config.resolve_person_generation(model_id)

    def _load_img(p: str):
        with Image.open(p) as im:
            return im.convert("RGB")

    style_panel = _pick_style_panel(page.get("index", 1))
    shot = page.get("screenshot")
    if product.get("id") == "livia":
        idx = page.get("index", 1)
        if idx in (1, 2, 3):
            model_ref = str(config.ASSETS_DIR / "female_models" / "model_03.png")
        else:
            model_ref = str(config.ASSETS_DIR / "male_models" / "model_04.png")
        person_mode = PERSON_MODE_OVERLAY
    else:
        model_ref = _pick_model_ref(page.get("index", 1), variant)
        person_mode = resolve_person_mode(page, shot)

    # 人物图本地覆盖（三级解析的前两级：页 → 全局）。命中则凌驾 livia 特例与
    # _pick_model_ref，作为本页最终 model_ref，供屏内换人与角落模特两步共用。
    mo_path, model_is_user_upload = resolve_model_override(page, product)
    if mo_path:
        model_ref = mo_path
        logger.info(f"使用本地上传人物图覆盖 model_ref: {Path(mo_path).name}")

    # 启发式判定（auto 基线）→ 应用本页 override（显隐三态/开关）。
    # 必须在 replace 预处理与 input_meta 之前完成，使后续判断读到覆盖后的值。
    auto_force_corner = should_force_corner_model(page, shot, person_mode)
    (person_mode, force_corner_overlay, show_headline, show_stickers,
     show_subtitle, model_override) = apply_page_override(
        person_mode, auto_force_corner, overrides,
    )

    pi = (
        palette_index
        if palette_index is not None
        else resolve_palette_index(variant, color_family)
    )

    # 解析布局策略；未知/缺省回退默认 centered_top（与历史输出像素一致）。
    from .layouts import get_layout
    layout_obj = get_layout(layout_id)
    # 文字样式预设；未知/缺省回退默认（与 layout 同模式，不传即像素级不变）。
    from .text_style import get_text_style
    text_style_obj = get_text_style(text_style_id)
    # 模特预设；未知/缺省回退默认（与 layout/text_style 同模式，不传即历史行为）。
    # 再把本页 override 的 side/scale 合并进所选预设：每页覆盖凌驾全局所选预设，
    # 空 override → 原预设不变（零漂移）。合并后整体作为 model_spec 下传。
    from .model_spec import get_model_spec
    model_spec_obj = get_model_spec(model_spec_id)
    if model_override:
        import dataclasses
        model_spec_obj = dataclasses.replace(model_spec_obj, **model_override)

    # 模特生成后端：决定右下角模特图「由谁生成」。未知/缺省回退默认 gemini（零漂移）。
    # gemini = 现有 Vertex 原生；chatgpt_image = OpenAI Images 透明背景人像。
    model_backend = get_model_backend(model_backend_id)

    # 背景 prompt 池：把 bg_prompt_id 解析为「可变描述」片段下传给背景生成。
    # 未知/缺省回退内置默认片段（_BUILTIN[0]）；背景已与主题解耦。
    from .bg_prompt import get_bg_fragment
    bg_fragment = get_bg_fragment(bg_prompt_id)

    # 本地背景：background_source == "upload" 时，按「页背景 → 项目全局背景」优先级解析；
    # 命中则跳过 AI 背景生成；找不到则回退 AI 生成（local_bg_path 保持 None）。
    local_bg_path = None
    if (background_source or "ai") == "upload":
        cand = page.get("background") or product.get("background_global")
        if cand and Path(cand).exists():
            local_bg_path = cand
            logger.info(f"使用本地上传背景: {Path(local_bg_path).name}")
        else:
            logger.info("background_source=upload 但未找到本地背景图，回退 AI 生成")

    app_layer_path = shot
    replace_prompt = None

    cfg = types.GenerateContentConfig(
        response_modalities=["IMAGE"],
        temperature=config.IMAGE_TEMPERATURE,
        image_config=types.ImageConfig(
            aspect_ratio=aspect_ratio,
            person_generation=person_gen,
        ),
        safety_settings=_loosest_safety_settings(),
    )

    last_err = None
    last_reason = None
    last_detail = ""
    last_diag = None
    ref_modes = config.ref_modes_for_model(model_id)
    last_ref_mode = ref_modes[0]

    if (
        person_mode == PERSON_MODE_REPLACE
        and shot
        and Path(shot).exists()
        and model_ref
        and Path(model_ref).exists()
    ):
        # 屏内换图新流程：定位 → 生成 → 回填（生成模型再也碰不到 UI，根除版式漂移）。
        # 启发式 resolve_person_mode 已做粗筛（省 VLM 调用）；这里在 REPLACE 候选上用
        # VLM 精确定位 + 二次确认占屏比，双重判据达标才换，否则当场回退 OVERLAY。
        loc = locate_largest_embedded_photo(client, shot)
        if loc and loc["area_frac"] >= config.UI_PHOTO_AREA_THRESHOLD:
            scene = loc.get("label") or ""
            from .prompt_builder import build_replace_prompt
            replace_prompt = build_replace_prompt(page, scene=scene or None)
            out = replace_photo_in_box(
                client, model_id, shot, loc["box_px"], model_ref, page, scene,
            )
            if out:
                app_layer_path = out
            else:
                logger.warning("框内生成失败，回退 OVERLAY（用原始截图，不做屏内换）")
                person_mode = PERSON_MODE_OVERLAY
        else:
            why = "未定位到内嵌大图" if not loc else f"占屏比 {loc['area_frac']:.4f} < 阈值"
            logger.info(f"{why}，回退 OVERLAY（用原始截图，不做屏内换）")
            person_mode = PERSON_MODE_OVERLAY

    ai_theme = _get_ai_theme(product, client)

    for ref_mode in ref_modes:
        last_ref_mode = ref_mode
        prompt = build_background_prompt(
            product, page, variant, ref_mode=ref_mode, palette_index=pi,
            force_corner_overlay=force_corner_overlay,
            ai_theme=ai_theme,
            background_hint=layout_obj.background_hint(),
            bg_fragment=bg_fragment,
        )
        contents = _build_background_contents(
            prompt, ref_mode, style_panel, _load_img,
        )
        input_meta = {
            "palette_index": pi,
            "color_family": color_family,
            "palette_label": palette_label(pi),
            "person_mode": person_mode,
            "force_corner_overlay": force_corner_overlay,
            "style_panel": style_panel if ref_mode == "background_style" else None,
            "model_ref": model_ref,
            "screenshot": shot,
            "app_layer": app_layer_path,
            "corner_model_paste": force_corner_overlay,
            "ref_mode": ref_mode,
            "replace_prompt": replace_prompt,
            "person_generation": person_gen,
            "model_is_user_upload": model_is_user_upload,
            "show_headline": show_headline,
            "show_stickers": show_stickers,
            "overrides": overrides,
        }

        # Background caching check（本地背景不参与 AI 缓存）
        if local_bg_path:
            cache_file, cached_data = None, None
        else:
            cache_file, cached_data = get_bg_cache(
                product["id"], batch_stamp, variant, tag, layout_id=layout_id,
            )

        for attempt in range(max_retries + 1):
            try:
                if local_bg_path:
                    # 本地上传背景：直接读取字节作为底图，跳过 AI 背景生成。
                    data = Path(local_bg_path).read_bytes()
                elif cached_data:
                    data = cached_data
                else:
                    resp = client.models.generate_content(
                        model=model_id,
                        contents=contents,
                        config=cfg,
                    )
                    data = _extract_image(resp)
                    if data and cache_file:
                        save_bg_cache(cache_file, data)

                if not data:
                    if local_bg_path:
                        last_err = "Local background image is empty"
                        last_reason = "LOCAL_BG_EMPTY"
                    elif not cached_data:
                        diag = _diagnose_no_image(resp)
                        last_diag = diag
                        last_err = diag["error"]
                        last_reason = diag["reason"]
                        last_detail = diag.get("detail") or ""
                        if diag["blocked"] and _is_input_image_person_block(diag):
                            break  # Break attempt loop, try fallback ref_mode
                        if diag["blocked"]:
                            break
                    else:
                        last_err = "Cached background data is empty"
                        last_reason = "CACHE_EMPTY"
                    continue

                if tag:
                    out_dir = config.OUTPUT_DIR / product["id"] / "_compare"
                    out_dir.mkdir(parents=True, exist_ok=True)
                    stamp = datetime.now().strftime("%Y%m%d_%H%M%S%f")
                    safe_model = model_id.replace(".", "-")
                    filename = (f"{product['id']}_p{page.get('index', 0)}"
                                f"_v{variant + 1}_{safe_model}_{stamp}.png")
                    rel_path = f"{product['id']}/_compare/{filename}"
                else:
                    out_dir = config.OUTPUT_DIR / product["id"]
                    out_dir.mkdir(parents=True, exist_ok=True)
                    stamp = batch_stamp or datetime.now().strftime("%Y%m%d_%H%M%S%f")
                    filename = f"{product['id']}_p{page.get('index', 0)}_v{variant + 1}_{stamp}.png"
                    rel_path = f"{product['id']}/{filename}"
                out_path = out_dir / filename
                tmp_out_path = out_path.with_suffix(".tmp.png")
                with open(tmp_out_path, "wb") as f:
                    f.write(data)

                # Step A: AI corner model generation
                generated_corner: str | None = None
                if force_corner_overlay and not model_is_user_upload:
                    try:
                        gender = _gender_for_index(page.get("index", 1))
                        pick_refs = _model_refs(gender)[:2]
                        if model_backend.kind == "chatgpt_image":
                            # OpenAI Images：透明背景人像，httpx 直连，自带凭证/base_url。
                            generated_corner = _openai_generate_corner_model(
                                pick_refs, product, page,
                            )
                        else:
                            generated_corner = _ai_generate_corner_model(
                                client, model_id, cfg, pick_refs,
                                product, page, _load_img,
                            )
                    except Exception as ce:  # noqa: BLE001
                        logger.warning(f"AI 模特生成异常，将回退使用 model_ref: {type(ce).__name__}: {ce}")

                # Step B: PIL layers compositing
                try:
                    _finalize_composite(
                        str(tmp_out_path), app_layer_path or "", person_mode, model_ref,
                        force_corner_overlay=force_corner_overlay,
                        product=product,
                        page=page,
                        variant=variant,
                        corner_model_path=generated_corner,
                        ai_theme=ai_theme,
                        layout=layout_obj,
                        show_stickers=show_stickers,
                        model_is_user_upload=model_is_user_upload,
                        model_spec=model_spec_obj,
                    )
                except Exception as pe:  # noqa: BLE001
                    logger.warning(f"固定图层合成失败: {type(pe).__name__}: {pe}")

                # Step C: Headline text overlay
                if show_headline:
                    try:
                        accent = config.PALETTE_ACCENTS[pi % len(config.PALETTE_ACCENTS)] if hasattr(config, 'PALETTE_ACCENTS') else (255, 230, 100)
                        # Use local accents if config doesn't have it (we defined it in prompt_builder)
                        from .prompt_builder import PALETTE_ACCENTS as LOCAL_ACCENTS
                        accent = LOCAL_ACCENTS[pi % len(LOCAL_ACCENTS)]
                        # 截图尺寸用于布局推导文案带（吸底等布局需真实 frame）。
                        app_size = None
                        if app_layer_path and Path(app_layer_path).exists():
                            try:
                                with Image.open(app_layer_path) as _ashot:
                                    app_size = _ashot.size
                            except Exception:  # noqa: BLE001
                                app_size = None
                        text_overlay.add_headline(
                            str(tmp_out_path), page.get("title", ""), accent_rgb=accent,
                            layout_obj=layout_obj, app_size=app_size,
                            style=text_style_obj,
                            show_subtitle=show_subtitle,
                        )
                    except Exception as te:  # noqa: BLE001
                        logger.warning(f"文案叠加失败: {type(te).__name__}: {te}")

                # Replace temporary output with actual output
                try:
                    tmp_out_path.replace(out_path)
                except Exception:
                    import shutil
                    shutil.move(str(tmp_out_path), str(out_path))

                if _has_white_block_artifact(str(out_path)):
                    _append_generation_log({
                        "ok": True,
                        "product_id": product["id"],
                        "page_index": page.get("index"),
                        "variant": variant + 1,
                        "model": model_id,
                        "rel_path": rel_path,
                        "batch_stamp": stamp,
                        "warning": "ARTIFACT_WHITE_BLOCK_DETECTED",
                    })

                _append_generation_log({
                    "ok": True,
                    "product_id": product["id"],
                    "page_index": page.get("index"),
                    "variant": variant + 1,
                    "model": model_id,
                    "rel_path": rel_path,
                    "batch_stamp": stamp,
                    "inputs": input_meta,
                })

                # —— 结果页重合成：持久化中间图层 + 参数快照（失败不影响产出）——
                try:
                    from . import layers_store as _ls
                    _stem = _ls._stem(rel_path)
                    _pid = product["id"]
                    # 背景层：data 是贴手机/模特/文字之前的纯背景字节。
                    _ls.save_layer_bytes(_ls.bg_path(_pid, _stem), data)
                    # 截图层：replace 合成后的截图（或原始截图）。
                    has_app = False
                    if app_layer_path:
                        has_app = _ls.save_layer_copy(
                            _ls.app_path(_pid, _stem), app_layer_path
                        )
                    # 模特图：优先 AI 生成的角落模特，否则用 model_ref（用户上传或系统挑）。
                    has_model = False
                    _model_src = generated_corner or (model_ref if force_corner_overlay else None)
                    if _model_src:
                        has_model = _ls.save_layer_copy(
                            _ls.model_path(_pid, _stem), _model_src
                        )
                    _ls.save_meta(_pid, _stem, {
                        "product_id": _pid,
                        "page_index": page.get("index"),
                        "variant": variant + 1,
                        "batch_stamp": stamp,
                        "layout_id": layout_id,
                        "text_style_id": text_style_id,
                        "model_spec_id": model_spec_id,
                        "model_backend_id": model_backend.id,
                        "bg_prompt_id": bg_prompt_id,
                        "show_subtitle": show_subtitle,
                        "show_headline": show_headline,
                        "show_stickers": show_stickers,
                        "title": page.get("title", ""),
                        "person_mode": person_mode,
                        "force_corner_overlay": force_corner_overlay,
                        # 即时调整新增：重画底图源与模特显隐三态的当前值。
                        # background_source 恒为 "ai"——生成落盘的 __bg.png 是重画基础底图
                        # （无论它由 AI 还是上传背景产出）；"upload" 指 recompose 期间新传的
                        # __bg_user.png 覆盖层，生成时尚不存在。
                        # show_model 生成时取 force_corner_overlay；老快照缺该字段时
                        # recompose 回退 force_corner_overlay，保持向后兼容。
                        "background_source": "ai",
                        "show_model": bool(force_corner_overlay),
                        "model_is_user_upload": model_is_user_upload,
                        "palette_index": pi,
                        "color_family": color_family,
                        "ai_theme": ai_theme,
                        "has_bg": True,
                        "has_app": has_app,
                        "has_model": has_model,
                    })
                except Exception as le:  # noqa: BLE001
                    logger.warning(f"图层持久化失败（不影响产出）: {type(le).__name__}: {le}")

                return {
                    "ok": True,
                    "path": str(out_path),
                    "filename": filename,
                    "rel_path": rel_path,
                    "prompt": prompt,
                    "person_mode": person_mode,
                    "page_index": page.get("index"),
                    "title": page.get("title"),
                    "variant": variant + 1,
                    "model": model_id,
                    "batch_stamp": stamp,
                    "batch": stamp,
                }
            except Exception as e:  # noqa: BLE001
                last_err = f"{type(e).__name__}: {e}"
                last_reason = "EXCEPTION"
                last_detail = str(e)
                err_msg = last_err.lower()
                if "429" in err_msg or "resource_exhausted" in err_msg or "exhausted" in err_msg or "quota" in err_msg:
                    sleep_time = 12 * (attempt + 1)
                    logger.warning(f"遭遇 Vertex AI 429/频率配额超限错误，等待 {sleep_time} 秒后重试... (Attempt {attempt+1}/{max_retries+1})")
                    time.sleep(sleep_time)
                else:
                    time.sleep(1.5 * (attempt + 1))

        if last_diag and _is_input_image_person_block(last_diag):
            if ref_mode != ref_modes[-1]:
                continue
            break
        if last_diag and last_diag.get("blocked"):
            break
        if last_reason == "EXCEPTION":
            break

    is_blocked = (
        last_diag.get("blocked", False) if last_diag
        else (last_reason in _BLOCKED_REASONS if last_reason else False)
    )

    artifact = None
    try:
        fail_dir = config.LOG_DIR / "failures"
        fail_dir.mkdir(exist_ok=True)
        fail_stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_reason = (last_reason or "FAIL").replace("/", "-")[:40]
        artifact_name = (
            f"{fail_stamp}_{product['id']}_p{page.get('index', 0)}"
            f"_v{variant + 1}_{safe_reason}.json"
        )
        payload = {
            "product_id": product["id"],
            "product_name": product.get("name"),
            "page_index": page.get("index"),
            "page": page.get("page"),
            "title": page.get("title"),
            "variant": variant + 1,
            "model": model_id,
            "reason": last_reason,
            "blocked": is_blocked,
            "error": last_err,
            "detail": last_detail,
            "batch_stamp": batch_stamp or stamp,
            "inputs": input_meta,
            "prompt": prompt,
            "person_generation": person_gen,
            "ref_mode": last_ref_mode,
        }
        artifact_path = fail_dir / artifact_name
        artifact_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        artifact = f"failures/{artifact_name}"
    except OSError:
        pass

    _append_generation_log({
        "ok": False,
        "product_id": product["id"],
        "page_index": page.get("index"),
        "variant": variant + 1,
        "model": model_id,
        "reason": last_reason,
        "blocked": is_blocked,
        "error": last_err,
        "detail": last_detail,
        "batch_stamp": batch_stamp or stamp,
        "inputs": input_meta,
        "artifact": artifact,
    })

    return {
        "ok": False,
        "error": last_err or "未知错误",
        "detail": last_detail,
        "prompt": prompt,
        "reason": last_reason,
        "blocked": is_blocked,
        "page_index": page.get("index"),
        "title": page.get("title"),
        "variant": variant + 1,
        "model": model_id,
        "batch_stamp": batch_stamp or stamp,
    }


def preview_bg_prompt(fragment: str, model: str | None = None,
                      aspect_ratio: str = "9:16") -> dict:
    """仅用所选 fragment 生成一张纯 AI 背景底图（不贴手机/模特/文字），供管理页预览。

    与 generate_single 共用 build_background_prompt 的结构铁律，但跳过 PIL 合成与
    持久化——只跑「fragment → 背景 prompt → 图像模型 → 落盘 previews/」最短链路。

    返回 {"ok": True, "rel_path": "_bg_previews/<file>.png"} 或 {"ok": False, "error": ...}。
    rel_path 走 /outputs/ 静态路由可直接预览（previews 目录在 OUTPUT_DIR 下）。
    """
    client = config.get_client()
    model_id = config.resolve_model(model)
    person_gen = config.resolve_person_generation(model_id)

    # 最小 product/page：build_background_prompt 只读 name/type/page 文案，与主题无关。
    product = {"id": "_preview", "name": "Preview", "type": "App"}
    page = {"index": 1, "page": "preview", "title": ""}

    prompt = build_background_prompt(
        product, page, variant=0, ref_mode="background_only",
        palette_index=0, force_corner_overlay=False,
        ai_theme=None, background_hint=None,
        bg_fragment=(fragment or None),
    )

    cfg = types.GenerateContentConfig(
        response_modalities=["IMAGE"],
        temperature=config.IMAGE_TEMPERATURE,
        image_config=types.ImageConfig(
            aspect_ratio=aspect_ratio,
            person_generation=person_gen,
        ),
        safety_settings=_loosest_safety_settings(),
    )

    try:
        resp = client.models.generate_content(
            model=model_id, contents=[prompt], config=cfg,
        )
        data = _extract_image(resp)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}

    if not data:
        diag = _diagnose_no_image(resp)
        return {"ok": False, "error": diag.get("error") or "无图像返回",
                "reason": diag.get("reason"), "blocked": diag.get("blocked", False)}

    out_dir = config.OUTPUT_DIR / "_bg_previews"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S%f")
    filename = f"preview_{stamp}.png"
    out_path = out_dir / filename
    tmp = out_path.with_suffix(".tmp.png")
    tmp.write_bytes(data)
    tmp.replace(out_path)

    return {"ok": True, "rel_path": f"_bg_previews/{filename}", "prompt": prompt}


def generate_bg_image_bytes(product: dict, page: dict, meta: dict | None = None,
                            model: str | None = None,
                            aspect_ratio: str = "9:16") -> dict:
    """只生成一张纯 AI 背景底图的字节（不贴手机/模特/文字、不落盘、不写缓存）。

    供「行级重生背景」复用：AI 只负责造背景，换图交给纯 PIL 的 recompose_single。
    与 generate_single 的背景生成共用同一套 build_background_prompt 结构铁律，并尽量
    贴合真实上下文——从 meta 回落 palette_index / bg_prompt_id / layout_id /
    force_corner_overlay，使新背景与原图的留白/配色取向一致。

    返回 {"ok": True, "data": <bytes>} 或 {"ok": False, "error": ..., "reason": ...}。
    """
    from .layouts import get_layout
    from .bg_prompt import get_bg_fragment

    meta = meta or {}
    client = config.get_client()
    model_id = config.resolve_model(model)
    person_gen = config.resolve_person_generation(model_id)

    pi = int(meta.get("palette_index", 0))
    variant = int(meta.get("variant", 1)) - 1
    layout_obj = get_layout(meta.get("layout_id"))
    bg_fragment = get_bg_fragment(meta.get("bg_prompt_id"))
    ai_theme = _get_ai_theme(product, client)
    force_corner = bool(meta.get("show_model",
                                 meta.get("force_corner_overlay", False)))

    # ref_mode 固定 background_only：纯文本 prompt 产背景，不引入参考图分支，
    # 与 recompose「只换底图」的语义最契合。
    prompt = build_background_prompt(
        product, page, variant, ref_mode="background_only", palette_index=pi,
        force_corner_overlay=force_corner, ai_theme=ai_theme,
        background_hint=layout_obj.background_hint(), bg_fragment=bg_fragment,
    )

    cfg = types.GenerateContentConfig(
        response_modalities=["IMAGE"],
        temperature=config.IMAGE_TEMPERATURE,
        image_config=types.ImageConfig(
            aspect_ratio=aspect_ratio,
            person_generation=person_gen,
        ),
        safety_settings=_loosest_safety_settings(),
    )

    try:
        resp = client.models.generate_content(
            model=model_id, contents=[prompt], config=cfg,
        )
        data = _extract_image(resp)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}

    if not data:
        diag = _diagnose_no_image(resp)
        return {"ok": False, "error": diag.get("error") or "无图像返回",
                "reason": diag.get("reason"), "blocked": diag.get("blocked", False)}

    return {"ok": True, "data": data}


def recompose_single(rel_path: str, product_id: str, params: dict) -> dict:
    """纯 PIL 重合成：用持久化图层 + 新参数原位重画该图，零 AI。

    params 可含：layout_id / text_style_id / model_spec_id / subtitle(on/off) /
    stickers(on/off) / headline(on/off) / title / model_box(模特自由定位框
    {x_frac,y_frac,w_frac})。缺省项回落 meta 快照。

    返回 {"ok": True, "rel_path": ...} 或 {"ok": False, "error": ...}。
    全程不 import / 不调用任何 AI client——这是 recompose 的核心契约。
    """
    import shutil
    from . import layers_store as ls
    from .layouts import get_layout
    from .text_style import get_text_style
    from .model_spec import get_model_spec
    from .overrides import resolve_toggle
    from .prompt_builder import PALETTE_ACCENTS

    stem = ls._stem(rel_path)
    if not ls.has_layers(product_id, stem):
        return {"ok": False, "error": "NO_LAYERS",
                "detail": "该图无持久化图层，请用「重试」重新生成"}

    meta = ls.load_meta(product_id, stem) or {}

    # 目标产出路径（原位替换）。rel_path 形如 <pid>/<file>.png。
    out_path = config.OUTPUT_DIR / rel_path
    if not out_path.parent.exists():
        return {"ok": False, "error": "OUTPUT_MISSING"}

    tmp_out = out_path.with_suffix(".recompose.tmp.png")

    # 1) 背景层 → tmp 底图。按 background_source 选底图源：
    #    "upload" 且 __bg_user.png 存在 → 用用户上传的覆盖层；
    #    否则（"ai" 或 upload 覆盖层缺失）→ 回退只读的 __bg.png。
    bg_source = (params.get("background_source")
                 or meta.get("background_source") or "ai")
    bg_user = ls.bg_user_path(product_id, stem)
    if bg_source == "upload" and bg_user.exists():
        bg = bg_user
    else:
        bg_source = "ai"
        bg = ls.bg_path(product_id, stem)
    if not bg.exists():
        return {"ok": False, "error": "NO_BG_LAYER"}
    shutil.copyfile(bg, tmp_out)

    # 2) 解析参数（新参数优先，缺省回落 meta）。
    layout_id = params.get("layout_id") or meta.get("layout_id")
    text_style_id = params.get("text_style_id") or meta.get("text_style_id")
    model_spec_id = params.get("model_spec_id") or meta.get("model_spec_id")
    # 背景描述 id：recompose 不重生背景，仅做快照一致性回填（下次下拉初值）；
    # 缺省回落 meta。要据新描述重画背景属 AI 范畴，走 retry。
    bg_prompt_id = params.get("bg_prompt_id") or meta.get("bg_prompt_id")
    layout_obj = get_layout(layout_id)
    text_style_obj = get_text_style(text_style_id)
    model_spec = get_model_spec(model_spec_id)

    # 模特自由定位框（前端拖拽/缩放）：请求带 model_box 优先，缺省回落 meta.model_box。
    # 三个 *_frac 齐全才合并进 model_spec（凌驾预设的 side/scale）；否则 model_spec 走预设。
    # 例外：请求显式选了 model_spec_id（预设）→ 视为「回到预设」，清掉自由定位框，
    # 否则拖拽过一次后预设下拉会被 meta.model_box 永久压制、再选预设无效。
    model_box = params.get("model_box")
    if model_box is None and not params.get("model_spec_id"):
        model_box = meta.get("model_box")
    if isinstance(model_box, dict) and all(
        model_box.get(k) is not None for k in ("x_frac", "y_frac", "w_frac")
    ):
        import dataclasses
        try:
            model_spec = dataclasses.replace(
                model_spec,
                x_frac=float(model_box["x_frac"]),
                y_frac=float(model_box["y_frac"]),
                w_frac=float(model_box["w_frac"]),
            )
        except (TypeError, ValueError):
            model_box = None  # 非法值 → 丢弃，回落预设
    else:
        model_box = None

    show_headline = resolve_toggle(params.get("headline"), bool(meta.get("show_headline", True)))
    show_stickers = resolve_toggle(params.get("stickers"), bool(meta.get("show_stickers", True)))
    show_subtitle = resolve_toggle(params.get("subtitle"), bool(meta.get("show_subtitle", True)))
    title = params.get("title") if params.get("title") is not None else meta.get("title", "")

    app_layer = ls.app_path(product_id, stem)
    app_layer_path = str(app_layer) if app_layer.exists() else None
    model_layer = ls.model_path(product_id, stem)
    has_model_layer = model_layer.exists()
    # 模特显隐三态：show_model 参数（on/off/""）优先；空则回落 meta.show_model，
    # 老快照缺该字段时再回落 force_corner_overlay（向后兼容）。最终还需 ∧ 图层存在。
    show_model_default = bool(meta.get("show_model",
                                       meta.get("force_corner_overlay", False)))
    show_model = resolve_toggle(params.get("show_model"), show_model_default)
    force_corner = show_model and has_model_layer
    model_is_user_upload = bool(meta.get("model_is_user_upload"))
    variant = int(meta.get("variant", 1)) - 1
    pi = int(meta.get("palette_index", 0))
    ai_theme = meta.get("ai_theme")

    # 重建最小 product/page（_finalize_composite 的贴纸路径要读 page.index/title）。
    page = {"index": meta.get("page_index", 1), "title": title}
    product = {"id": product_id}

    try:
        # 3) 贴手机 + 模特 + 贴纸（纯 PIL）。
        #    用户上传的模特图当作 model_ref（保留 alpha 直贴）；
        #    AI 模特图当作 corner_model_path（白底抠图）。
        _finalize_composite(
            str(tmp_out), app_layer_path or "", meta.get("person_mode", PERSON_MODE_OVERLAY),
            str(model_layer) if has_model_layer else None,
            force_corner_overlay=force_corner,
            product=product, page=page, variant=variant,
            corner_model_path=(str(model_layer)
                               if (has_model_layer and not model_is_user_upload) else None),
            ai_theme=ai_theme, layout=layout_obj, show_stickers=show_stickers,
            model_is_user_upload=model_is_user_upload, model_spec=model_spec,
        )
        # 4) 标题（纯 PIL）。
        if show_headline and title:
            accent = PALETTE_ACCENTS[pi % len(PALETTE_ACCENTS)]
            app_size = None
            if app_layer_path and Path(app_layer_path).exists():
                try:
                    with Image.open(app_layer_path) as _a:
                        app_size = _a.size
                except Exception:  # noqa: BLE001
                    app_size = None
            text_overlay.add_headline(
                str(tmp_out), title, accent_rgb=accent,
                layout_obj=layout_obj, app_size=app_size,
                style=text_style_obj, show_subtitle=show_subtitle,
            )
        # 5) 原子替换。
        tmp_out.replace(out_path)
    except Exception as e:  # noqa: BLE001
        if tmp_out.exists():
            try:
                tmp_out.unlink()
            except OSError:
                pass
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}

    # 重合成后更新 meta 快照（下拉初值随之改变）。
    meta.update({
        "layout_id": layout_id, "text_style_id": text_style_id,
        "model_spec_id": model_spec_id, "show_subtitle": show_subtitle,
        "show_headline": show_headline, "show_stickers": show_stickers,
        "title": title,
        # 即时调整新增：回写本次重画的底图源与模特显隐，作下次 recompose 初值。
        "background_source": bg_source, "show_model": show_model,
        # 背景描述 id 快照回填（recompose 不重生背景，仅供下次下拉初值）。
        "bg_prompt_id": bg_prompt_id,
        # 模特自由定位框：本次用 box 重画则回写，供下次编辑器初值与重画回落。
        # 未用 box（走预设）则置 None，让下次回落预设。
        "model_box": model_box,
    })
    ls.save_meta(product_id, stem, meta)

    return {"ok": True, "rel_path": rel_path}
