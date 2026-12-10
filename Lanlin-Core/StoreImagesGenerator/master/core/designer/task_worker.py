"""后台生成任务执行器：默认 3 个任务同时跑（环境变量 DESIGNER_TASK_WORKERS），套内仍按页并行。

生成流程：
  0. 任务级：主题色与模特主题同时算，标题风格只随机一次
  每页并行（最多 5 页同时）：
    1. 屏内换女模特 与 slogan 文案 与 背景具体化 三件同时进行
    2. 底图生成 与 标题艺术字同时进行，再合成
    3. 保存 generated_{page_index}.png

    标题是模板发布后的运行时行为，不在设计阶段生成。
"""
from __future__ import annotations

import logging
import os
import queue
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from PIL import Image

from core.designer import draft_store, generator, layout_render, page_config, task_store
from core.designer.prompt_text import as_prompt_text, has_full_image_direction
from core.designer.gen_mark import close_designer_page, open_designer_page, submit_keeping_page

logger = logging.getLogger(__name__)

# 一套里多页同时出图。单页仍是「文案/换模特/背景具体化」然后「底图/标题」两段；多页一起跑时最多 5 页并行。
_PAGE_WORKERS = 5
# 设计台同时跑的生成任务数。套内逻辑不变。可通过环境变量 DESIGNER_TASK_WORKERS 覆盖。
_TASK_WORKERS = int(os.environ.get("DESIGNER_TASK_WORKERS", "3"))
_result_lock = threading.Lock()

_task_queue: queue.Queue[str] = queue.Queue()
_worker_threads: list[threading.Thread] = []
_reaper_thread: threading.Thread | None = None
_started = False
_reaper_started = False
# 本进程正在执行的任务。磁盘上其它 running 都视为孤儿（热重载/崩溃残留）。
_current_task_ids: set[str] = set()
_current_lock = threading.Lock()
# 孤儿 running 超过这个分钟数标失败，不再重试。
_STALE_RUNNING_MINUTES = 10
_REAPER_INTERVAL_SEC = 30


def enqueue(task_id: str) -> None:
    """将任务放入执行队列，如果 worker 未启动则自动启动。"""
    _task_queue.put(task_id)
    _ensure_worker()


def _ensure_worker() -> None:
    global _started
    alive = [thread for thread in _worker_threads if thread.is_alive()]
    if _started and len(alive) >= _TASK_WORKERS:
        _worker_threads[:] = alive
        _ensure_reaper()
        return
    _started = True
    _worker_threads[:] = alive
    while len(_worker_threads) < _TASK_WORKERS:
        thread = threading.Thread(
            target=_worker_loop, daemon=True,
            name=f"designer-gen-worker-{len(_worker_threads) + 1}",
        )
        _worker_threads.append(thread)
        thread.start()
    logger.info("生成任务 worker 已启动（同时 %s 套）", _TASK_WORKERS)
    _ensure_reaper()


def _ensure_reaper() -> None:
    """后台清扫磁盘上残留的 running，不依赖 worker 是否正阻塞在出图。"""
    global _reaper_started, _reaper_thread
    if _reaper_started and _reaper_thread and _reaper_thread.is_alive():
        return
    _reaper_started = True
    _reaper_thread = threading.Thread(target=_reaper_loop, daemon=True, name="designer-gen-reaper")
    _reaper_thread.start()


def _reaper_loop() -> None:
    while True:
        time.sleep(_REAPER_INTERVAL_SEC)
        try:
            n = reap_orphaned_running()
            if n:
                logger.info(f"清理了 {n} 个孤儿 running 任务")
        except Exception:
            logger.exception("清理孤儿生成任务失败")


def _task_age_minutes(started_at: str | None) -> float | None:
    if not started_at:
        return None
    try:
        started = datetime.fromisoformat(started_at)
    except ValueError:
        return None
    return (datetime.now(timezone.utc) - started).total_seconds() / 60


def _is_current_task(task_id: str) -> bool:
    with _current_lock:
        return task_id in _current_task_ids


def _mark_stale_error(task_id: str, age_min: float) -> None:
    task_store.update_status(
        task_id,
        task_store.STATUS_ERROR,
        error=f"任务执行超时（已运行 {int(age_min)} 分钟），可能因服务重启丢失",
    )
    logger.warning(f"标记超时任务 {task_id}（已运行 {int(age_min)} 分钟）")


def _requeue_running(task_id: str) -> None:
    task_store.update_status(
        task_id, task_store.STATUS_QUEUED, started_at=None, error=None,
    )
    enqueue(task_id)
    logger.info(f"重新入队孤儿 running 任务 {task_id}")


def recover_stale_tasks() -> int:
    """启动时恢复因进程重启而卡死的 queued / running 任务。

    running 且正由本进程 worker 执行的任务不动。其它 running 视为孤儿：
    超过 10 分钟标失败；未满 10 分钟（或缺少 started_at）重置为 queued 并重新入队。
    queued 一律重新入队。返回恢复的任务数。
    """
    recovered = 0
    for t in task_store.list_tasks(limit=100):
        if t["status"] not in ("queued", "running"):
            continue
        try:
            full = task_store.load_task(t["id"])
        except FileNotFoundError:
            continue
        if full["status"] == "running":
            if _is_current_task(full["id"]):
                continue
            age_min = _task_age_minutes(full.get("started_at"))
            if age_min is not None and age_min > _STALE_RUNNING_MINUTES:
                _mark_stale_error(full["id"], age_min)
                recovered += 1
                continue
            _requeue_running(full["id"])
            recovered += 1
            continue
        if full["status"] == "queued":
            enqueue(full["id"])
            recovered += 1
            logger.info(f"重新入队任务 {full['id']}")
    return recovered


