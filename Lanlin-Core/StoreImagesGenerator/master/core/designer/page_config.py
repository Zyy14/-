"""设计台页面配置：新旧字段的统一读取与镜像写回。"""

from __future__ import annotations

from typing import Any

# 标题贴图基准尺寸（scale=1）
_BASE_TITLE_W = 1290
_BASE_TITLE_H = 543

_SCALE_MIN = 0.25
_SCALE_MAX = 2.0
_MAX_MODELS = 4
_MAX_TITLES = 4

_VALID_GENDERS = frozenset({"female", "male"})


def is_hidden(page: dict | None) -> bool:
    """页被收起。参考图和配置还在，生成、截图对应和发布都跳过它。"""
    return isinstance(page, dict) and page.get("hidden") is True


def _normalize_gender(raw: Any) -> str:
    gender = str(raw).strip().lower() if raw is not None else ""
    return gender if gender in _VALID_GENDERS else "female"


def _to_int(raw: Any) -> int:
    try:
        return int(raw)
    except (TypeError, ValueError):
        return 0


def _normalize_scale(raw: Any) -> float:
    try:
        value = float(raw)
    except (TypeError, ValueError):
        value = 1.0
    return max(_SCALE_MIN, min(_SCALE_MAX, value))


def resolve_models(
    source: dict,
    *,
    legacy_flag: str = "has_model",
    legacy_gender: str = "model_gender",
) -> list[dict]:
    """从 source 解析模特条目；新字段优先，否则回退旧布尔与性别。"""
    if "models" in source:
        items = source.get("models") or []
        result: list[dict] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            result.append({"gender": _normalize_gender(item.get("gender"))})
            if len(result) >= _MAX_MODELS:
                break
        return result

    if source.get(legacy_flag):
        return [{"gender": _normalize_gender(source.get(legacy_gender))}]
    return []


def resolve_placements(
    source: dict,
    *,
    placements_key: str = "title_placements",
    x_key: str = "title_x",
    y_key: str = "title_y",
) -> list[dict]:
    """解析标题摆放；新列表优先（含空列表），否则由单点坐标合成一处。"""
    if placements_key in source:
        raw_list = source.get(placements_key) or []
        return [
            {
                "x": _to_int(item.get("x") if isinstance(item, dict) else None),
                "y": _to_int(item.get("y") if isinstance(item, dict) else None),
                "scale": _normalize_scale(item.get("scale") if isinstance(item, dict) else None),
            }
            for item in raw_list
            if isinstance(item, dict)
        ]

    return [
        {
            "x": _to_int(source.get(x_key)),
            "y": _to_int(source.get(y_key)),
            "scale": 1.0,
        }
    ]


def resolve_draft_copy(cfg: dict, task_slogan: str = "") -> tuple[str, str, str]:
    """解析主标题、副标题与来源（ai / manual）。

    slogan_mode 为 ai 时以文案来源单选为准，不读已填的主副标题。
    否则有 main_title / subtitle 就用手填内容，两段都空也保持 manual。
    """
    if cfg.get("slogan_mode") == "ai":
        return ("", "", "ai")

    has_main = "main_title" in cfg
    has_sub = "subtitle" in cfg
    if has_main or has_sub:
        main = str(cfg.get("main_title", "")).strip()
        subtitle = str(cfg.get("subtitle", "")).strip()
        return (main, subtitle, "manual")

    text = str(cfg.get("slogan") or "").strip()
    if not text:
        text = str(task_slogan or "").strip()
    if "\n" in text:
        main_part, _, rest = text.partition("\n")
        return (main_part, rest, "manual")
    return (text, "", "manual")


def join_slogan(main: str, subtitle: str) -> str:
    """将主标题与副标题合并为旧版 slogan 字符串。"""
    main = main or ""
    subtitle = subtitle or ""
    if main and subtitle:
        return f"{main}\n{subtitle}"
    return main or subtitle


def resolve_screenshot_count(cfg: dict | None) -> int:
    """整图要从传入列表拿的张数。缺省或非法时为 1，超过 4 时为 4。"""
    try:
        count = int((cfg or {}).get("screenshot_count", 1))
    except (TypeError, ValueError):
        return 1
    if count < 1:
        return 1
    return min(count, 4)


def select_page_screenshots(
    incoming: list,
    ordinal: int,
    count: int,
    *,
    use_count: bool,
) -> list:
    """从传入列表取出这一页要用的截图。

    use_count 为假，或张数不超过 1 时，只取编号那一张。
    use_count 为真且张数大于 1 时，从列表开头连续取，不够就全部返回。
    """
    shots = list(incoming or [])
    if not use_count or count <= 1:
        if ordinal < 0 or ordinal >= len(shots):
            return []
        return [shots[ordinal]]
    return shots[:count]


def _legacy_title_text(source: dict, task_slogan: str, mode_key: str) -> str:
    """旧配置的一句文案。来源是 AI 时不读残留文字。"""
    if source.get(mode_key) == "ai":
        return ""
    if "main_title" in source or "subtitle" in source:
        return join_slogan(
            str(source.get("main_title") or "").strip(),
            str(source.get("subtitle") or "").strip(),
        )
    text = str(source.get("slogan") or "").strip()
    if not text:
        text = str(task_slogan or "").strip()
    return text


