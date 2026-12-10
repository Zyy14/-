"""每页 LLM 智能配色的纯函数地基（无外部 IO）。

职责拆分：
- LLM（plan 57）负责「审美」——按背景/主题给一组文字配色；
- 本模块负责「可读性底线」——采样背景主色、按 WCAG 对比度兜底校验，
  把不可读的配色推到能读为止；
- 渲染注入（plan 58）通过 dataclasses.replace 把配色覆盖进 TextStyle。

约定：
- 本模块只依赖标准库 + PIL，不 import orchestrator / product_profile / 任何
  网络客户端，保持可独立单测的纯函数核。
- 配色数据模型 TextPalette 只承载「颜色」字段（main_fill_gradient / main_stroke_rgba
  / sub_color_rgb / sub_stroke_rgba / shadow_rgb），to_style_overrides() 产出可直接喂给
  replace(TextStyle, **kw) 的字典。描边「宽度」（如 sub_stroke_frac）属几何量、由模板/预设
  提供，配色层不生产、不覆盖。
"""

from __future__ import annotations

import io
import json
import logging
from dataclasses import dataclass, replace

from PIL import Image

logger = logging.getLogger(__name__)

# 背景采样失败时的中性兜底色（中灰，不偏明暗）。
_NEUTRAL_BG = (128, 128, 128)

# 对比度底线阈值（WCAG contrast_ratio 口径，1.0~21.0）。主标题字号大、自带描边，
# 阈值可略低于副标题；副标题字号小、更依赖与背景的明度差，阈值略高。两值均为
# 「可读性下限」而非追求 AA/AAA 全达标——审美交给 LLM，这里只防「看不见」。
_MAIN_MIN_CONTRAST = 2.5
_SUB_MIN_CONTRAST = 3.0
# 横幅底色可读性阈值：白字压在横幅上的最低对比。横幅字号大且满铺，用比正文略高的
# 4.5（≈WCAG AA 正文级），保证「深底横幅 + 白字」（样式 22 口径）恒清晰。
_BANNER_MIN_CONTRAST = 4.5


@dataclass(frozen=True)
class TextPalette:
    """一页文字的配色（不可变）。字段口径对齐 TextStyle 的颜色字段。"""

    # 主标题填充：上下两色 ((r,g,b),(r,g,b))；纯色时上下同色。对应 main_fill_gradient。
    main_fill: tuple
    # 主标题描边颜色 RGBA，对应 main_stroke_rgba。
    main_stroke_rgba: tuple
    # 副标题文字颜色 RGB，对应 sub_color_rgb。
    sub_color_rgb: tuple
    # 副标题描边颜色 RGBA；None=无副标题描边。对应 sub_stroke_rgba。
    sub_stroke_rgba: tuple | None = None
    # 文字投影颜色 RGB；None=黑投影（旧行为，逐像素零漂移）。对应 shadow_rgb。
    # 主/副标题共用一个投影色（对齐参考图「文字色 + 描边色 + 投影色」三元组）。
    shadow_rgb: tuple | None = None
    # 横幅（decor 胶囊带）底色 RGBA；None=不产出该覆盖（模板保持写死 fill / 回落 accent）。
    # 供 effects 模板的 `palette.banner_fill` 语义键消费（「深底横幅 + 白字」口径）。
    banner_fill_rgba: tuple | None = None

    def to_style_overrides(self) -> dict:
        """投影成配色覆盖字典（供渲染层消费）。

        大部分键是 TextStyle 的合法「颜色」字段名，能直接喂 dataclasses.replace(TextStyle,
        **kwargs)（builtin 路径）；banner_fill_rgba 是**例外**——它无 TextStyle 对应字段，
        只供 effects 的 palette.banner_fill 语义键经 text_palette= 入参消费，builtin 注入时
        被 orchestrator 的 valid_names 过滤网丢弃（与 palette_lib_index 同理，不炸 replace）。
        sub_stroke_rgba 为 None 时省略，保持模板/预设的默认（无描边色）。描边宽度
        sub_stroke_frac 是几何量、由模板提供，配色层从不产出，故这里绝不覆盖它。shadow_rgb
        为 None 时省略，保持默认黑投影（像素零漂移）。
        """
        overrides: dict = {
            "main_fill_gradient": self.main_fill,
            "main_stroke_rgba": self.main_stroke_rgba,
            "sub_color_rgb": self.sub_color_rgb,
        }
        if self.sub_stroke_rgba is not None:
            overrides["sub_stroke_rgba"] = self.sub_stroke_rgba
        if self.shadow_rgb is not None:
            overrides["shadow_rgb"] = self.shadow_rgb
        # banner_fill_rgba 非 TextStyle 字段，只供 effects 的 palette.banner_fill 消费；
        # None 时省略（模板不引用该语义键时零漂移）。
        if self.banner_fill_rgba is not None:
            overrides["banner_fill_rgba"] = self.banner_fill_rgba
        return overrides


