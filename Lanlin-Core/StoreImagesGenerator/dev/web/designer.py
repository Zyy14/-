"""模板设计台：参考图分析 → Prompt 调试 → 发布为模板。"""
from __future__ import annotations

import logging
import os
from pathlib import Path

from flask import (
    Blueprint, abort, jsonify, render_template, request, send_from_directory,
)
from werkzeug.utils import secure_filename
from PIL import Image

import config
from core.designer import (
    analyzer,
    draft_store,
    generator,
    page_config,
    publisher,
    splitter,
    task_store,
    task_worker,
)
from core.designer.prompt_text import as_prompt_text
from core.logo_prompt_v2.product_theme import ProductDocError, read_product_doc_text

bp = Blueprint("designer", __name__)
logger = logging.getLogger(__name__)

ALLOWED_EXT = {".png", ".jpg", ".jpeg", ".webp"}

@bp.record_once
def _on_register(state):
    """蓝图注册时恢复因进程重启而卡死的任务。

    只在 werkzeug 干活进程跑（WERKZEUG_RUN_MAIN=true）。监督进程同样会注册蓝图，
    若也跑恢复/清扫，会把子进程正在执行的 running 误判成孤儿。
    """
    if os.environ.get("WERKZEUG_RUN_MAIN") != "true":
        return
    n = task_worker.recover_stale_tasks()
    if n:
        logger.info(f"恢复了 {n} 个卡死的生成任务")
    task_worker._ensure_reaper()


def _asset_version() -> int:
    files = [
        config.BASE_DIR / "static" / "designer.js",
        config.BASE_DIR / "static" / "designer.css",
        config.BASE_DIR / "static" / "style.css",
    ]
    mtimes = [int(p.stat().st_mtime) for p in files if p.exists()]
    return max(mtimes) if mtimes else 0


def _asset_url(draft_id: str, filename: str) -> str:
    return f"/api/designer/assets/{draft_id}/{filename}"


def _make_page(index: int, ref_filename: str) -> dict:
    """创建标准页数据结构。"""
    return {
        "index": index,
        "ref_image": ref_filename,
        "analysis": None,
        "config": {
            "prompt": "",
            "has_model": False,
            "model_gender": "female",
            "has_screenshot": True,
            "slogan_mode": "manual",
            "title_style_source": "library",
            "title_style": "random",
            "title_x": 0,
            "title_y": 0,
            "bg_prompt": "",
            "ai_prompt": "",
            "slogan": "",
            "screenshot": "",
            "render_mode": "ai_edit",
            "layout_id": "",
            "frame_style_id": "auto",
        },
        "generated_image": None,
    }


def _page_analysis_done(page: dict) -> bool:
    """分析还对得上当前页或当前连页。过期和空结果都不算完成。"""
    from core.designer.spread import analysis_is_current
    return analysis_is_current(page)


def _visible_pages(pages: list) -> list:
    """还参与生成和发布的页。隐藏页留在草稿里，但不算进这一列。"""
    return [p for p in pages if not page_config.is_hidden(p)]


def _sync_analyzed_status(draft: dict) -> bool:
    """按真实分析内容对齐 status：可见页全部成功则升为 analyzed，否则从 analyzed 退回 split。"""
    pages = _visible_pages(draft.get("pages") or [])
    if not pages:
        return False
    status = draft.get("status")
    if status == "published":
        return False
    all_done = all(_page_analysis_done(p) for p in pages)
    if all_done and status in ("split", "analyzing"):
        draft["status"] = "analyzed"
        return True
    if not all_done and status == "analyzed":
        draft["status"] = "split"
        return True
    return False


_ANALYSIS_PROMPT_FIELDS = (
    ("initial_prompt", "prompt"),
    ("bg_prompt", "bg_prompt"),
    ("decor_prompt", "decor_prompt"),
    ("ai_prompt", "ai_prompt"),
)
_PROMPT_CONFIG_KEYS = ("prompt", "bg_prompt", "decor_prompt")


def _analysis_field(analysis: dict, name: str):
    """按大小写不敏感查找分析字段。键不存在时返回 (None, False)。"""
    if name in analysis:
        return analysis[name], True
    target = name.casefold()
    for key, value in analysis.items():
        if isinstance(key, str) and key.casefold() == target:
            return value, True
    return None, False


def _write_analyzed_models(cfg: dict, person_present: bool) -> None:
    """按分析结果写 models，并镜像旧的 has_model / model_gender。

    有人且当前没有条目时写一条女模特。没人写成空数组。
    已有条目（含只有旧字段的一条）不改性别和条数。
    """
    if person_present:
        models = page_config.resolve_models(cfg)
        if not models:
            models = [{"gender": "female"}]
    else:
        models = []
    cfg["models"] = models
    cfg["has_model"] = bool(models)
    cfg["model_gender"] = models[0]["gender"] if models else "female"