def reap_orphaned_running() -> int:
    """把本进程未在执行、且 running 已超过 10 分钟的任务标为失败。"""
    reaped = 0
    for t in task_store.list_tasks(limit=100):
        if t["status"] != "running":
            continue
        if _is_current_task(t["id"]):
            continue
        try:
            full = task_store.load_task(t["id"])
        except FileNotFoundError:
            continue
        if full["status"] != "running" or _is_current_task(full["id"]):
            continue
        age_min = _task_age_minutes(full.get("started_at"))
        if age_min is None or age_min <= _STALE_RUNNING_MINUTES:
            continue
        _mark_stale_error(full["id"], age_min)
        reaped += 1
    return reaped


def _worker_loop() -> None:
    """持续从队列取任务并执行。"""
    while True:
        try:
            task_id = _task_queue.get(timeout=30)
        except queue.Empty:
            continue
        try:
            _execute_task(task_id)
        except Exception as e:
            logger.error(f"任务 {task_id} 执行异常：{type(e).__name__}: {e}\n{traceback.format_exc()}")
            try:
                task_store.update_status(task_id, task_store.STATUS_ERROR, error=str(e))
            except Exception:
                pass
        finally:
            _task_queue.task_done()


def _execute_task(task_id: str) -> None:
    """执行一个生成任务：逐页生成底图，实时更新状态。"""
    with _current_lock:
        _current_task_ids.add(task_id)
    try:
        _run_task(task_id)
    finally:
        with _current_lock:
            _current_task_ids.discard(task_id)


def _reserve(used: list[str], gender: str) -> str | None:
    path = generator.pick_model_image(used, gender)
    if path:
        used.append(path)
    return path


def _with_title_failures(note: str | None, failures) -> str | None:
    """已有说明后面接上没贴上的标题序号，例如「；第 2 处标题没有贴上」。"""
    indexes = []
    for item in failures or []:
        try:
            indexes.append(int(item))
        except (TypeError, ValueError):
            continue
    if not indexes:
        return note
    extra = "；".join(f"第 {index} 处标题没有贴上" for index in indexes)
    if note:
        return f"{note}；{extra}"
    return extra


def _layout_title_note(status: str, page_slogan: str, source: str, slogan_ai_failed: bool) -> str | None:
    if status == layout_render.TITLE_INTEGRATED:
        prefix = "AI 生成标题文案 " if source == "ai" else ""
        return f"AI 直出模式：{prefix}标题「{page_slogan}」交给最后一步画进图里"
    if status == layout_render.TITLE_PASTED:
        if source == "ai":
            return f"AI 生成标题文案：「{page_slogan}」"
        return None
    if status == layout_render.TITLE_SKIPPED_FAILED:
        return "标题生成失败，已跳过合成，仅输出底图"
    if slogan_ai_failed:
        return "AI 生成标题文案失败，本次未合成标题"
    return "未填写 Slogan，本次未合成标题"


def _lines_title_note(texts, ai_failed, art_failures, written) -> str | None:
    """多条标题的结果说明。序号从 1 计。"""
    missed = list(ai_failed or []) + [
        index for index in (art_failures or []) if index not in set(ai_failed or [])
    ]
    visible = [text for text in texts or [] if text]
    if not visible:
        if ai_failed:
            extra = "；".join(f"第 {index} 条标题没有贴上" for index in ai_failed)
            return f"AI 生成标题文案失败，本次未合成标题；{extra}"
        return "未填写 Slogan，本次未合成标题"
    parts = [f"第 {index} 条 AI 生成标题文案：「{text}」" for index, text in written or []]
    parts.extend(f"第 {index} 条标题没有贴上" for index in missed)
    return "；".join(parts) or None


