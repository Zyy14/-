"""运行时识别单张 App 截图中可放大的真实功能区。"""
from __future__ import annotations

from typing import Any

from PIL import Image

from ._events import emit_fallback

_SCHEMA = {"type": "OBJECT", "properties": {"candidates": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {"id": {"type": "STRING"}, "bbox_norm": {"type": "ARRAY", "items": {"type": "NUMBER"}}, "summary": {"type": "STRING"}, "visual_type": {"type": "STRING"}, "presentation": {"type": "STRING"}, "importance": {"type": "NUMBER"}, "safe_to_enlarge": {"type": "BOOLEAN"}}, "required": ["id", "bbox_norm", "summary", "visual_type", "presentation", "importance", "safe_to_enlarge"]}}}, "required": ["candidates"]}
_FALLBACK = {"id": "primary_content", "bbox_norm": [0.08, 0.16, 0.84, 0.64], "summary": "primary visible app content", "visual_type": "primary_content", "presentation": "framed_zoom", "importance": 1, "safe_to_enlarge": True}


def handle_analyze_screenshot_features(ctx, inputs: Any, params: dict) -> dict:
    """分析一张 runtime screenshot，返回按重要度排序的候选功能区。"""
    screenshot = _first_image(inputs)
    max_candidates = _max_candidates(params or {})
    prompt = (
        "分析这一张 App 截图，为上架图中的真实截图局部放大选择功能焦点。\n"
        f"App 描述：{str(ctx.shared.app_desc or '').strip()}\n"
        f"返回 0 到 {max_candidates} 个候选，按 importance 从高到低。bbox_norm 必须是 [x,y,w,h]（0~1 相对截图坐标），紧贴一个可读的功能、状态、数据结果或操作区。第一候选必须优先选择最能解释 App 价值的完整主卡片、关键操作、结果或状态；不要把孤立的小数字、弱统计标签、导航项或通用设置项排在主要功能之前。避开状态栏、刘海、底部导航、纯装饰、整张页面和敏感个人信息。summary 只用简短英文说明该区表达什么；visual_type 用 progress/statistic/action/list/status/tool/result/comparison/primary_content 之一。presentation 必须是 magnifier/framed_zoom/result_showcase：只有小而独立且语义完整的控件才选 magnifier；需要完整阅读的功能块选 framed_zoom；可见的编辑结果、前后对比或媒体结果选 result_showcase。不要猜测截图里不可见的功能或虚构编辑结果。如果没有独立、完整、值得放大的功能块，返回空 candidates；禁止用整页或泛化的 primary visible app content 凑数。"
    )
    candidates = []
    attempts = _attempts(params or {})
    for _ in range(attempts):
        try:
            candidates = _normalize(
                ctx.ai.analyze_images([screenshot], prompt, _SCHEMA), max_candidates,
                min_width=float((params or {}).get("min_width_frac", 0.05)),
                min_height=float((params or {}).get("min_height_frac", 0.05)),
            )
        except Exception as exc:  # noqa: BLE001 - 内容读取失败不应中断整套出图
            emit_fallback(ctx, (params or {}).get("_step_id", "analyze_screenshot_features"),
                          "feature_analysis_failed", "primary_content", exc)
            candidates = []
        if candidates:
            break
    if not candidates:
        emit_fallback(ctx, (params or {}).get("_step_id", "analyze_screenshot_features"),
                      "feature_candidates_empty", "primary_content")
    return {"candidates": candidates or [dict(_FALLBACK)], "_fallback": not bool(candidates)}


def _first_image(inputs: Any) -> Image.Image:
    for item in (inputs if isinstance(inputs, list) else [inputs]):
        if isinstance(item, Image.Image):
            return item
    raise ValueError("analyze_screenshot_features 需要 1 张 Image 输入")


def _max_candidates(params: dict) -> int:
    raw = params.get("max_candidates", 3)
    if isinstance(raw, bool):
        raise ValueError("analyze_screenshot_features params.max_candidates 须为 1..5 的整数")
    try:
        value = int(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError("analyze_screenshot_features params.max_candidates 须为 1..5 的整数") from exc
    if not 1 <= value <= 5:
        raise ValueError("analyze_screenshot_features params.max_candidates 须为 1..5 的整数")
    return value


def _attempts(params: dict) -> int:
    raw = params.get("max_attempts", 1)
    if isinstance(raw, bool):
        raise ValueError("analyze_screenshot_features params.max_attempts 须为 1..3 的整数")
    try:
        value = int(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError("analyze_screenshot_features params.max_attempts 须为 1..3 的整数") from exc
    if not 1 <= value <= 3:
        raise ValueError("analyze_screenshot_features params.max_attempts 须为 1..3 的整数")
    return value


def _normalize(raw: Any, maximum: int, *, min_width: float = 0.05,
               min_height: float = 0.05) -> list[dict]:
    if not isinstance(raw, dict) or not isinstance(raw.get("candidates"), list):
        return []
    result = []
    for index, item in enumerate(raw["candidates"]):
        if not isinstance(item, dict):
            continue
        bbox = _bbox(item.get("bbox_norm"))
        if bbox is None:
            continue
        if bbox[2] < min_width or bbox[3] < min_height:
            continue
        try:
            importance = float(item.get("importance", 0))
        except (TypeError, ValueError):
            importance = 0
        visual_type = str(item.get("visual_type") or "primary_content").strip() or "primary_content"
        presentation = str(item.get("presentation") or "").strip()
        if presentation not in {"magnifier", "framed_zoom", "result_showcase"}:
            presentation = "result_showcase" if visual_type in {"result", "comparison"} else "framed_zoom"
        summary = str(item.get("summary") or "").strip()
        safe = bool(item.get("safe_to_enlarge", True))
        generic = visual_type == "primary_content" and (
            not summary or summary.lower() in {"primary visible app content", "primary app content"}
        )
        if not safe or generic:
            continue
        result.append({"id": str(item.get("id") or f"candidate_{index + 1}").strip() or f"candidate_{index + 1}", "bbox_norm": bbox, "summary": summary, "visual_type": visual_type, "presentation": presentation, "importance": importance, "safe_to_enlarge": safe})
    return sorted(result, key=lambda item: item["importance"], reverse=True)[:maximum]


def _bbox(raw: Any) -> list[float] | None:
    if not isinstance(raw, (list, tuple)) or len(raw) != 4:
        return None
    try:
        x, y, w, h = (float(value) for value in raw)
    except (TypeError, ValueError):
        return None
    x, y = max(0.0, min(1.0, x)), max(0.0, min(1.0, y))
    w, h = max(0.0, min(1.0 - x, w)), max(0.0, min(1.0 - y, h))
    return [x, y, w, h] if w >= 0.05 and h >= 0.05 else None