def sample_bg_dominant(img_or_bytes) -> tuple[int, int, int]:
    """采样背景图主色，返回 (r,g,b)。

    接受 PIL.Image 或 bytes。复用项目「降采样 + 平均」的成熟取色手法：缩到 ~120px
    后按 alpha 加权求平均（透明像素不参与，避免抠图边缘/透明区污染主色）。
    全透明 / 异常输入返回中性兜底色，绝不抛异常。
    """
    try:
        if isinstance(img_or_bytes, (bytes, bytearray)):
            img = Image.open(io.BytesIO(bytes(img_or_bytes)))
        elif isinstance(img_or_bytes, Image.Image):
            img = img_or_bytes
        else:
            return _NEUTRAL_BG
        img = img.convert("RGBA")
    except Exception:
        logger.warning("sample_bg_dominant 解码失败，回落中性色", exc_info=True)
        return _NEUTRAL_BG

    w, h = img.size
    if w <= 0 or h <= 0:
        return _NEUTRAL_BG

    # 降采样到约 120px 长边，足够稳定地表征主色又便宜。
    scale = 120.0 / max(w, h)
    if scale < 1.0:
        img = img.resize(
            (max(1, int(w * scale)), max(1, int(h * scale))),
            Image.Resampling.LANCZOS,
        )

    sum_r = sum_g = sum_b = 0.0
    sum_a = 0.0
    for r, g, b, a in img.getdata():
        sum_r += r * a
        sum_g += g * a
        sum_b += b * a
        sum_a += a
    if sum_a <= 0:  # 全透明
        return _NEUTRAL_BG
    return (
        int(round(sum_r / sum_a)),
        int(round(sum_g / sum_a)),
        int(round(sum_b / sum_a)),
    )


def _linearize(channel: int) -> float:
    """sRGB 单通道 [0,255] → 线性光 [0,1]（WCAG 公式）。"""
    cs = channel / 255.0
    return cs / 12.92 if cs <= 0.03928 else ((cs + 0.055) / 1.055) ** 2.4


def relative_luminance(rgb) -> float:
    """WCAG 相对亮度 L = 0.2126 R + 0.7152 G + 0.0722 B（线性化后加权）。"""
    r, g, b = (int(c) for c in rgb[:3])
    return (
        0.2126 * _linearize(r)
        + 0.7152 * _linearize(g)
        + 0.0722 * _linearize(b)
    )


def contrast_ratio(rgb1, rgb2) -> float:
    """WCAG 对比度 (L1+0.05)/(L2+0.05)，L1≥L2。黑白=21，同色=1.0。"""
    l1 = relative_luminance(rgb1)
    l2 = relative_luminance(rgb2)
    lighter, darker = (l1, l2) if l1 >= l2 else (l2, l1)
    return (lighter + 0.05) / (darker + 0.05)


def _push_for_contrast(fg, bg, min_ratio: float) -> tuple[int, int, int]:
    """把前景色朝「黑或白中对比更高的一端」逐步混合，直到对比≥min_ratio。

    已达标则原样返回（保证幂等）。混合方向取黑/白里 vs bg 对比更高者，确保收敛到
    可达的最大对比；中性灰背景下黑/白的最大对比也远超阈值，故必能满足。
    """
    fg = tuple(int(c) for c in fg[:3])
    if contrast_ratio(fg, bg) >= min_ratio:
        return fg
    black, white = (0, 0, 0), (255, 255, 255)
    target = black if contrast_ratio(black, bg) >= contrast_ratio(white, bg) else white
    r, g, b = fg
    tr, tg, tb = target
    for step in range(1, 21):
        t = step / 20.0
        cand = (
            int(round(r + (tr - r) * t)),
            int(round(g + (tg - g) * t)),
            int(round(b + (tb - b) * t)),
        )
        if contrast_ratio(cand, bg) >= min_ratio:
            return cand
    return target