def _compose_ai_edit(
    cfg: dict,
    final_prompt: str,
    screenshot,
    model_img,
    model_images,
    ref_rgba,
    page_slogan: str,
    title_blocks: list,
    title_mode: str,
    source: str,
    slogan_ai_failed: bool,
    resolved_random_title_style: str | None,
    title_lines: list | None = None,
    ai_failed: list | None = None,
    written: list | None = None,
    screenshots: list | None = None,
):
    """整图 AI：出底图，再按标题模式把每一处艺术字贴上。"""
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
        size = page_config.placement_size(placement["scale"])
        line = placement.get("text") if title_lines is not None else page_slogan
        line = str(line or "").strip()
        if cfg.get("title_style_source", "library") == "ai_mimic_reference":
            return generator.generate_title_image(
                line, reference_image=ref_rgba, out_size=size,
            )
        title_style = cfg.get("title_style") or "random"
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
        if not page_slogan:
            return []
        # 每一处并行出图，收回时仍按摆放顺序，失败序号才是「第 N 处」。
        placements = page_config.resolve_placements(cfg)
        if not placements:
            return []
        with ThreadPoolExecutor(max_workers=len(placements)) as pool:
            futures = [
                submit_keeping_page(pool, _one_title, placement)
                for placement in placements
            ]
            return [future.result() for future in futures]

    with ThreadPoolExecutor(max_workers=2) as pool:
        store_future = submit_keeping_page(pool, _store)
        title_future = submit_keeping_page(pool, _titles)
        store_img = store_future.result()
        title_images = title_future.result()

    if title_lines is not None:
        failures = []
        if title_mode != "ai_integrated":
            for index, (line, title_img) in enumerate(
                zip(title_lines, title_images), start=1,
            ):
                if not str(line.get("text") or "").strip() or title_img == "":
                    continue
                if not title_img:
                    failures.append(index)
                    continue
                store_img = generator.compose_final(
                    store_img, title_img, int(line["x"]), int(line["y"]),
                )
        texts = [str(line.get("text") or "").strip() for line in title_lines]
        return store_img, _lines_title_note(texts, ai_failed, failures, written)

    placements = page_config.resolve_placements(cfg) if title_images else []
    title_note = None
    failures: list[int] = []
    if title_mode == "ai_integrated":
        if title_blocks:
            title_note = (
                f"AI 直出模式：AI 生成标题文案 {page_slogan} "
                "已由出图 AI 直接渲染在图中"
            )
        elif page_slogan:
            prefix = "AI 生成标题文案 " if source == "ai" else ""
            title_note = f"AI 直出模式：{prefix}标题「{page_slogan}」已由出图 AI 直接渲染在图中"
        elif slogan_ai_failed:
            title_note = "AI 直出模式：标题文案生成失败，已让出图模型按产品文档在原标题位置写新标题"
        else:
            title_note = "AI 直出模式：未提供标题文案，已让出图模型按产品文档在原标题位置写新标题"
    elif page_slogan and placements:
        pasted = False
        for index, (placement, title_img) in enumerate(
            zip(placements, title_images), start=1,
        ):
            if not title_img:
                failures.append(index)
                continue
            store_img = generator.compose_final(
                store_img, title_img, int(placement["x"]), int(placement["y"]),
            )
            pasted = True
        if pasted:
            if source == "ai":
                title_note = f"AI 生成标题文案：「{page_slogan}」"
        else:
            title_note = "标题生成失败，已跳过合成，仅输出底图"
            logger.warning(title_note)
        title_note = _with_title_failures(title_note, failures)
    elif slogan_ai_failed:
        title_note = "AI 生成标题文案失败，本次未合成标题"
    else:
        title_note = "未填写 Slogan，本次未合成标题"
    return store_img, title_note


def _save_page_layer(job: dict, page_index: int, stem: str, image) -> str | None:
    """把一页的检查图存进资产目录。没有图时不写文件。"""
    if image is None:
        return None
    name = f"{stem}_{page_index}.png"
    image.save(str(job["asset_dir"] / name), format="PNG")
    return f"/api/designer/assets/{job['draft_id']}/{name}"


def _remember_page_layer(page: dict, field: str, url: str | None, filename: str) -> None:
    if url:
        page[field] = filename
    else:
        page.pop(field, None)


def _spread_panel(job: dict) -> dict:
    """把一页试生成材料收成宽图的一幅。标题文案仍按这一页的切片。"""
    cfg = job["cfg"]
    ai_prompt = as_prompt_text(cfg.get("ai_prompt") or "").strip()
    bg_prompt = ""
    if not ai_prompt:
        bg_prompt = generator.materialize_background_prompt(
            as_prompt_text(cfg.get("bg_prompt", "")),
            job["product_doc"],
            job["theme_colors"],
        )
    screenshot = job.get("screenshot")
    if screenshot is not None and job.get("screenshot_is_shared"):
        screenshot = screenshot.copy()
    if screenshot is not None and job.get("screen_model_path"):
        with Image.open(job["screen_model_path"]) as model_img:
            model_img.load()
            model_rgba = model_img.convert("RGBA")
        model_rgba.info["picked_path"] = job["screen_model_path"]
        screenshot = generator.replace_screenshot_model(
            screenshot, model_rgba, job["product_doc"], job["model_theme"],
        )
    shots = [screenshot] if screenshot is not None and job.get("has_screenshot", True) else []
    model_images = []
    model_labels = []
    for path, gender in job.get("outer_paths") or []:
        with Image.open(path) as opened:
            opened.load()
            model_images.append(opened.convert("RGBA"))
        model_labels.append("man" if gender == "male" else "woman")
    title_mode = cfg.get("title_mode", "separate")
    main, sub, source = page_config.resolve_draft_copy(cfg, job.get("task_slogan") or "")
    title_text = page_config.join_slogan(main, sub)
    if source == "ai":
        if title_mode == "ai_integrated":
            blocks = generator.generate_title_copy(job["ref_rgba"], job["product_doc"])
            title_text = generator.format_title_copy(blocks)
        else:
            title_text = generator.generate_slogan(
                as_prompt_text(cfg.get("prompt", "")), job["product_doc"],
            )
    titles = []
    if title_mode != "ai_integrated" and title_text:
        _slotted, slots = page_config.resolve_title_slots(
            cfg, task_slogan=job.get("task_slogan") or "",
        )
        placements = slots or page_config.resolve_placements(cfg)
        style = cfg.get("title_style") or "random"
        if style == "random" and job.get("resolved_random_title_style"):
            style = job["resolved_random_title_style"]
        for placement in placements:
            size = page_config.placement_size(placement.get("scale", 1))
            if cfg.get("title_style_source", "library") == "ai_mimic_reference":
                image = generator.generate_title_image(
                    title_text, reference_image=job["ref_rgba"], out_size=size,
                )
            else:
                image = generator.generate_title_image(title_text, style, out_size=size)
            if image is not None:
                titles.append({
                    "image": image,
                    "x": placement.get("x", 0),
                    "y": placement.get("y", 0),
                })
    index = int((job["page"].get("spread") or {}).get("index") or 0) + 1
    return {
        "ai_prompt": ai_prompt,
        "bg_prompt": bg_prompt,
        "lock_text": as_prompt_text(cfg.get("prompt", "")) if cfg.get("lock_layout") else "",
        "title_mode": title_mode,
        "title_text": title_text,
        "screenshots": [f"panel-{index}-screenshot-{n}.png" for n in range(1, len(shots) + 1)],
        "screenshot_images": shots,
        "models": model_labels,
        "model_images": model_images,
        "titles": titles,
        "slice_ref": job["ref_rgba"],
        "review_shot": shots[0] if shots else None,
    }


