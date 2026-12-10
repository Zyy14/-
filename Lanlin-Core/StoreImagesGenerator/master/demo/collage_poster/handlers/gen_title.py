"""gen_title handler：把标题文案画到 149 给的 `geom.headline_center` 上。

普通展示图原先没有「标题系统」——slogan 靠 decorate→ai_image 让出图模型画进画面，
字形/字号/落点全不可控。本 handler 把标题收回本地渲染：

    inputs:  [base, geom, theme?]   # base=已叠手机的底图；geom=resolve_layout 产出
    params:  {"engine": "pil", "text_style_id": "big_first", "text": "覆盖文案(可选,默认取 shared.slogan)"}
    产出:    叠好标题的 RGBA 图

两条引擎按 `params.engine` 分派：
  - `pil`（默认）：复用主工具的 PIL 标题内核 `text_overlay.add_headline_im`
    （`add_headline` 的内存孪生：同一内核，不读写文件——handler 一律只吃/吐内存图）。
  - `ai_artword`：复用 `core.title_gen` 让出图模型画一整块透明艺术字，再由本 handler
    自持贴回（纯 PIL、按 geom 中心居中、超画布等比缩入）。**不用**
    `orchestrator.paste_ai_headline_layer`——那是文件路径版（读写磁盘），与 handler
    只吃/吐内存图的契约冲突；贴回算式与它同源。
    艺术字任一环硬失败（无图 / 安全拦截 / 抠图空 / 异常）→ 自动回退 pil，
    **每张图恒有标题**（对齐主工具 `_try_ai_artword_headline` 的兜底口径）。
    其余未知值按项目惯例（get_layout / place_phone.mode）回退 pil。

**落点单点**：中心不在这里重算，而是把 `geom.headline_center` 折成 `text_pos`
（{x_frac, y_frac}）透传给内核——`layouts.resolve_headline_center` 的第 ① 优先级就是
text_pos，故内核逐字画在 geom 给的中心上，与 `place_phone` 共用同一份几何。

**主/副拆分**分两条口径，与主工具一致：
  - PIL 侧由 `style.emphasis_mode` / `emphasis_n` 声明、在内核（text_effects.Geometry）
    内部完成，本 handler 整句 slogan 原样交给内核、不在外面预切；
  - 艺术字侧必须外部预切成 (主, 副) 两段喂 prompt，故本模块自持 `_split_title`——
    分段规则与 Geometry._build / orchestrator._split_headline_text 同源，并支持艺术字
    风格的 `main_words` 覆盖（title_styles.json）。

**宽画布字号**：`canvas.tiles > 1` 时底图是整幅（如 4×1290=5160），而内核按底图宽算字号
与折行宽，直接画会让字大 tiles 倍。故 PIL 渲染前把 TextStyle 里「按画布宽算」的 4 个 frac
缩到**单格 1290 的口径**（`_scale_style_for_tiles`），字号与折行宽逐值等于不分格时：

    main_size_frac / sub_size_frac / sub_offset_x_frac  → 直接 / tiles
    side_margin_frac                                    → 1 - (1 - frac) / tiles

`side_margin_frac` 是「留白占比」而非「量占比」，**不许直接除**——可用宽 = W*(1-frac)，
要让它保持单格值得解 full_w*(1-frac')=w*(1-frac)。core 里按画布宽算的仅此 4 个量，其余
（行距/描边等）都按字号派生、自动跟着对，故 core 零改动。标题因此可自然压过格子边界
跨到隔壁图（`max_text_w` 只决定折不折行、不裁剪），裁切留给最后的分格步。

**配色内置**：从底图背景采主色 → `text_palette.derive_text_palette` 派生整套文字配色 →
按「有无 effects」注入（口径对齐主工具 `_apply_text_palette`：builtin 预设 replace 进
TextStyle，effects 模板只作渲染入参、绝不 replace）。整段包 try，失败仅 warning 并回落
`get_text_style` 预设自带配色——**标题必出**，绝不因配色失败而丢标题。

隔离：只调 core / text_overlay 的公开 API（`get_text_style` / `sample_bg_dominant` /
`derive_text_palette` / `TextPalette.to_style_overrides` / `add_headline_im` /
`title_gen.derive_main_color` / `resolve_title_style` / `style_main_words` /
`generate_title_bytes`），不 import 私有函数、不碰文件系统。
"""
from __future__ import annotations

