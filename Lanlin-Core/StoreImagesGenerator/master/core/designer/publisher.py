"""草稿发布：草稿配置 → collage 模板 JSON + 参考图资产。"""
from __future__ import annotations

import json
import logging
import shutil
from pathlib import Path

import config
from . import page_config, prompt_audit, spread
from .draft_store import assets_dir, load_draft, save_draft
from .prompt_text import as_prompt_text

logger = logging.getLogger(__name__)

_TEMPLATES_DIR = config.BASE_DIR / "demo" / "collage_poster" / "templates"
_DEMO_ROOT = config.BASE_DIR / "demo" / "collage_poster"


def _read_template_json(template_id: str) -> dict | None:
    """读已发布的模板 JSON；文件不存在或损坏返回 None。"""
    path = _TEMPLATES_DIR / f"{template_id}.json"
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def published_info(draft: dict) -> dict:
    """草稿已发布模板的现状，供前端决定显示「发布」还是「更新」。

    只有模板文件仍在磁盘上才算 exists；文件被删后草稿 published_as 仍在，
    此时前端应当回到普通发布流程。
    """
    template_id = draft.get("published_as")
    if not template_id or "/" in template_id or "\\" in template_id or ".." in template_id:
        return {"published_exists": False, "published_label": ""}
    data = _read_template_json(template_id)
    if data is None:
        return {"published_exists": False, "published_label": ""}
    return {
        "published_exists": True,
        "published_label": str(data.get("label") or template_id),
    }