def _render_designer_spread(members: list[dict]) -> bool:
    """一组一次出图。失败时不改任何一页的旧成品。"""
    from core.designer.spread import generate_spread_slices, spread_of

    if not members:
        return False
    first = members[0]
    task_id = first["task_id"]
    asset_dir = first["asset_dir"]
    group = spread_of(first["page"]) or {}
    ref_path = asset_dir / str(group.get("ref") or "")
    if not ref_path.is_file():
        for job in members:
            task_store.add_page_result(task_id, job["index"], error="缺少合并参考图")
        return True
    try:
        panel = _spread_panel(members[0])
        with Image.open(ref_path) as ref_img:
            ref_img.load()
            reference = ref_img.convert("RGBA")

        def _review(image):
            if not first.get("quality_gate"):
                return None
            from core.designer import page_review
            return page_review.review_page(
                image, reference=panel["slice_ref"], screenshot=panel.get("review_shot"),
            )

        started = time.perf_counter()
        slices, prompt = generate_spread_slices(
            reference, panel, count=len(members),
            quality_gate=bool(first.get("quality_gate")), review=_review,
        )
        elapsed = round(time.perf_counter() - started, 1)
        temporary = []
        for job, image in zip(members, slices):
            dest = asset_dir / f"generated_{job['index']}.png"
            tmp = dest.with_name(f".{dest.name}.tmp")
            image.save(tmp, format="PNG")
            temporary.append((tmp, dest, job))
        for tmp, dest, job in temporary:
            tmp.replace(dest)
            out_url = f"/api/designer/assets/{job['draft_id']}/{dest.name}"
            with _result_lock:
                job["page"]["generated_image"] = dest.name
                job["page"]["sent_prompt"] = prompt
                job["page"]["elapsed_sec"] = elapsed
                task_store.add_page_result(
                    task_id, job["index"], url=out_url, final_prompt=prompt, elapsed_sec=elapsed,
                )
        return False
    except Exception as exc:
        err = f"{type(exc).__name__}: {exc}"
        logger.error("任务 %s 连页生成失败：%s", task_id, err)
        for job in members:
            task_store.add_page_result(task_id, job["index"], error=err)
        return True