def _apply_analysis_to_config(analysis: dict, cfg: dict) -> None:
    """将 AI 分析结果写入页面配置。Prompt 先收成字符串，缺键时不覆盖已有值。"""
    if isinstance(analysis, dict):
        for source, dest in _ANALYSIS_PROMPT_FIELDS:
            value, found = _analysis_field(analysis, source)
            if found:
                cfg[dest] = as_prompt_text(value)
    a = analysis.get("analysis", {})
    if isinstance(a, dict):
        _write_analyzed_models(cfg, bool(a.get("person_present", False)))
        from core.designer.spread import phone_needs_screenshot
        cfg["has_screenshot"] = phone_needs_screenshot(a.get("phone_position"))
    elif isinstance(analysis.get("person"), dict):
        _write_analyzed_models(cfg, bool(analysis["person"].get("present", False)))


def _enrich_draft(draft: dict) -> dict:
    """为草稿添加前端需要的 URL 字段，返回浅拷贝避免污染存储数据。"""
    result = {**draft}
    draft_id = result.get("id", "")
    enriched_pages = []
    for page in result.get("pages", []):
        ep = {**page}
        cfg = ep.get("config")
        if isinstance(cfg, dict):
            # 只改返回给前端的副本，磁盘上的对象留到用户下次保存。
            copied = dict(cfg)
            for key in _PROMPT_CONFIG_KEYS:
                if key in copied:
                    copied[key] = as_prompt_text(copied[key])
            ep["config"] = copied
        ref = ep.get("ref_image")
        if ref:
            ep["ref_url"] = _asset_url(draft_id, ref)
        group = ep.get("spread") if isinstance(ep.get("spread"), dict) else None
        if group and group.get("ref") and "/" not in str(group.get("ref")):
            ep["spread_url"] = _asset_url(draft_id, group["ref"])
        gen = ep.get("generated_image")
        if gen:
            ep["gen_url"] = _asset_url(draft_id, gen)
        else:
            ep["gen_url"] = None
        mid = ep.get("intermediate_image")
        ep["intermediate_url"] = _asset_url(draft_id, mid) if mid else None
        raw = ep.get("greenscreen_raw_image")
        ep["greenscreen_raw_url"] = _asset_url(draft_id, raw) if raw else None
        keyed = ep.get("greenscreen_keyed_image")
        ep["greenscreen_keyed_url"] = _asset_url(draft_id, keyed) if keyed else None
        enriched_pages.append(ep)
    result["pages"] = enriched_pages
    result.update(publisher.published_info(result))
    return result


# ---------- 页面 ----------

@bp.route("/designer")
def designer_page():
    return render_template("designer.html", asset_version=_asset_version())


# ---------- 草稿 CRUD ----------

@bp.route("/api/designer/drafts", methods=["GET"])
def api_list_drafts():
    return jsonify(draft_store.list_drafts())


@bp.route("/api/designer/drafts", methods=["POST"])
def api_create_draft():
    name = request.form.get("name", "").strip() or "未命名草稿"
    files = request.files.getlist("files") or request.files.getlist("files[]")

    draft = draft_store.create_draft(name)
    draft_id = draft["id"]
    asset_dir = draft_store.assets_dir(draft_id)

    saved_files: list[str] = []
    for i, f in enumerate(files):
        if not f.filename:
            continue
        raw_ext = Path(f.filename).suffix.lower()
        fname = secure_filename(f.filename) or f"upload_{i}{raw_ext}"
        ext = Path(fname).suffix.lower() or raw_ext
        if ext not in ALLOWED_EXT:
            continue
        if len(files) == 1:
            dest_name = fname
        else:
            dest_name = f"ref_p{i}{ext}"
        dest = asset_dir / dest_name
        f.save(str(dest))
        saved_files.append(dest_name)

    if not saved_files:
        draft_store.delete_draft(draft_id)
        return jsonify({"error": "没有有效的图片文件（支持 PNG/JPG/WEBP）"}), 400

    if len(saved_files) == 1:
        draft["status"] = "uploaded"
        draft["original_image"] = saved_files[0]
    else:
        draft["status"] = "split"
        draft["pages"] = [
            _make_page(i, fname)
            for i, fname in enumerate(saved_files)
        ]

    draft_store.save_draft(draft_id, draft, 1)
    return jsonify(_enrich_draft(draft)), 201


