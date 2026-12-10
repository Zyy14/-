"""gen_badge handler：AI 出「麦穗/桂冠 + 排名/信任型文案」的透明徽章层。

自成一体的一步：内部串两次 AI 调用，产出一张透明徽章层（麦穗 + 文案），
由下游 `overlay_layer` 摆位。与 gen_layer 的关键区别是**它不吃 prompt 字符串**——
文案由 handler 内部一次 LLM 判断自主选型 + 生成（公式库钉在本模块内），出图 prompt
全在内部拼。

内部两步：
  ① `ctx.ai.analyze_images`：喂 `ctx.shared.app_desc` + inputs 里的截图，按内嵌公式库
     自主选「排名/权威型（No.1 模型）」或「用户信任/规模型（Trusted by 模型）」并填空，
     返回 `badge_type` / `main` / `sub`。
  ② `ctx.ai.foreground_on_greenscreen`：喂麦穗参考图 + 内部拼的出图 prompt（两侧对称麦穗、
     中间上大号衬线写 main、下小号写 sub，有 theme 则统一 accent_color 衬线风格），
     抠绿 → 透明层 → 复用 gen_layer 缩放范式（取最接近合法档、resize 到精确 out_size 不裁边）。

**一处有意的例外**：`analyze_theme` docstring 原称「唯一调 ai.analyze_images 的地方」。
gen_badge 是**第二个**合法调用者——本设计明确选择「文案生成收进徽章 handler、不单开通用
step」（这不是通用逻辑）。见 HANDLERS.md gen_badge 段的注明。

inputs 契约（按类型自动分，顺序无所谓）：
  - 所有 **Image** → refs，依序喂 AI。典型是麦穗参考素材（`load_asset` 读进来），
    可选再加 App 截图供 ① 分析。
  - 可选一个 **dict** → theme（`analyze_theme` 产出），取 `accent_color` / 字体风格喂 ② 的
    出图 prompt。给了就用，不给走中性默认。
  - **不吃 prompt 字符串**。

params：
  - `out_size`（必填，`[w, h]`）：透明徽章层精确尺寸（同 gen_layer 口径）。
  - `size`（可选）：AI 出图档；缺省按 out_size 取最接近合法档。
  - `main_text` / `sub_text`（可选 str）：**两个都给**则走覆盖捷径、完全跳过 ① 的 LLM。
  - `category_hint`（可选 str）：给 ① 的方向提示，不给则 LLM 全自主。
  - `keep_debug_layers`（bool，默认 False）：挂抠绿前 AI 原图到 `.info["greenscreen_raw"]`。
  - `backdrop`（可选，bool | dict，默认无）：抠绿后在徽章层**之下**垫一块半透明暗色圆角
    底板，令麦穗/文字在杂底照片上更可读。`True` 走默认（暗色 rgb(20,20,24)、alpha=150、
    圆角=min(w,h)*0.12、铺满）；给 dict 可覆盖 `color`（'#RRGGBB'/'r,g,b'/[r,g,b]）/
    `alpha`(0-255) / `radius_frac` / `padding_frac`（四周内缩比例，0=铺满）。产物尺寸不变。
  - `backend`（可选 str）：出图后端透传（openai/gemini，对齐 gen_layer / plan 162）。

降级（对齐 analyze_theme 范式）：① 抛错 / 返回非法 dict → 回落中性文案
`main="No.1"`、`sub=<app 名或通用类目词>`，徽章必出，降级与否落 log。

产物：RGBA `Image`，尺寸恰为 `out_size` 的**透明徽章层**，需配 `overlay_layer` 叠回。
"""
from __future__ import annotations

import logging
from typing import Any

from PIL import Image, ImageDraw, ImageOps

_logger = logging.getLogger("collage_poster.gen_badge")

# backdrop 缺省：半透明暗色圆角底板，垫在抠绿后的徽章之下，令麦穗/文字在杂底照片上更可读。
_BACKDROP_DEFAULTS = {
    "color": (20, 20, 24),  # 暗色
    "alpha": 150,           # 0-255 半透明
    "radius_frac": 0.12,    # 圆角半径 = min(w,h)*该比例
    "padding_frac": 0.0,    # 底板四周相对 out_size 的内缩比例（0=铺满）
}

# ① 选型 + 文案的 response_schema（gemini 风格）：三字段全 required。
_BADGE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "badge_type": {"type": "STRING"},
        "main": {"type": "STRING"},
        "sub": {"type": "STRING"},
    },
    "required": ["badge_type", "main", "sub"],
}