def _render_designer_page(job: dict) -> bool:
    """跑一页。返回 True 表示这一页失败。可与其它页并行。"""
    task_id = job["task_id"]
    pi = job["index"]
    page = job["page"]
    cfg = job["cfg"]
    page_token = open_designer_page(pi)
    page_started = time.perf_counter()
    try:
        screenshot = job["screenshot"]
        if screenshot is not None and job["screenshot_is_shared"]:
            screenshot = screenshot.copy()
        multi_shots = _load_named_screenshots(job.get("multi_screenshot_paths") or [])
        page_prompt = job["page_prompt"]
        product_doc = job["product_doc"]
        model_theme = job["model_theme"]
        screen_model_path = job["screen_model_path"]
        title_mode = cfg.get("title_mode", "separate")
        layout_mode = cfg.get("render_mode") in ("layout_decorate", "fan")
        fan_mode = cfg.get("render_mode") == "fan"
        # 删光落点后 titles 是空数组。空数组按无槽处理，AI 直出才能写文案。
        title_slots: list[dict] = []
        if "titles" in cfg:
            _slotted, title_slots = page_config.resolve_title_slots(
                cfg, task_slogan=job.get("task_slogan") or "",
            )
        use_slots = bool(title_slots)
        main, sub, source = page_config.resolve_draft_copy(cfg, job.get("task_slogan") or "")

        def _copy():
            if use_slots:
                mode = "ai" if cfg.get("slogan_mode") == "ai" else "manual"
                plan = page_config.plan_title_copies(
                    title_slots, slotted=True, mode=mode, published=False,
                )
                texts, ai_failed, written = page_config.collect_title_texts(
                    plan,
                    lambda avoid: generator.generate_slogan(
                        page_prompt, product_doc, avoid=avoid, single_line=True,
                    ),
                )
                lines = [
                    {**slot, "text": text}
                    for slot, text in zip(title_slots, texts)
                ]
                return "\n".join(text for text in texts if text), [], lines, ai_failed, written, mode
            if source == "ai" and title_mode == "ai_integrated":
                blocks = generator.generate_title_copy(job["ref_rgba"], product_doc)
                return generator.format_title_copy(blocks), blocks, None, [], [], source
            if source == "ai":
                return generator.generate_slogan(page_prompt, product_doc), [], None, [], [], source
            return page_config.join_slogan(main, sub), [], None, [], [], source

        def _screen():
            # 多张时直接附上草稿里的原图。只换第一张会让其余几张和提示对不上。
            if len(multi_shots) >= 2 or screenshot is None or not screen_model_path:
                return screenshot
            with Image.open(screen_model_path) as model_img:
                model_img.load()
                model_rgba = model_img.convert("RGBA")
            model_rgba.info["picked_path"] = screen_model_path
            return generator.replace_screenshot_model(
                screenshot, model_rgba, product_doc, model_theme,
            )

        # 旧草稿没有整图 Prompt。缺字段或只有空白时，整图继续用背景 Prompt。
        ai_prompt = as_prompt_text(cfg.get("ai_prompt") or "").strip()

        def _bg_prompt():
            if ai_prompt and not layout_mode:
                return ""
            return generator.materialize_background_prompt(
                as_prompt_text(cfg.get("bg_prompt", "")),
                product_doc,
                job["theme_colors"],
            )

        with ThreadPoolExecutor(max_workers=3) as pool:
            copy_future = submit_keeping_page(pool, _copy)
            screen_future = submit_keeping_page(pool, _screen)
            bg_future = submit_keeping_page(pool, _bg_prompt)
            page_slogan, title_blocks, title_lines, ai_failed, written, slot_mode = copy_future.result()
            screenshot = screen_future.result()
            page_bg = bg_future.result()
        if use_slots:
            source = slot_mode
        slogan_ai_failed = source == "ai" and not page_slogan and not use_slots

        outer_paths = job.get("outer_paths") or []
        model_images = []
        model_genders = []
        for path, gender in outer_paths:
            with Image.open(path) as opened:
                opened.load()
                image = opened.convert("RGBA")
            image.info["picked_path"] = path
            model_images.append(image)
            model_genders.append(gender)
        # 旧参数仍要布尔值：抽到几个人就传几个人，不再只看 cfg["has_model"]。
        has_model = bool(outer_paths)
        model_img = model_images[0] if model_images else None
        model_gender = model_genders[0] if model_genders else "female"
        model_path = outer_paths[0][0] if outer_paths else None

        def _paint(retry_hint: str):
            hint = (retry_hint or "").strip()
            fix = f"\n\nCorrect the previous image: {hint}" if hint else ""
            if layout_mode:
                title_style = cfg.get("title_style") or "random"
                resolved = job["resolved_random_title_style"]
                if title_style == "random" and resolved:
                    title_style = resolved
                rendered = layout_render.render_layout_page(
                    bg_prompt=page_bg,
                    screenshot=screenshot,
                    reference_image=job["ref_rgba"],
                    slogan=page_slogan,
                    title_style_source=cfg.get("title_style_source", "library"),
                    title_style=title_style,
                    title_mode=title_mode,
                    title_x=int(cfg.get("title_x", 0)),
                    title_y=int(cfg.get("title_y", 0)),
                    model_image=model_img if has_model else None,
                    model_gender=model_gender if has_model else "female",
                    model_images=model_images,
                    model_genders=model_genders,
                    title_placements=page_config.resolve_placements(cfg),
                    title_lines=title_lines,
                    model_theme=model_theme if has_model else "",
                    layout_id=cfg.get("layout_id") or "",
                    frame_style_id=cfg.get("frame_style_id") or "auto",
                    decorate_mode=cfg.get("decorate_mode") or "edit",
                    decor_theme=product_doc,
                    page_prompt=page_prompt + fix,
                    decor_prompt=as_prompt_text(cfg.get("decor_prompt") or "") + fix,
                    fan=fan_mode,
                    screenshots=job.get("fan_screenshots") or [],
                )
                painted = rendered["image"]
                painted_prompt = _join_sent_prompts(rendered.get("sent_prompts")) or rendered["prompt"]
                if use_slots:
                    painted_note = _lines_title_note(
                        [str(line.get("text") or "").strip() for line in (title_lines or [])],
                        ai_failed,
                        rendered.get("title_failures"),
                        written,
                    )
                else:
                    painted_note = _layout_title_note(
                        rendered["title_status"], page_slogan, source, slogan_ai_failed,
                    )
                    painted_note = _with_title_failures(painted_note, rendered.get("title_failures"))
                if rendered["title_status"] == layout_render.TITLE_SKIPPED_FAILED:
                    logger.warning(f"任务 {task_id} 页 {pi} {painted_note}")
                return (
                    painted, painted_prompt, painted_note,
                    rendered.get("intermediate"),
                    rendered.get("greenscreen_raw"),
                    rendered.get("greenscreen_keyed"),
                )
            painted_prompt = generator.build_generation_prompt(
                page_prompt=page_prompt,
                bg_prompt=page_bg,
                has_model=has_model,
                has_screenshot=job["has_screenshot"],
                screenshot_provided=screenshot is not None,
                product_doc=product_doc,
                slogan="" if title_blocks else page_slogan,
                title_mode=title_mode,
                title_blocks=title_blocks,
                model_theme=model_theme if has_model else "",
                model_gender=model_gender if has_model else "female",
                model_genders=model_genders,
                layout_lock=page_prompt if cfg.get("lock_layout") else "",
                ai_prompt=ai_prompt,
                screenshot_count=len(multi_shots) if len(multi_shots) >= 2 else (1 if screenshot is not None else 0),
            )
            if fix:
                painted_prompt += fix
            logger.info(f"任务 {task_id} 页 {pi} 最终 Prompt 长度={len(painted_prompt)} title_mode={title_mode}")
            painted, painted_note = _compose_ai_edit(
                cfg, painted_prompt, screenshot, model_img, model_images, job["ref_rgba"],
                page_slogan, title_blocks, title_mode, source, slogan_ai_failed,
                job["resolved_random_title_style"],
                title_lines=title_lines,
                ai_failed=ai_failed,
                written=written,
                screenshots=multi_shots if len(multi_shots) >= 2 else None,
            )
            return painted, painted_prompt, painted_note, None, None, None

        store_img, final_prompt, title_note, intermediate_img, greenscreen_raw, greenscreen_keyed = _paint("")
        quality = None
        if job.get("quality_gate"):
            from core.designer import page_review
            source_shot = job.get("screenshot") if job.get("has_screenshot") else None

            def _again(hint: str):
                return _paint(hint)[0]

            store_img, quality = page_review.keep_best(
                store_img, _again,
                lambda image: page_review.review_page(
                    image, reference=job["ref_rgba"], screenshot=source_shot,
                ),
            )
            review_note = page_review.note_for(quality)
            if review_note:
                title_note = f"{title_note}；{review_note}" if title_note else review_note

        out_name = f"generated_{pi}.png"
        store_img.save(str(job["asset_dir"] / out_name), format="PNG")
        out_url = f"/api/designer/assets/{job['draft_id']}/{out_name}"
        intermediate_url = _save_page_layer(job, pi, "intermediate", intermediate_img)
        greenscreen_raw_url = _save_page_layer(job, pi, "greenscreen_raw", greenscreen_raw)
        greenscreen_keyed_url = _save_page_layer(job, pi, "greenscreen_keyed", greenscreen_keyed)
        with _result_lock:
            elapsed = time.perf_counter() - page_started
            page["generated_image"] = out_name
            page["sent_prompt"] = final_prompt
            page["elapsed_sec"] = round(elapsed, 1)
            _stamp_generation_scene(
                page, final_prompt, job.get("model_path"),
                elapsed_sec=elapsed, title_note=title_note or "",
            )
            _remember_page_layer(page, "intermediate_image", intermediate_url, f"intermediate_{pi}.png")
            _remember_page_layer(page, "greenscreen_raw_image", greenscreen_raw_url, f"greenscreen_raw_{pi}.png")
            _remember_page_layer(page, "greenscreen_keyed_image", greenscreen_keyed_url, f"greenscreen_keyed_{pi}.png")
            task_store.add_page_result(
                task_id, pi, url=out_url,
                final_prompt=final_prompt,
                model_used=model_path,
                title_note=title_note,
                intermediate_url=intermediate_url,
                greenscreen_raw_url=greenscreen_raw_url,
                greenscreen_keyed_url=greenscreen_keyed_url,
                elapsed_sec=elapsed,
                quality=quality,
            )
        logger.info("任务 %s P%s 生成完成 耗时=%.1fs", task_id, pi + 1, elapsed)
        return False
    except Exception as e:
        err_msg = f"{type(e).__name__}: {e}"
        elapsed = time.perf_counter() - page_started
        logger.error("任务 %s P%s 生成失败 耗时=%.1fs：%s", task_id, pi + 1, elapsed, err_msg)
        with _result_lock:
            task_store.add_page_result(task_id, pi, error=err_msg, elapsed_sec=elapsed)
            _stamp_generation_scene(
                page, "", job.get("model_path"),
                elapsed_sec=elapsed, title_note="", error=err_msg,
            )
        return True
    finally:
        close_designer_page(page_token)