@bp.route("/api/designer/drafts/<draft_id>", methods=["GET"])
def api_get_draft(draft_id: str):
    try:
        draft = draft_store.load_draft(draft_id)
    except FileNotFoundError:
        return jsonify({"error": "草稿不存在"}), 404
    if _sync_analyzed_status(draft):
        saved = draft_store.save_draft(draft_id, draft, draft["version"])
        if "error" not in saved:
            draft["version"] = saved["version"]
    return jsonify(_enrich_draft(draft))


@bp.route("/api/designer/drafts/<draft_id>", methods=["PUT"])
def api_update_draft(draft_id: str):
    body = request.get_json(silent=True)
    if not body:
        return jsonify({"error": "请求体为空"}), 400

    client_version = body.pop("client_version", None)
    if client_version is None:
        return jsonify({"error": "缺少 client_version"}), 400

    try:
        current = draft_store.load_draft(draft_id)
    except FileNotFoundError:
        return jsonify({"error": "草稿不存在"}), 404

    current.update(body)
    from core.designer.spread import spread_of, validate_stored
    for page in current.get("pages") or []:
        if not isinstance(page, dict):
            continue
        mode = ((page.get("config") or {}).get("render_mode") or "ai_edit")
        if spread_of(page) and mode != "ai_edit":
            return jsonify({"error": "连页里的页要改成其它生成模式，请先解散这一组"}), 400
    stored_errors = validate_stored([
        page for page in (current.get("pages") or []) if isinstance(page, dict)
    ])
    if stored_errors:
        return jsonify({"error": "；".join(stored_errors)}), 400
    result = draft_store.save_draft(draft_id, current, client_version)

    if "error" in result:
        return jsonify(result), 409
    return jsonify(result)


@bp.route("/api/designer/drafts/<draft_id>", methods=["DELETE"])
def api_delete_draft(draft_id: str):
    ok = draft_store.delete_draft(draft_id)
    if not ok:
        return jsonify({"error": "草稿不存在"}), 404
    return jsonify({"ok": True})


# ---------- 切分 ----------

@bp.route("/api/designer/drafts/<draft_id>/split", methods=["POST"])
def api_split(draft_id: str):
    try:
        draft = draft_store.load_draft(draft_id)
    except FileNotFoundError:
        return jsonify({"error": "草稿不存在"}), 404

    body = request.get_json(silent=True) or {}
    count = body.get("count")
    if not count or not isinstance(count, int) or count < 2:
        return jsonify({"error": "count 必须为 >= 2 的整数"}), 400

    original = draft.get("original_image")
    if not original:
        return jsonify({"error": "草稿未上传宽幅图"}), 400

    asset_dir = draft_store.assets_dir(draft_id)
    img_path = asset_dir / original
    if not img_path.exists():
        return jsonify({"error": "原始图片文件不存在"}), 404

    try:
        with Image.open(img_path) as img:
            img.load()
            points = splitter.detect_split_points(img, count)
            sub_images = splitter.split_image(img, points)
    except Exception as e:
        logger.error(f"切分失败：{type(e).__name__}: {e}")
        return jsonify({"error": f"切分失败：{e}"}), 500

    pages = []
    for i, sub_img in enumerate(sub_images):
        fname = f"ref_p{i}.png"
        sub_img.save(str(asset_dir / fname), format="PNG")
        pages.append(_make_page(i, fname))

    draft["split_points"] = points
    draft["pages"] = pages
    draft["status"] = "split"
    for stale in asset_dir.glob("spread_*.png"):
        if stale.is_file():
            stale.unlink()
    save_result = draft_store.save_draft(draft_id, draft, draft["version"])
    if "error" in save_result:
        return jsonify({"error": "切分完成但保存失败：草稿已被其他用户修改，请刷新"}), 409

    return jsonify({
        "ok": True,
        "version": save_result.get("version"),
        "pages": [
            {"index": i, "ref_url": _asset_url(draft_id, f"ref_p{i}.png")}
            for i in range(len(sub_images))
        ],
        "split_points": points,
    })


