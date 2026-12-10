"""发布前检查会进模型的 Prompt，拦住写死的主题、文案、造型、装饰和品牌色。"""
from __future__ import annotations

import json
import logging

from core.ai_providers.fallback import analyze_with_fallback

from . import page_config
from .prompt_text import as_prompt_text

logger = logging.getLogger(__name__)

_FIELD_LABELS = {
    "ai_prompt": "整图 Prompt",
    "bg_prompt": "背景 Prompt",
    "prompt": "页面生成 Prompt",
    "decor_prompt": "绿幕 Prompt",
}

_KINDS = {"theme", "copy", "styling", "decoration", "brand_color"}

_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "issues": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "page_index": {"type": "INTEGER"},
                    "field": {"type": "STRING"},
                    "quote": {"type": "STRING"},
                    "kind": {"type": "STRING"},
                    "reason": {"type": "STRING"},
                },
                "required": ["page_index", "field", "quote", "kind", "reason"],
            },
        },
    },
    "required": ["issues"],
}

_INSTRUCTION = """\
你在检查 App Store 模板的 Prompt。这些模板会套到不同的产品上。下面每一段都会送进生图模型。

可以留下的只有版式：手机、标题区、人物区域的位置、尺寸、角度、比例，画布尺寸，以及装饰贴在哪、指向谁。

下面五类必须随当前产品变化。Prompt 把它们写成了具体事实，就要报出来：
- theme：背景主题、场景、品类物件
- copy：标题原文
- styling：人物的衣服、道具、动作
- decoration：装饰具体画成什么
- brand_color：品牌色或色值

只说「这些要换成当前产品的主题 / 文案 / 造型 / 装饰 / 品牌色」，不报。
quote 必须是原文里的连续片段。没有问题就返回空的 issues。
只输出 JSON。
"""


def audit_targets(page: dict) -> list[dict]:
    """这一页会进模型、因而要检查的字段。隐藏页和空白字段不返回。"""
    if page_config.is_hidden(page):
        return []
    cfg = page.get("config") if isinstance(page.get("config"), dict) else {}
    render_mode = cfg.get("render_mode") or "ai_edit"
    layout = render_mode in ("layout_decorate", "fan")
    overlay = layout and (cfg.get("decorate_mode") or "edit") == "overlay"
    ai_prompt = as_prompt_text(cfg.get("ai_prompt")).strip()
    bg_prompt = as_prompt_text(cfg.get("bg_prompt")).strip()
    page_prompt = as_prompt_text(cfg.get("prompt")).strip()
    decor_prompt = as_prompt_text(cfg.get("decor_prompt")).strip()
    chosen: list[tuple[str, str]] = []
    if not layout:
        if ai_prompt:
            chosen.append(("ai_prompt", ai_prompt))
        else:
            if bg_prompt:
                chosen.append(("bg_prompt", bg_prompt))
            if cfg.get("lock_layout") or not bg_prompt:
                chosen.append(("prompt", page_prompt))
    else:
        chosen.append(("bg_prompt", bg_prompt))
        if overlay and decor_prompt:
            chosen.append(("decor_prompt", decor_prompt))
        else:
            chosen.append(("prompt", page_prompt))
    return [
        {"field": field, "label": _FIELD_LABELS[field], "text": text}
        for field, text in chosen
        if text
    ]


def audit_pages(pages: list[dict]) -> dict:
    """检查可见页。模型失败时 skipped=True、issues 为空，调用方照常发布。"""
    bundled = []
    for page in pages:
        if not isinstance(page, dict):
            continue
        targets = audit_targets(page)
        if not targets:
            continue
        bundled.append({
            "page_index": page.get("index", 0),
            "fields": targets,
        })
    if not bundled:
        return {"issues": [], "skipped": False}

    payload = json.dumps(bundled, ensure_ascii=False)
    try:
        data = analyze_with_fallback(None, f"{_INSTRUCTION}\n\n{payload}", _SCHEMA, prefer="gemini")
    except Exception as exc:
        logger.warning(f"Prompt 检查失败，发布不因此中断：{type(exc).__name__}: {exc}")
        return {"issues": [], "skipped": True}
    if not isinstance(data, dict) or not isinstance(data.get("issues"), list):
        logger.warning("Prompt 检查返回的结构无法使用，发布不因此中断")
        return {"issues": [], "skipped": True}
    return {"issues": _keep_issues(data["issues"], bundled), "skipped": False}


def _keep_issues(raw_issues: list, bundled: list[dict]) -> list[dict]:
    allowed = {
        (item["page_index"], field["field"]): field["text"]
        for item in bundled
        for field in item["fields"]
    }
    kept = []
    seen = set()
    for issue in raw_issues:
        if not isinstance(issue, dict):
            continue
        try:
            page_index = int(issue.get("page_index"))
        except (TypeError, ValueError):
            continue
        field = str(issue.get("field") or "")
        text = allowed.get((page_index, field))
        quote = str(issue.get("quote") or "").strip()
        kind = str(issue.get("kind") or "")
        reason = str(issue.get("reason") or "").strip()
        if text is None or not quote or quote not in text or kind not in _KINDS or not reason:
            continue
        key = (page_index, field, quote, kind)
        if key in seen:
            continue
        seen.add(key)
        kept.append({
            "page_index": page_index,
            "field": field,
            "label": _FIELD_LABELS[field],
            "quote": quote,
            "kind": kind,
            "reason": reason,
        })
    return kept