def _slot_from_item(item: dict) -> dict:
    return {
        "text": str(item.get("text") or ""),
        "x": _to_int(item.get("x")),
        "y": _to_int(item.get("y")),
        "scale": _normalize_scale(item.get("scale")),
    }


def resolve_title_slots(
    source: dict,
    *,
    task_slogan: str = "",
    titles_key: str = "titles",
    placements_key: str = "title_placements",
    x_key: str = "title_x",
    y_key: str = "title_y",
    mode_key: str = "slogan_mode",
) -> tuple[bool, list[dict]]:
    """读取标题条。有 titles 时返回 (True, 条)；否则把一句旧文案贴到每一处。"""
    if titles_key in source:
        slots: list[dict] = []
        for item in source.get(titles_key) or []:
            if not isinstance(item, dict):
                continue
            slots.append(_slot_from_item(item))
            if len(slots) >= _MAX_TITLES:
                break
        return True, slots

    text = _legacy_title_text(source, task_slogan, mode_key)
    placements = resolve_placements(
        source, placements_key=placements_key, x_key=x_key, y_key=y_key,
    )[:_MAX_TITLES]
    return False, [
        {"text": text, "x": item["x"], "y": item["y"], "scale": item["scale"]}
        for item in placements
    ]


def plan_title_copies(
    slots: list[dict],
    *,
    slotted: bool,
    mode: str,
    published: bool,
    external: str = "",
) -> list[tuple]:
    """逐条决定用现成文字还是交给 AI。返回 ("fixed", 文案) 或 ("ai",)。"""
    external = (external or "").strip()
    ai = mode == "ai"
    if not slotted:
        if published:
            if external:
                choice: tuple = ("fixed", external)
            elif ai:
                choice = ("ai",)
            else:
                choice = ("fixed", "")
        elif ai:
            choice = ("ai",)
        else:
            shared = str(slots[0].get("text") or "").strip() if slots else ""
            choice = ("fixed", shared)
        return [choice for _ in slots]

    planned: list[tuple] = []
    for index, slot in enumerate(slots):
        if published:
            if index == 0:
                if external:
                    planned.append(("fixed", external))
                elif ai:
                    planned.append(("ai",))
                else:
                    planned.append(("fixed", ""))
            else:
                planned.append(("ai",))
            continue
        if ai:
            planned.append(("ai",))
            continue
        text = str(slot.get("text") or "").strip()
        if index == 0 or text:
            planned.append(("fixed", text))
        else:
            planned.append(("ai",))
    return planned


def collect_title_texts(
    plan: list[tuple],
    generate,
    *,
    shared: bool = False,
) -> tuple[list[str], list[int], list[tuple[int, str]]]:
    """按计划得到每条文案。generate(已有句子) 写一条。

    返回 (文案列表, AI 没写出的序号, 成功写成的 (序号, 句子))。序号从 1 计。
    shared 时整页只向 AI 要一次，再贴到每一处。
    """
    if not plan:
        return [], [], []
    if shared and plan[0][0] == "ai":
        text = str(generate([]) or "").strip()
        if not text:
            return [""] * len(plan), list(range(1, len(plan) + 1)), []
        return [text] * len(plan), [], [(1, text)]

    texts: list[str] = []
    failed: list[int] = []
    written: list[tuple[int, str]] = []
    chosen: list[str] = []
    for index, item in enumerate(plan, start=1):
        if item[0] == "fixed":
            text = str(item[1] or "").strip()
            texts.append(text)
            if text:
                chosen.append(text)
            continue
        text = str(generate(list(chosen)) or "").strip()
        if not text or text in chosen:
            texts.append("")
            failed.append(index)
            continue
        texts.append(text)
        chosen.append(text)
        written.append((index, text))
    return texts, failed, written


def placement_size(scale: float) -> tuple[int, int]:
    """按 scale 计算标题贴图像素尺寸。"""
    s = _normalize_scale(scale)
    return (round(_BASE_TITLE_W * s), round(_BASE_TITLE_H * s))


def mirror_draft(cfg: dict) -> dict:
    """就地写回新字段，并镜像旧字段以保持兼容。"""
    models = resolve_models(cfg)
    if "titles" in cfg:
        _slotted, slots = resolve_title_slots(cfg)
        cfg["titles"] = slots
        placements = [
            {"x": item["x"], "y": item["y"], "scale": item["scale"]}
            for item in slots
        ]
        first = slots[0] if slots else {"text": "", "x": 0, "y": 0, "scale": 1.0}
        main = str(first.get("text") or "")
        subtitle = ""
        mode = "ai" if cfg.get("slogan_mode") == "ai" else "manual"
    else:
        placements = resolve_placements(cfg)
        main, subtitle, mode = resolve_draft_copy(cfg)

    cfg["models"] = models
    cfg["title_placements"] = placements
    cfg["main_title"] = main
    cfg["subtitle"] = subtitle

    cfg["has_model"] = bool(models)
    cfg["model_gender"] = models[0]["gender"] if models else "female"

    first = placements[0] if placements else {"x": 0, "y": 0, "scale": 1.0}
    cfg["title_x"] = first["x"]
    cfg["title_y"] = first["y"]

    cfg["slogan"] = join_slogan(main, subtitle)
    cfg["slogan_mode"] = mode
    return cfg