def publish_draft(
    draft_id: str,
    template_id: str,
    label: str,
    overwrite: bool = False,
    acknowledge: bool = False,
    acknowledge_stale: bool = False,
) -> dict:
    """将草稿配置转为 collage 模板 JSON，复制参考图资产。

    overwrite=True：更新已发布模板（原地覆盖同 ID 的 JSON 与参考图）。只允许这份草稿
    覆盖它自己发布出去的模板（模板 JSON 的 source_draft 等于本草稿，或草稿的
    published_as 等于该 ID），否则返回 error="not_owner"，避免误盖别的模板。
    目标不存在时 overwrite 等同首次发布。

    写文件前检查会进模型的 Prompt。写死了应随产品变化的内容时返回
    error="prompt_locked"，不落盘。acknowledge=True 表示设计师已看过问题并仍要发布，
    跳过这次检查。模型检查失败不拦住发布，成功结果里 prompt_check 为 "skipped"。

    engine="designer_ai"：core/collage_adapter.py 有专门分支识别并分派到
    core/designer/runtime.py 执行（见该模块），与 step-DAG 引擎（engine="collage"，
    默认字段）完全独立，互不影响。

    参考图统一落在 demo/collage_poster/references/<template_id>/evidence/ 下——
    这既是每页 ref_image（运行时定向编辑的基底图）的存放位置，也同时满足
    demo_root/template_catalog.preview_entries() 对 preview_images 路径必须位于
    「references/<template_id>/」下的强校验，不需要重复拷贝一份。没有这份
    preview_images，发布出的模板不会出现在主工具模板列表里（list_templates()
    要求 require_toolflow_template() 通过，即 preview_images 非空且全部指向真实
    存在的文件）。
    """
    if "/" in template_id or "\\" in template_id or ".." in template_id:
        return {"error": "invalid", "message": "template_id 包含非法字符"}
    draft = load_draft(draft_id)

    target_json = _TEMPLATES_DIR / f"{template_id}.json"
    updating = False
    if target_json.exists():
        if not overwrite:
            return {
                "error": "duplicate",
                "message": f"模板 ID {template_id!r} 已存在",
            }
        existing = _read_template_json(template_id) or {}
        owns = (
            existing.get("source_draft") == draft_id
            or draft.get("published_as") == template_id
        )
        if not owns:
            return {
                "error": "not_owner",
                "message": f"模板 {template_id!r} 不是由这份草稿发布的，不能覆盖",
            }
        updating = True

    pages = [p for p in draft.get("pages", []) if not page_config.is_hidden(p)]
    if not pages:
        return {"error": "invalid", "message": "没有可发布的页面"}
    stored_errors = spread.validate_stored(pages)
    if stored_errors:
        return {"error": "invalid", "message": "；".join(stored_errors)}
    stale_pages = [page for page in pages if spread.analysis_is_stale(page)]
    prompt_check = "acknowledged" if acknowledge else "ok"
    report = {"issues": [], "skipped": False} if acknowledge else prompt_audit.audit_pages(pages)
    if report["issues"] or (stale_pages and not acknowledge_stale):
        payload = {
            "error": "prompt_locked" if report["issues"] else "analysis_stale",
            "message": "Prompt 写死了应该随产品变化的内容"
            if report["issues"] else "连页分析已过期",
            "issues": report["issues"],
        }
        if stale_pages and not acknowledge_stale:
            payload["analysis_stale"] = True
            payload["stale_indexes"] = [page.get("index") for page in stale_pages]
        return payload
    if not acknowledge and report.get("skipped"):
        prompt_check = "skipped"

    evidence_dir = _DEMO_ROOT / "references" / template_id / "evidence"
    evidence_dir.mkdir(parents=True, exist_ok=True)
    if updating:
        # 页数减少或扩展名变化时，旧页图不能残留在参考图目录里。
        for pattern in ("page_*", "spread_*"):
            for stale in evidence_dir.glob(pattern):
                if stale.is_file():
                    stale.unlink()

    draft_assets = assets_dir(draft_id)
    for page in pages:
        group = spread.spread_of(page)
        if not group:
            continue
        src = draft_assets / str(group.get("ref") or "")
        if not src.is_file():
            return {"error": "invalid", "message": "连页合并参考图不存在"}
    template_pages = []
    preview_images = []
    copied_spreads: set[str] = set()
    for ordinal, page in enumerate(pages, start=1):
        cfg = page.get("config", {})
        idx = page.get("index", 0)
        ref_name = page.get("ref_image", "")
        ref_rel = ""
        if ref_name:
            src = draft_assets / ref_name
            if src.is_file():
                ext = Path(ref_name).suffix or ".png"
                dest_name = f"page_{idx}{ext}"
                shutil.copy2(src, evidence_dir / dest_name)
                ref_rel = f"references/{template_id}/evidence/{dest_name}"
                preview_images.append({"path": ref_rel, "label": f"效果图 {ordinal}"})
        # 只读草稿。不要 mirror_draft，避免把旧的空手填页改写成 AI。
        models = page_config.resolve_models(cfg)
        _slotted, slots = page_config.resolve_title_slots(cfg)
        source = "ai" if cfg.get("slogan_mode") == "ai" else "manual"
        placements = [
            {"x": item["x"], "y": item["y"], "scale": item["scale"]}
            for item in slots
        ]
        first = slots[0] if slots else {"text": "", "x": 0, "y": 0}
        template_pages.append({
            "index": idx,
            "prompt": as_prompt_text(cfg.get("prompt", "")),
            "decor_prompt": as_prompt_text(cfg.get("decor_prompt", "")),
            "models": models,
            "has_person": bool(models),
            "model_gender": models[0]["gender"] if models else "female",
            "has_screenshot": cfg.get("has_screenshot", True),
            "screenshot_count": page_config.resolve_screenshot_count(cfg),
            "render_mode": cfg.get("render_mode") or "ai_edit",
            "layout_id": cfg.get("layout_id") or "",
            "frame_style_id": cfg.get("frame_style_id") or "auto",
            "decorate_mode": cfg.get("decorate_mode") or "edit",
            "bg_prompt": as_prompt_text(cfg.get("bg_prompt", "")),
            "ai_prompt": as_prompt_text(cfg.get("ai_prompt", "")),
            "lock_layout": bool(cfg.get("lock_layout", False)),
            "title": {
                "mode": cfg.get("title_mode", "separate"),
                # text_source 是整页开关。titles 里第 1 条的字只给预览对照，
                # 已发布运行不拿它当项目标题。
                "text_source": source,
                "titles": slots,
                # style_source="ai_mimic_reference"：不查本地艺术字风格库，AI 照
                # 这一页参考图（下面的 ref_image）的标题视觉风格现场生成。
                "style_source": cfg.get("title_style_source", "library"),
                "style": cfg.get("title_style", "random"),
                "main_title": str(first.get("text") or ""),
                "subtitle": "",
                "placements": placements,
                "x": int(first["x"]),
                "y": int(first["y"]),
            },
            "ref_image": ref_rel,
        })
        group = spread.spread_of(page)
        if group:
            src = draft_assets / str(group.get("ref") or "")
            dest_name = f"spread_{group['id']}.png"
            if group["id"] not in copied_spreads:
                shutil.copy2(src, evidence_dir / dest_name)
                copied_spreads.add(group["id"])
            template_pages[-1]["spread"] = {
                "id": group["id"],
                "index": group.get("index"),
                "count": group.get("count"),
                "ref": f"references/{template_id}/evidence/{dest_name}",
            }

    template_data = {
        "id": template_id,
        "label": label,
        "engine": "designer_ai",
        "toolflow_enabled": True,
        "tiles": len(pages),
        "source_draft": draft_id,
        "preview_images": preview_images,
        "pages": template_pages,
    }

    _TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)
    # 主工具每次从磁盘读模板：先写临时文件再原子替换，避免读到写了一半的 JSON。
    tmp_json = target_json.with_name(f".{target_json.name}.tmp")
    tmp_json.write_text(
        json.dumps(template_data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    tmp_json.replace(target_json)

    draft["published_as"] = template_id
    draft["status"] = "published"
    save_result = save_draft(draft_id, draft, draft["version"])
    if "error" in save_result:
        logger.warning(f"模板已创建但草稿状态更新失败：{save_result.get('message', '版本冲突')}")

    logger.info(f"草稿 {draft_id} 已{'更新' if updating else '发布'}模板 {template_id}")
    return {
        "ok": True,
        "updated": updating,
        "template_id": template_id,
        "path": str(target_json.relative_to(config.BASE_DIR)),
        "prompt_check": prompt_check,
    }
