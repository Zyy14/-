"""连页：相邻页合成一次宽图，再等分裁回每一页。

单页没有 spread 字段。analysis_for 为空或缺省表示单页分析；
"stale" 表示连页关系变过，不能当成已经分析完成。
"""
from __future__ import annotations

import copy

from PIL import Image

from .page_config import is_hidden
from .prompt_text import as_prompt_text

STORE_W = 1290
STORE_H = 2796
MAX_COUNT = 6
STALE = "stale"
_WIDTH_SLACK = 1


def phone_needs_screenshot(phone_position: str | None) -> bool:
    """屏幕中心在本幅才附截图。none 与 crosses- 都不附。"""
    text = str(phone_position or "").strip().lower()
    if not text:
        return True
    if text == "none" or text.startswith("crosses-") or text.startswith("crosses"):
        return False
    return not any(word in text for word in ("无", "没有", "no ", "none", "无手机", "无截图"))


def spread_of(page: dict | None) -> dict | None:
    if not isinstance(page, dict):
        return None
    raw = page.get("spread")
    return raw if isinstance(raw, dict) and raw.get("id") else None


def analysis_is_stale(page: dict) -> bool:
    """连页关系变过，或组内分析还不是这一次。单页缺省不算过期。"""
    marker = page.get("analysis_for", None)
    group = spread_of(page)
    if group:
        return marker != group.get("id")
    return marker == STALE


def analysis_is_current(page: dict) -> bool:
    """这一页的分析还对得上当前连页关系。"""
    from .analyzer import analysis_has_content

    if not analysis_has_content(page.get("analysis")):
        return False
    marker = page.get("analysis_for", None)
    group = spread_of(page)
    if group:
        return marker == group.get("id")
    if marker in (None, ""):
        return True
    return False


def _render_mode(page: dict) -> str:
    cfg = page.get("config") if isinstance(page.get("config"), dict) else {}
    return str(cfg.get("render_mode") or "ai_edit")


def _by_index(pages: list[dict]) -> dict[int, dict]:
    return {int(page.get("index")): page for page in pages if isinstance(page, dict)}


def assign_groups(pages: list[dict], groups: list[list[int]]) -> None:
    """按页 index 重写 spread。关系变了的页把 analysis_for 标成 stale。"""
    index_of = _by_index(pages)
    previous = {idx: (spread_of(page) or {}).get("id") for idx, page in index_of.items()}
    claimed: dict[int, list[int]] = {}
    normalized: list[list[int]] = []
    for raw in groups or []:
        indexes = [int(item) for item in raw]
        if len(indexes) < 2:
            raise ValueError("连页至少两页")
        if len(indexes) > MAX_COUNT:
            raise ValueError(f"一组最多 {MAX_COUNT} 张")
        if indexes != list(range(indexes[0], indexes[0] + len(indexes))):
            raise ValueError("连页必须是页码相邻的一段")
        for idx in indexes:
            page = index_of.get(idx)
            if page is None:
                raise ValueError(f"页面 {idx} 不存在")
            if is_hidden(page):
                raise ValueError("隐藏页不能连页")
            if _render_mode(page) != "ai_edit":
                raise ValueError("连页的每一页都必须是整图 AI")
            if idx in claimed:
                raise ValueError("同一页不能属于两组")
            claimed[idx] = indexes
        normalized.append(indexes)

    for page in pages:
        page.pop("spread", None)
    for indexes in normalized:
        group_id = f"p{indexes[0]}-p{indexes[-1]}"
        ref_name = f"spread_{group_id}.png"
        for offset, idx in enumerate(indexes):
            index_of[idx]["spread"] = {
                "id": group_id,
                "index": offset,
                "count": len(indexes),
                "ref": ref_name,
            }
    for idx, page in index_of.items():
        new_id = (spread_of(page) or {}).get("id")
        if previous.get(idx) != new_id:
            page["analysis_for"] = STALE
    for indexes in normalized:
        anchor = index_of[indexes[0]]
        shared = copy.deepcopy(anchor.get("config") or {})
        for idx in indexes:
            index_of[idx]["config"] = copy.deepcopy(shared)