def enforce_contrast(palette: TextPalette, bg_rgb) -> TextPalette:
    """对 LLM 给的配色做可读性底线校验，返回新的 frozen TextPalette。

    - 主标题填充（上下两色任一）vs 背景对比不足 _MAIN_MIN_CONTRAST 时，把填充朝
      黑/白中对比更高的一端推，并加重描边（描边色向暗推）以与提亮后的填充拉开层次；
    - 副标题填充 vs 背景对比不足 _SUB_MIN_CONTRAST 时同理推高。

    已达标的配色原样返回（幂等）。这是「LLM 负责审美、代码负责可读性底线」的兜底闸门。
    """
    bg = tuple(int(c) for c in bg_rgb[:3])

    top, bottom = palette.main_fill
    need_main = (
        contrast_ratio(top, bg) < _MAIN_MIN_CONTRAST
        or contrast_ratio(bottom, bg) < _MAIN_MIN_CONTRAST
    )
    new_main_fill = palette.main_fill
    new_main_stroke = palette.main_stroke_rgba
    if need_main:
        new_top = _push_for_contrast(top, bg, _MAIN_MIN_CONTRAST)
        new_bottom = _push_for_contrast(bottom, bg, _MAIN_MIN_CONTRAST)
        new_main_fill = (new_top, new_bottom)
        # 加重描边：把描边推暗，与推高后的填充拉开层次。
        sr, sg, sb = (int(c) for c in palette.main_stroke_rgba[:3])
        sa = palette.main_stroke_rgba[3] if len(palette.main_stroke_rgba) > 3 else 255
        new_main_stroke = (sr // 2, sg // 2, sb // 2, sa)

    new_sub = palette.sub_color_rgb
    if contrast_ratio(palette.sub_color_rgb, bg) < _SUB_MIN_CONTRAST:
        new_sub = _push_for_contrast(palette.sub_color_rgb, bg, _SUB_MIN_CONTRAST)

    return replace(
        palette,
        main_fill=new_main_fill,
        main_stroke_rgba=new_main_stroke,
        sub_color_rgb=new_sub,
    )


def derive_banner_fill(palette: TextPalette, alpha: int = 255) -> tuple:
    """从一套配色派生「横幅底色」RGBA（供 palette.banner_fill 语义键消费）。

    口径 = 「深底横幅 + 白字」（样式 22）：取该套的鲜亮主色（shadow_rgb，缺省回落
    main_stroke 前三位），压暗到白字可读（vs 白至少 _BANNER_MIN_CONTRAST），再拼上
    alpha。压暗复用 _push_for_contrast（朝黑白中对比更高端混合，此处 bg=白必朝黑）。

    纯函数、不抛：任何异常回落一个安全深色 (38,28,120,alpha)（样式 22 原写死值）。
    """
    _SAFE = (38, 28, 120)
    try:
        base = palette.shadow_rgb or palette.main_stroke_rgba
        base = tuple(int(c) for c in base[:3])
        # 压暗到白字可读：以白为背景把底色朝对比更高端（必是黑）推。
        dark = _push_for_contrast(base, (255, 255, 255), _BANNER_MIN_CONTRAST)
        a = max(0, min(255, int(alpha)))
        return (int(dark[0]), int(dark[1]), int(dark[2]), a)
    except Exception:  # noqa: BLE001 — 绝不炸，回落安全深色。
        logger.warning("derive_banner_fill 失败，回落安全深色", exc_info=True)
        return (*_SAFE, max(0, min(255, int(alpha))))


def _rgb_tuple(seq, n: int):
    """把 LLM 返回的颜色数组钳成 n 元整数元组（每通道 [0,255]）。非法返回 None。"""
    try:
        vals = [max(0, min(255, int(round(float(c))))) for c in seq[:n]]
    except Exception:
        return None
    if len(vals) < n:
        return None
    return tuple(vals)


def derive_text_palette(bg_rgb, mood_tone, client=None) -> "TextPalette | None":
    """[已废弃，plan 74] 让 LLM 自由生成整套文字配色 RGB。

    自 plan 74 起生成期改走「本地精选配色库 + pick_palette 选择器」（core.text_palette_library
    + pick_palette），本函数已无生产调用点（orchestrator 不再调用），仅保留供既有单测与
    未来「放回 LLM 自由生成」的实现参考。新代码请勿新增调用。

    输入纯文本（采样得到的背景主色 RGB + 配色方向锚），不喂整张背景图——更便宜更确定。
    输出经 response_schema 约束的结构化配色，解析成 TextPalette。设计规范写进 prompt：
    与背景拉对比、主副层级清晰、亮填充配暗描边增厚重感。

    任何环节失败（无 client、网络/解析异常、字段非法）→ 返回 None，由上游兜底回落旧配色，
    绝不抛、绝不炸生成（照 product_profile.derive_profile 的 try/except 回落 None 风格）。
    """
    bg = _rgb_tuple(bg_rgb, 3) or _NEUTRAL_BG
    tone = (mood_tone or "").strip()

    if client is None:
        try:
            import config

            client = config.get_client()
        except Exception:
            logger.warning("derive_text_palette 无可用 client，回落 None", exc_info=True)
            return None

    prompt = (
        "You are a senior graphic designer choosing TEXT colors for one app-store "
        "promo image. The headline + subtitle sit on a background whose dominant "
        f"color is RGB {bg}. The product's overall color/mood direction is: "
        f"\"{tone or 'modern, clean, vibrant'}\".\n\n"
        "Output a JSON color scheme for the overlaid text with these rules:\n"
        "1. Contrast: the headline fill and subtitle fill must stand out clearly "
        "against the background dominant color (avoid colors too close to it).\n"
        "2. Hierarchy: headline is the hero (bigger, bolder); subtitle is secondary "
        "and should read as supportive, not competing.\n"
        "3. Weight: pair a bright/light fill with a darker stroke to add heft and "
        "legibility (light fill + dark outline reads punchy on photos).\n"
        "4. Stay aligned with the mood/color direction above while keeping text readable.\n\n"
        "Return:\n"
        "- main_fill: a vertical gradient as two [r,g,b] colors (top then bottom). "
        "Use the same color twice for a solid fill.\n"
        "- main_stroke: [r,g,b,a] outline for the headline (usually dark, alpha 0-255).\n"
        "- sub_fill: [r,g,b] for the subtitle text.\n"
        "- sub_stroke: [r,g,b,a] outline for the subtitle, or null if no outline is needed."
    )

    try:
        from google.genai import types

        resp = client.models.generate_content(
            model="gemini-3.5-flash",
            contents=prompt,
            config=types.GenerateContentConfig(
                thinking_config=types.ThinkingConfig(thinking_level="low"),
                response_mime_type="application/json",
                response_schema=dict(
                    type="OBJECT",
                    properties=dict(
                        main_fill=dict(
                            type="ARRAY",
                            items=dict(
                                type="ARRAY",
                                items=dict(type="INTEGER"),
                            ),
                        ),
                        main_stroke=dict(type="ARRAY", items=dict(type="INTEGER")),
                        sub_fill=dict(type="ARRAY", items=dict(type="INTEGER")),
                        sub_stroke=dict(
                            type="ARRAY", items=dict(type="INTEGER"), nullable=True
                        ),
                    ),
                    required=["main_fill", "main_stroke", "sub_fill"],
                ),
            ),
        )
        data = json.loads(resp.text)

        raw_fill = data.get("main_fill") or []
        if not isinstance(raw_fill, list) or not raw_fill:
            return None
        top = _rgb_tuple(raw_fill[0], 3)
        bottom = _rgb_tuple(raw_fill[1], 3) if len(raw_fill) > 1 else top
        if top is None:
            return None
        if bottom is None:
            bottom = top
        main_fill = (top, bottom)

        main_stroke = _rgb_tuple(data.get("main_stroke"), 4)
        if main_stroke is None:
            main_stroke = (0, 0, 0, 255)

        sub_fill = _rgb_tuple(data.get("sub_fill"), 3)
        if sub_fill is None:
            return None

        raw_sub_stroke = data.get("sub_stroke")
        sub_stroke = _rgb_tuple(raw_sub_stroke, 4) if raw_sub_stroke else None

        palette = TextPalette(
            main_fill=main_fill,
            main_stroke_rgba=main_stroke,
            sub_color_rgb=sub_fill,
            sub_stroke_rgba=sub_stroke,
        )
        logger.info(
            "derive_text_palette 成功: main_fill=%s main_stroke=%s sub_fill=%s sub_stroke=%s",
            main_fill, main_stroke, sub_fill, sub_stroke,
        )
        return palette
    except Exception as e:  # noqa: BLE001 — 任何失败都回落 None，上游兜底回落旧配色。
        logger.warning("derive_text_palette 失败，回落 None: %s", e)
        return None


# resolve_page_palette 的配色缓存（按 cache_key，与背景缓存键同源）：同一背景不重复调 LLM。
_PALETTE_CACHE: dict = {}


def resolve_page_palette(
    bg_image_or_bytes, mood_tone, cache_key=None, client=None
):
    """[已废弃，plan 74] 每页配色编排入口：采样背景主色 → LLM 自由生成配色 → 对比度兜底。

    自 plan 74 起生成期改走 pick_palette + text_palette_library（选 index → 取库配色），
    本函数已无生产调用点，仅保留供既有单测与未来「放回自由生成」参考。新代码勿新增调用。

    返回可直接喂 dataclasses.replace(TextStyle, **kw) 的配色字典（键名对齐 TextStyle 颜色
    字段），失败或开关关闭返回 None。

    - 开关 config.ENABLE_LLM_TEXT_PALETTE 为 False → 直接 None；
    - 命中配色缓存（cache_key）→ 复用，不重复调 LLM；
    - 采样 / LLM / 解析任一环失败 → None（绝不抛、绝不炸生成）。
    """
    try:
        import config

        if not getattr(config, "ENABLE_LLM_TEXT_PALETTE", True):
            return None
    except Exception:
        # 连 config 都导入不了时保守回落 None。
        return None

    if cache_key is not None and cache_key in _PALETTE_CACHE:
        return _PALETTE_CACHE[cache_key]

    try:
        bg_rgb = sample_bg_dominant(bg_image_or_bytes)
        palette = derive_text_palette(bg_rgb, mood_tone, client=client)
        if palette is None:
            return None
        palette = enforce_contrast(palette, bg_rgb)
        overrides = palette.to_style_overrides()
    except Exception as e:  # noqa: BLE001 — 绝不炸生成，失败回落 None。
        logger.warning("resolve_page_palette 失败，回落 None: %s", e)
        return None

    if cache_key is not None:
        _PALETTE_CACHE[cache_key] = overrides
    return overrides


# ---- plan 74：可插拔配色选择器 ----------------------------------------------
# pick_palette 的选中 index 缓存（按 cache_key，与背景缓存键同源）：同一背景不重复调 LLM。
_PICK_CACHE: dict = {}


def _default_index_for_bg(bg_rgb) -> int:
    """解析失败 / 无 client 时的确定性兜底 index：按背景明暗在库内取一套。

    纯确定性、不调 AI、不抛。亮背景与暗背景各偏向不同套，避免总是同一套。
    """
    try:
        from .text_palette_library import default_index, palette_count

        n = palette_count()
        lum = relative_luminance(bg_rgb)
        # 明暗二分映射到库内两个确定位置（库默认位 与 其后一位），保证在 [0,n)。
        base = default_index()
        return (base if lum < 0.5 else base + 1) % max(1, n)
    except Exception:  # noqa: BLE001
        return 0


def pick_palette(bg_ref, mood_tone, cache_key=None, client=None) -> int:
    """唯一配色选择入口：按背景色 + mood 从库里挑一套，返回 0..N-1 的 index。

    当前实现 = 轻量 LLM 看「背景主色 + mood」从候选清单里选一个整数 index + 简短理由。
    日后要换成纯脚本按对比度/色相打分、或放回 LLM 自由生成 RGB，只需替换本函数体，
    签名（输入背景 + mood、输出 index）与数据层/渲染层零改动。

    - 开关 config.ENABLE_LLM_TEXT_PALETTE 为 False → 回落确定性默认 index（不调 AI）；
    - 命中 cache_key 缓存 → 复用，不重复调 LLM；
    - 无 client / 解析失败 / 越界 → 回落按背景明暗的确定性默认 index（不抛、不再调 AI）。
    """
    # 先采样背景主色（供 LLM 说明与确定性兜底共用）。
    try:
        bg_rgb = sample_bg_dominant(bg_ref)
    except Exception:  # noqa: BLE001
        bg_rgb = _NEUTRAL_BG

    # 库信息（清单 + 套数）。
    try:
        from .text_palette_library import load_palette_library

        palettes, _default = load_palette_library()
        n = len(palettes)
    except Exception:  # noqa: BLE001
        return 0

    if n <= 1:
        return 0

    # 开关关：不调 AI，直接确定性兜底。
    try:
        import config

        if not getattr(config, "ENABLE_LLM_TEXT_PALETTE", True):
            return _default_index_for_bg(bg_rgb)
    except Exception:  # noqa: BLE001
        return _default_index_for_bg(bg_rgb)

    if cache_key is not None and cache_key in _PICK_CACHE:
        return _PICK_CACHE[cache_key]

    if client is None:
        try:
            client = config.get_client()
        except Exception:
            logger.warning("pick_palette 无可用 client，回落确定性默认 index", exc_info=True)
            return _default_index_for_bg(bg_rgb)

    tone = (mood_tone or "").strip()
    # 拼候选清单：index + label + 主投影色，供 LLM 参考。
    lines = []
    for i, p in enumerate(palettes):
        shadow = p.shadow_rgb or (0, 0, 0)
        lines.append(f"{i}: shadow/accent color RGB {tuple(shadow)}")
    catalog = "\n".join(lines)

    prompt = (
        "You are a senior graphic designer choosing ONE text color scheme for an "
        "app-store promo image headline + subtitle. The text sits on a background "
        f"whose dominant color is RGB {tuple(bg_rgb)}. The product's overall "
        f"color/mood direction is: \"{tone or 'modern, clean, vibrant'}\".\n\n"
        "Pick the ONE scheme (by its integer index) whose accent/shadow color best "
        "harmonizes with the mood while standing out against the background "
        "(avoid an accent too close to the background color). Prefer punchy, "
        "readable, on-brand choices.\n\n"
        f"Candidate schemes (index: accent color):\n{catalog}\n\n"
        "Return a JSON object: {\"index\": <int 0.." + str(n - 1) + ">, "
        "\"reason\": <short string>}."
    )

    try:
        from google.genai import types

        resp = client.models.generate_content(
            model="gemini-3.5-flash",
            contents=prompt,
            config=types.GenerateContentConfig(
                thinking_config=types.ThinkingConfig(thinking_level="low"),
                response_mime_type="application/json",
                response_schema=dict(
                    type="OBJECT",
                    properties=dict(
                        index=dict(type="INTEGER"),
                        reason=dict(type="STRING"),
                    ),
                    required=["index"],
                ),
            ),
        )
        data = json.loads(resp.text)
        idx = int(data.get("index"))
        if not (0 <= idx < n):
            logger.warning("pick_palette 返回越界 index=%s，回落确定性默认", idx)
            idx = _default_index_for_bg(bg_rgb)
        else:
            logger.info("pick_palette 选中 index=%s reason=%s", idx, data.get("reason"))
    except Exception as e:  # noqa: BLE001 — 绝不炸生成，失败回落确定性默认 index。
        logger.warning("pick_palette 失败，回落确定性默认 index: %s", e)
        idx = _default_index_for_bg(bg_rgb)

    if cache_key is not None:
        _PICK_CACHE[cache_key] = idx
    return idx