import dataclasses
import io
import logging
import re
from typing import Any

from PIL import Image

import text_overlay
from core import layouts, text_palette, text_style, title_gen

from ._events import emit_fallback

_logger = logging.getLogger("collage_poster.gen_title")

# 配色方向锚的中性缺省：模板/主题没给氛围词时用它，保证 derive 的入参恒确定。
_NEUTRAL_MOOD = "modern, clean, vibrant"

# 主题 dict 的识别字段（与 analyze_theme 产出、build_prompt._find_theme 同口径）。
_THEME_KEYS = ("primary_color", "accent_color", "title_text_color",
               "font_style", "icon_motif", "vibe_words")

# 配色只覆盖「颜色」：sub_stroke_frac 是几何量、归模板所有，配色层永不覆盖它
# （对齐 orchestrator._apply_text_palette 里的同名剔除，见记忆 sub-stroke-frac-owned-by-template）。
_PALETTE_NEVER_OVERRIDE = ("sub_stroke_frac",)

# 「未传参」哨兵：配色 overrides 的 None 是有意义的合法值（派生失败 → 回落预设配色），
# 故不能拿 None 区分「没传」与「传了 None」。
_UNSET = object()
_HEX_COLOR_RE = re.compile(r"^#?([0-9a-fA-F]{6})$")


