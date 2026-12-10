"""设计台单张出图的质检：肢体和截图内容不合格时再出一张，留分高的。"""
from __future__ import annotations

import logging
from typing import Callable

from PIL import Image

logger = logging.getLogger(__name__)

_MIN_SCORE = 60


def review_prompt(*, check_screenshot: bool) -> str:
    """给看图模型的验收说明。换脸不算改截图。"""
    lines = [
        "你是上架图质检员。只根据看得见的证据打分，不要因为画面好看就放过结构错误。",
        "图 1 是待检的成品。图 2 是这一页的参考图，用来对照人物和手机大概在哪。",
    ]
    if check_screenshot:
        lines.append(
            "图 3 是放进手机屏幕的原始截图。"
            "屏幕里的界面、文字、按钮、列表必须和这张一致。"
            "只换掉屏幕里人物的脸，不算改截图。"
        )
    lines.extend([
        "person_anatomy：成品里如果有人，检查多出来的手、腿、手指、脸，"
        "以及关节和肢体明显拧断、粘连、数量不对。没有人就给 100，不要因此 hard_fail。",
        "screenshot_fidelity：如果提供了原始截图，手机屏幕里的界面被重画、文字改掉、按钮移位，"
        f"这一维必须低于 {_MIN_SCORE}，并且 hard_fail=true。"
        "没有手机屏幕，或没有原始截图可对照时，给 100。",
        f"两个维度都是 0 到 100。任一适用维度低于 {_MIN_SCORE}，或 hard_fail 为 true，则 passed=false。",
        "issues 写出能定位的问题。retry_hint 用一句英文，只写下一次出图要改掉的肢体或截图问题。",
    ])
    return "\n".join(lines)


def _schema() -> dict:
    return {
        "type": "OBJECT",
        "properties": {
            "score": {"type": "INTEGER"},
            "passed": {"type": "BOOLEAN"},
            "hard_fail": {"type": "BOOLEAN"},
            "summary": {"type": "STRING"},
            "issues": {"type": "ARRAY", "items": {"type": "STRING"}},
            "retry_hint": {"type": "STRING"},
            "dimensions": {
                "type": "OBJECT",
                "properties": {
                    "person_anatomy": {"type": "INTEGER"},
                    "screenshot_fidelity": {"type": "INTEGER"},
                },
                "required": ["person_anatomy", "screenshot_fidelity"],
            },
        },
        "required": [
            "score", "passed", "hard_fail", "summary", "issues", "retry_hint", "dimensions",
        ],
    }


def _clamp(value) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return max(0.0, min(100.0, float(value)))


def judge(raw: dict, *, check_screenshot: bool) -> dict:
    """按维度分决定过不过。模型自己的 passed 不能把硬问题放行。"""
    dimensions = raw.get("dimensions") if isinstance(raw.get("dimensions"), dict) else {}
    anatomy = _clamp(dimensions.get("person_anatomy"))
    fidelity = _clamp(dimensions.get("screenshot_fidelity"))
    scored = {"person_anatomy": anatomy}
    applicable = [anatomy] if anatomy is not None else []
    if check_screenshot:
        scored["screenshot_fidelity"] = fidelity
        if fidelity is not None:
            applicable.append(fidelity)
    complete = anatomy is not None and (not check_screenshot or fidelity is not None)
    score = sum(applicable) / len(applicable) if applicable else 0.0
    low = any(item is not None and item < _MIN_SCORE for item in (
        [anatomy, fidelity] if check_screenshot else [anatomy]
    ))
    hard_fail = bool(raw.get("hard_fail", False)) or low
    passed = complete and not hard_fail
    issues = raw.get("issues")
    issue_list = [str(item) for item in issues if isinstance(item, (str, int, float))] if isinstance(issues, list) else []
    if not complete:
        issue_list.append("评分缺少维度分")
        passed = False
    return {
        "score": score,
        "passed": passed,
        "hard_fail": hard_fail,
        "summary": str(raw.get("summary") or ""),
        "issues": issue_list,
        "retry_hint": str(raw.get("retry_hint") or ""),
        "dimensions": {key: value for key, value in scored.items() if value is not None},
    }


def review_page(
    image: Image.Image,
    *,
    reference: Image.Image,
    screenshot: Image.Image | None,
) -> dict | None:
    """看图打分。接口失败时返回 None，调用方沿用已有的图。"""
    check_screenshot = screenshot is not None
    images = [image, reference]
    if check_screenshot:
        images.append(screenshot)
    try:
        from core.ai_providers.fallback import analyze_with_fallback
        raw = analyze_with_fallback(
            images, review_prompt(check_screenshot=check_screenshot), _schema(), prefer="gemini",
        )
    except Exception as exc:
        logger.warning("单页质检失败，沿用已有图：%s", exc)
        return None
    if not isinstance(raw, dict):
        logger.warning("单页质检返回的不是对象，沿用已有图")
        return None
    try:
        return judge(raw, check_screenshot=check_screenshot)
    except Exception as exc:
        logger.warning("单页质检结果无法解析，沿用已有图：%s", exc)
        return None


def keep_best(first_image: Image.Image, produce_again: Callable[[str], Image.Image], review: Callable[[Image.Image], dict | None]):
    """第一张合格就用。不合格再出一张，留分更高的那张。"""
    first_report = review(first_image)
    attempts = []
    if first_report is not None:
        attempts.append({**first_report, "attempt": 1})
    if first_report is None or first_report["passed"]:
        return first_image, _selection(1, first_report, attempts)
    second_image = produce_again(first_report["retry_hint"])
    second_report = review(second_image)
    if second_report is not None:
        attempts.append({**second_report, "attempt": 2})
    if second_report is not None and second_report["score"] > first_report["score"]:
        return second_image, _selection(2, second_report, attempts)
    return first_image, _selection(1, first_report, attempts)


def _selection(attempt: int, report: dict | None, attempts: list[dict]) -> dict:
    return {
        "selected_attempt": attempt,
        "selected_score": None if report is None else report["score"],
        "passed": None if report is None else report["passed"],
        "attempts": attempts,
    }


def note_for(selection: dict | None) -> str:
    """写进任务说明，方便看这次用了第几次、多少分。"""
    if not selection or selection.get("selected_score") is None:
        return ""
    passed = "合格" if selection.get("passed") else "未过线"
    return f"质量分 {selection['selected_score']:.0f}（{passed}），采用第 {selection['selected_attempt']} 次"