def _rebuild_spread_refs(draft: dict) -> None:
    """按当前分组重写合并参考图，并删掉不再引用的文件。"""
    from core.designer.spread import merge_reference, spread_of

    asset_dir = draft_store.assets_dir(draft["id"])
    pages = draft.get("pages") or []
    original = None
    original_name = draft.get("original_image")
    if original_name and (asset_dir / original_name).is_file():
        original = Image.open(asset_dir / original_name)
    points = draft.get("split_points")
    grouped: dict[str, list] = {}
    for page in pages:
        group = spread_of(page)
        if group:
            grouped.setdefault(group["id"], []).append(page)
    used: set[str] = set()
    try:
        for members in grouped.values():
            members.sort(key=lambda page: int(page["spread"]["index"]))
            slices = []
            for page in members:
                with Image.open(asset_dir / page["ref_image"]) as ref:
                    ref.load()
                    slices.append(ref.convert("RGBA"))
            merged = merge_reference(
                slices,
                original=original,
                split_points=points if isinstance(points, list) else None,
                page_indexes=[int(page["index"]) for page in members],
                page_count=len(pages),
            )
            ref_name = str(members[0]["spread"]["ref"])
            merged.save(asset_dir / ref_name, format="PNG")
            used.add(ref_name)
    finally:
        if original is not None:
            original.close()
    for path in asset_dir.glob("spread_*.png"):
        if path.name not in used and path.is_file():
            path.unlink()


@bp.route("/api/designer/drafts/<draft_id>/spreads", methods=["PUT"])
def api_set_spreads(draft_id: str):
    """保存整稿连页分组，并重建合并参考图。"""
    from core.designer.spread import assign_groups

    body = request.get_json(silent=True) or {}
    client_version = body.get("client_version")
    if client_version is None:
        return jsonify({"error": "缺少 client_version"}), 400
    try:
        draft = draft_store.load_draft(draft_id)
    except FileNotFoundError:
        return jsonify({"error": "草稿不存在"}), 404
    try:
        assign_groups(draft.get("pages") or [], body.get("groups") or [])
        _rebuild_spread_refs(draft)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    saved = draft_store.save_draft(draft_id, draft, client_version)
    if "error" in saved:
        return jsonify(saved), 409
    draft["version"] = saved["version"]
    return jsonify(_enrich_draft(draft))


# ---------- 分析 ----------

@bp.route("/api/designer/drafts/<draft_id>/analyze", methods=["POST"])
def api_analyze(draft_id: str):
    try:
        draft = draft_store.load_draft(draft_id)
    except FileNotFoundError:
        return jsonify({"error": "草稿不存在"}), 404

    pages = draft.get("pages", [])
    if not pages:
        return jsonify({"error": "草稿没有页面，请先切分"}), 400

    asset_dir = draft_store.assets_dir(draft_id)
    result_pages = []

    for page in pages:
        if page_config.is_hidden(page):
            continue
        idx = page.get("index", 0)
        ref_name = page.get("ref_image")
        if not ref_name:
            result_pages.append({"index": idx, "status": "error", "error": "缺少参考图"})
            continue

        ref_path = asset_dir / ref_name
        if not ref_path.exists():
            result_pages.append({"index": idx, "status": "error", "error": f"参考图 {ref_name} 不存在"})
            continue

        try:
            with Image.open(ref_path) as img:
                img.load()
                analysis = analyzer.analyze_reference_image(img)
        except Exception as e:
            logger.error(f"分析页 {idx} 失败：{e}")
            analysis = {"error": str(e)}

        page["analysis"] = analysis
        if analyzer.analysis_has_content(analysis):
            cfg = page.setdefault("config", {})
            _apply_analysis_to_config(analysis, cfg)
            result_pages.append({"index": idx, "status": "ok"})
        else:
            result_pages.append({
                "index": idx, "status": "error",
                "error": analysis.get("error") or "分析结果为空，请重试",
            })

    visible = _visible_pages(pages)
    if visible and all(_page_analysis_done(p) for p in visible):
        draft["status"] = "analyzed"
    elif draft.get("status") == "analyzed":
        draft["status"] = "split"
    save_result = draft_store.save_draft(draft_id, draft, draft["version"])
    if "error" in save_result:
        return jsonify({"error": "分析完成但保存失败：草稿已被其他用户修改，请刷新"}), 409

    return jsonify({"ok": True, "pages": result_pages})