def handle_gen_title(ctx, inputs: Any, params: dict) -> Image.Image:
    """按 engine 分派画标题；落点恒取 geom.headline_center。产出 RGBA。

    ai_artword 硬失败自动回退 pil，故本函数**只要 inputs 合法就必定产出带标题的图**。
    """
    params = params or {}
    base, geom = _base_and_geom(inputs)
    engine = str(params.get("engine") or "pil").strip().lower()

    layer_size = _layer_size(params)
    if layer_size is not None:
        if engine != "pil":
            raise ValueError("gen_title 的 layer_size 模式只支持 engine='pil'")
        width, height = layer_size
        layer_base = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        layer_geom = {**geom, "headline_center": (width // 2, height // 2)}
        # layer_size 是独立的局部透明标题层；即使最终会贴回宽画布，字号也只能按
        # 该层自身的单格坐标系计算，不能再被 shared.canvas.tiles 缩小一次。
        layer = _render_pil(ctx, layer_base, layer_geom, inputs, params, tiles_override=1)
        degrees = _rotation_degrees(params)
        if degrees:
            # PIL 正角度为逆时针；模板的正值口径为顺时针。
            layer = layer.rotate(-degrees, resample=Image.Resampling.BICUBIC,
                                 expand=False, fillcolor=(0, 0, 0, 0))
        return layer

    if engine == "ai_artword":
        # 配色只派生一次，艺术字（描边/辅色/阴影入 prompt）与回退 PIL 共用同一套。
        overrides = _palette_for_params(ctx, base, inputs, params)
        out = _render_ai_artword(ctx, base, geom, params, overrides)
        if out is not None:
            return out
        _logger.warning("gen_title 艺术字未产出，回退 pil 标题")
        emit_fallback(ctx, params.get("_step_id", "gen_title"), "artword_failed", "pil")
        return _render_pil(ctx, base, geom, inputs, params, overrides=overrides)

    # pil（默认）与未知 engine：回退确定性 PIL 渲染。
    if engine != "pil":
        _logger.warning("gen_title 未知 engine=%r，回退 pil", engine)
        emit_fallback(ctx, params.get("_step_id", "gen_title"),
                      "unknown_title_engine", "pil", engine)
    return _render_pil(ctx, base, geom, inputs, params)


def _layer_size(params: dict) -> tuple[int, int] | None:
    """读取固定透明标题层尺寸；未配置则保留历史的整幅合成行为。"""
    raw = params.get("layer_size")
    if raw is None:
        return None
    if not isinstance(raw, (list, tuple)) or len(raw) != 2:
        raise ValueError(f"gen_title 的 params.layer_size 须为 [w, h]，得到 {raw!r}")
    try:
        width, height = int(raw[0]), int(raw[1])
    except (TypeError, ValueError) as e:
        raise ValueError(f"gen_title 的 params.layer_size 须为整数，得到 {raw!r}") from e
    if width <= 0 or height <= 0:
        raise ValueError(f"gen_title 的 params.layer_size 须为正整数，得到 {raw!r}")
    return width, height


def _rotation_degrees(params: dict) -> float:
    raw = params.get("rotation_deg", 0)
    try:
        return float(raw)
    except (TypeError, ValueError) as e:
        raise ValueError(f"gen_title 的 params.rotation_deg 须为数字，得到 {raw!r}") from e


# ---- inputs 契约 -------------------------------------------------------------

def _base_and_geom(inputs: Any) -> tuple[Image.Image, dict]:
    """解析 inputs=[base, geom]；缺项/形态不对当场点名报错。"""
    items = inputs if isinstance(inputs, list) else [inputs]
    if len(items) < 2:
        raise ValueError("gen_title 需 inputs=[base, geom]（geom 为 resolve_layout 产出）")

    base = items[0]
    if not hasattr(base, "size"):
        raise ValueError(
            f"gen_title 的 inputs[0] 必须是图片产物（需 .size），得到 {type(base).__name__}"
        )

    geom = items[1]
    if not isinstance(geom, dict) or "headline_center" not in geom:
        raise ValueError(
            "gen_title 的 inputs[1] 必须是 resolve_layout 产出（需含 headline_center），"
            f"得到 {type(geom).__name__}"
        )
    center = geom["headline_center"]
    try:
        cx, cy = int(center[0]), int(center[1])
    except (TypeError, ValueError, IndexError) as e:
        raise ValueError(
            f"gen_title 的 geom.headline_center 必须是 (cx, cy)，得到 {center!r}"
        ) from e
    geom = {**geom, "headline_center": (cx, cy)}
    return base, geom


def _find_theme(inputs: Any) -> dict | None:
    """从 inputs 里挑出 analyze_theme 的主题 dict（按主题字段特征识别）；没有返回 None。

    模板可在 [base, geom] 之后追加主题产物；不给就走中性 mood（缺省不炸）。geom 自身
    不含主题字段，故不会被误判。
    """
    items = inputs if isinstance(inputs, list) else [inputs]
    for it in items:
        if isinstance(it, dict) and any(k in it for k in _THEME_KEYS):
            return it
    return None


def _mood_tone(inputs: Any, params: dict) -> str:
    """配色方向锚：主题 vibe_words 优先，其次 params.mood_tone，最后中性缺省。"""
    theme = _find_theme(inputs)
    if theme is not None:
        vibe = theme.get("vibe_words")
        if isinstance(vibe, list):
            words = [str(w).strip() for w in vibe if str(w).strip()]
            if words:
                return "、".join(words)
    hint = str(params.get("mood_tone") or "").strip()
    return hint or _NEUTRAL_MOOD


def _resolve_text(ctx, params: dict) -> str:
    """本步要画的文案，三级优先级：

    1. `params.text`（模板显式写死，最高）——非空则用；
    2. `params.slogan_index` 指向的 `shared.slogans[N]`——idx 为有效 int、
       在 `slogans` 范围内且该项 strip 后非空时用（每张截图一句文案）；
    3. `shared.slogan`（全局回落，始终存在）。

    宽画布多格模板里多句标题共用一条链、却要各画一句不同文案：老做法靠 per-step 的
    `params.text` 写死；现新增 `slogan_index` 让文案改从项目库 `slogans` 按张取。
    idx 越界 / `slogans` 不够长 / 该项为空 → 回落 `slogan`，不抛。不给 text 也不给
    slogan_index 时行为不变（沿用全局 slogan），故老模板零改动。两条引擎（pil /
    ai_artword）都经此取文案，跨缝/配色/字号缩放逻辑完全不受影响——它们只吃字符串。
    """
    text = str(params.get("text") or "").strip()
    if text:
        return text
    idx = params.get("slogan_index")
    if isinstance(idx, int) and not isinstance(idx, bool):
        slogans = getattr(ctx.shared, "slogans", ()) or ()
        if 0 <= idx < len(slogans):
            picked = str(slogans[idx] or "").strip()
            if picked:
                return picked
    return str(ctx.shared.slogan or "").strip()


# ---- 落点 / 配色（两条引擎共用）-----------------------------------------------

def _center_to_text_pos(center: tuple[int, int], canvas_size: tuple[int, int]) -> dict:
    """把 geom 的标题中心（画布绝对像素）折成内核吃的 text_pos {x_frac, y_frac}。

    `layouts.text_pos_to_xy` 用 `int(round(frac * W))` 还原，故 px/total 能逐值折返
    回同一个像素（无需像 renderer._px_to_frac 那样补半像素——那边内核用 int() 截断）。
    """
    w, h = canvas_size
    return {
        "x_frac": (center[0] / w) if w > 0 else 0.0,
        "y_frac": (center[1] / h) if h > 0 else 0.0,
    }


def _resolve_palette(ctx, base: Image.Image, mood: str) -> dict | None:
    """采底图主色 → 派生整套文字配色 → 返回 overrides dict；任何失败返回 None。

    client 传 None：`derive_text_palette` 会自行取 core 侧的文本模型 client。**不传
    ctx.ai**——那是 demo 的出图适配层（text_to_image / image_to_image / analyze_images），
    形状与这里需要的 `client.models.generate_content` 不同，传进去只会必然失败。
    """
    try:
        bg_rgb = text_palette.sample_bg_dominant(base)
        palette = text_palette.derive_text_palette(bg_rgb, mood, client=None)
        if palette is None:
            _logger.warning("gen_title 配色派生返回 None，回落预设默认配色")
            return None
        return dict(palette.to_style_overrides())
    except Exception:  # noqa: BLE001 — 配色失败绝不能吞掉标题，回落预设默认
        _logger.warning("gen_title 配色派生异常，回落预设默认配色", exc_info=True)
        return None


def _theme_title_color_palette(inputs: Any) -> dict | None:
    """把主题色映射成标题样式需要的多角色配色。

    四个 slogan 共用这一套角色，不按 tile/位置轮换：主体填充使用 title_text_color，
    描边使用 accent_color，阴影使用 primary_color。颜色无效时返回 None。
    """
    theme = _find_theme(inputs)
    theme = theme or {}
    raws = [theme.get("title_text_color"), theme.get("accent_color"), theme.get("primary_color")]
    matches = [_HEX_COLOR_RE.fullmatch(str(value or "").strip()) for value in raws]
    if matches[0] and not matches[1] and not matches[2]:
        value = matches[0].group(1)
        rgb = tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))
        return _solid_title_palette(rgb)
    if not all(matches):
        _logger.warning("gen_title 主题标题角色色无效，回落动态配色：%r", raws)
        return None
    rgbs = [tuple(int(m.group(1)[i:i + 2], 16) for i in (0, 2, 4)) for m in matches]
    fill, stroke, shadow = rgbs
    return {
        "main_fill_gradient": (fill, fill),
        "main_stroke_rgba": (*stroke, 255),
        "sub_color_rgb": fill,
        "sub_stroke_rgba": (*stroke, 255),
        "shadow_rgb": shadow,
    }


