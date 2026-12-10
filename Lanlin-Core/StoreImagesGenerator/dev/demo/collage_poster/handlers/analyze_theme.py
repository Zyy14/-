"""analyze_theme handler：前置一次性视觉主题分析（唯一调 ai.analyze_images 的地方）。

喂 App 描述（`ctx.shared.app_desc`）+ 若干截图（`inputs` 黑板产物），经 147 的
`ai.analyze_images` 出一份**结构化视觉主题** dict（主色/强调色/标题字色/字体风格/
图标母题/氛围词），写进黑板。下游 `decorate`（及可选 `portrait_bg`/`clean_bg`）**只读
这份产物**拼词——四张共用同一份具体值，字体/字色/装饰母题从此一致。

遵循主工具「派生一次、处处复用」范式（见记忆 text-palette-derived-at-generation-only）：
主题只在本前置 step 调一次 LLM，下游 step 绝不再调 LLM，只读黑板。

**降级不炸**：`ai.analyze_images` 抛错（AIClientError 等）时，返回一份确定性中性兜底
dict（安全默认色 + 空母题 + 通用字体词），保证下游 decorate 仍可拼出可用 prompt、整套
不因主题分析失败而全挂。降级与否落在产物 `_fallback` 便于排查。

隔离：只碰 ctx.ai（口子1）与 ctx.shared，不 import core/PIL 私有。

`params.derive`（可选 dict）：模板声明的派生字段，key=字段名 value=一句话角色，运行时动态
并入 schema（STRING + required）+ 追加进分析 prompt（引擎负责详细度）；AI 挂时派生字段不进
中性兜底（自然缺席），下游 build_prompt 占位符负责移除。缺省/非 dict → 完全走 6 字段旧行为。
"""
from __future__ import annotations

import colorsys
import re
from typing import Any

from ._events import emit_fallback

# 基础主题字段（六项）：抽成模块级常量，供 _build_schema 拼动态 schema 复用。
# vibe_words 为字符串数组，其余为字符串——与历史 _THEME_SCHEMA 完全一致。
_BASE_PROPERTIES = {
    "primary_color": {"type": "STRING"},
    "accent_color": {"type": "STRING"},
    "title_text_color": {"type": "STRING"},
    "font_style": {"type": "STRING"},
    "icon_motif": {"type": "STRING"},
    "vibe_words": {"type": "ARRAY", "items": {"type": "STRING"}},
}
_BASE_REQUIRED = [
    "primary_color", "accent_color", "title_text_color",
    "font_style", "icon_motif", "vibe_words",
]


def _build_schema(derive) -> dict:
    """按 derive（模板声明的派生字段）动态拼 schema：基础 6 字段 + 派生字段（STRING+required）。

    与基础字段重名的派生 key 跳过（基础字段优先）。derive 缺省/非 dict → 只返回基础 6 字段。
    """
    props = dict(_BASE_PROPERTIES)
    required = list(_BASE_REQUIRED)
    if isinstance(derive, dict):
        for name in derive:
            if name in props:
                continue
            props[str(name)] = {"type": "STRING"}
            required.append(str(name))
    return {"type": "OBJECT", "properties": props, "required": required}


# 分析用的 response_schema（gemini 风格）：六个主题字段全 required，下游按名取值拼词。
# 供不传 derive 的调用与旧测试兼容。
_THEME_SCHEMA = _build_schema(None)

# 分析 prompt 骨架（业务措辞钉在这里）：据 App 描述 + 截图分析视觉主题，产出结构化字段。
_ANALYZE_PROMPT = (
    "你是一名资深 App 上架视觉设计师。请综合下面这段 App 描述与随附的 App 截图，"
    "提炼出这款 App 的整体视觉主题，用于后续为它生成风格统一的上架宣传图。\n"
    "App 描述：{app_desc}\n"
    "请输出以下结构化字段：\n"
    "- primary_color：品牌主色（十六进制色值，如 #FF6B9D），取自截图与描述整体调性；\n"
    "- accent_color：强调色（十六进制，用于点缀/关键词高亮，与主色和谐且更亮/更跳）；\n"
    "- title_text_color：标题文字主体色（十六进制，保证在浅色背景上清晰可读）；\n"
    "- title_text_colors：4 个可轮换的、彼此区分且与背景有足够对比的标题十六进制颜色；\n"
    "- font_style：适合该主题的中文字体风格词（如「圆润无衬线」「优雅衬线」「现代几何无衬线」）；\n"
    "- icon_motif：能代表这款 App 主题的图标母题（一个具体名词）——优先选讨喜、有情绪"
    "与美感的象征符号（如「心形」「星光」「笑脸」「花朵」），避开生硬的工具性物件"
    "（如「衣架」「图钉」「齿轮」）；\n"
    "- vibe_words：3~5 个氛围关键词（中文短词列表，如 温暖、正能量、清新）。\n"
    "所有色值必须是可直接使用的十六进制串，母题与字体风格要贴合这款 App 的真实主题。"
)