def validate_stored(pages: list[dict]) -> list[str]:
    """已写入的 spread 不合法时返回说明。不把坏组拆成单页。"""
    errors: list[str] = []
    ordered = sorted(
        (page for page in pages if isinstance(page, dict)),
        key=lambda page: int(page.get("index") or 0),
    )
    cursor = 0
    while cursor < len(ordered):
        group = spread_of(ordered[cursor])
        if not group:
            cursor += 1
            continue
        group_id = group.get("id")
        members = [ordered[cursor]]
        cursor += 1
        while cursor < len(ordered) and (spread_of(ordered[cursor]) or {}).get("id") == group_id:
            members.append(ordered[cursor])
            cursor += 1
        label = f"连页 {group_id}"
        count = int(group.get("count") or 0)
        if count < 2 or count > MAX_COUNT:
            errors.append(f"{label} 张数必须在 2 到 {MAX_COUNT} 之间")
            continue
        if len(members) != count:
            errors.append(f"{label} 的页数和 count 不一致")
            continue
        indexes = [int(page.get("index")) for page in members]
        if indexes != list(range(indexes[0], indexes[0] + count)):
            errors.append(f"{label} 必须是页码相邻的一段")
        for offset, page in enumerate(members):
            stored = spread_of(page) or {}
            if stored.get("index") is None or int(stored.get("index")) != offset:
                errors.append(f"{label} 的组内序号不连续")
            if stored.get("count") != count or stored.get("ref") != group.get("ref"):
                errors.append(f"{label} 的成员字段不一致")
            if is_hidden(page):
                errors.append(f"{label} 包含隐藏页")
            if _render_mode(page) != "ai_edit":
                errors.append(f"{label} 包含非整图 AI 的页")
    return errors


def units_for(pages: list[dict], selected: list[int] | None) -> list[list[dict]]:
    """补全组内没点到的页，再按 spread.id 归并。同一个 id 只留一个单元。"""
    index_of = _by_index(pages)
    if selected is None:
        chosen = [int(page.get("index")) for page in pages if not is_hidden(page)]
    else:
        chosen = [int(item) for item in selected]
    wanted: list[int] = []
    seen: set[int] = set()

    def _add(idx: int) -> None:
        if idx in seen or idx not in index_of:
            return
        seen.add(idx)
        wanted.append(idx)

    for idx in chosen:
        page = index_of.get(idx)
        group = spread_of(page)
        if not group:
            _add(idx)
            continue
        group_id = group.get("id")
        for other in pages:
            if (spread_of(other) or {}).get("id") == group_id:
                _add(int(other.get("index")))
    wanted.sort()
    units: list[list[dict]] = []
    cursor = 0
    ordered = [index_of[idx] for idx in wanted]
    while cursor < len(ordered):
        group = spread_of(ordered[cursor])
        if not group:
            units.append([ordered[cursor]])
            cursor += 1
            continue
        group_id = group.get("id")
        members = []
        while cursor < len(ordered) and (spread_of(ordered[cursor]) or {}).get("id") == group_id:
            members.append(ordered[cursor])
            cursor += 1
        members.sort(key=lambda page: int((spread_of(page) or {}).get("index") or 0))
        units.append(members)
    return units