def _theme_style_palette(inputs: Any, style_id: str | None) -> dict | None:
    """按文字样式语义映射主题色角色，不按 tile 或 slogan 位置换色。"""
    theme = _find_theme(inputs) or {}
    values = {
        key: _HEX_COLOR_RE.fullmatch(str(theme.get(key) or "").strip())
        for key in ("primary_color", "accent_color", "title_text_color")
    }
    if not all(values.values()):
        return None

    def rgb(key: str) -> tuple[int, int, int]:
        raw = values[key].group(1)
        return tuple(int(raw[i:i + 2], 16) for i in (0, 2, 4))

    if (style_id or "big_first") in {"big_first", "big_first_crisp"}:
        fill, stroke, shadow = rgb("accent_color"), rgb("title_text_color"), rgb("primary_color")
        return {
            "main_fill_gradient": (fill, fill),
            "main_stroke_rgba": (*stroke, 255),
            "sub_color_rgb": fill,
            "sub_stroke_rgba": (*stroke, 255),
            "shadow_rgb": shadow,
        }
    return _theme_title_color_palette(inputs)


def _solid_title_palette(rgb: tuple[int, int, int]) -> dict:
    """构造纯色标题的 fill/stroke 配色，避免预设残留其它字色。"""
    # block_caps 是 uniform 标题，只画 main 段。fill/stroke 同色，确保视觉上严格锁定
    # 指定颜色，而不是残留预设的深灰描边。
    return {
        "main_fill_gradient": (rgb, rgb),
        "main_stroke_rgba": (*rgb, 255),
        "sub_color_rgb": rgb,
        "sub_stroke_rgba": (*rgb, 255),
        "shadow_rgb": rgb,
    }