# ① 的 prompt 公式库（业务措辞钉这里）：两大类型 + 各方向 + 禁忌，令 LLM 自主选型 + 填空。
_BADGE_PROMPT = (
    "你是一名资深 App 上架视觉文案设计师。请综合下面这段 App 描述与随附的 App 截图，"
    "为这款 App 生成一枚「徽章」上架图元素的文案（两侧对称麦穗/桂冠 + 中间排名/信任型短句）。\n"
    "App 描述：{app_desc}\n"
    "{hint}"
    "请从以下两大公式类型中自主选定最贴合这款 App 的一种，并填空：\n"
    "【类型1 排名/权威型（No.1 模型）】方向可选：类目领先 / 用户选择 / 体验领先 / "
    "解决方案 / 创作者生态。示例：main=「No.1」sub=「Baking Journal」。\n"
    "【类型2 用户信任/规模型（Trusted by 模型）】方向可选：用户数 / 内容数 / 行为数 / "
    "收藏 / 社区 / 全球 / 时间沉淀 / 速度效率。示例：main=「Trusted by 60K+」sub=「Bakers」。\n"
    "禁忌：避免「World's No.1」「Best App Ever」这类绝对全球第一的夸大措辞；"
    "优先落到该 App 的**垂直类目**（如烘焙日记、旅行记录），不要空泛的「Best App」。\n"
    "请输出结构化字段：\n"
    "- badge_type：\"ranking\"（类型1，No.1 类）或 \"trust\"（类型2，Trusted by 类）；\n"
    "- main：徽章主文案（如 \"No.1\" / \"Trusted by 60K+\"），英文、简短、拼写准确；\n"
    "- sub：徽章副文案（如 \"Baking Journal\" / \"Bakers\"），英文、贴合垂直类目。\n"
)


def _out_size(params: dict) -> tuple[int, int]:
    """读 params.out_size 成 (w, h)；缺失/形状不对/非正数一律当场点名报错（同 gen_layer 口径）。"""
    raw = (params or {}).get("out_size")
    if raw is None:
        raise ValueError("gen_badge 需 params.out_size=[w, h]（产物精确尺寸）")
    if not isinstance(raw, (list, tuple)) or len(raw) != 2:
        raise ValueError(f"gen_badge params.out_size 须为 [w, h] 两项，得到 {raw!r}")
    try:
        w, h = int(raw[0]), int(raw[1])
    except (TypeError, ValueError) as e:
        raise ValueError(f"gen_badge params.out_size 两项须为整数，得到 {raw!r}") from e
    if w <= 0 or h <= 0:
        raise ValueError(f"gen_badge params.out_size 须为正整数，得到 {raw!r}")
    return w, h


def _split_inputs(inputs: Any) -> tuple[list[Image.Image], dict | None]:
    """把 inputs 拆成 (refs, theme)：所有 Image → refs，可选一个 dict → theme，不吃 str。"""
    items = inputs if isinstance(inputs, list) else ([] if inputs is None else [inputs])
    refs: list[Image.Image] = []
    theme: dict | None = None
    for it in items:
        if isinstance(it, Image.Image):
            refs.append(it)
        elif isinstance(it, dict):
            if theme is not None:
                raise ValueError("gen_badge 收到多个 dict 输入，无法判定哪个是 theme")
            theme = it
        else:
            raise ValueError(
                f"gen_badge 输入项须为 Image(参考图) 或 dict(theme)，得到 {type(it).__name__}"
            )
    return refs, theme


def _fallback_texts(ctx) -> tuple[str, str]:
    """中性兜底文案：main 恒 "No.1"，sub 取 app 名，无名则通用类目词。"""
    name = str(getattr(ctx.shared, "project_name", "") or "").strip()
    return "No.1", (name or "Choice")