def merge_reference(
    slices: list[Image.Image],
    *,
    original: Image.Image | None,
    split_points: list[int] | None,
    page_indexes: list[int],
    page_count: int,
) -> Image.Image:
    """等宽且切分坐标完整时从原图截一整段；否则每张切片先收到标准页再拼接。"""
    count = len(slices)
    if count < 2:
        raise ValueError("连页至少两页")
    target = (STORE_W * count, STORE_H)
    widths = [image.width for image in slices]
    equal = max(widths) - min(widths) <= _WIDTH_SLACK
    if original is not None and split_points is not None:
        if len(split_points) != page_count + 1:
            raise ValueError("切分坐标和页数对不上，请重新切分")
        if equal and page_indexes == list(range(page_indexes[0], page_indexes[0] + count)):
            left = int(split_points[page_indexes[0]])
            right = int(split_points[page_indexes[-1] + 1])
            block = original.convert("RGBA").crop((left, 0, right, original.height))
            return block.resize(target, Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", target, (0, 0, 0, 0))
    for offset, image in enumerate(slices):
        fitted = image.convert("RGBA").resize((STORE_W, STORE_H), Image.Resampling.LANCZOS)
        canvas.paste(fitted, (offset * STORE_W, 0))
    return canvas


def crop_spread(image: Image.Image, count: int) -> list[Image.Image]:
    """缩回精确宽画布后按 1290 等分。"""
    if count < 2:
        raise ValueError("连页至少两页")
    target = (STORE_W * count, STORE_H)
    sheet = image.convert("RGBA")
    if sheet.size != target:
        sheet = sheet.resize(target, Image.Resampling.LANCZOS)
    return [
        sheet.crop((offset * STORE_W, 0, (offset + 1) * STORE_W, STORE_H))
        for offset in range(count)
    ]


def build_spread_prompt(panel: dict, count: int) -> str:
    """一组只有一份配置。方向、截图、模特和标题都按这一份写进整张宽图。"""
    width = STORE_W * count
    lines = [
        f"You are editing reference.png into one continuous image of {count} side-by-side App Store screenshots.",
        f"Output one image, {width}×{STORE_H}.",
        f"It will be cut into {count} equal vertical slices of {STORE_W}×{STORE_H}, left to right.",
        "Patterns, stickers, and phones may cross the cuts.",
        "Do not draw a divider, gutter, border, or fold.",
        "",
        "Use one configuration for the whole image. Do not invent a second layout for the right side.",
        "The background is one continuous background layer.",
        "A pattern, gradient, or object that crosses a cut in reference.png stays one object.",
        "Do not start a second background at a cut.",
        "",
        "## Input images",
        "1. reference.png — the wide layout reference for the entire image.",
    ]
    image_no = 2
    for shot_no, name in enumerate(panel.get("screenshots") or [], start=1):
        lines.append(
            f"{image_no}. {name} — screenshot {shot_no} for the whole image, "
            "counting devices from the left."
        )
        image_no += 1
    for name in panel.get("models") or []:
        lines.append(f"{image_no}. {name} — a model for a main person in the whole image.")
        image_no += 1
    lines.append("")
    lines.append("## Direction")
    lines.append(
        "The following is the only layout direction. "
        f"It applies to the full {width}×{STORE_H} image, not to one slice."
    )
    ai_prompt = as_prompt_text(panel.get("ai_prompt")).strip()
    bg_prompt = as_prompt_text(panel.get("bg_prompt")).strip()
    lock_text = as_prompt_text(panel.get("lock_text")).strip()
    if ai_prompt:
        lines.append(ai_prompt)
    elif bg_prompt:
        lines.append(bg_prompt)
    if lock_text:
        lines.append("Foreground structure to keep for the whole image.")
        lines.append(lock_text)
    title_mode = panel.get("title_mode") or "separate"
    title_text = str(panel.get("title_text") or "").strip()
    if title_mode == "ai_integrated":
        if title_text:
            lines.append(f'Title copy, replacing any old title words: "{title_text}".')
        else:
            lines.append("Write the title from the product document.")
    else:
        lines.append("Do not paint any title text. The title is composited later.")
    lines.append("")
    lines.append(
        f"Output exactly one {width}×{STORE_H} image. "
        f"Do not output a single {STORE_W}×{STORE_H} portrait."
    )
    return "\n".join(lines)


def generate_spread_slices(
    reference: Image.Image,
    panel: dict,
    *,
    count: int,
    quality_gate: bool = False,
    review=None,
) -> tuple[list[Image.Image], str]:
    """按一份配置出一张宽图，等分后每一张都贴同一套标题。"""
    from . import generator

    images = panel.get("screenshot_images")
    if images is None:
        images = [item for item in (panel.get("screenshots") or []) if hasattr(item, "size")]
    models = list(panel.get("model_images") or [])

    def _once(hint: str) -> tuple[list[Image.Image], str]:
        prompt = build_spread_prompt(panel, count)
        if hint:
            prompt += f"\n\nCorrect the previous image: {hint}"
        wide = generator.generate_store_image(
            reference_image=reference,
            prompt=prompt,
            screenshots=images,
            model_images=models,
            target_wh=(STORE_W * count, STORE_H),
        )
        return crop_spread(wide, count), prompt

    def _paste(image: Image.Image) -> Image.Image:
        page = image
        if (panel.get("title_mode") or "separate") == "ai_integrated":
            return page
        for item in panel.get("titles") or []:
            title_image = item.get("image")
            if title_image is None:
                continue
            page = generator.compose_final(
                page, title_image, int(item.get("x") or 0), int(item.get("y") or 0),
            )
        return page

    def _score(slices: list[Image.Image]) -> tuple[float | None, str]:
        if review is None:
            return None, ""
        scored = []
        for image in slices:
            report = review(image)
            if isinstance(report, dict) and isinstance(report.get("score"), (int, float)):
                scored.append(report)
        if not scored:
            return None, ""
        worst = min(scored, key=lambda item: item["score"])
        return float(worst["score"]), str(worst.get("retry_hint") or "")

    slices, prompt = _once("")
    chosen_score, hint = _score(slices) if quality_gate else (None, "")
    if quality_gate:
        second, second_prompt = _once(hint)
        second_score, _second_hint = _score(second)
        if second_score is not None and (chosen_score is None or second_score > chosen_score):
            slices, prompt = second, second_prompt
    return [_paste(image) for image in slices], prompt