def _white_navy_gold_title_palette() -> dict:
    """four-panel-showcase 的固定三色标题：白填充、深蓝描边、金色阴影。"""
    fill = (255, 255, 255)
    stroke = (17, 43, 69)      # #112B45，确保浅色背景上的白字仍有清晰轮廓。
    shadow = (196, 126, 48)    # #C47E30，低饱和暖金，给标题增加与冷色描边不同的层次。
    return {
        "main_fill_gradient": (fill, fill),
        "main_stroke_rgba": (*stroke, 255),
        "sub_color_rgb": fill,
        "sub_stroke_rgba": (*stroke, 255),
        "shadow_rgb": shadow,
    }


def _palette_for_params(ctx, base: Image.Image, inputs: Any, params: dict) -> dict | None:
    """按模板指定的颜色来源选择标题配色；默认保持动态背景取色的旧行为。

    ``style_palette`` 不注入任何覆盖，让 ``text_style_id`` 自带的填充、描边、阴影和
    装饰色完整生效。它和“配色派生失败”同为 ``None``，但前者是模板的明确视觉决策，
    因而不会先做一次无意义的背景采色/模型调用。
    """
    if params.get("color_mode") == "style_palette":
        return None
    if params.get("color_mode") == "fixed_white":
        return _white_navy_gold_title_palette()
    if params.get("color_mode") == "theme_title_text_color":
        locked = _theme_title_color_palette(inputs)
        if locked is not None:
            return locked
    if params.get("color_mode") == "theme_style_palette":
        styled = _theme_style_palette(inputs, params.get("text_style_id"))
        if styled is not None:
            return styled
    return _resolve_palette(ctx, base, _mood_tone(inputs, params))


def _inject_palette(style, overrides: dict | None):
    """把配色 overrides 注入样式，返回 (style, render_palette)。

    口径对齐主工具 `_apply_text_palette`：
      - effects 模板不读 TextStyle 颜色字段 → overrides 只作渲染入参 text_palette= 透出，
        绝不 replace（避免误改只有 builtin 才消费的字段）；
      - builtin 预设 → 按 TextStyle 合法字段名过滤后 replace（未知键丢弃，不炸 replace），
        并显式剔除 sub_stroke_frac（几何量归模板）。
    overrides 为 None（未派生/失败）→ 原样返回，渲染回落预设自带配色。
    """
    if not overrides:
        return style, None
    if getattr(style, "effects", None):
        return style, overrides

    valid = {f.name for f in dataclasses.fields(style)}
    kw = {k: v for k, v in overrides.items()
          if k in valid and k not in _PALETTE_NEVER_OVERRIDE}
    if not kw:
        return style, None
    return dataclasses.replace(style, **kw), None


# ---- 宽画布字号缩放 ----------------------------------------------------------

def _scale_style_for_tiles(style, tiles: int):
    """宽画布（tiles>1）下把「按画布宽算」的 4 个 frac 缩到单格口径，返回新 style。

    内核（`core/text_effects/base.py`）按底图宽 W 算字号与折行宽：

        main_size  = max(min_main, int(W * main_size_frac))   # :725
        sub_size   = max(min_sub,  int(W * sub_size_frac))     # :726
        max_text_w = W - int(W * side_margin_frac)             # :729
        sub_dx     = int(round(W * sub_offset_x_frac))         # :801

    底图是整幅 5160 时这 4 个量全被放大 tiles 倍（字被撑爆，落点仍是对的）。全 core 里
    按画布宽算的**只有**这 4 个量，且全是 TextStyle 字段——其余量都按**字号**派生
    （行距 = sub_size * line_gap_frac、描边 = main_size * main_stroke_frac），字号一对
    它们自动跟着对。故不改 core，在这里缩 frac 即可。

    换算口径（`tiles=4` 时逐值相等于单格 1290，不是近似）：
      - `main_size_frac` / `sub_size_frac` / `sub_offset_x_frac`：**直接除** tiles
        （它们是「量占画布宽的比例」，画布宽涨 tiles 倍 → 比例缩 tiles 倍）。
      - `side_margin_frac`：**不能直接除**。它是「留白占比」，可用宽 = W*(1-frac)，
        要让可用宽保持单格的 w*(1-frac)，得解 full_w*(1-frac') = w*(1-frac)
        → `frac' = 1 - (1 - frac) / tiles`。直接除会让可用宽变成整幅的近全宽。

    `min_main` / `min_sub` 是绝对像素下限、与画布宽无关，故不参与缩放。
    tiles<=1（含缺省）原样返回**同一对象** —— 不分格的模板逐像素零漂移。

    tiles 只认真整数（bool 除外，与 `Canvas` 的校验同源）：非整数一律视作不分格、原样
    返回。`Canvas` 构造期就已拒了非正整数，这里不重复报错——标题渲染不该因此丢标题。
    """
    n = tiles
    if not isinstance(n, int) or isinstance(n, bool) or n <= 1:
        return style

    valid = {f.name for f in dataclasses.fields(style)}
    kw: dict[str, float] = {}
    # 直接除 tiles 的三个「占画布宽比例」字段。
    for name in ("main_size_frac", "sub_size_frac", "sub_offset_x_frac"):
        if name not in valid:
            continue
        kw[name] = float(getattr(style, name, 0.0) or 0.0) / n
    # 留白占比：换算而非直接除（见 docstring）。
    if "side_margin_frac" in valid:
        margin = float(getattr(style, "side_margin_frac", 0.0) or 0.0)
        kw["side_margin_frac"] = 1.0 - (1.0 - margin) / n

    if not kw:
        return style
    return dataclasses.replace(style, **kw)