def _resolve_texts(ctx, refs: list[Image.Image], params: dict) -> tuple[str, str, bool]:
    """定 (main, sub, fallback)：两 text 都给走覆盖捷径（跳过 LLM）；否则调 ① LLM，失败降级。

    返回的 fallback 标识是否走了中性兜底（供 log / 调试），覆盖捷径不算降级。
    """
    override_main = params.get("main_text")
    override_sub = params.get("sub_text")
    if (isinstance(override_main, str) and override_main.strip()
            and isinstance(override_sub, str) and override_sub.strip()):
        _logger.info("[gen_badge] 走 main_text/sub_text 覆盖捷径，跳过 LLM 选型")
        return override_main.strip(), override_sub.strip(), False

    app_desc = str(getattr(ctx.shared, "app_desc", "") or "").strip()
    hint = params.get("category_hint")
    hint_line = (
        f"方向提示（供参考，可不采纳）：{str(hint).strip()}\n"
        if isinstance(hint, str) and hint.strip() else ""
    )
    prompt = _BADGE_PROMPT.format(app_desc=app_desc, hint=hint_line)

    try:
        raw = ctx.ai.analyze_images(refs, prompt, _BADGE_SCHEMA)
    except Exception:  # noqa: BLE001 — 文案选型失败不该拖垮整套，降级为中性兜底
        _logger.warning("[gen_badge] analyze_images 抛错，文案降级为中性兜底", exc_info=True)
        main, sub = _fallback_texts(ctx)
        return main, sub, True

    if not isinstance(raw, dict):
        _logger.warning("[gen_badge] analyze_images 返回非 dict(%r)，文案降级", type(raw).__name__)
        main, sub = _fallback_texts(ctx)
        return main, sub, True

    main = raw.get("main")
    sub = raw.get("sub")
    main = main.strip() if isinstance(main, str) and main.strip() else None
    sub = sub.strip() if isinstance(sub, str) and sub.strip() else None
    if not main or not sub:
        _logger.warning("[gen_badge] LLM 返回 main/sub 不全(%r/%r)，文案降级", main, sub)
        fmain, fsub = _fallback_texts(ctx)
        return fmain, fsub, True
    return main, sub, False


def _build_image_prompt(main: str, sub: str, theme: dict | None) -> str:
    """拼 ② 的出图 prompt：两侧对称麦穗（参照参考图形态描边）+ 中间上大号衬线 main、下小号 sub。

    末尾追加**纯绿幕硬约束**（对齐 build_prompt._KEEP_GREENSCREEN / ai_client 抠绿口径）：
    徽章元素以外整张必须是纯绿 RGB(0,255,0)，下游 `_chroma_key_green` 才能抠成透明层。
    没有这条，模型会把徽章画在白底上（白底 g-r≈0 抠不掉），产物就是「没抠图」的白块。
    """
    lines = [
        "两侧对称画麦穗/桂冠（参照提供的参考图那对麦穗的形态与描边风格）；",
        f"中间上方用大号衬线字写主文案「{main}」，下方用小号衬线字写副文案「{sub}」；",
    ]
    accent = None
    if isinstance(theme, dict):
        accent = theme.get("accent_color")
        accent = accent.strip() if isinstance(accent, str) and accent.strip() else None
    if accent:
        lines.append(f"麦穗与文字统一使用主题强调色 {accent}，衬线字体风格；")
    else:
        lines.append("麦穗与文字使用清晰醒目的深色，衬线字体风格；")
    lines.append("文字必须完整清晰、拼写准确、不被裁切；")
    # 纯绿幕硬约束：徽章以外整张纯绿，供下游抠绿转透明。麦穗/文字本身绝不用绿色，免得被一起抠掉。
    lines.append(
        "只绘制上述麦穗与文字徽章本身，徽章以外的整个背景必须是纯正的绿色"
        "（RGB 约 0,255,0）的纯色背景，不要有任何阴影、渐变、花纹、边框、其它物体或装饰，"
        "背景只保留纯绿；麦穗与文字本身绝对不要使用绿色（避免抠图时被一起抠掉）。"
    )
    return "\n".join(lines)


def _parse_color(s: str) -> tuple[int, int, int] | None:
    """把 '#RRGGBB' / 'RRGGBB' / 'r,g,b' 解析成 (r,g,b)；解析不出返回 None（同 bottom_mask 口径）。"""
    s = (s or "").strip()
    if not s:
        return None
    if "," in s:
        try:
            parts = [int(p) for p in s.split(",")]
        except ValueError:
            return None
        if len(parts) == 3 and all(0 <= v <= 255 for v in parts):
            return (parts[0], parts[1], parts[2])
        return None
    h = s.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        return None
    try:
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    except ValueError:
        return None


def _resolve_backdrop(params: dict) -> dict | None:
    """读 params.backdrop：None/False → 不加底板；True → 默认暗色；dict → 覆盖默认字段。

    返回归一化的 {color:(r,g,b), alpha:int, radius_frac:float, padding_frac:float} 或 None。
    """
    raw = (params or {}).get("backdrop")
    if raw is None or raw is False:
        return None
    cfg = dict(_BACKDROP_DEFAULTS)
    if raw is True:
        return cfg
    if not isinstance(raw, dict):
        raise ValueError(f"gen_badge params.backdrop 须为 bool 或 dict，得到 {raw!r}")
    if "color" in raw:
        c = raw["color"]
        rgb = _parse_color(c) if isinstance(c, str) else (
            tuple(c) if isinstance(c, (list, tuple)) and len(c) == 3 else None)
        if rgb is None:
            raise ValueError(f"gen_badge backdrop.color 无法解析：{c!r}")
        cfg["color"] = (int(rgb[0]), int(rgb[1]), int(rgb[2]))
    if "alpha" in raw:
        cfg["alpha"] = max(0, min(255, int(raw["alpha"])))
    if "radius_frac" in raw:
        cfg["radius_frac"] = max(0.0, float(raw["radius_frac"]))
    if "padding_frac" in raw:
        cfg["padding_frac"] = max(0.0, min(0.49, float(raw["padding_frac"])))
    return cfg