def _join_sent_prompts(parts) -> str:
    """把一次页面里实际发出的各段 Prompt 按顺序拼成一份全文。"""
    blocks = []
    for part in parts or []:
        if not isinstance(part, dict):
            continue
        text = str(part.get("text") or "").strip()
        if not text:
            continue
        title = str(part.get("title") or "").strip()
        blocks.append(f"## {title}\n{text}" if title else text)
    return "\n\n".join(blocks)


def _stamp_generation_scene(
    page: dict,
    final_prompt: str,
    model_path,
    *,
    elapsed_sec: float | None = None,
    title_note: str = "",
    error: str = "",
) -> None:
    """把这次的执行结果写回确认时留下的现场，输入和流程保持原样。"""
    scene = page.get("generation_scene")
    if not isinstance(scene, dict):
        return
    scene["final_prompt"] = final_prompt
    picked = str(model_path).rsplit("/", 1)[-1] if model_path else ""
    if picked:
        for item in scene.get("images") or []:
            if isinstance(item, dict) and item.get("name") == "模特":
                item["detail"] = f"本次抽到 {picked}"
    scene["execution"] = {
        "status": "error" if error else "done",
        "elapsed_sec": None if elapsed_sec is None else round(elapsed_sec, 1),
        "title_note": title_note or "",
        "model_used": picked,
        "error": error or "",
    }