# ---- ai_artword 引擎 ---------------------------------------------------------

def _split_title(title: str, style, n_override: int | None) -> tuple[str, str]:
    """把整条标题拆成 (主段, 副段) 喂艺术字 prompt。

    分段规则与 `text_effects.base.Geometry._build` / `orchestrator._split_headline_text`
    同源：first_word → 前 1 词、first_n → 前 emphasis_n 词、其余（uniform/none/未知）→
    整句无主段。n_override 非 None 时优先（艺术字风格的 title_styles.json:main_words）。
    副段为空时 title_gen 用 prompt 模板的 no_sub 兜底。

    自持而非 import `orchestrator._split_headline_text`：那是 core 私有函数，handler 只
    调公开 API（见模块头「隔离」）。PIL 侧永不用本函数——那边拆分在内核内部做。
    """
    words = (title or "").split()
    if n_override is not None:
        n = max(0, int(n_override))
    else:
        mode = getattr(style, "emphasis_mode", "first_n")
        if mode == "first_word":
            n = 1
        elif mode == "first_n":
            try:
                n = max(0, int(getattr(style, "emphasis_n", 1) or 0))
            except (TypeError, ValueError):
                n = 1
        else:  # uniform / none / 未知 → 整句无主段
            n = 0
    n = min(n, len(words))
    if n == 0:
        return " ".join(words), ""
    return " ".join(words[:n]), " ".join(words[n:])


def _artword_client(ctx):
    """艺术字出图用的 client：ctx.ai 形状对得上就用它，否则交 title_gen 自取。

    `generate_title_bytes` 要的是 `client.models.generate_content` 那副形状（google-genai）。
    demo 的 `ctx.ai` 是出图适配层（text_to_image / image_to_image / analyze_images），
    当前并不暴露 `.models`——硬塞进去只会每次白走一轮失败再降级。故按鸭子类型判断：
    对得上就走注入的口子1，对不上返回 None 让 title_gen 按 config 自取默认 client。
    """
    ai = getattr(ctx, "ai", None)
    return ai if getattr(ai, "models", None) is not None else None


def _paste_artword(base: Image.Image, data: bytes,
                   center: tuple[int, int]) -> Image.Image | None:
    """透明艺术字 PNG 按 center 居中贴回 base（纯 PIL）。空图/零尺寸返回 None。

    贴回算式与 `orchestrator.paste_ai_headline_layer` 同源（超画布等比缩入保字形不变形、
    中心对齐后 alpha_composite），差别只在这里**不碰文件系统**：吃字节、吐内存图，
    落点直接用 geom 给的中心而不重算 resolve_headline_center。
    """
    with Image.open(io.BytesIO(data)) as raw:
        layer = raw.convert("RGBA")
    lw, lh = layer.size
    if lw <= 0 or lh <= 0:
        return None

    W, H = base.size
    scale = min(1.0, W / lw, H / lh)
    if scale < 1.0:
        lw, lh = max(1, int(round(lw * scale))), max(1, int(round(lh * scale)))
        layer = layer.resize((lw, lh), Image.Resampling.LANCZOS)

    cx, cy = center
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    canvas.paste(layer, (int(round(cx - lw / 2.0)), int(round(cy - lh / 2.0))))
    return Image.alpha_composite(base.convert("RGBA"), canvas)