@bp.route("/api/designer/drafts/<draft_id>/analyze/<int:page_index>", methods=["POST"])
def api_analyze_page(draft_id: str, page_index: int):
    """逐页分析：前端可逐个调用以实现实时进度"""
    try:
        draft = draft_store.load_draft(draft_id)
    except FileNotFoundError:
        return jsonify({"error": "草稿不存在"}), 404

    pages = draft.get("pages", [])
    page = next((p for p in pages if p.get("index") == page_index), None)
    if page is None:
        return jsonify({"error": f"页面 {page_index} 不存在"}), 404

    from core.designer.spread import spread_of

    body = request.get_json(silent=True) or {}
    force = body.get("force") is True
    group = spread_of(page)
    if group:
        members = sorted(
            [item for item in pages if (spread_of(item) or {}).get("id") == group["id"]],
            key=lambda item: int(item["spread"]["index"]),
        )
        cached = (
            not force
            and all(
                item.get("analysis_for") == group["id"] and _page_analysis_done(item)
                for item in members
            )
        )
        if not cached:
            asset_dir = draft_store.assets_dir(draft_id)
            ref_path = asset_dir / str(group.get("ref") or "")
            if not ref_path.is_file():
                return jsonify({"index": page_index, "status": "error", "error": "缺少合并参考图"}), 400
            try:
                with Image.open(ref_path) as img:
                    img.load()
                    panels = analyzer.analyze_spread(img, len(members))
            except Exception as e:
                logger.error(f"连页分析 {group['id']} 失败：{e}")
                return jsonify({"index": page_index, "status": "error", "error": str(e)}), 500
            import copy
            for member, panel in zip(members, panels):
                member["analysis"] = panel
                member["analysis_for"] = group["id"]
            _apply_analysis_to_config(panels[0], members[0].setdefault("config", {}))
            shared = copy.deepcopy(members[0].get("config") or {})
            shared_analysis = members[0].get("analysis")
            for member in members:
                member["config"] = copy.deepcopy(shared)
                member["analysis"] = shared_analysis
                member["analysis_for"] = group["id"]
        analysis = page.get("analysis")
        all_analyzed = all(_page_analysis_done(item) for item in _visible_pages(pages))
        if all_analyzed:
            draft["status"] = "analyzed"
        save_result = draft_store.save_draft(draft_id, draft, draft["version"])
        if "error" in save_result:
            return jsonify({"error": "分析完成但保存失败：草稿已被其他用户修改，请刷新"}), 409
        draft["version"] = save_result.get("version", draft.get("version"))
        return jsonify({
            "index": page_index,
            "status": "ok",
            "analysis": analysis,
            "pages": [
                {
                    "index": item.get("index"),
                    "analysis": item.get("analysis"),
                    "analysis_for": item.get("analysis_for"),
                    "models": (item.get("config") or {}).get("models") or [],
                    "has_screenshot": (item.get("config") or {}).get("has_screenshot", True),
                }
                for item in members
            ],
            "all_done": all_analyzed,
            "draft_status": draft.get("status"),
            "version": draft.get("version"),
            "models": (page.get("config") or {}).get("models") or [],
        })

    ref_name = page.get("ref_image")
    if not ref_name:
        return jsonify({"index": page_index, "status": "error", "error": "缺少参考图"}), 400

    asset_dir = draft_store.assets_dir(draft_id)
    ref_path = asset_dir / ref_name
    if not ref_path.exists():
        return jsonify({"index": page_index, "status": "error", "error": "参考图文件不存在"}), 404

    try:
        with Image.open(ref_path) as img:
            img.load()
            analysis = analyzer.analyze_reference_image(img)
    except Exception as e:
        logger.error(f"分析页 {page_index} 失败：{e}")
        return jsonify({"index": page_index, "status": "error", "error": str(e)}), 500

    if not analyzer.analysis_has_content(analysis):
        return jsonify({
            "index": page_index, "status": "error",
            "error": "分析结果为空，请重试",
        }), 500

    page["analysis"] = analysis
    page["analysis_for"] = ""
    cfg = page.setdefault("config", {})
    _apply_analysis_to_config(analysis, cfg)

    all_analyzed = all(_page_analysis_done(p) for p in _visible_pages(pages))
    if all_analyzed:
        draft["status"] = "analyzed"

    save_result = draft_store.save_draft(draft_id, draft, draft["version"])
    if "error" in save_result:
        latest = draft_store.load_draft(draft_id)
        latest_page = next((p for p in latest.get("pages", []) if p.get("index") == page_index), None)
        if latest_page is not None:
            latest_page["analysis"] = analysis
            latest_page["analysis_for"] = ""
            latest_cfg = latest_page.setdefault("config", {})
            _apply_analysis_to_config(analysis, latest_cfg)
        all_analyzed = all(_page_analysis_done(p) for p in _visible_pages(latest.get("pages", [])))
        if all_analyzed:
            latest["status"] = "analyzed"
        save_result = draft_store.save_draft(draft_id, latest, latest["version"])
        if "error" in save_result:
            return jsonify({"error": "分析完成但保存失败：草稿已被其他用户修改，请刷新"}), 409
        draft = latest
        logger.warning(f"逐页分析保存冲突（草稿 {draft_id}），已重试并写入")

    saved_page = next(
        (p for p in draft.get("pages", []) if p.get("index") == page_index),
        None,
    )
    saved_models = ((saved_page or {}).get("config") or {}).get("models") or []
    return jsonify({
        "index": page_index, "status": "ok",
        "analysis": analysis,
        "all_done": all_analyzed,
        "draft_status": draft.get("status"),
        "version": draft.get("version"),
        "models": saved_models,
    })