# 派生字段引擎级总要求：详细度由引擎保证，模板作者只给一句话角色（方案 B）。
_DERIVE_PREAMBLE = (
    "\n此外，请针对本模板额外需要的以下派生字段，各产出一段"
    "【具体、详细、紧贴这款App真实品类、可直接用于生图】的描述——"
    "要有场景/材质/光线/道具这类可落地的细节，不要泛泛而谈、不要只给抽象形容词：\n"
)

_HIGH_SATURATION_PREAMBLE = (
    "\n本模板要求高饱和主题色：primary_color 的 HSV 饱和度必须至少为 70%，"
    "accent_color 必须至少为 78%，两者都不得使用灰、米白、莫兰迪低饱和色；"
    "仍须从截图/App 调性中选择正确色相。title_text_color 以文字对比度为准，不受此限制。"
)
_HEX_COLOR_RE = re.compile(r"^#?([0-9a-fA-F]{6})$")


def _build_prompt(app_desc, derive, color_saturation=None) -> str:
    """拼分析 prompt：基础 6 字段骨架 + （若 derive 为非空 dict）派生字段引擎级总要求 + 逐字段角色句。"""
    prompt = _ANALYZE_PROMPT.format(app_desc=app_desc)
    if isinstance(derive, dict) and derive:
        bullets = "\n".join(f"- {name}：{role}" for name, role in derive.items())
        prompt += _DERIVE_PREAMBLE + bullets
    if color_saturation == "high":
        prompt += _HIGH_SATURATION_PREAMBLE
    return prompt

# 确定性中性兜底主题：分析失败时用，保证下游 decorate 仍能拼出可用且中性的约束。
_FALLBACK_THEME = {
    "primary_color": "#4A5568",
    "accent_color": "#3182CE",
    "title_text_color": "#1A202C",
    "font_style": "圆润无衬线",
    "icon_motif": "",
    "vibe_words": ["简约", "清新", "现代"],
    "_fallback": True,
}


def _normalize_images(inputs: Any) -> list:
    """把 inputs 归一成图片列表：单值→[单值]，None/[]→[]，列表原样。"""
    if inputs is None:
        return []
    if isinstance(inputs, list):
        return list(inputs)
    return [inputs]


def _coerce_theme(raw: dict, derive=None) -> dict:
    """把 LLM 返回的主题 dict 规整为字段齐全的确定结构（缺字段用中性默认补齐）。

    derive（若为 dict）声明的每个非基础字段：raw 里是非空 str → strip 存入，否则存空串。
    """
    theme: dict[str, Any] = {}
    for key in ("primary_color", "accent_color", "title_text_color",
                "font_style", "icon_motif"):
        v = raw.get(key)
        theme[key] = str(v).strip() if isinstance(v, str) else _FALLBACK_THEME[key]

    vibe = raw.get("vibe_words")
    if isinstance(vibe, list):
        theme["vibe_words"] = [str(w).strip() for w in vibe if str(w).strip()]
    else:
        theme["vibe_words"] = list(_FALLBACK_THEME["vibe_words"])

    if isinstance(derive, dict):
        for key in derive:
            if key in _BASE_PROPERTIES:
                continue
            v = raw.get(key)
            theme[str(key)] = str(v).strip() if isinstance(v, str) and v.strip() else ""

    theme["_fallback"] = False
    return theme


def _apply_override(theme: dict, override: Any) -> dict:
    """把模板 params.override 里显式给的主题字段覆盖到分析结果上（模板作者钉死某几项）。

    只覆盖 override 里真实给出的键（值须为非空 str，vibe_words 须为非空 list），其余字段仍
    走 AI 派生 / 中性兜底。override 缺省 / 非 dict → 原样返回，行为与旧版一致（零回归）。
    典型用途：card-fan 钉死紫色主题色，但让 font_style / icon_motif / vibe_words 仍随主题走。
    """
    if not isinstance(override, dict):
        return theme
    for key in ("primary_color", "accent_color", "title_text_color",
                "font_style", "icon_motif"):
        v = override.get(key)
        if isinstance(v, str) and v.strip():
            theme[key] = v.strip()
    colors = override.get("title_text_colors")
    if isinstance(colors, list) and any(str(v).strip() for v in colors):
        theme["title_text_colors"] = [str(v).strip() for v in colors if str(v).strip()]
    vibe = override.get("vibe_words")
    if isinstance(vibe, list) and any(str(w).strip() for w in vibe):
        theme["vibe_words"] = [str(w).strip() for w in vibe if str(w).strip()]
    return theme


def _raise_saturation(value: Any, minimum: float) -> Any:
    """将合法的 #RRGGBB 色值提升至最低 HSV 饱和度，其他值原样保留。"""
    if not isinstance(value, str):
        return value
    match = _HEX_COLOR_RE.fullmatch(value.strip())
    if not match:
        return value
    raw = match.group(1)
    rgb = tuple(int(raw[i:i + 2], 16) / 255 for i in (0, 2, 4))
    hue, saturation, brightness = colorsys.rgb_to_hsv(*rgb)
    if saturation >= minimum:
        return f"#{raw.upper()}"
    boosted = colorsys.hsv_to_rgb(hue, minimum, brightness)
    return "#" + "".join(f"{round(channel * 255):02X}" for channel in boosted)