def _render_ai_artword(ctx, base: Image.Image, geom: dict, params: dict,
                       overrides: dict | None) -> Image.Image | None:
    """艺术字引擎：反推主色 → 出透明艺术字 → 按 geom 中心贴回。硬失败返回 None（调用方回退 PIL）。

    主色单独反推（背景主色朝黑/白推开对比），描边/辅色/阴影沿用已派生的配色 overrides
    —— 与主工具 `_try_ai_artword_headline` 同口径。任何一环失败（无图/拦截/抠图空/异常）
    只记 warning 并返回 None，绝不让标题丢失。

    **宽画布无需在此缩字号**：艺术字整块由 AI 出图，字号由出图尺寸决定，不吃 TextStyle
    的 4 个 frac；`_paste_artword` 也只按贴图尺寸落（超画布才等比缩入）。本函数返回 None
    时调用方回退 `_render_pil`，缩放在那里统一做（见 `_scale_style_for_tiles`）。
    """
    try:
        title = _resolve_text(ctx, params)
        # 主色：直接喂 PIL 图（sample_bg_dominant 公开契约同时收 Image 与 bytes），
        # 省掉一次无谓的 PNG 编码；采样失败时 title_gen 内部自有中性兜底。
        main_color = title_gen.derive_main_color(base)

        ov = overrides or {}
        final_style = title_gen.resolve_title_style(
            override=params.get("style_id") or params.get("title_style_id")
        )
        main_text, sub_text = _split_title(
            title,
            text_style.get_text_style(params.get("text_style_id")),
            title_gen.style_main_words(final_style),
        )
        data = title_gen.generate_title_bytes(
            main_text, sub_text,
            main_color=main_color,
            stroke=ov.get("main_stroke_rgba"),
            sub_color=ov.get("sub_color_rgb"),
            shadow=ov.get("shadow_rgb"),
            style_id=final_style,
            client=_artword_client(ctx),
        )
        if not data:
            # 无图 / 安全拦截 / 抠图后全透明：title_gen 已按约定返回 None。
            _logger.warning("gen_title 艺术字生成无产出（style=%s）", final_style)
            return None
        return _paste_artword(base, data, geom["headline_center"])
    except Exception:  # noqa: BLE001 — 艺术字是增强项，失败一律降级 PIL，标题必出
        _logger.warning("gen_title 艺术字异常，回退 pil 标题", exc_info=True)
        return None


# ---- pil 渲染 ----------------------------------------------------------------

def _render_pil(ctx, base: Image.Image, geom: dict, inputs: Any, params: dict,
                overrides: dict | None | object = _UNSET,
                tiles_override: int | None = None) -> Image.Image:
    """PIL 引擎：预设样式 + 内置配色 → 在 geom.headline_center 画字，产出 RGBA。

    overrides 传入已派生的配色时直接复用（艺术字回退路径用，避免二次派生/二次调 LLM）；
    留 _UNSET 表示本函数自行派生。None 是合法值（= 派生失败，回落预设配色），故不能用
    None 当「未传」的哨兵。
    """
    title = _resolve_text(ctx, params)
    style = text_style.get_text_style(params.get("text_style_id"))
    if overrides is _UNSET:
        overrides = _palette_for_params(ctx, base, inputs, params)
    style, render_palette = _inject_palette(style, overrides)
    # 宽画布字号缩放放在配色注入**之后**：两处都用 dataclasses.replace，先后颠倒会让
    # 配色那次 replace 拿旧 style 作基底、把缩好的 frac 覆盖回去。
    # 艺术字失败回退也经过这里（`_render_ai_artword` 走的是本函数），故两条引擎的 PIL
    # 渲染都吃到缩放，无需在别处再补一次。
    tiles = tiles_override if tiles_override is not None else getattr(ctx.shared.canvas, "tiles", 1)
    style = _scale_style_for_tiles(style, tiles)

    # 不传 app_size：内核只用它算 frame，而 frame 只喂 headline_box——这里 text_pos
    # 已把中心钉死（优先级 ①），frame 不参与任何落点，故无需在此复现截图尺寸。
    return text_overlay.add_headline_im(
        base.convert("RGBA"),
        title,
        layout_obj=layouts.get_layout(geom.get("layout_id")),
        style=style,
        text_pos=_center_to_text_pos(geom["headline_center"], base.size),
        text_palette=render_palette,
    )