# ---------- 生成（异步任务） ----------

def _bind_uploaded_screenshots(targets: list[dict], files, asset_dir: Path) -> str:
    """把本次上传的截图落到页面配置。

    - 多张：按 has_screenshot 页的顺序写成 screenshot_p{index}.png（覆盖该页原截图）
    - 单张：只作为全局 fallback（task_screenshot.png），不覆盖已有逐页截图
    返回全局 fallback 路径（可能为空字符串）。
    """
    uploads = [f for f in files if f and getattr(f, "filename", None)]
    if not uploads:
        return ""

    saved: list[Image.Image] = []
    for f in uploads:
        try:
            saved.append(Image.open(f.stream).convert("RGBA"))
        except Exception as e:
            raise ValueError(f"截图解码失败：{e}") from e

    global_ss_path = str(asset_dir / "task_screenshot.png")
    saved[0].save(global_ss_path, format="PNG")

    if len(saved) < 2:
        return global_ss_path

    need = [p for p in targets if p.get("config", {}).get("has_screenshot", True)]
    for page, img in zip(need, saved):
        idx = page.get("index", 0)
        filename = f"screenshot_p{idx}.png"
        img.save(str(asset_dir / filename), format="PNG")
        page.setdefault("config", {})["screenshot"] = filename
    return global_ss_path


@bp.route("/api/designer/drafts/<draft_id>/product-doc", methods=["PUT"])
def api_update_product_doc(draft_id: str):
    """更新草稿级「主题信息」：手填文本，或飞书文档链接（服务器端联网读正文）。

    这是主题信息常驻面板的专用小端点——从原来「点生成才顺手读/存」的
    api_generate 里搬出来，改为可独立编辑、随手自动保存的入口。

    与 api_upload_page_screenshot 同款：不接 client_version，永远读盘上最新草稿，
    只改 product_doc / product_doc_url 这两个字段再存，不会覆盖客户端尚未保存的
    其它字段（pages / name 等）。前端拿到本响应的 version 后要更新本地 d.version，
    避免下次点「保存」按钮时因版本号落后而 409。
    """
    try:
        draft = draft_store.load_draft(draft_id)
    except FileNotFoundError:
        return jsonify({"error": "草稿不存在"}), 404

    body = request.get_json(silent=True) or {}
    source = body.get("source", "manual")

    if source == "feishu":
        url = (body.get("product_doc_url") or "").strip()
        if not url:
            return jsonify({"error": "缺少飞书文档链接"}), 400
        try:
            text = read_product_doc_text(url)
        except ProductDocError as e:
            return jsonify({"error": f"飞书文档读取失败：{e}"}), 400
        draft["product_doc_url"] = url
        draft["product_doc"] = text
    else:
        draft["product_doc_url"] = ""
        draft["product_doc"] = (body.get("product_doc") or "").strip()

    result = draft_store.save_draft(draft_id, draft, draft["version"])
    if "error" in result:
        return jsonify(result), 409

    return jsonify({
        "ok": True,
        "version": result["version"],
        "product_doc": draft["product_doc"],
        "product_doc_url": draft["product_doc_url"],
    })


@bp.route("/api/designer/drafts/<draft_id>/pages/<int:page_index>/hidden", methods=["PUT"])
def api_set_page_hidden(draft_id: str, page_index: int):
    """隐藏或恢复一页。只改这一页的 hidden，不覆盖其它未保存的配置。"""
    body = request.get_json(silent=True) or {}
    hidden = body.get("hidden")
    if not isinstance(hidden, bool):
        return jsonify({"error": "hidden 必须是布尔值"}), 400
    try:
        draft = draft_store.load_draft(draft_id)
    except FileNotFoundError:
        return jsonify({"error": "草稿不存在"}), 404
    pages = draft.get("pages") or []
    page = next((p for p in pages if p.get("index") == page_index), None)
    if page is None:
        return jsonify({"error": f"页面 {page_index} 不存在"}), 404
    if hidden and not page_config.is_hidden(page) and len(_visible_pages(pages)) <= 1:
        return jsonify({"error": "至少保留一页"}), 400
    page["hidden"] = hidden
    if hidden:
        from core.designer.spread import STALE, spread_of
        group = spread_of(page)
        if group:
            group_id = group["id"]
            for member in pages:
                if (spread_of(member) or {}).get("id") == group_id:
                    member.pop("spread", None)
                    member["analysis_for"] = STALE
            _rebuild_spread_refs(draft)
    saved = draft_store.save_draft(draft_id, draft, draft["version"])
    if "error" in saved:
        return jsonify(saved), 409
    return jsonify({"ok": True, "version": saved["version"], "hidden": hidden, "index": page_index})