def _apply_color_saturation(theme: dict, color_saturation: Any) -> dict:
    """按模板 opt-in 约束主题主/强调色；缺省不改变历史主题结果。"""
    if color_saturation != "high":
        return theme
    saturated = dict(theme)
    saturated["primary_color"] = _raise_saturation(theme.get("primary_color"), 0.70)
    saturated["accent_color"] = _raise_saturation(theme.get("accent_color"), 0.78)
    return saturated


def _normalize_hex(value: Any) -> str | None:
    """合法 HEX 归一成 #RRGGBB；其他值返回 None。"""
    if not isinstance(value, str):
        return None
    match = _HEX_COLOR_RE.fullmatch(value.strip())
    return f"#{match.group(1).upper()}" if match else None


def _relative_luminance(value: str) -> float:
    """按 WCAG 2.x 计算 #RRGGBB 的相对亮度。"""
    raw = value.lstrip("#")
    channels = [int(raw[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast_ratio(first: str, second: str) -> float:
    lighter, darker = sorted((_relative_luminance(first), _relative_luminance(second)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def _apply_contrast_pairs(theme: dict, config: Any) -> dict:
    """校验模板声明的背景/前景派生色；不合格时只纠正前景色。

    config 每项形如 {"background":"torn_paper_color", "foreground":
    "torn_paper_text_color", "min_ratio":4.5, "background_fallback":"primary_color"}。
    缺失/非法背景色回退到指定主题字段；前景色非法或对比不足时，在纯白与近黑中选择
    对比更高者。未配置时完全不改变旧模板行为。
    """
    if not isinstance(config, list):
        return theme
    checked = dict(theme)
    for pair in config:
        if not isinstance(pair, dict):
            continue
        background_key = pair.get("background")
        foreground_key = pair.get("foreground")
        if not isinstance(background_key, str) or not isinstance(foreground_key, str):
            continue
        background = _normalize_hex(checked.get(background_key))
        if background is None:
            fallback_key = pair.get("background_fallback", "primary_color")
            background = _normalize_hex(checked.get(fallback_key)) or "#4A5568"
        checked[background_key] = background
        try:
            minimum = float(pair.get("min_ratio", 4.5))
        except (TypeError, ValueError):
            minimum = 4.5
        foreground = _normalize_hex(checked.get(foreground_key))
        if foreground is None or _contrast_ratio(background, foreground) < max(1.0, minimum):
            candidates = ("#FFFFFF", "#111111")
            foreground = max(candidates, key=lambda color: _contrast_ratio(background, color))
        checked[foreground_key] = foreground
    return checked


def handle_analyze_theme(ctx, inputs: Any, params: dict) -> dict:
    """前置主题分析：喂 app_desc + 截图 → 主题 dict；分析失败降级为中性兜底（标 _fallback）。

    `params.override`（可选 dict）：模板可钉死若干主题字段（如 card-fan 固定紫色主题色），
    覆盖发生在 AI 派生与降级兜底**之后**——无论分析成功与否，被钉的字段都取 override 值。

    `params.derive`（可选 dict）：模板声明的派生字段，key=字段名 value=一句话角色，
    动态并入 schema + 追加进分析 prompt；AI 挂时不进兜底（派生字段自然缺席）。
    `params.color_saturation="high"`（可选）：要求高饱和主/强调色，并在合法 HEX 返回值偏低时
    做确定性 HSV 兜底；缺省保持历史行为。
    """
    app_desc = str(ctx.shared.app_desc or "").strip()
    imgs = _normalize_images(inputs)
    override = params.get("override")
    derive = params.get("derive")
    color_saturation = params.get("color_saturation")
    contrast_pairs = params.get("contrast_pairs")
    schema = _build_schema(derive)
    prompt = _build_prompt(app_desc, derive, color_saturation)

    try:
        raw = ctx.ai.analyze_images(imgs, prompt, schema)
    except Exception as exc:  # noqa: BLE001 — 主题分析失败不该拖垮整套，降级为中性兜底
        emit_fallback(ctx, params.get("_step_id", "analyze_theme"),
                      "theme_analysis_failed", "local_theme", exc)
        fallback = dict(_FALLBACK_THEME)
        return _apply_contrast_pairs(_apply_color_saturation(
            _apply_override(fallback, override), color_saturation), contrast_pairs)

    if not isinstance(raw, dict):
        emit_fallback(ctx, params.get("_step_id", "analyze_theme"),
                      "theme_response_invalid", "local_theme")
        fallback = dict(_FALLBACK_THEME)
        return _apply_contrast_pairs(_apply_color_saturation(
            _apply_override(fallback, override), color_saturation), contrast_pairs)
    return _apply_contrast_pairs(_apply_color_saturation(
        _apply_override(_coerce_theme(raw, derive), override), color_saturation), contrast_pairs)