def _draft_screenshot_paths(pages: list, asset_dir) -> list:
    """草稿里按页序排好的截图文件。隐藏页和缺文件的页都跳过，不拿全局那一张补。"""
    paths = []
    visible = [page for page in pages if not page_config.is_hidden(page)]
    for page in sorted(visible, key=lambda item: int(item.get("index") or 0)):
        name = str((page.get("config") or {}).get("screenshot") or "")
        path = asset_dir / name if name else None
        if path is not None and path.is_file():
            paths.append(path)
    return paths


def _load_named_screenshots(paths: list) -> list:
    """按给定路径读出截图。路径不足两张时返回空列表，调用方改走单张。"""
    if len(paths) < 2:
        return []
    shots = []
    for path in paths:
        with Image.open(path) as img:
            img.load()
            shots.append(img.convert("RGBA"))
    return shots


def _load_screenshot_pool(pages: list, asset_dir, global_screenshot: Image.Image | None) -> list:
    """全套截图，按页序号。没有逐页文件时，用任务级那一张。"""
    shots = []
    for path in _draft_screenshot_paths(pages, asset_dir):
        with Image.open(path) as img:
            img.load()
            shots.append(img.convert("RGBA"))
    if not shots and global_screenshot is not None:
        shots.append(global_screenshot)
    return shots