@bp.route("/api/designer/drafts/<draft_id>/generate", methods=["POST"])
def api_generate(draft_id: str):
    """提交生成任务。

    每页使用自己的截图和 slogan（存在页面 config 中）。
    生成弹窗可上传一张全局截图（缺逐页截图时的 fallback），或一次上传多张，
    按「需要展示截图」的页面顺序写成 screenshot_p{index}.png。

    主题信息（product_doc）不再从这里的表单读取——已经改为常驻面板独立编辑保存
    （见 api_update_product_doc），这里只读草稿上已持久化的值。
    """
    try:
        draft = draft_store.load_draft(draft_id)
    except FileNotFoundError:
        return jsonify({"error": "草稿不存在"}), 404

    pages = draft.get("pages", [])
    if not pages:
        return jsonify({"error": "草稿没有页面"}), 400

    product_doc = draft.get("product_doc", "")
    page_index_raw = request.form.get("page_index")

    if page_index_raw is not None and page_index_raw != "":
        try:
            pi = int(page_index_raw)
        except (ValueError, TypeError):
            return jsonify({"error": f"page_index 无效：{page_index_raw!r}"}), 400
        targets = [p for p in pages if p.get("index") == pi]
        if not targets:
            return jsonify({"error": f"页面 {pi} 不存在"}), 404
        if page_config.is_hidden(targets[0]):
            return jsonify({"error": "这一页已隐藏"}), 400
        from core.designer.spread import units_for
        targets = [page for unit in units_for(pages, [pi]) for page in unit]
    else:
        targets = _visible_pages(pages)
        if not targets:
            return jsonify({"error": "没有可生成的页面"}), 400

    asset_dir = draft_store.assets_dir(draft_id)
    uploaded = (
        request.files.getlist("screenshots[]")
        or request.files.getlist("screenshots")
        or ([request.files.get("screenshot")] if request.files.get("screenshot") else [])
    )

    try:
        global_ss_path = _bind_uploaded_screenshots(targets, uploaded, asset_dir)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    if uploaded:
        saved = draft_store.save_draft(draft_id, draft, draft["version"])
        if "error" in saved:
            logger.warning(f"生成前保存截图映射冲突（草稿 {draft_id}）：{saved.get('message')}")

    scope = "single" if (page_index_raw is not None and page_index_raw != "") else "all"
    quality_gate = scope == "single" and request.form.get("quality_gate") == "1"

    missing_ss = []
    for p in targets:
        cfg = p.get("config", {})
        if not cfg.get("has_screenshot", True):
            continue
        page_ss = cfg.get("screenshot", "")
        if page_ss:
            full = asset_dir / page_ss
            if full.exists():
                continue
        if not global_ss_path:
            missing_ss.append(p.get("index", 0))

    if missing_ss and scope == "single":
        return jsonify({
            "error": f"页面 {missing_ss} 缺少截图，请为每页上传截图或提供全局截图"
        }), 400

    page_indices = [p.get("index", 0) for p in targets]

    task = task_store.create_task(
        draft_id=draft_id,
        draft_name=draft.get("name", ""),
        scope=scope,
        page_indices=page_indices,
        screenshot_path=global_ss_path,
        product_doc=product_doc,
        quality_gate=quality_gate,
    )

    task_worker.enqueue(task["id"])

    return jsonify({
        "ok": True,
        "task_id": task["id"],
        "status": task["status"],
        "progress": task["progress"],
    })


# ---------- 任务 API ----------

@bp.route("/api/designer/tasks", methods=["GET"])
def api_list_tasks():
    """列出任务（可按 draft_id 过滤）。"""
    draft_id = request.args.get("draft_id")
    tasks = task_store.list_tasks(draft_id=draft_id)
    return jsonify(tasks)


@bp.route("/api/designer/tasks/<task_id>", methods=["GET"])
def api_get_task(task_id: str):
    """查询单个任务详情。"""
    try:
        task = task_store.load_task(task_id)
    except FileNotFoundError:
        return jsonify({"error": "任务不存在"}), 404
    return jsonify(task)


@bp.route("/api/designer/tasks/<task_id>", methods=["DELETE"])
def api_delete_task(task_id: str):
    if task_store.delete_task(task_id):
        return jsonify({"ok": True})
    return jsonify({"error": "任务不存在"}), 404