def _apply_backdrop(layer: Image.Image, cfg: dict) -> Image.Image:
    """在抠绿后的徽章层之下垫一块半透明暗色圆角底板，产物尺寸不变（= layer.size）。"""
    w, h = layer.size
    pad = int(round(min(w, h) * cfg["padding_frac"]))
    box = (pad, pad, w - 1 - pad, h - 1 - pad)
    r, g, b = cfg["color"]
    radius = int(round(min(w, h) * cfg["radius_frac"]))

    panel = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(panel)
    fill = (r, g, b, int(cfg["alpha"]))
    if radius > 0:
        draw.rounded_rectangle(box, radius=radius, fill=fill)
    else:
        draw.rectangle(box, fill=fill)
    # 底板在下、徽章在上
    return Image.alpha_composite(panel, layer.convert("RGBA"))


def _remove_light_background(layer: Image.Image, threshold: int = 238) -> Image.Image:
    """Remove near-white pixels left by providers that ignore the green-screen request."""
    rgba = layer.convert("RGBA")
    px = rgba.load()
    for y in range(rgba.height):
        for x in range(rgba.width):
            r, g, b, a = px[x, y]
            if a and r >= threshold and g >= threshold and b >= threshold:
                px[x, y] = (r, g, b, 0)
    return rgba


def handle_gen_badge(ctx, inputs: Any, params: dict) -> Image.Image:
    """AI 出徽章（麦穗+文案）→ 抠绿 → 缩到 out_size，产出该尺寸的透明徽章层。"""
    params = params or {}
    refs, theme = _split_inputs(inputs)
    out_w, out_h = _out_size(params)

    main, sub, fallback = _resolve_texts(ctx, refs, params)
    prompt = _build_image_prompt(main, sub, theme)

    size = params.get("size")
    legal = str(size) if size else ctx.ai.canvas_to_size(out_w, out_h)

    _logger.info(
        "[gen_badge] refs=%d out_size=%sx%s size=%s fallback=%s main=%r sub=%r\n"
        "----- prompt -----\n%s\n------------------",
        len(refs), out_w, out_h, legal, fallback, main, sub, prompt,
    )

    keep_debug = bool(params.get("keep_debug_layers", False))
    kw = {"keep_raw": True} if keep_debug else {}
    fg = ctx.ai.foreground_on_greenscreen(
        refs, prompt, size=legal, backend=params.get("backend"), **kw)

    layer = fg.convert("RGBA")
    if params.get("remove_light_background"):
        layer = _remove_light_background(layer)
    # Preserve the provider's original transparent badge before any contain/resize
    # operation so visual QA can distinguish model distortion from placement.
    original = layer.copy()
    if params.get("fit_mode") == "alpha_contain":
        bbox = layer.getchannel("A").getbbox()
        content = layer.crop(bbox) if bbox else layer
        fitted = ImageOps.contain(content, (out_w, out_h), method=Image.Resampling.LANCZOS)
        layer = Image.new("RGBA", (out_w, out_h), (0, 0, 0, 0))
        layer.alpha_composite(fitted, ((out_w - fitted.width) // 2, (out_h - fitted.height) // 2))
    elif layer.size != (out_w, out_h):
        layer = layer.resize((out_w, out_h), Image.LANCZOS)
    _logger.info("[gen_badge] 抠绿层 %s → 缩放至 %sx%s", fg.size, out_w, out_h)

    backdrop = _resolve_backdrop(params)
    if backdrop is not None:
        layer = _apply_backdrop(layer, backdrop)
        _logger.info(
            "[gen_badge] 叠暗色底板 color=%s alpha=%s radius_frac=%s padding_frac=%s",
            backdrop["color"], backdrop["alpha"],
            backdrop["radius_frac"], backdrop["padding_frac"],
        )

    if keep_debug:
        raw = fg.info.get("greenscreen_raw")
        if raw is not None:
            layer.info["greenscreen_raw"] = raw
        layer.info["badge_original"] = original
    return layer