def _run_task(task_id: str) -> None:
    """_execute_task 的实际工作；由外层负责登记/清理正在执行的任务。"""
    task = task_store.update_status(task_id, task_store.STATUS_RUNNING)

    draft_id = task["draft_id"]
    try:
        draft = draft_store.load_draft(draft_id)
    except FileNotFoundError:
        task_store.update_status(task_id, task_store.STATUS_ERROR, error="草稿不存在")
        return

    global_ss_path = task.get("screenshot_path", "")
    global_screenshot = None
    if global_ss_path:
        try:
            global_screenshot = Image.open(global_ss_path).convert("RGBA")
        except Exception as e:
            logger.warning(f"全局截图读取失败（将尝试逐页截图）：{e}")

    pages = draft.get("pages", [])
    page_indices = task.get("page_indices", [])
    asset_dir = draft_store.assets_dir(draft_id)

    # ── 主题色：任务级只算一次，从一张真实截图判断品牌色，替代「背景继承参考图色系」──
    theme_colors: dict = {}
    representative_screenshot = global_screenshot
    if representative_screenshot is None:
        for pi in page_indices:
            page = next((p for p in pages if p.get("index") == pi), None)
            if page is None:
                continue
            page_ss_name = page.get("config", {}).get("screenshot", "")
            if not page_ss_name:
                continue
            candidate = asset_dir / page_ss_name
            if not candidate.exists():
                continue
            try:
                representative_screenshot = Image.open(str(candidate)).convert("RGBA")
            except Exception:
                continue
            break
    product_doc = task.get("product_doc", "")

    def _theme_colors() -> dict:
        if representative_screenshot is None:
            return {}
        try:
            return generator.extract_theme_colors(representative_screenshot)
        except Exception as e:
            logger.warning(f"任务 {task_id} 主题色提取失败（降级不覆盖背景配色）：{type(e).__name__}: {e}")
            return {}

    # 主题色要看截图，模特主题只看文案，两件互不依赖，一起算。
    with ThreadPoolExecutor(max_workers=2) as pool:
        colors_future = pool.submit(_theme_colors)
        theme_future = pool.submit(generator.resolve_model_theme, product_doc)
        theme_colors = colors_future.result()
        model_theme = theme_future.result()

    used_model_paths: list[str] = []

    # ── 标题风格：任务级只随机一次，避免多页各自 random 导致同一套内风格不统一 ──
    # title_style_source="ai_mimic_reference" 的页不查本地风格库（每页各自照自己
    # 的参考图现场仿），不参与这里的「整任务随机一次」预扫描。
    resolved_random_title_style = None
    for pi in page_indices:
        page = next((p for p in pages if p.get("index") == pi), None)
        if page is None:
            continue
        cfg = page.get("config", {})
        if cfg.get("title_mode", "separate") == "ai_integrated":
            continue
        if cfg.get("title_style_source", "library") == "ai_mimic_reference":
            continue
        if (cfg.get("title_style") or "random") == "random":
            resolved_random_title_style = generator.pick_random_title_style()
            break

    has_error = False
    jobs = []
    fan_pool = _load_screenshot_pool(pages, asset_dir, global_screenshot)
    from core.designer.spread import units_for, validate_stored
    stored_errors = validate_stored(pages)
    if stored_errors:
        task_store.update_status(task_id, task_store.STATUS_ERROR, error="；".join(stored_errors))
        return
    expanded = []
    for unit in units_for(pages, list(page_indices)):
        for unit_page in unit:
            idx = int(unit_page.get("index"))
            if idx not in expanded:
                expanded.append(idx)
    page_indices = expanded
    for pi in page_indices:
        page = next((p for p in pages if p.get("index") == pi), None)
        if page is None:
            task_store.add_page_result(task_id, pi, error=f"页面 {pi} 不存在")
            has_error = True
            continue

        cfg = page.get("config", {})
        page_prompt = as_prompt_text(cfg.get("prompt", ""))
        layout_mode = cfg.get("render_mode") in ("layout_decorate", "fan")
        if layout_mode:
            if not page_prompt:
                task_store.add_page_result(task_id, pi, error="缺少 Prompt")
                has_error = True
                continue
        elif not has_full_image_direction(cfg.get("ai_prompt"), cfg.get("bg_prompt")):
            task_store.add_page_result(task_id, pi, error="缺少整图 Prompt 或背景 Prompt")
            has_error = True
            continue

        ref_name = page.get("ref_image")
        if not ref_name:
            task_store.add_page_result(task_id, pi, error="缺少参考图")
            has_error = True
            continue

        ref_path = asset_dir / ref_name
        if not ref_path.exists():
            task_store.add_page_result(task_id, pi, error="参考图文件不存在")
            has_error = True
            continue

        has_screenshot = cfg.get("has_screenshot", True)
        page_ss_name = cfg.get("screenshot", "")
        page_ss_path = asset_dir / page_ss_name if page_ss_name else None
        screenshot: Image.Image | None = None
        screenshot_is_shared = False
        if page_ss_path and page_ss_path.exists():
            screenshot = Image.open(str(page_ss_path)).convert("RGBA")
        elif global_screenshot:
            screenshot = global_screenshot
            screenshot_is_shared = True
        elif cfg.get("render_mode") == "fan":
            if not fan_pool:
                task_store.add_page_result(task_id, pi, error="缺少截图（页面和全局均无）")
                has_error = True
                continue
        elif has_screenshot or cfg.get("render_mode") == "layout_decorate":
            task_store.add_page_result(task_id, pi, error="缺少截图（页面和全局均无）")
            has_error = True
            continue

        # 整图张数大于 1 时，按页序从草稿已有截图里连续取。不足两张就仍只用本页这一张。
        multi_screenshot_paths: list = []
        if (
            not layout_mode
            and has_screenshot is not False
            and page_config.resolve_screenshot_count(cfg) > 1
        ):
            chosen = page_config.select_page_screenshots(
                _draft_screenshot_paths(pages, asset_dir),
                0,
                page_config.resolve_screenshot_count(cfg),
                use_count=True,
            )
            if len(chosen) >= 2:
                multi_screenshot_paths = chosen

        # 屏内女模特先占；没有截图（含 has_screenshot 为假且未附截图）不占这一名额。
        # 多张截图直接用原图，不再为每一张另占模特。
        # 画面外再按每条模特占住，后面各页并行时不会抽到同一个人。
        screen_model_path = (
            None if multi_screenshot_paths
            else _reserve(used_model_paths, "female") if screenshot is not None else None
        )
        outer_paths = []
        for slot in page_config.resolve_models(cfg):
            path = _reserve(used_model_paths, slot["gender"])
            if path:
                outer_paths.append((path, slot["gender"]))
        with Image.open(ref_path) as ref_img:
            ref_img.load()
            ref_rgba = ref_img.convert("RGBA")
        jobs.append({
            "task_id": task_id,
            "index": pi,
            "page": page,
            "cfg": cfg,
            "draft_id": draft_id,
            "asset_dir": asset_dir,
            "page_prompt": page_prompt,
            "product_doc": product_doc,
            "model_theme": model_theme,
            "theme_colors": theme_colors,
            "task_slogan": task.get("slogan", ""),
            "screenshot": screenshot,
            "screenshot_is_shared": screenshot_is_shared,
            "multi_screenshot_paths": multi_screenshot_paths,
            "fan_screenshots": fan_pool,
            "screen_model_path": screen_model_path,
            "has_screenshot": has_screenshot,
            "outer_paths": outer_paths,
            "model_path": outer_paths[0][0] if outer_paths else None,
            "ref_rgba": ref_rgba,
            "resolved_random_title_style": resolved_random_title_style,
            "quality_gate": task.get("quality_gate") is True,
        })

    units = []
    cursor = 0
    while cursor < len(jobs):
        group = (jobs[cursor]["page"].get("spread") or {})
        group_id = group.get("id")
        if not group_id:
            units.append(jobs[cursor:cursor + 1])
            cursor += 1
            continue
        bunch = []
        while cursor < len(jobs) and (jobs[cursor]["page"].get("spread") or {}).get("id") == group_id:
            bunch.append(jobs[cursor])
            cursor += 1
        bunch.sort(key=lambda item: int((item["page"].get("spread") or {}).get("index") or 0))
        if len(bunch) < 2:
            for job in bunch:
                task_store.add_page_result(task_id, job["index"], error="连页不完整")
            has_error = True
            continue
        units.append(bunch)

    def _run_unit(unit):
        if len(unit) > 1:
            return _render_designer_spread(unit)
        return _render_designer_page(unit[0])

    if units:
        workers = min(_PAGE_WORKERS, len(units))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for failed in pool.map(_run_unit, units):
                if failed:
                    has_error = True

    try:
        draft_store.save_draft(draft_id, draft, draft["version"])
    except Exception as e:
        logger.warning(f"任务 {task_id} 保存草稿失败：{e}")

    final_status = task_store.STATUS_ERROR if has_error else task_store.STATUS_DONE
    task_store.update_status(task_id, final_status)
    logger.info(f"任务 {task_id} {'部分失败' if has_error else '全部成功'}（共 {len(page_indices)} 页）")