# ---------- 发布 ----------

@bp.route("/api/designer/drafts/<draft_id>/publish", methods=["POST"])
def api_publish(draft_id: str):
    body = request.get_json(silent=True) or {}
    template_id = (body.get("template_id") or "").strip()
    label = (body.get("label") or "").strip()
    overwrite = body.get("overwrite") is True
    acknowledge = body.get("acknowledge") is True
    acknowledge_stale = body.get("acknowledge_stale") is True

    if not template_id:
        return jsonify({"error": "缺少 template_id"}), 400
    if not label:
        return jsonify({"error": "缺少 label"}), 400
    if "/" in template_id or "\\" in template_id or ".." in template_id:
        return jsonify({"error": "template_id 不能包含路径字符"}), 400

    try:
        result = publisher.publish_draft(
            draft_id, template_id, label, overwrite=overwrite, acknowledge=acknowledge,
            acknowledge_stale=acknowledge_stale,
        )
    except FileNotFoundError:
        return jsonify({"error": "草稿不存在"}), 404
    except Exception as e:
        logger.error(f"发布失败：{type(e).__name__}: {e}")
        return jsonify({"error": f"发布失败：{e}"}), 500

    if "error" in result:
        return jsonify(result), 409
    return jsonify(result)


# ---------- 分析配置 ----------

@bp.route("/api/designer/analysis-config", methods=["GET"])
def api_get_analysis_config():
    return jsonify(analyzer.load_analysis_config())


@bp.route("/api/designer/analysis-config", methods=["PUT"])
def api_update_analysis_config():
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or not body:
        return jsonify({"error": "请求体为空"}), 400

    # 设计台只提交 model 和 system_prompt。合并进已有配置，避免把 output_schema 覆盖掉。
    current = analyzer.load_analysis_config()
    current.update(body)
    analyzer.save_analysis_config(current)
    return jsonify({"ok": True})


# ---------- 标题风格列表 ----------

@bp.route("/api/designer/drafts/<draft_id>/pages/<int:page_index>/screenshot", methods=["POST"])
def api_upload_page_screenshot(draft_id: str, page_index: int):
    """上传某页的独立 App 截图。"""
    try:
        draft = draft_store.load_draft(draft_id)
    except FileNotFoundError:
        return jsonify({"error": "草稿不存在"}), 404

    page = next((p for p in draft.get("pages", []) if p.get("index") == page_index), None)
    if page is None:
        return jsonify({"error": f"页面 {page_index} 不存在"}), 404

    f = request.files.get("screenshot")
    if not f:
        return jsonify({"error": "缺少 screenshot 文件"}), 400

    try:
        img = Image.open(f.stream).convert("RGBA")
    except Exception as e:
        return jsonify({"error": f"截图解码失败：{e}"}), 400

    asset_dir = draft_store.assets_dir(draft_id)
    filename = f"screenshot_p{page_index}.png"
    img.save(str(asset_dir / filename), format="PNG")

    cfg = page.setdefault("config", {})
    cfg["screenshot"] = filename
    draft_store.save_draft(draft_id, draft, draft["version"])

    return jsonify({
        "ok": True,
        "screenshot_url": _asset_url(draft_id, filename),
        "version": draft["version"],
    })


@bp.route("/api/designer/layout-options", methods=["GET"])
def api_layout_options():
    """设计台布局下拉。不含跨页延伸布局。"""
    from core.designer.layout_render import list_selectable_layouts
    return jsonify({"layouts": list_selectable_layouts()})


@bp.route("/api/designer/title-styles", methods=["GET"])
def api_title_styles():
    """返回 AI 艺术字风格列表，供前端下拉框使用。"""
    try:
        from core import title_gen
        data = title_gen.list_styles_full()
        options = [{"id": "random", "label": "随机"}]
        for s in data.get("styles", []):
            options.append({
                "id": s["id"],
                "label": s.get("label_cn") or s["id"],
            })
        return jsonify(options)
    except Exception as e:
        logger.warning(f"加载标题风格失败：{e}")
        return jsonify([{"id": "random", "label": "随机"}])


# ---------- 静态资产 ----------

@bp.route("/api/designer/assets/<draft_id>/<filename>")
def serve_asset(draft_id: str, filename: str):
    name = Path(filename).name
    if name != filename or name in {".", ".."}:
        abort(400)

    d = draft_store.assets_dir(draft_id).resolve()
    full = (d / name).resolve()

    if not str(full).startswith(str(d)):
        abort(403)
    if not full.is_file():
        abort(404)
    return send_from_directory(d, name)
