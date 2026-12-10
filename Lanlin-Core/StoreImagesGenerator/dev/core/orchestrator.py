import json
import logging
import hashlib
import tempfile
import time
from datetime import datetime
from pathlib import Path
from PIL import Image
from google.genai import types
import config
import text_overlay
from .prompt_builder import (
    resolve_palette_index,
    palette_label,
    PERSON_MODE_REPLACE,
    PERSON_MODE_OVERLAY,
    _BLOCKED_REASONS,
    _pick_style_panel,
    _pick_model_ref,
    _gender_for_index,
    _build_background_contents,
    build_background_prompt,
    _build_breakout_model_prompt,
    _build_breakout_scene_model_prompt,
    _loosest_safety_settings,
    _model_refs,
    pick_model_refs,
    BG_LIGHTNESS_IDS,
    BG_LIGHT_TEXTURE_IDS,
    BG_PATTERN_IDS,
    BG_PATTERN_WEIGHTED_POOL,
)
from .image_utils import (
    BREAKOUT_OVERSHOOT,
    _finalize_composite,
    _has_white_block_artifact,
    compute_initial_sticker_specs,
    pick_random_sticker_subjects,
    resolve_person_mode,
    should_force_corner_model,
)
from .vertex_client import (
    _ai_generate_corner_model,
    _extract_image,
    _diagnose_no_image,
    _is_input_image_person_block,
    _append_generation_log,
)
from core.ai_providers.errors import AIClientError, ModerationBlocked
from core.ai_providers.fallback import generate_image_with_fallback
from core.ai_providers.relay_pool import is_fatal_relay_error, is_rate_limit_error
from .openai_image_client import (
    _openai_generate_corner_model,
)
from .photo_locator import (
    locate_largest_embedded_photo,
    replace_photo_in_box,
    fill_scene_in_box,
)
from .model_backend import get_model_backend
from .cache_manager import (
    get_bg_cache,
    save_bg_cache,
)
from .overrides import apply_page_override, resolve_model_override

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from .grade import Grade
    from .grade_planner import PagePlan

logger = logging.getLogger(__name__)


def _generation_error_retry_delay(exc: BaseException, attempt: int) -> float | None:
    """生图失败后的退避：None = 不再重试；float = sleep 秒数后再试。

    400 协议不兼容、403 额度不足已经在 RelayPool 里切过站，再空等当 Vertex 429
    只会拖慢失败。真 429 才走 12s 基数退避。
    """
    if is_fatal_relay_error(exc):
        return None
    if is_rate_limit_error(exc):
        return 12 * (attempt + 1)
    return 1.5 * (attempt + 1)


def _normalize_theme_stickers(raw) -> list[dict]:
    """规范 theme_stickers（[{subject, label}, ...]）。

    保留为薄转发：实现已搬到 core.product_profile._normalize_motifs（避免重复逻辑）。
    部分老调用点 / 测试仍按本名引用，故留本函数作别名。
    """
    from .product_profile import _normalize_motifs

    return _normalize_motifs(raw)


def _get_ai_theme(product: dict, client) -> dict | None:
    """薄封装：派生产品画像，再投影成下游仍认识的 ai_theme dict。

    历史职责（直接产 theme_palette/backflow/decorations/stickers）已让位给
    core.product_profile.derive_profile：后者吃**完整 App 描述**派生结构化画像，
    各环节各取一片。这里：
      - 把画像投影回 ai_theme（theme_stickers = key_motifs），使 image_utils /
        贴纸链路零改动；
      - 同时把画像本体写回 product["profile"]（若调用点未预置），让模特链路
        （build_corner_model_prompt 读 product["profile"]["lifestyle_scene"]）
        无需改签名即可取用。
    失败回落 None，下游各有兜底。
    """
    from .product_profile import derive_profile, profile_to_ai_theme

    profile = product.get("profile") or derive_profile(product, client)
    if profile and not product.get("profile"):
        product["profile"] = profile
    return profile_to_ai_theme(profile)


# 配色覆盖里的颜色字段（投影自 TextPalette.to_style_overrides）。meta JSON 往返会把
# 这些元组退化成 list，PIL 与渲染端期望元组，故注入前统一规整回元组（含嵌套渐变两色）。
_PALETTE_TUPLE_FIELDS = frozenset({
    "main_fill_gradient", "main_stroke_rgba", "sub_color_rgb", "sub_stroke_rgba",
    "shadow_rgb", "banner_fill_rgba",
})


def _to_tuple_deep(v):
    """把 list（可能嵌套）递归转 tuple；其它类型原样返回。"""
    if isinstance(v, (list, tuple)):
        return tuple(_to_tuple_deep(x) for x in v)
    return v


def _palette_overrides_to_tuples(overrides: dict) -> dict:
    """规整配色覆盖 dict 的颜色字段为元组（meta 读回的 list 也能直接喂 replace）。"""
    out = dict(overrides)
    for k in _PALETTE_TUPLE_FIELDS:
        if k in out and out[k] is not None:
            out[k] = _to_tuple_deep(out[k])
    return out


def _uses_palette_semantic(effects) -> bool:
    """扫描 effects 声明里是否出现 `palette.*` 语义色引用。

    effects 为 handler 参数 dict 列表；递归扫描各项的字符串值（含 gradient.colors
    等嵌套 list/dict），命中任一以 `palette.` 开头的字符串即返回 True。用于决定
    effects 模板是否需要触发选色（未用则零选色、零 LLM、像素零漂移）。
    """
    def _scan(v) -> bool:
        if isinstance(v, str):
            return v.strip().lower().startswith("palette.")
        if isinstance(v, dict):
            return any(_scan(x) for x in v.values())
        if isinstance(v, (list, tuple)):
            return any(_scan(x) for x in v)
        return False

    return _scan(effects or ())


def _apply_text_palette(text_style_obj, ai_theme, bg_ref,
                        cache_key=None, existing=None, allow_derive=True):
    """按「背景主色 + mood_tone」派生每页智能配色并注入 TextStyle（三处渲染共用）。

    与 font_id 注入完全同构（dataclasses.replace 覆盖 frozen TextStyle 的颜色字段）：
    得到配色覆盖 dict 时用 replace 覆盖 main_fill_gradient / main_stroke_rgba /
    sub_color_rgb /（可选）sub_stroke_rgba / sub_stroke_frac；为 None（开关关 / 失败 /
    无背景）时原样返回 text_style_obj，渲染回落旧 PALETTE_ACCENTS（像素零漂移）。

    - existing 非空（recompose 从 meta 读回已存配色）→ 直接复用，不重新采样/调 LLM，
      保证重合成像素一致；
    - allow_derive=False（recompose / 预览等「纯 PIL 零 AI」路径）→ 只复用 existing，
      绝不触发采样/LLM；老快照无配色时回落旧 accent（同样像素零漂移）。这是项目硬约束
      「recompose 不调 AI」的兜底；
    - builtin 渲染路径（effects 为空）消费这些颜色字段并 replace 进 TextStyle；
    - effects 模板走 handler 管线、不读 TextStyle 颜色字段：仅当模板显式用了 palette.*
      语义色（_uses_palette_semantic）才选色并把 overrides 通过返回值透出（供渲染入参
      text_palette= 消费），且**不 replace 进 TextStyle**；未用则零选色、零 LLM、零漂移。

    返回 (text_style_obj, overrides_or_None)。overrides 供调用方落 meta 持久化，
    effects 模板另用它作 render 的 text_palette 入参。
    """
    effects = getattr(text_style_obj, "effects", None)
    # effects 模板：只有显式用了 palette.* 才需要选色，否则跳过（省一次 LLM、零漂移）。
    is_effects = bool(effects)
    if is_effects and not _uses_palette_semantic(effects):
        return text_style_obj, None

    overrides = existing
    # existing 缺省且允许现算且有背景参考时才走「选择器 → 库」（仅首次生成走此路径）。
    # allow_derive=False（recompose/预览）或无背景参考 → 不臆造、不调 LLM，
    # 直接回落旧 accent，保持像素零漂移、守住「recompose 零 AI」硬约束。
    if overrides is None and allow_derive and bg_ref is not None:
        try:
            from .text_palette import pick_palette
            from .text_palette_library import get_palette
            mood_tone = (ai_theme or {}).get("mood_tone") if isinstance(ai_theme, dict) else None
            # plan 74：改为「本地精选配色库 + 可插拔选择器」——选择器只吐 index，
            # 从库里取一套显式调好的三色组，确定性、免费、必好看，且颜色必被渲染用上。
            idx = pick_palette(bg_ref, mood_tone, cache_key=cache_key)
            palette = get_palette(idx)
            overrides = dict(palette.to_style_overrides())
            # 落 index 进 meta（供 recompose/调试溯源；注入时被字段过滤网忽略）。
            overrides["palette_lib_index"] = idx
        except Exception:  # noqa: BLE001 — 绝不炸生成，失败回落 None（旧 accent）。
            overrides = None

    # effects 模板不读 TextStyle 颜色字段——overrides 只通过返回值透出供 text_palette=
    # 渲染入参消费，绝不 replace 进 TextStyle（避免误改 builtin 才消费的字段）。
    if is_effects:
        return text_style_obj, (
            _palette_overrides_to_tuples(overrides) if overrides else None
        )

    if overrides:
        import dataclasses
        kw = _palette_overrides_to_tuples(overrides)
        # 配色只覆盖「颜色」。描边宽度 sub_stroke_frac 是几何量、由模板/预设提供，配色层
        # 永不覆盖它——即便 recompose 从旧 meta 读回的 overrides 仍带历史 sub_stroke_frac
        # （它是 TextStyle 合法字段、能穿过下方 valid_names 过滤网），也在此显式剔除，
        # 保证模板的 sub_stroke_frac 始终生效。
        kw.pop("sub_stroke_frac", None)
        # 防御网：按 TextStyle 合法字段名过滤，丢弃未知键（并记 debug）。这样即便未来
        # palette 再扩字段而 TextStyle 未跟上，最坏是「新字段不生效」，而非 replace 抛
        # TypeError 被上层 try/except 吞掉、整份配色崩塌回落白色（plan 73 白描边根因）。
        valid_names = {f.name for f in dataclasses.fields(text_style_obj)}
        unknown = [k for k in kw if k not in valid_names]
        if unknown:
            logger.debug("丢弃 palette 未知键（TextStyle 无此字段）: %s", unknown)
            kw = {k: v for k, v in kw.items() if k in valid_names}
        text_style_obj = dataclasses.replace(text_style_obj, **kw)
    return text_style_obj, overrides


def _split_headline_text(
    title: str, text_style_obj, n_override: int | None = None
) -> tuple[str, str]:
    """把整条标题拆成 (强调段, 普通段)，喂给 AI 艺术字。

    默认与 core/text_effects/base.py::Geometry._build 的分段规则同源（first_word → 前 1
    词、first_n → 前 emphasis_n 词、其余 → 整句无强调），保证 AI 艺术字的「主标题 / 副
    标题」层级与 PIL 渲染看到的一致。无普通段时副标题为空串（title_gen 用 no_sub 兜底）。

    n_override 非 None 时优先生效：艺术字风格（title_styles.json 的 main_words）可指定
    「主标题取前几个词」，覆盖文字模板的 emphasis 声明；PIL 渲染侧永不传此参数，故零漂移。
    """
    words = (title or "").split()
    if n_override is not None:
        n = max(0, int(n_override))
    else:
        mode = getattr(text_style_obj, "emphasis_mode", "first_n")
        if mode == "first_word":
            n = 1
        elif mode == "first_n":
            try:
                n = max(0, int(getattr(text_style_obj, "emphasis_n", 1) or 0))
            except (TypeError, ValueError):
                n = 1
        else:  # uniform / none / 未知 → 整句无强调段
            n = 0
    n = min(n, len(words))
    if n == 0:
        return " ".join(words), ""
    return " ".join(words[:n]), " ".join(words[n:])


def paste_ai_headline_layer(
    image_path: str,
    layer_path: str,
    layout_obj=None,
    app_size: tuple[int, int] | None = None,
    text_pos=None,
) -> bool:
    """把 AI 艺术字图层居中贴到 image_path（纯 PIL，零 AI）。生成时与 recompose 共用。

    定位走 layouts.resolve_headline_center（标题中心唯一真源，与 PIL 标题同一落点）：
    图层按固定宽高居中锚定到该中心；超出画布则等比缩入再居中。

    成功返回 True；图层缺失/损坏/任何异常返回 False，调用方据此回退 PIL 重画标题。
    """
    try:
        lp = Path(layer_path)
        if not lp.exists():
            return False
        from .layouts import get_layout, resolve_headline_center

        layout = layout_obj if layout_obj is not None else get_layout(None)
        with Image.open(image_path) as _base:
            base = _base.convert("RGBA")
        W, H = base.size
        # 截图内屏区：有真实截图尺寸时按它算，缺失时与渲染路径同一默认值（零漂移）。
        frame = layout.app_frame((W, H), app_size or (1179, 2556))
        cx, cy = resolve_headline_center((W, H), frame, text_pos=text_pos)

        with Image.open(lp) as _layer:
            layer = _layer.convert("RGBA")
        lw, lh = layer.size
        if lw <= 0 or lh <= 0:
            return False
        # 超画布 → 等比缩入（保字形不变形）。
        scale = min(1.0, W / lw, H / lh)
        if scale < 1.0:
            lw, lh = max(1, int(round(lw * scale))), max(1, int(round(lh * scale)))
            layer = layer.resize((lw, lh), Image.Resampling.LANCZOS)

        canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        canvas.paste(layer, (int(round(cx - lw / 2.0)), int(round(cy - lh / 2.0))))
        Image.alpha_composite(base, canvas).convert("RGB").save(image_path)
        return True
    except Exception as e:  # noqa: BLE001 — 贴图失败只回退 PIL，绝不中断产出
        logger.warning(f"AI 艺术字图层贴回失败: {type(e).__name__}: {e}")
        return False


def _generate_ai_headline_layer(
    rel_path: str,
    product_id: str,
    title: str,
    text_style_obj,
    palette_overrides,
    bg_bytes,
    screenshot_path: str | None,
    title_style_id: str | None,
    client=None,
    model_id: str | None = None,
) -> dict | None:
    """AI 艺术字标题「只生成 + 落盘图层」（**不贴回底图**），返回 meta 片段。

    成功返回 {title_style_id, main_color, headline_ai_layer}；任一环硬失败
    （空标题 / 生成返回 None / 落盘失败）返回 None。贴回由调用方另做，
    使本函数可被「生成时」`_try_ai_artword_headline` 与「结果页换风格」
    `regen_ai_headline` 共用（一处只落盘、贴回各走各的路径）。

    配色沿用 _apply_text_palette 已派生的 overrides（描边/辅色/阴影），只有主色是本
    通路新反推的（背景主色 → 拉开对比），与设计文档一致。
    """
    from . import layers_store as ls
    from . import title_gen

    title = (title or "").strip()
    if not title:
        return None

    # 主色：从背景像素反推再与背景拉开对比；背景采样失败时用截图兜底。
    shot_bytes = None
    if screenshot_path and Path(screenshot_path).exists():
        try:
            shot_bytes = Path(screenshot_path).read_bytes()
        except OSError:
            shot_bytes = None
    main_color = title_gen.derive_main_color(bg_bytes, screenshot_bytes=shot_bytes)

    # 描边/辅色/阴影：复用配色库那套 overrides（缺省则留空槽，由 prompt 模板兜底）。
    ov = palette_overrides or {}
    stroke = ov.get("main_stroke_rgba")
    sub_color = ov.get("sub_color_rgb")
    shadow = ov.get("shadow_rgb")

    final_style = title_gen.resolve_title_style(override=title_style_id)
    # 风格若声明了 main_words（title_styles.json），按它拆主/副；否则回落文字模板 emphasis。
    main_text, sub_text = _split_headline_text(
        title, text_style_obj, n_override=title_gen.style_main_words(final_style)
    )
    data = title_gen.generate_title_bytes(
        main_text, sub_text,
        main_color=main_color, stroke=stroke, sub_color=sub_color, shadow=shadow,
        style_id=final_style, client=client, model_id=model_id,
    )
    if not data:
        logger.warning(f"AI 艺术字标题无产出（{title!r}），回退 PIL 标题")
        return None

    stem = ls._stem(rel_path)
    layer_path = ls.headline_ai_path(product_id, stem)
    try:
        ls.save_layer_bytes(layer_path, data)
    except OSError as e:
        logger.warning(f"AI 艺术字图层落盘失败，回退 PIL 标题: {type(e).__name__}: {e}")
        return None

    return {
        "title_style_id": final_style,
        "main_color": [int(c) for c in main_color],
        # 相对 outputs/ 的图层路径（与前端取其它图层同构：<pid>/_layers/<file>）。
        "headline_ai_layer": f"{product_id}/_layers/{layer_path.name}",
    }


def _try_ai_artword_headline(
    tmp_out_path,
    rel_path: str,
    product_id: str,
    title: str,
    text_style_obj,
    palette_overrides,
    bg_bytes,
    screenshot_path: str | None,
    title_style_id: str | None,
    layout_obj,
    app_size,
    client=None,
    model_id: str | None = None,
) -> dict | None:
    """AI 艺术字标题一次完整尝试：生成+落盘图层（`_generate_ai_headline_layer`）→ 居中贴回。

    成功返回 meta 片段 {title_style_id, main_color, headline_ai_layer}；
    任一环硬失败（空标题 / 生成返回 None / 落盘失败 / 贴回失败）返回 None，
    由调用方回退 PIL add_headline（保证每张图恒有标题）。生成路径专用。
    """
    from . import layers_store as ls

    frag = _generate_ai_headline_layer(
        rel_path=rel_path, product_id=product_id, title=title,
        text_style_obj=text_style_obj, palette_overrides=palette_overrides,
        bg_bytes=bg_bytes, screenshot_path=screenshot_path,
        title_style_id=title_style_id, client=client, model_id=model_id,
    )
    if not frag:
        return None

    stem = ls._stem(rel_path)
    layer_path = ls.headline_ai_path(product_id, stem)
    if not paste_ai_headline_layer(
        str(tmp_out_path), str(layer_path),
        layout_obj=layout_obj, app_size=app_size,
    ):
        return None
    return frag


def _resolve_breakout_param(key: str, grade, overrides: dict | None, fallback):
    """突破式几何参数优先级链：override > grade 默认 > 常量 fallback。

    - override（本页 overrides）命中该键且可解析 → 返回。数值键（overshoot/scale_mul）
      试转 float，字符串键（h_align）取原值。非法值忽略、继续降级。
    - 否则 grade 非空且有该属性 → 返回 grade 的默认值。
    - 否则返回 fallback（模块常量）。
    最终 clamp 由合成层 _clamp_breakout_params 统一兜底，此处只负责取值。
    """
    ov = overrides or {}
    if key in ov and ov[key] is not None:
        val = ov[key]
        if key == "breakout_h_align":
            return val
        try:
            return float(val)
        except (TypeError, ValueError):
            pass
    if grade is not None and hasattr(grade, key):
        return getattr(grade, key)
    return fallback


# 1290×2796 按比例缩进 OpenAI 1K 竖图档 1024×1536。下游再 cover 回标准画布。
_STORE_BG_WH = (709, 1536)


def _generate_store_background(prompt: str) -> bytes:
    """普通工具流背景：OpenAI 1K 文生图。"""
    return generate_image_with_fallback(
        prompt, _STORE_BG_WH, ref_images=None, prefer="openai",
    )[0]


def generate_single(product: dict, page: dict, variant: int = 0,
                    aspect_ratio: str = "9:16", max_retries: int = 2,
                    model: str | None = None, tag: str | None = None,
                    batch_stamp: str | None = None,
                    palette_index: int | None = None,
                    color_family: str | None = None,
                    layout_id: str | None = None,
                    background_source: str | None = None,
                    overrides: dict | None = None,
                    text_style_id: str | None = None,
                    model_spec_id: str | None = None,
                    bg_prompt_id: str | None = None,
                    model_backend_id: str | None = None,
                    frame_style_id: str | None = None,
                    bg_lightness: str | None = None,
                    bg_light_texture: str | None = None,
                    bg_pattern: str | None = None,
                    model_ref_override: str | None = None,
                    sticker_style_id: str | None = None,
                    font_id: str | None = None,
                    headline_mode: str = "pil",
                    title_style_id: str | None = None,
                    page_plan: "PagePlan | None" = None,
                    grade: "Grade | None" = None,
                    breakout: bool = False,
                    breakout_mode: str = "single",
                    breakout_local: bool = False,
                    prev_extend_layout_id: str | None = None,
                    prev_extend_shot: str | None = None,
                    prev_extend_page_index: int = 1) -> dict:
    """
    生成单张商店图。返回:
        {"ok":True, "path": "...", "filename": "...", "prompt": "..."}
      或
        {"ok":False, "error": "...", "prompt": "..."}

    page_plan / grade 均为可选：传入 page_plan 则按 planner 产出的人像策略执行
    （none 跳过 / replace 复用已定位框不重探 VLM / corner 外放并按 grade 覆盖
    model_spec 的 scale/overflow_frac）；均为 None 时完全回落现有启发式，像素零回归。

    headline_mode: 标题维度。"pil"（默认）= 现状纯 PIL 渲染标题（零行为漂移）；
        "ai_artword" = 走 core/title_gen 让图像模型画一整块透明艺术字、落盘
        {stem}__headline_ai.png 并居中贴回，替代 PIL 标题。AI 任一环硬失败
        （无图 / 拦截 / 抠图空 / 异常）自动回退 PIL，保证每张图恒有标题。
    title_style_id: 艺术字风格 id（见 core/title_styles.json），仅 headline_mode ==
        "ai_artword" 时有意义；None / 非法值由 title_gen.resolve_title_style 回落库默认。
    page_plan: 传入则按 plan 执行人像策略（none 跳过 / replace 复用已定位框不重探 VLM /
        corner 外放）；None 则回落现有启发式（零回归）。
    grade: 与 page_plan 配套，corner 分支据此覆盖 model_spec 的 scale / overflow_frac；
        None 时不覆盖。
    breakout: 显式开启「突破式内嵌」，独立手动路径，不由 planner/override 触发。为真时
        走「框内出无人场景 + 半身人像从框顶冲出」流程，与普通 replace / 角落模特互斥；
        任一环失败均回退普通 OVERLAY，不硬合成毁版式。默认 False → 完全走旧逻辑（零回归）。
    breakout_mode: 突破式内嵌的实现路径，仅当 breakout=True 时有意义。
        "single"（默认）= 新单图路径：一张图同时承担「上半去背透明冲出框顶 + 下半保留
        场景铺满框内」，跳过 fill_scene_in_box（框内场景由单图下半提供）。
        "two_image" = 旧两图路径：fill_scene_in_box 回填无人场景 + generate_breakout_model
        出半身透明人像 + _paste_breakout_model_im 叠加。两条路径互斥。
    breakout_local: 临时肉眼验收开关，仅对 breakout=True 的单图路径有意义。为真时
        跳过生图，从 assets/*_models 随机挑一张本地图当人像素材（半图抠图与合成几何
        完全走真实路径），便于先看「半身冲出框顶」的版式。默认 False → 正常生图。
    prev_extend_layout_id / prev_extend_shot / prev_extend_page_index：跨页延伸接收
        （方案 B）——本页为「上一页延伸手机的接收页」时，由编排层传入「上一页所用延伸
        布局 id + 上一页截图路径 + 上一页页索引」。三者齐全且本页布局 phone_extends_from_prev
        为真时，合成阶段先在左缘纯算重建上一页那部右溢手机的右半（并发安全，不读上一页
        产物）。默认全缺省 → 不进延伸接收分支，零回归。
    """
    client = None  # 199清理：config.get_client() 已删除；client 现在只是喂给下游已弃用死参数的占位 None
    model_id = config.resolve_model(model)
    person_gen = config.resolve_person_generation(model_id)

    def _load_img(p: str):
        with Image.open(p) as im:
            return im.convert("RGB")

    style_panel = _pick_style_panel(page.get("index", 1))
    shot = page.get("screenshot")
    if product.get("id") == "livia":
        idx = page.get("index", 1)
        if idx in (1, 2, 3):
            model_ref = str(config.ASSETS_DIR / "female_models" / "model_03.png")
        else:
            model_ref = str(config.ASSETS_DIR / "male_models" / "model_04.png")
        person_mode = PERSON_MODE_OVERLAY
    else:
        # 批量入口会预分配并透传 model_ref_override。没传、或文件已不在时，
        # 每次重新抽一张并避开黑名单。livia 特例与下方本地上传仍优先于这次抽取。
        if model_ref_override and Path(model_ref_override).exists():
            model_ref = model_ref_override
        else:
            # 每次生成都重新抽，并避开黑名单。抽空时才退回固定轮换。
            gender = _gender_for_index(page.get("index", 1))
            drawn = pick_model_refs(gender, 1)
            model_ref = drawn[0] if drawn else _pick_model_ref(page.get("index", 1), variant)
        person_mode = resolve_person_mode(page, shot)

    # 人物图本地覆盖（三级解析的前两级：页 → 全局）。命中则凌驾 livia 特例与
    # _pick_model_ref，作为本页最终 model_ref，供屏内换人与角落模特两步共用。
    mo_path, model_is_user_upload = resolve_model_override(page, product)
    if mo_path:
        model_ref = mo_path
        logger.info(f"使用本地上传人物图覆盖 model_ref: {Path(mo_path).name}")

    # 启发式判定（auto 基线）→ 应用本页 override（显隐三态/开关）。
    # 必须在 replace 预处理与 input_meta 之前完成，使后续判断读到覆盖后的值。
    auto_force_corner = should_force_corner_model(page, shot, person_mode)
    (person_mode, force_corner_overlay, show_headline, show_stickers,
     model_override) = apply_page_override(
        person_mode, auto_force_corner, overrides,
    )

    # 级别规划器覆写：page_plan 非空则按其 person 决策覆写人像策略（跳过上面的
    # 启发式结果）；None 则完全走旧路径（零回归）。planned_replace_box 在 replace
    # 分支携带 VLM 已定位的框，供下方 replace 预处理复用、不再重探 VLM。
    planned_replace_box = None
    # replace 页的样式变体：in_frame（旧屏内换人）/ breakout（突破式单图冲框）。
    # 仅对 person=="replace" 有意义；下方 replace 执行段据此分叉（breakout 不进旧
    # REPLACE 段，改走突破式单图路径并复用 planned_replace_box 跳过重探）。
    planned_replace_style = "in_frame"
    if page_plan is not None:
        if page_plan.person == "none":
            person_mode = PERSON_MODE_OVERLAY
            force_corner_overlay = False
        elif page_plan.person == "replace":
            person_mode = PERSON_MODE_REPLACE
            force_corner_overlay = False
            planned_replace_box = page_plan.replace_box
            planned_replace_style = page_plan.replace_style or "in_frame"
        elif page_plan.person == "corner":
            person_mode = PERSON_MODE_OVERLAY
            force_corner_overlay = True

    # 贴纸风格人工覆盖：归一为「非空 id 或 None」。最终风格由出图段的
    # resolve_sticker_style(ai_theme, override) 决定（override > ai_theme > 库 default）。
    sticker_style_override = (sticker_style_id or "").strip() or None

    # 标题维度归一：只认 "ai_artword"，其余（含空/非法值）一律回落 "pil"（现状路径）。
    # 注：headline_mode **暂不纳入 core/scheduler.py 的批量参数调度器**（见
    # core/scheduler_config.json）——默认恒 pil，只有用户在生成面板显式选 AI 艺术字
    # 才走 AI 分支，故调度器不为它随机取值，大批量出图行为与改造前完全一致。
    headline_mode_final = (
        "ai_artword" if (headline_mode or "").strip() == "ai_artword" else "pil"
    )
    title_style_override = (title_style_id or "").strip() or None

    pi = (
        palette_index
        if palette_index is not None
        else resolve_palette_index(variant, color_family)
    )

    # 解析布局策略；未知/缺省回退默认 centered_top（与历史输出像素一致）。
    from .layouts import get_layout
    layout_obj = get_layout(layout_id)

    # 跨页延伸接收（方案 B）：本页布局声明 phone_extends_from_prev，且编排层传入了上一页
    # 延伸布局 id + 上一页截图 → 组装 prev_extend 供合成阶段在左缘纯算重建上一页右溢半边。
    # 并发安全（不读上一页产物，只用上一页截图+布局纯算）。任一条件不满足 → None，零回归。
    prev_extend = None
    if (
        getattr(layout_obj, "phone_extends_from_prev", False)
        and prev_extend_layout_id and prev_extend_shot
        and Path(prev_extend_shot).exists()
    ):
        _prev_layout_obj = get_layout(prev_extend_layout_id)
        if getattr(_prev_layout_obj, "phone_extends_next", False):
            prev_extend = {
                "shot": prev_extend_shot,
                "layout": _prev_layout_obj,
                "page_index": prev_extend_page_index,
            }
        else:
            logger.warning(
                f"跨页延伸接收：上一页布局 {prev_extend_layout_id} 未声明 "
                f"phone_extends_next，跳过接续（仅合成本页内容）"
            )
    # 文字样式预设；未知/缺省回退默认（与 layout 同模式，不传即像素级不变）。
    from .text_style import get_text_style
    text_style_obj = get_text_style(text_style_id)
    # 字体注入：font_id 非空才覆盖（dataclasses.replace），为空则不动 TextStyle，
    # 渲染期沿用模板自带 font_candidates（像素零漂移）。AI 抉择/随机选字都汇入此点。
    if font_id:
        import dataclasses
        text_style_obj = dataclasses.replace(text_style_obj, font_id=font_id)
    # 模特预设；未知/缺省回退默认（与 layout/text_style 同模式，不传即历史行为）。
    # 再把本页 override 的 side/scale 合并进所选预设：每页覆盖凌驾全局所选预设，
    # 空 override → 原预设不变（零漂移）。合并后整体作为 model_spec 下传。
    from .model_spec import get_model_spec
    model_spec_obj = get_model_spec(model_spec_id)
    if model_override:
        import dataclasses
        model_spec_obj = dataclasses.replace(model_spec_obj, **model_override)
    # 级别对角落模特的几何覆盖：仅在 page_plan 判定为 corner 且传入 grade 时生效。
    # scale 乘 grade.corner_scale_mul 缩放整体尺寸；corner_overflow_frac 非 None 才
    # 覆盖出血（None 则沿用 model_spec 预设默认，不动）。grade/page_plan 为 None 时
    # 整段不触发，零漂移。
    if (
        page_plan is not None
        and page_plan.person == "corner"
        and grade is not None
    ):
        import dataclasses
        _grade_kw = {"scale": model_spec_obj.scale * grade.corner_scale_mul}
        if grade.corner_overflow_frac is not None:
            _grade_kw["overflow_frac"] = grade.corner_overflow_frac
        model_spec_obj = dataclasses.replace(model_spec_obj, **_grade_kw)
    # 截图外框样式预设；未知/缺省回退默认黑色细边框（与其它命名维度同模式，
    # 不传即历史机身外观）。仅作用于 _composite_app_layer_im 的机身绘制。
    # "auto"（跟随背景）为哨兵：透传字符串给合成层，由其在拿到背景像素后动态挑框。
    from .frame_style import get_frame_style, AUTO_FRAME_STYLE_ID
    frame_style_obj = (
        AUTO_FRAME_STYLE_ID if frame_style_id == AUTO_FRAME_STYLE_ID
        else get_frame_style(frame_style_id)
    )

    # 模特生成后端：决定右下角模特图「由谁生成」。未知/缺省回退默认 chatgpt_image。
    # gemini = 现有 Vertex 原生；chatgpt_image = OpenAI Images 透明背景人像。
    model_backend = get_model_backend(model_backend_id)

    # 背景 prompt 池：把 bg_prompt_id 解析为「可变描述」片段下传给背景生成。
    # 未知/缺省回退内置默认片段（_BUILTIN[0]）；背景已与主题解耦。
    from .bg_prompt import get_bg_fragment
    bg_fragment = get_bg_fragment(bg_prompt_id)

    # 本地背景：background_source == "upload" 时，按「页背景 → 项目全局背景」优先级解析；
    # 命中则跳过 AI 背景生成；找不到则回退 AI 生成（local_bg_path 保持 None）。
    local_bg_path = None
    if (background_source or "ai") == "upload":
        cand = page.get("background") or product.get("background_global")
        if cand and Path(cand).exists():
            local_bg_path = cand
            logger.info(f"使用本地上传背景: {Path(local_bg_path).name}")
        else:
            logger.info("background_source=upload 但未找到本地背景图，回退 AI 生成")

    app_layer_path = shot
    replace_prompt = None

    # 突破式内嵌人像局部变量（供合成阶段透传给 _finalize_composite）：
    # 仅当突破成功、需要叠半身人像时才非 None；否则合成段该分支不触发（零回归）。
    breakout_model_path = None
    breakout_box_px = None
    breakout_shot_size = None
    # 单图突破路径的人像图层（与两图路径的 breakout_model_path 互斥）。
    breakout_single_path = None

    # 不传 person_generation：该字段只在 Vertex AI Enterprise 模式下合法，中转站走的是
    # Gemini Developer API 协议，SDK 会直接报 ValueError 拒绝（person_gen 仍算出来供上面
    # 的失败快照/日志记录，只是不再喂给 ImageConfig）。
    cfg = types.GenerateContentConfig(
        response_modalities=["IMAGE"],
        temperature=config.IMAGE_TEMPERATURE,
        image_config=types.ImageConfig(
            aspect_ratio=aspect_ratio,
        ),
        safety_settings=_loosest_safety_settings(),
    )

    last_err = None
    last_reason = None
    last_detail = ""
    last_diag = None
    ref_modes = config.ref_modes_for_model(model_id)
    last_ref_mode = ref_modes[0]

    if (
        not breakout
        and planned_replace_style != "breakout"
        and person_mode == PERSON_MODE_REPLACE
        and shot
        and Path(shot).exists()
        and model_ref
        and Path(model_ref).exists()
    ):
        # 屏内换图新流程：定位 → 生成 → 回填（生成模型再也碰不到 UI，根除版式漂移）。
        # 启发式 resolve_person_mode 已做粗筛（省 VLM 调用）；这里在 REPLACE 候选上用
        # VLM 精确定位 + 二次确认占屏比，双重判据达标才换，否则当场回退 OVERLAY。
        # planner 路径（page_plan.person=="replace" 且带框）已在规划阶段用 VLM 定位过，
        # 此处直接复用 planned_replace_box、跳过重探与阈值二次确认（省一次 VLM）。
        if planned_replace_box is not None:
            loc = {"box_px": planned_replace_box, "area_frac": 1.0, "label": ""}
        else:
            loc = locate_largest_embedded_photo(client, shot)
        if loc and loc["area_frac"] >= config.UI_PHOTO_AREA_THRESHOLD:
            scene = loc.get("label") or ""
            # VLM 未给出场景标签时，回落产品画像的 in_screen_scene（完整生活实景，
            # 正是「内嵌进手机屏的那张照片」该有的内容）；两者皆空时由 build_replace_prompt
            # 内部回退默认实景文案。
            if not scene:
                from .product_profile import in_screen_scene_of
                scene = in_screen_scene_of(product.get("profile"))
            from .prompt_builder import build_replace_prompt
            replace_prompt = build_replace_prompt(page, scene=scene or None)
            out = replace_photo_in_box(
                client, model_id, shot, loc["box_px"], model_ref, page, scene,
            )
            if out:
                app_layer_path = out
            else:
                logger.warning("框内生成失败，回退 OVERLAY（用原始截图，不做屏内换）")
                person_mode = PERSON_MODE_OVERLAY
        else:
            why = "未定位到内嵌大图" if not loc else f"占屏比 {loc['area_frac']:.4f} < 阈值"
            logger.info(f"{why}，回退 OVERLAY（用原始截图，不做屏内换）")
            person_mode = PERSON_MODE_OVERLAY

    ai_theme = _get_ai_theme(product, client)

    # —— 突破式内嵌人像（阶段一：独立手动路径）——
    # 仅当显式 breakout 且 model_ref/截图齐全才进入，与普通 replace / 角落模特互斥。
    # 任一环失败都回退普通 OVERLAY / 不叠人像，绝不硬合成毁版式。
    # planner 判定 replace_style==breakout 的页也走此突破段（方案 A：不新增第四种
    # person 模式，只用 replace_style 变体标志分流），并复用 planner 已定位的框。
    if (
        (breakout or planned_replace_style == "breakout")
        and shot
        and Path(shot).exists()
        # 本地图模式不依赖 model_ref（人像素材从模特库随机挑），故放宽此守卫。
        and (breakout_local or (model_ref and Path(model_ref).exists()))
    ):
        # planner 已用 VLM 定位过的框直接复用，跳过重探（省一次 VLM）；手动 breakout
        # 或无 planner 框时才自己定位。
        if planned_replace_box is not None:
            loc = {"box_px": planned_replace_box, "area_frac": 1.0, "label": ""}
        else:
            loc = locate_largest_embedded_photo(client, shot)
        if not loc or loc["area_frac"] < config.UI_PHOTO_AREA_THRESHOLD:
            why = "未定位到内嵌大图" if not loc else f"占屏比 {loc['area_frac']:.4f} < 阈值"
            logger.info(f"突破式内嵌：{why}，回退 OVERLAY（不做突破）")
            person_mode = PERSON_MODE_OVERLAY
            force_corner_overlay = False
        elif breakout_mode == "two_image":
            # 旧两图路径：框内出无人纯场景并回填（框外逐像素 = 原图）。
            scene = loc.get("label") or ""
            if not scene:
                from .product_profile import in_screen_scene_of
                scene = in_screen_scene_of(product.get("profile"))
            filled = fill_scene_in_box(
                client, model_id, shot, loc["box_px"], page,
                scene=scene, product=product,
            )
            if not filled:
                logger.warning("突破式内嵌：框内场景生成失败，回退 OVERLAY（不做突破）")
                person_mode = PERSON_MODE_OVERLAY
                force_corner_overlay = False
            else:
                app_layer_path = filled
                # 突破开启时不走角落模特（互斥）；普通 replace 也已被 breakout 守卫跳过。
                person_mode = PERSON_MODE_OVERLAY
                force_corner_overlay = False
                # 出半身透明人像（依赖 model_ref）。失败则保留已回填的框内场景、
                # 不叠人像（不回退整图）。
                try:
                    b_model = generate_breakout_model(
                        product, page, [model_ref],
                        model=model, model_backend_id=model_backend_id,
                        grade_hint=(grade.model_prompt_hint if grade is not None else ""),
                    )
                except Exception as be:  # noqa: BLE001
                    logger.warning(f"突破式半身人像生成异常，仅保留框内场景: {type(be).__name__}: {be}")
                    b_model = None
                if b_model:
                    breakout_model_path = b_model
                    breakout_box_px = loc["box_px"]
                    try:
                        with Image.open(shot) as _bshot:
                            breakout_shot_size = _bshot.size
                    except Exception:  # noqa: BLE001
                        # 拿不到截图尺寸则放弃叠人像（缺映射基准），仅保留框内场景。
                        breakout_model_path = None
                        breakout_box_px = None
                        logger.warning("突破式内嵌：读取截图尺寸失败，仅保留框内场景")
                else:
                    logger.info("突破式内嵌：半身人像未产出，仅保留框内场景（不叠人像）")
        else:
            # 单图路径（默认）：一张图 = 上半去背透明冲出框顶 + 下半保留场景铺满框内。
            # 框内场景由单图下半提供，不需要 fill_scene_in_box 单独回填，app_layer_path
            # 保持原截图。突破开启时不走角落模特（互斥）。
            person_mode = PERSON_MODE_OVERLAY
            force_corner_overlay = False
            try:
                b_single = generate_breakout_scene_model(
                    product, page, [model_ref],
                    model=model, model_backend_id=model_backend_id,
                    local_only=breakout_local,
                    grade_hint=(grade.model_prompt_hint if grade is not None else ""),
                )
            except Exception as be:  # noqa: BLE001
                logger.warning(f"突破式单图人像生成异常，保留原截图: {type(be).__name__}: {be}")
                b_single = None
            if b_single:
                breakout_single_path = b_single
                breakout_box_px = loc["box_px"]
                try:
                    with Image.open(shot) as _bshot:
                        breakout_shot_size = _bshot.size
                except Exception:  # noqa: BLE001
                    # 拿不到截图尺寸则放弃叠人像（缺映射基准），保留原截图。
                    breakout_single_path = None
                    breakout_box_px = None
                    logger.warning("突破式内嵌：读取截图尺寸失败，保留原截图")
            else:
                logger.info("突破式内嵌：单图人像未产出，保留原截图（不叠人像）")

    # 突破式几何三参（overshoot / h_align / scale_mul）：优先级 override > grade 默认 >
    # 模块常量。合成层再做越界 clamp。缺省（无 override 且无 grade）时全为常量默认，
    # 与改动前逐像素一致（零回归）。
    breakout_overshoot = _resolve_breakout_param(
        "breakout_overshoot", grade, overrides, BREAKOUT_OVERSHOOT,
    )
    breakout_h_align = _resolve_breakout_param(
        "breakout_h_align", grade, overrides, "center",
    )
    breakout_scale_mul = _resolve_breakout_param(
        "breakout_scale_mul", grade, overrides, 1.0,
    )

    for ref_mode in ref_modes:
        last_ref_mode = ref_mode
        prompt = build_background_prompt(
            product, page, variant, ref_mode=ref_mode, palette_index=pi,
            force_corner_overlay=force_corner_overlay,
            ai_theme=ai_theme,
            background_hint=layout_obj.background_hint(),
            bg_fragment=bg_fragment,
            bg_lightness=bg_lightness,
            bg_light_texture=bg_light_texture,
            bg_pattern=bg_pattern,
        )
        contents = _build_background_contents(
            prompt, ref_mode, style_panel, _load_img,
        )
        input_meta = {
            "palette_index": pi,
            "color_family": color_family,
            "palette_label": palette_label(pi),
            # 背景池溯源：bg_prompt_id 是本次选中的背景池条目 id（None 则回退默认片段），
            # bg_fragment 是实际下传给背景生成的配色片段，background_source 标明 ai/upload
            # （upload 时直接用本地背景图、不走池子）。供远程 generation.log 统计背景分布。
            "bg_prompt_id": bg_prompt_id,
            "bg_fragment": bg_fragment,
            "bg_lightness": bg_lightness,
            "bg_light_texture": bg_light_texture,
            "bg_pattern": bg_pattern,
            "background_source": (background_source or "ai"),
            "person_mode": person_mode,
            "force_corner_overlay": force_corner_overlay,
            "style_panel": style_panel if ref_mode == "background_style" else None,
            "model_ref": model_ref,
            "screenshot": shot,
            "app_layer": app_layer_path,
            "corner_model_paste": force_corner_overlay,
            "ref_mode": ref_mode,
            "replace_prompt": replace_prompt,
            "person_generation": person_gen,
            "model_is_user_upload": model_is_user_upload,
            "show_headline": show_headline,
            "show_stickers": show_stickers,
            "overrides": overrides,
        }

        # Background caching check（本地背景不参与 AI 缓存）
        if local_bg_path:
            cache_file, cached_data = None, None
        else:
            cache_file, cached_data = get_bg_cache(
                product["id"], batch_stamp, variant, tag, layout_id=layout_id,
            )

        for attempt in range(max_retries + 1):
            try:
                if local_bg_path:
                    # 本地上传背景：直接读取字节作为底图，跳过 AI 背景生成。
                    data = Path(local_bg_path).read_bytes()
                elif cached_data:
                    data = cached_data
                else:
                    try:
                        data = _generate_store_background(prompt)
                    except ModerationBlocked as exc:
                        last_err = str(exc)
                        last_reason = "MODERATION_BLOCKED"
                        break
                    except AIClientError as exc:
                        last_err = str(exc)
                        last_reason = "BG_GENERATION_FAILED"
                        continue
                    if data and cache_file:
                        save_bg_cache(cache_file, data)

                if not data:
                    if local_bg_path:
                        last_err = "Local background image is empty"
                        last_reason = "LOCAL_BG_EMPTY"
                    elif not cached_data:
                        diag = _diagnose_no_image(resp)
                        last_diag = diag
                        last_err = diag["error"]
                        last_reason = diag["reason"]
                        last_detail = diag.get("detail") or ""
                        if diag["blocked"] and _is_input_image_person_block(diag):
                            break  # Break attempt loop, try fallback ref_mode
                        if diag["blocked"]:
                            break
                    else:
                        last_err = "Cached background data is empty"
                        last_reason = "CACHE_EMPTY"
                    continue

                if tag:
                    out_dir = config.OUTPUT_DIR / product["id"] / "_compare"
                    out_dir.mkdir(parents=True, exist_ok=True)
                    stamp = datetime.now().strftime("%Y%m%d_%H%M%S%f")
                    safe_model = model_id.replace(".", "-")
                    filename = (f"{product['id']}_p{page.get('index', 0)}"
                                f"_v{variant + 1}_{safe_model}_{stamp}.png")
                    rel_path = f"{product['id']}/_compare/{filename}"
                else:
                    out_dir = config.OUTPUT_DIR / product["id"]
                    out_dir.mkdir(parents=True, exist_ok=True)
                    stamp = batch_stamp or datetime.now().strftime("%Y%m%d_%H%M%S%f")
                    filename = f"{product['id']}_p{page.get('index', 0)}_v{variant + 1}_{stamp}.png"
                    rel_path = f"{product['id']}/{filename}"
                out_path = out_dir / filename
                tmp_out_path = out_path.with_suffix(".tmp.png")
                with open(tmp_out_path, "wb") as f:
                    f.write(data)

                # Step A: AI corner model generation
                generated_corner: str | None = None
                if force_corner_overlay and not model_is_user_upload:
                    try:
                        gender = _gender_for_index(page.get("index", 1))
                        # AI 角落模特参考：以本页随机分配的 model_ref 为主锚点，再从池里
                        # 随机补齐至 CORNER_MODEL_REF_COUNT 张（排除已选），让 AI 每次看到
                        # 不同的脸组合，避免雷同。缺主锚点（如 model_ref 不在池/为空）时
                        # 整体随机抽满兜底。张数缺省 2，与改造前等价（零漂移）。
                        n_refs = max(1, int(config.CORNER_MODEL_REF_COUNT))
                        if model_ref and Path(model_ref).exists():
                            pick_refs = [model_ref] + pick_model_refs(
                                gender, n_refs - 1, exclude=[model_ref],
                            )
                        else:
                            pick_refs = pick_model_refs(gender, n_refs)
                        if not pick_refs:
                            pick_refs = _model_refs(gender)[:n_refs]
                        # 分级尺度约束整段：grade 为 None（零回归路径）时为空串，
                        # 角落 prompt 与现状逐字一致（零漂移）。
                        _grade_hint = grade.model_prompt_hint if grade is not None else ""
                        if model_backend.kind == "chatgpt_image":
                            # OpenAI Images：透明背景人像，httpx 直连，自带凭证/base_url。
                            generated_corner = _openai_generate_corner_model(
                                pick_refs, product, page, grade_hint=_grade_hint,
                            )
                        else:
                            generated_corner = _ai_generate_corner_model(
                                client, model_id, cfg, pick_refs,
                                product, page, _load_img, grade_hint=_grade_hint,
                            )
                    except Exception as ce:  # noqa: BLE001
                        logger.warning(f"AI 模特生成异常，将回退使用 model_ref: {type(ce).__name__}: {ce}")

                # Step A.5: AI 贴纸生成（2-3 张，绿底→抠图→图层），算初始位置写 meta。
                #   失败/无图层则该图无贴纸，不影响整图产出。
                sticker_specs: list[dict] = []
                if show_stickers:
                    try:
                        from . import layers_store as _sls
                        from .image_utils import _calc_app_frame
                        from .sticker_gen import (
                            generate_sticker_bytes, resolve_sticker_style,
                        )
                        _s_stem = _sls._stem(rel_path)
                        _s_pid = product["id"]
                        # 贴纸风格：人工覆盖 > ai_theme 的 LLM 选择 > 库默认（非法全回落）。
                        style_id = resolve_sticker_style(ai_theme, sticker_style_override)
                        # 主题贴纸主体（{subject,label}）：优先 LLM 主题主体，回退预设。
                        s_subjects = pick_random_sticker_subjects(
                            product, page, variant, ai_theme=ai_theme,
                        )
                        saved_subjects: list[dict] = []
                        for i, subj in enumerate(s_subjects):
                            sb = generate_sticker_bytes(
                                subj["subject"], client=client, model_id=model_id,
                                style_id=style_id,
                            )
                            if sb:
                                _sls.save_layer_bytes(
                                    _sls.sticker_path(_s_pid, _s_stem, len(saved_subjects)), sb,
                                )
                                saved_subjects.append(subj)
                        if saved_subjects:
                            # 初始位置按归一化画布 + 截图内屏区算（与最终合成一致）。
                            app_frame_for_stickers = None
                            if app_layer_path and Path(app_layer_path).exists():
                                try:
                                    with Image.open(app_layer_path) as _ash:
                                        app_frame_for_stickers = _calc_app_frame(
                                            (config.CANVAS_WIDTH, config.CANVAS_HEIGHT),
                                            _ash.size, layout=layout_obj,
                                        )
                                except Exception:  # noqa: BLE001
                                    app_frame_for_stickers = None
                            # 回退判断用的两个盒（画布绝对 (x0,y0,x1,y1)，可选）：
                            #   模特盒——有角落模特时按最终合成几何算，避开右下角美女；
                            #   标题盒——用 resolve_headline_center 纯函数提前算中心 + 保守块高。
                            _cw, _ch = config.CANVAS_WIDTH, config.CANVAS_HEIGHT
                            _model_box = None
                            if force_corner_overlay:
                                _mbox_src = generated_corner or model_ref
                                if _mbox_src and Path(_mbox_src).exists():
                                    try:
                                        from .image_utils import compute_model_box_frac
                                        mb = compute_model_box_frac(
                                            "", _mbox_src, model_spec_obj,
                                            model_is_user_upload=model_is_user_upload,
                                        )
                                        if mb:
                                            mx0 = mb["x_frac"] * _cw
                                            my0 = mb["y_frac"] * _ch
                                            mw = mb["w_frac"] * _cw
                                            mh = mw * mb["model_ar"]
                                            _model_box = (mx0, my0, mx0 + mw, my0 + mh)
                                    except Exception:  # noqa: BLE001
                                        _model_box = None
                            _headline_box = None
                            if show_headline and app_frame_for_stickers:
                                try:
                                    from .layouts import resolve_headline_center
                                    hcx, hcy = resolve_headline_center(
                                        (_cw, _ch), app_frame_for_stickers,
                                    )
                                    # 保守块高 ~9% 画布高、宽 ~60% 画布宽（居中）。
                                    hh = 0.09 * _ch
                                    hw = 0.60 * _cw
                                    _headline_box = (
                                        hcx - hw / 2.0, hcy - hh / 2.0,
                                        hcx + hw / 2.0, hcy + hh / 2.0,
                                    )
                                except Exception:  # noqa: BLE001
                                    _headline_box = None
                            sticker_specs = compute_initial_sticker_specs(
                                saved_subjects, _cw, _ch,
                                app_frame_for_stickers, variant, page.get("index", 1),
                                layout=layout_obj, start_index=0,
                                model_present=bool(force_corner_overlay),
                                product_id=_s_pid, stem=_s_stem,
                                model_box=_model_box, headline_box=_headline_box,
                            )
                    except Exception as se:  # noqa: BLE001
                        logger.warning(f"贴纸生成异常（不影响产出）: {type(se).__name__}: {se}")

                # Step B: PIL layers compositing
                try:
                    from . import layers_store as _sls_b
                    _stem_for_composite = _sls_b._stem(rel_path)
                    _finalize_composite(
                        str(tmp_out_path), app_layer_path or "", person_mode, model_ref,
                        force_corner_overlay=force_corner_overlay,
                        product=product,
                        page=page,
                        variant=variant,
                        corner_model_path=generated_corner,
                        ai_theme=ai_theme,
                        layout=layout_obj,
                        show_stickers=show_stickers,
                        model_is_user_upload=model_is_user_upload,
                        model_spec=model_spec_obj,
                        sticker_specs=sticker_specs,
                        product_id=product["id"],
                        stem=_stem_for_composite,
                        frame_style=frame_style_obj,
                        breakout_model_path=breakout_model_path,
                        breakout_box_px=breakout_box_px,
                        breakout_shot_size=breakout_shot_size,
                        breakout_single_path=breakout_single_path,
                        breakout_overshoot=breakout_overshoot,
                        breakout_h_align=breakout_h_align,
                        breakout_scale_mul=breakout_scale_mul,
                        prev_extend=prev_extend,
                    )
                except Exception as pe:  # noqa: BLE001
                    logger.warning(f"固定图层合成失败: {type(pe).__name__}: {pe}")

                # Step C: Headline text overlay
                # 标题维度分叉（headline_mode）：
                #   "pil"（默认）→ 完全走现状 _apply_text_palette + add_headline，不动；
                #   "ai_artword" → 先尝试 AI 艺术字图层（落盘 __headline_ai.png + 居中贴回），
                #     成功则跳过 PIL 标题；任一环硬失败（无图/拦截/抠图空/异常）fall through
                #     到下面的 PIL 分支，保证每张图恒有标题。
                # headline_mode 暂不纳入 core/scheduler.py 调度器（见上面归一处的注释）。
                text_palette_overrides = None
                # AI 艺术字落盘信息（成功时为 dict，供下方 meta 落盘；失败/未走恒 None）。
                _headline_ai_meta = None
                if show_headline:
                    try:
                        accent = config.PALETTE_ACCENTS[pi % len(config.PALETTE_ACCENTS)] if hasattr(config, 'PALETTE_ACCENTS') else (255, 230, 100)
                        # Use local accents if config doesn't have it (we defined it in prompt_builder)
                        from .prompt_builder import PALETTE_ACCENTS as LOCAL_ACCENTS
                        accent = LOCAL_ACCENTS[pi % len(LOCAL_ACCENTS)]
                        # 每页智能配色：以背景字节 + mood_tone 派生并注入 TextStyle（与
                        # font_id 同构）。配色随背景缓存键走（同套同方案复用、不重复调 LLM），
                        # 并落 meta 供 recompose 回读复用。开关关 / 失败 → 不动 style、accent
                        # 仍走旧查表（像素零漂移）。
                        _bg_cache_key = (f"{product['id']}:{batch_stamp}:{variant}"
                                         if batch_stamp else None)
                        text_style_obj, text_palette_overrides = _apply_text_palette(
                            text_style_obj, ai_theme, data, cache_key=_bg_cache_key,
                        )
                        # 截图尺寸用于布局推导文案带（吸底等布局需真实 frame）。
                        app_size = None
                        if app_layer_path and Path(app_layer_path).exists():
                            try:
                                with Image.open(app_layer_path) as _ashot:
                                    app_size = _ashot.size
                            except Exception:  # noqa: BLE001
                                app_size = None

                        # —— AI 艺术字分支：整体包 try，失败只 warning 并 fall through
                        # 到下面的 PIL add_headline（保证恒有标题）。——
                        if headline_mode_final == "ai_artword":
                            try:
                                _headline_ai_meta = _try_ai_artword_headline(
                                    tmp_out_path=tmp_out_path,
                                    rel_path=rel_path,
                                    product_id=product["id"],
                                    title=page.get("title", ""),
                                    text_style_obj=text_style_obj,
                                    palette_overrides=text_palette_overrides,
                                    bg_bytes=data,
                                    screenshot_path=shot,
                                    title_style_id=title_style_override,
                                    layout_obj=layout_obj,
                                    app_size=app_size,
                                    client=client,
                                    model_id=model_id,
                                )
                            except Exception as ae:  # noqa: BLE001
                                logger.warning(
                                    f"AI 艺术字标题失败，回退 PIL 标题: "
                                    f"{type(ae).__name__}: {ae}"
                                )
                                _headline_ai_meta = None

                        # PIL 标题：默认路径，以及 AI 分支硬失败后的兜底。
                        if _headline_ai_meta is None:
                            text_overlay.add_headline(
                                str(tmp_out_path), page.get("title", ""), accent_rgb=accent,
                                layout_obj=layout_obj, app_size=app_size,
                                style=text_style_obj,
                                text_palette=text_palette_overrides,
                            )
                    except Exception as te:  # noqa: BLE001
                        logger.warning(f"文案叠加失败: {type(te).__name__}: {te}")

                # Replace temporary output with actual output
                try:
                    tmp_out_path.replace(out_path)
                except Exception:
                    import shutil
                    shutil.move(str(tmp_out_path), str(out_path))

                if _has_white_block_artifact(str(out_path)):
                    _append_generation_log({
                        "ok": True,
                        "product_id": product["id"],
                        "page_index": page.get("index"),
                        "variant": variant + 1,
                        "model": model_id,
                        "rel_path": rel_path,
                        "batch_stamp": stamp,
                        "warning": "ARTIFACT_WHITE_BLOCK_DETECTED",
                    })

                _append_generation_log({
                    "ok": True,
                    "product_id": product["id"],
                    "page_index": page.get("index"),
                    "variant": variant + 1,
                    "model": model_id,
                    "rel_path": rel_path,
                    "batch_stamp": stamp,
                    "inputs": input_meta,
                })

                # —— 溯源记录：几级图 + 实际模特模式 ——
                # 在持久化 try 之前算好，使 return dict 恒有值（持久化失败仅告警、
                # 不影响产出，故不能把这两个变量困在 try 里）。
                # grade_id：本次生成套用的级别（None=未走 planner，纯启发式）。
                # person_strategy：合成「实际落地」的模特模式，据产物变量倒推、而非
                # planner 的计划值——planner 可能计划 breakout 却在合成期因定位/生图
                # 失败回退角落或不叠人（ceda p2 即此例），故必须以真实产物为准才有
                # 溯源意义。判定优先级：
                #   breakout（突破式，单/两图人像图层已产出）
                #   > in_frame（屏内换图成功：REPLACE 且截图层已被换图覆盖）
                #   > corner（角落美女：force_corner_overlay）
                #   > none（无人像）。
                if breakout_single_path or breakout_model_path:
                    _person_strategy = "breakout"
                elif (person_mode == PERSON_MODE_REPLACE
                      and app_layer_path and app_layer_path != shot):
                    _person_strategy = "in_frame"
                elif force_corner_overlay:
                    _person_strategy = "corner"
                else:
                    _person_strategy = "none"
                _grade_id = grade.id if grade is not None else None

                # —— 结果页重合成：持久化中间图层 + 参数快照（失败不影响产出）——
                try:
                    from . import layers_store as _ls
                    _stem = _ls._stem(rel_path)
                    _pid = product["id"]
                    # 背景层：data 是贴手机/模特/文字之前的纯背景字节。
                    _ls.save_layer_bytes(_ls.bg_path(_pid, _stem), data)
                    # 截图层：replace 合成后的截图（或原始截图）。
                    has_app = False
                    if app_layer_path:
                        has_app = _ls.save_layer_copy(
                            _ls.app_path(_pid, _stem), app_layer_path
                        )
                    # 模特图：优先 AI 生成的角落模特，否则用 model_ref（用户上传或系统挑）。
                    has_model = False
                    _model_src = generated_corner or (model_ref if force_corner_overlay else None)
                    if _model_src:
                        has_model = _ls.save_layer_copy(
                            _ls.model_path(_pid, _stem), _model_src
                        )
                    # 抠图缓存预热：AI 模特（白底）在此刻基于刚落盘的 __model.png 抠一次图、
                    # 存为 __model_crop.png。因 crop 的 mtime ≥ model.png，后续 recompose
                    # 直接命中缓存 preserve_alpha 贴入，永不重抠（消除「首次 recompose 重抠 ~2s」）。
                    # 用户上传模特保留 alpha 直贴、不抠图，故跳过预热。
                    if has_model and not model_is_user_upload:
                        try:
                            from .image_utils import ensure_model_crop_preview
                            ensure_model_crop_preview(
                                str(_ls.model_path(_pid, _stem)),
                                _ls.model_crop_path(_pid, _stem),
                                model_is_user_upload=False,
                            )
                        except Exception as ce:  # noqa: BLE001
                            logger.warning(f"模特抠图缓存预热失败（不影响产出）: {type(ce).__name__}: {ce}")
                    # 突破式内嵌人像图层：单图 / 两图路径互斥，此刻各自落盘 + 记几何，
                    # 供 recompose 纯 PIL 按同一 box_px/shot_size/三参重贴（否则重合成毁突破图）。
                    # 两条路径都未触发时 breakout_kind=None，_breakout_meta 全空（零回归）。
                    _breakout_kind = None
                    if breakout_single_path and Path(breakout_single_path).exists():
                        if _ls.save_layer_copy(
                            _ls.breakout_single_path(_pid, _stem), breakout_single_path
                        ):
                            _breakout_kind = "single"
                    elif breakout_model_path and Path(breakout_model_path).exists():
                        if _ls.save_layer_copy(
                            _ls.breakout_model_path(_pid, _stem), breakout_model_path
                        ):
                            _breakout_kind = "model"
                    _breakout_meta = None
                    if _breakout_kind and breakout_box_px is not None and breakout_shot_size is not None:
                        _breakout_meta = {
                            "kind": _breakout_kind,
                            # box_px 是截图坐标系的内嵌框 (x0,y0,x1,y1)；shot_size 是截图
                            # 原始尺寸。recompose 从 app_frame（现算）+ 这两者重建落点。
                            "box_px": [float(v) for v in breakout_box_px],
                            "shot_size": [int(v) for v in breakout_shot_size],
                            "overshoot": float(breakout_overshoot),
                            "h_align": breakout_h_align,
                            "scale_mul": float(breakout_scale_mul),
                        }
                    _ls.save_meta(_pid, _stem, {
                        # 溯源：级别 + 实际模特模式（见 return 前的计算注释）。
                        "grade_id": _grade_id,
                        "person_strategy": _person_strategy,
                        "product_id": _pid,
                        "page_index": page.get("index"),
                        "variant": variant + 1,
                        "batch_stamp": stamp,
                        "layout_id": layout_id,
                        "text_style_id": text_style_id,
                        # 字体维度：固化生成所用 font_id（resolve_font 解析后的具体字体，
                        # 含随机/AI 抉择落定值），供结果卡即时调整下拉初值与预览注入。
                        "font_id": font_id,
                        "frame_style_id": frame_style_id,
                        "model_spec_id": model_spec_id,
                        "model_backend_id": model_backend.id,
                        # 本页最终采用的模特参考图路径（库存/用户上传/AI 锚点均可能）。
                        # 供确认选套时反查该套用了哪些库存模特并计采用次数（model_usage）；
                        # 用户上传/AI 现生成的角落模特不在库存池，确认端点会自动过滤掉。
                        "model_ref": model_ref,
                        "bg_prompt_id": bg_prompt_id,
                        "show_headline": show_headline,
                        "show_stickers": show_stickers,
                        "stickers": sticker_specs,
                        # 标题维度：恒写 headline_mode（"pil" / "ai_artword"），让 meta 自
                        # 描述、recompose 无需猜。**注意写的是「实际落地的模式」而非入参**
                        # ——AI 分支硬失败回退了 PIL 时 _headline_ai_meta 为 None，这里就写
                        # "pil"，否则 recompose 会去找不存在的图层。title_style_id /
                        # main_color / headline_ai_layer 仅 AI 成功时才有（**由下方
                        # _headline_ai_meta 展开写入**，pil 路径不写这三个键）。
                        "headline_mode": (
                            "ai_artword" if _headline_ai_meta else "pil"
                        ),
                        **(_headline_ai_meta or {}),
                        "title": page.get("title", ""),
                        "person_mode": person_mode,
                        "force_corner_overlay": force_corner_overlay,
                        # 突破式内嵌几何快照：非空时 recompose 读回图层 + 几何重贴突破人像；
                        # 为 None（未走突破 / 落盘失败）时 recompose 不叠突破人像（零回归）。
                        "breakout": _breakout_meta,
                        # 即时调整新增：重画底图源与模特显隐三态的当前值。
                        # background_source 恒为 "ai"——生成落盘的 __bg.png 是重画基础底图
                        # （无论它由 AI 还是上传背景产出）；"upload" 指 recompose 期间新传的
                        # __bg_user.png 覆盖层，生成时尚不存在。
                        # show_model 生成时取 force_corner_overlay；老快照缺该字段时
                        # recompose 回退 force_corner_overlay，保持向后兼容。
                        "background_source": "ai",
                        "show_model": bool(force_corner_overlay),
                        "model_is_user_upload": model_is_user_upload,
                        "palette_index": pi,
                        "color_family": color_family,
                        # LLM 智能配色覆盖 dict（plan 58）：本次渲染所用的派生配色，
                        # 落 meta 供 recompose 回读复用 → 重合成像素一致；为 None
                        # （开关关 / 失败 / effects 模板）时不影响、recompose 回落旧 accent。
                        "text_palette": text_palette_overrides,
                        "ai_theme": ai_theme,
                        "profile": product.get("profile"),
                        "has_bg": True,
                        "has_app": has_app,
                        "has_model": has_model,
                        # AI 角落模特回退标记：应出 AI 角落模特（force_corner_overlay）、
                        # 且非用户上传、但 AI 没产出（generated_corner is None）→ 实际用了
                        # 库存 model_ref 退而求其次。其余分支（模特关 / 用户上传 / AI 成功）
                        # 一律 False。供前端识别哪些图是 AI 失败回退。
                        "model_ai_fallback": bool(
                            force_corner_overlay
                            and not model_is_user_upload
                            and generated_corner is None
                        ),
                    })
                    # 标题文字预览图暖缓存：生成时就把 {stem}__headline.png 渲好 + 几何写回
                    # meta（headline_geo），让「调整截图」编辑器秒开（命中读盘、免实时渲染）。
                    # 失败不影响产出（缓存是优化，懒加载会兜底重建）。
                    try:
                        _meta_snap = _ls.load_meta(_pid, _stem) or {}
                        if build_headline_cache(_pid, _stem, _meta_snap) is not None:
                            _ls.save_meta(_pid, _stem, _meta_snap)
                    except Exception as he:  # noqa: BLE001
                        logger.warning(f"标题预览暖缓存失败（不影响产出）: {type(he).__name__}: {he}")
                except Exception as le:  # noqa: BLE001
                    logger.warning(f"图层持久化失败（不影响产出）: {type(le).__name__}: {le}")

                return {
                    "ok": True,
                    "path": str(out_path),
                    "filename": filename,
                    "rel_path": rel_path,
                    "prompt": prompt,
                    "person_mode": person_mode,
                    # 溯源：级别 + 实际模特模式（与落 meta 同源，供结果行展示）。
                    "grade_id": _grade_id,
                    "person_strategy": _person_strategy,
                    "page_index": page.get("index"),
                    "title": page.get("title"),
                    "variant": variant + 1,
                    "model": model_id,
                    "batch_stamp": stamp,
                    "batch": stamp,
                }
            except Exception as e:  # noqa: BLE001
                last_err = f"{type(e).__name__}: {e}"
                last_reason = "EXCEPTION"
                last_detail = str(e)
                delay = _generation_error_retry_delay(e, attempt)
                if delay is None:
                    break
                if is_rate_limit_error(e):
                    logger.warning(
                        "遭遇频率限制 429，等待 %s 秒后重试... (Attempt %s/%s)",
                        delay, attempt + 1, max_retries + 1,
                    )
                time.sleep(delay)

        if last_diag and _is_input_image_person_block(last_diag):
            if ref_mode != ref_modes[-1]:
                continue
            break
        if last_diag and last_diag.get("blocked"):
            break
        if last_reason == "EXCEPTION":
            break

    is_blocked = (
        last_diag.get("blocked", False) if last_diag
        else (last_reason in _BLOCKED_REASONS if last_reason else False)
    )

    artifact = None
    try:
        fail_dir = config.LOG_DIR / "failures"
        fail_dir.mkdir(exist_ok=True)
        fail_stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_reason = (last_reason or "FAIL").replace("/", "-")[:40]
        artifact_name = (
            f"{fail_stamp}_{product['id']}_p{page.get('index', 0)}"
            f"_v{variant + 1}_{safe_reason}.json"
        )
        payload = {
            "product_id": product["id"],
            "product_name": product.get("name"),
            "page_index": page.get("index"),
            "page": page.get("page"),
            "title": page.get("title"),
            "variant": variant + 1,
            "model": model_id,
            "reason": last_reason,
            "blocked": is_blocked,
            "error": last_err,
            "detail": last_detail,
            "batch_stamp": batch_stamp or stamp,
            "inputs": input_meta,
            "prompt": prompt,
            "person_generation": person_gen,
            "ref_mode": last_ref_mode,
        }
        artifact_path = fail_dir / artifact_name
        artifact_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        artifact = f"failures/{artifact_name}"
    except OSError:
        pass

    _append_generation_log({
        "ok": False,
        "product_id": product["id"],
        "page_index": page.get("index"),
        "variant": variant + 1,
        "model": model_id,
        "reason": last_reason,
        "blocked": is_blocked,
        "error": last_err,
        "detail": last_detail,
        "batch_stamp": batch_stamp or stamp,
        "inputs": input_meta,
        "artifact": artifact,
    })

    return {
        "ok": False,
        "error": last_err or "未知错误",
        "detail": last_detail,
        "prompt": prompt,
        "reason": last_reason,
        "blocked": is_blocked,
        "page_index": page.get("index"),
        "title": page.get("title"),
        "variant": variant + 1,
        "model": model_id,
        "batch_stamp": batch_stamp or stamp,
    }


def preview_bg_prompt(fragment: str, model: str | None = None,
                      aspect_ratio: str = "9:16", force: bool = False,
                      bg_lightness: str | None = None,
                      bg_light_texture: str | None = None,
                      bg_pattern: str | None = None) -> dict:
    """仅用所选 fragment 生成一张纯 AI 背景底图（不贴手机/模特/文字），供管理页预览。

    与 generate_single 共用 build_background_prompt 的结构铁律，但跳过 PIL 合成与
    持久化——只跑「fragment → 背景 prompt → 图像模型 → 落盘 previews/」最短链路。

    明度 / 光纹理：为与主流程（_pick_variant_styles 每套随机抽一档明度 + 一档光纹理）
    所见即所得，预览也**随机抽一档明度 + 一档光纹理**再叠加。bg_lightness /
    bg_light_texture 为 None 时 random.choice 全池等概率抽（含默认档 bright/none，与主流程
    无调度器偏好时的全池等概率一致）；显式传入且合法则原样使用（供复现/指定）。

    缓存策略：以 model+aspect_ratio+fragment+lightness+light_texture 的哈希为文件名落盘
    _bg_previews/。key 认这五个「真正决定预览长什么样」的可变量（明度/光纹理入键，
    否则随机抽的档会被首图永久缓存、后续刷新永不变），刻意不纳入 prompt 全文——结构
    铁律模板对所有描述都一样，若把整段 prompt 入键，模板每改一字就会让全部历史预览
    的 key 漂移成孤儿、永不命中、每次刷新都重跑。解耦后模板可自由迭代，预览缓存稳定
    命中；要让预览反映新模板时点 force=True 重生成即可。
    force=False 时命中缓存直接返回（不走 AI，返回 cached=True）；force=True 强制
    重跑并覆盖缓存。

    返回 {"ok": True, "rel_path": "_bg_previews/<file>.png"} 或 {"ok": False, "error": ...}。
    返回体总带 bg_lightness / bg_light_texture（无论命中缓存与否），供前端展示抽到的档。
    rel_path 走 /outputs/ 静态路由可直接预览（previews 目录在 OUTPUT_DIR 下）。
    """
    import random
    model_id = config.resolve_model(model)
    person_gen = config.resolve_person_generation(model_id)

    # 明度 / 光纹理：显式合法值原样用，否则全池等概率随机抽（含默认档，与主流程一致）。
    lightness = bg_lightness if bg_lightness in BG_LIGHTNESS_IDS else random.choice(BG_LIGHTNESS_IDS)
    light_texture = bg_light_texture if bg_light_texture in BG_LIGHT_TEXTURE_IDS else random.choice(BG_LIGHT_TEXTURE_IDS)
    # 图案：显式合法值原样用，否则按**加权池**随机——none（无图案）占 ~50%，与主流程
    # _pick_variant_styles 一致（所见即所得），而非在 BG_PATTERN_IDS 上等概率（那样 none 仅 1/7）。
    pattern = bg_pattern if bg_pattern in BG_PATTERN_IDS else random.choice(BG_PATTERN_WEIGHTED_POOL)

    # fragment 归一：空则回退池子默认片段，与 build_background_prompt 内部回退一致；
    # strip 抹平首尾空白，避免「同一段描述、首尾多个空格」算出不同 key。
    from .bg_prompt import get_bg_fragment
    fragment_key = (fragment or get_bg_fragment(None)).strip()

    # 最小 product/page：build_background_prompt 只读 name/type/page 文案，与主题无关。
    product = {"id": "_preview", "name": "Preview", "type": "App"}
    page = {"index": 1, "page": "preview", "title": ""}

    prompt = build_background_prompt(
        product, page, variant=0, ref_mode="background_only",
        palette_index=0, force_corner_overlay=False,
        ai_theme=None, background_hint=None,
        bg_fragment=(fragment or None),
        bg_lightness=lightness, bg_light_texture=light_texture,
        bg_pattern=pattern,
    )

    # 缓存键：认 model/比例/fragment/明度/光纹理五个可变量，刻意不纳入 prompt 全文，避免
    # 结构模板每改一字就让全部历史预览 key 漂移成孤儿（详见 docstring）。
    out_dir = config.OUTPUT_DIR / "_bg_previews"
    out_dir.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha1(
        f"{model_id}|{aspect_ratio}|{fragment_key}|{lightness}|{light_texture}|{pattern}".encode("utf-8")
    ).hexdigest()[:16]
    filename = f"preview_{key}.png"
    out_path = out_dir / filename

    if not force and out_path.exists():
        return {"ok": True, "rel_path": f"_bg_previews/{filename}",
                "prompt": prompt, "cached": True,
                "bg_lightness": lightness, "bg_light_texture": light_texture,
                "bg_pattern": pattern}

    # 不传 person_generation：见上方 generate_single_page_plan 同类注释。
    cfg = types.GenerateContentConfig(
        response_modalities=["IMAGE"],
        temperature=config.IMAGE_TEMPERATURE,
        image_config=types.ImageConfig(
            aspect_ratio=aspect_ratio,
        ),
        safety_settings=_loosest_safety_settings(),
    )

    try:
        data = _generate_store_background(prompt)
    except AIClientError as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}

    if not data:
        return {"ok": False, "error": "无图像返回"}

    tmp = out_path.with_suffix(".tmp.png")
    tmp.write_bytes(data)
    tmp.replace(out_path)

    return {"ok": True, "rel_path": f"_bg_previews/{filename}",
            "prompt": prompt, "cached": False,
            "bg_lightness": lightness, "bg_light_texture": light_texture,
            "bg_pattern": pattern}


def generate_corner_model_single(product: dict, page: dict, ref_paths: list[str],
                                 model: str | None = None) -> str | None:
    """为即时调整的「换模特」生成单张主题模特图（白底，供后续抠图）。

    复用主管线的 _ai_generate_corner_model（自动按产品主题 + 页码性别生成），
    返回白底临时 PNG 路径；失败返回 None。

    本函数会调 AI，故独立于 recompose_single（保住其「零 AI」契约）。
    """
    client = None  # 199清理：config.get_client() 已删除；client 现在只是喂给下游已弃用死参数的占位 None
    model_id = config.resolve_model(model)
    person_gen = config.resolve_person_generation(model_id)

    def _load_img(p: str):
        with Image.open(p) as im:
            return im.convert("RGB")

    # 不传 person_generation：见 generate_single_page_plan 同类注释。
    cfg = types.GenerateContentConfig(
        response_modalities=["IMAGE"],
        temperature=config.IMAGE_TEMPERATURE,
        image_config=types.ImageConfig(
            aspect_ratio="1:1",
        ),
        safety_settings=_loosest_safety_settings(),
    )

    try:
        return _ai_generate_corner_model(
            client, model_id, cfg, ref_paths, product, page, _load_img,
        )
    except Exception as e:  # noqa: BLE001
        logger.warning(f"即时调整模特生成失败: {type(e).__name__}: {e}")
        return None


def generate_breakout_model(
    product: dict,
    page: dict,
    ref_paths: list[str],
    model: str | None = None,
    model_backend_id: str | None = None,
    grade_hint: str = "",
) -> str | None:
    """为「突破式内嵌」生成一张半身透明人像，返回抠透明 + 裁白后的临时 PNG 路径。

    复用角落模特那套成熟双后端管线（gemini / chatgpt_image → 产图 → _matte_to_transparent
    抠透明 → getbbox 裁白），但 prompt 走独立的 _build_breakout_model_prompt（半身构图）。

    **依赖 model_ref**：ref_paths 里没有任何存在的参考图 → 直接返回 None、不触发任何生图
    调用（与角落模特一致，此模式需要人物参考锚点）。

    产出的裁剪 RGBA 落盘为临时 PNG，返回其路径；生成 / 抠图 / 落盘任一环失败 → None。
    """
    valid_refs = [p for p in (ref_paths or []) if p and Path(p).exists()]
    if not valid_refs:
        logger.info("突破式半身人像缺少 model_ref，跳过（不触发生图）")
        return None

    prompt = _build_breakout_model_prompt(product, page, grade_hint=grade_hint)
    model_backend = get_model_backend(model_backend_id)

    try:
        if model_backend.kind == "chatgpt_image":
            # OpenAI Images：透明背景人像，httpx 直连，自带凭证/base_url。
            raw = _openai_generate_corner_model(
                valid_refs, product, page, prompt_override=prompt,
            )
        else:
            client = None  # 199清理：config.get_client() 已删除；client 现在只是喂给下游已弃用死参数的占位 None
            model_id = config.resolve_model(model)
            person_gen = config.resolve_person_generation(model_id)

            def _load_img(p: str):
                with Image.open(p) as im:
                    return im.convert("RGB")

            # 不传 person_generation：见 generate_single_page_plan 同类注释。
            cfg = types.GenerateContentConfig(
                response_modalities=["IMAGE"],
                temperature=config.CORNER_MODEL_TEMPERATURE,
                image_config=types.ImageConfig(
                    aspect_ratio="1:1",
                ),
                safety_settings=_loosest_safety_settings(),
            )
            raw = _ai_generate_corner_model(
                client, model_id, cfg, valid_refs, product, page, _load_img,
                prompt_override=prompt,
            )
    except Exception as e:  # noqa: BLE001
        logger.warning(f"突破式半身人像生成异常: {type(e).__name__}: {e}")
        return None

    if not raw:
        return None

    # 抠透明 + getbbox 裁白：复用与最终贴图完全同源的 _prepare_corner_model
    # （透明产出直接 preserve、白底走 MATTING_BACKEND 去背景，再裁掉留白）。
    try:
        from .image_utils import _prepare_corner_model
        model = _prepare_corner_model(raw, use_white_removal=True)
        out = Path(tempfile.gettempdir()) / (
            f"bsi_breakout_model_{datetime.now().strftime('%Y%m%d_%H%M%S%f')}.png"
        )
        model.save(out)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"突破式半身人像抠图/落盘失败: {type(e).__name__}: {e}")
        return None
    logger.info(f"突破式半身人像生成成功: {out.name}")
    return str(out)


def generate_breakout_scene_model(
    product: dict,
    page: dict,
    ref_paths: list[str],
    model: str | None = None,
    model_backend_id: str | None = None,
    top_frac: float | None = None,
    local_only: bool = False,
    grade_hint: str = "",
) -> str | None:
    """为「突破式内嵌 · 单图变体」生成一张实景人像，返回半图抠图后的临时 PNG 路径。

    与 generate_breakout_model 并列，复用同一套双后端产图管线（gemini / chatgpt_image），
    但 prompt 走独立的 _build_breakout_scene_model_prompt（人物头/上半身在画面上部、下半为
    贴合主题的真实场景背景）。

    local_only=True（临时肉眼验收用）：**完全跳过生图**，从 assets/*_models 随机挑一张
    本地模特图当作 raw，再走下面同一套半图抠图 + 落盘。合成端几何与真实路径完全一致，
    只是省掉 API 生图，便于先看「半身冲出框顶」的版式效果。本地库为空时返回 None。

    **抠图关键差异**：产图后**不走 _prepare_corner_model 的整张抠图 + getbbox 整裁**（那会把
    下半场景背景也抠掉、并裁掉留白破坏「框顶线」比例基准）。改为直接调半图抠图
    _matte_to_transparent(raw, top_frac=...)——上半（top_frac 比例）去背透明、下半原样保留
    场景；**不做 getbbox 裁剪**，保住整图高度作为比例基准。top_frac 缺省 None 时用
    image_utils.BREAKOUT_SINGLE_TOP_FRAC（与合成端同源，保证「框顶线」比例一致）。

    **依赖 model_ref**：ref_paths 里没有任何存在的参考图 → 直接返回 None、不触发任何生图。
    产出的半图抠图 RGBA 落盘为临时 PNG，返回其路径；生成 / 抠图 / 落盘任一环失败 → None。
    """
    # 本地图快捷分支（临时肉眼验收）：跳过生图，从模特库随机挑一张当 raw，
    # 后续半图抠图 + 落盘完全复用真实路径。本地库为空 → None（不报错）。
    if local_only:
        import random as _random
        from .prompt_builder import _model_refs
        local_pool = _model_refs("female") + _model_refs("male")
        if not local_pool:
            logger.info("突破式单图（本地图模式）：assets 模特库为空，跳过")
            return None
        raw = _random.choice(local_pool)
        logger.info(f"突破式单图（本地图模式）：跳过生图，使用本地图 {Path(raw).name}")
    else:
        valid_refs = [p for p in (ref_paths or []) if p and Path(p).exists()]
        if not valid_refs:
            logger.info("突破式单图实景人像缺少 model_ref，跳过（不触发生图）")
            return None

        prompt = _build_breakout_scene_model_prompt(product, page, grade_hint=grade_hint)
        model_backend = get_model_backend(model_backend_id)

        try:
            if model_backend.kind == "chatgpt_image":
                raw = _openai_generate_corner_model(
                    valid_refs, product, page, prompt_override=prompt,
                )
            else:
                client = None  # 199清理：config.get_client() 已删除；client 现在只是喂给下游已弃用死参数的占位 None
                model_id = config.resolve_model(model)
                person_gen = config.resolve_person_generation(model_id)

                def _load_img(p: str):
                    with Image.open(p) as im:
                        return im.convert("RGB")

                # 不传 person_generation：见 generate_single_page_plan 同类注释。
                cfg = types.GenerateContentConfig(
                    response_modalities=["IMAGE"],
                    temperature=config.CORNER_MODEL_TEMPERATURE,
                    image_config=types.ImageConfig(
                        aspect_ratio="9:16",
                    ),
                    safety_settings=_loosest_safety_settings(),
                )
                raw = _ai_generate_corner_model(
                    client, model_id, cfg, valid_refs, product, page, _load_img,
                    prompt_override=prompt,
                )
        except Exception as e:  # noqa: BLE001
            logger.warning(f"突破式单图实景人像生成异常: {type(e).__name__}: {e}")
            return None

    if not raw:
        return None

    # 半图抠图：上半 top_frac 去背透明、下半原样保留场景；不做 getbbox 整裁（保住整图高度
    # 作为「框顶线」比例基准，与合成端 BREAKOUT_SINGLE_TOP_FRAC 同源）。
    try:
        from .image_utils import _matte_to_transparent, BREAKOUT_SINGLE_TOP_FRAC
        top_frac_eff = top_frac if top_frac is not None else BREAKOUT_SINGLE_TOP_FRAC
        with Image.open(raw) as raw_im:
            src = raw_im.convert("RGBA")
        model = _matte_to_transparent(src, top_frac=top_frac_eff)
        out = Path(tempfile.gettempdir()) / (
            f"bsi_breakout_scene_{datetime.now().strftime('%Y%m%d_%H%M%S%f')}.png"
        )
        model.save(out)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"突破式单图实景人像抠图/落盘失败: {type(e).__name__}: {e}")
        return None
    logger.info(f"突破式单图实景人像生成成功: {out.name}")
    return str(out)


def generate_bg_image_bytes(product: dict, page: dict, meta: dict | None = None,
                            model: str | None = None,
                            aspect_ratio: str = "9:16",
                            bg_prompt_id: str | None = None,
                            bg_fragment: str | None = None) -> dict:
    """只生成一张纯 AI 背景底图的字节（不贴手机/模特/文字、不落盘、不写缓存）。

    供「行级重生背景」复用：AI 只负责造背景，换图交给纯 PIL 的 recompose_single。
    与 generate_single 的背景生成共用同一套 build_background_prompt 结构铁律，并尽量
    贴合真实上下文——从 meta 回落 palette_index / bg_prompt_id / layout_id /
    force_corner_overlay，使新背景与原图的留白/配色取向一致。

    手动指定的背景描述优先级高于 meta：显式 bg_fragment（自由文本）> 显式 bg_prompt_id
    （预设片段）> meta.bg_prompt_id（原图所用片段）。供「行级重生背景」时用户改描述覆盖旧值。

    返回 {"ok": True, "data": <bytes>} 或 {"ok": False, "error": ..., "reason": ...}。
    """
    from .layouts import get_layout
    from .bg_prompt import get_bg_fragment

    meta = meta or {}
    client = None  # 199清理：config.get_client() 已删除；client 现在只是喂给下游已弃用死参数的占位 None
    model_id = config.resolve_model(model)
    person_gen = config.resolve_person_generation(model_id)

    pi = int(meta.get("palette_index", 0))
    variant = int(meta.get("variant", 1)) - 1
    layout_obj = get_layout(meta.get("layout_id"))
    # 背景描述片段：显式自由文本 > 显式预设 id > meta 预设 id。
    if bg_fragment is None:
        bg_fragment = get_bg_fragment(bg_prompt_id or meta.get("bg_prompt_id"))
    ai_theme = _get_ai_theme(product, client)
    force_corner = bool(meta.get("show_model",
                                 meta.get("force_corner_overlay", False)))

    # ref_mode 固定 background_only：纯文本 prompt 产背景，不引入参考图分支，
    # 与 recompose「只换底图」的语义最契合。
    prompt = build_background_prompt(
        product, page, variant, ref_mode="background_only", palette_index=pi,
        force_corner_overlay=force_corner, ai_theme=ai_theme,
        background_hint=layout_obj.background_hint(), bg_fragment=bg_fragment,
        bg_lightness=meta.get("bg_lightness"),
        bg_light_texture=meta.get("bg_light_texture"),
        bg_pattern=meta.get("bg_pattern"),
    )

    # 不传 person_generation：见 generate_single_page_plan 同类注释。
    cfg = types.GenerateContentConfig(
        response_modalities=["IMAGE"],
        temperature=config.IMAGE_TEMPERATURE,
        image_config=types.ImageConfig(
            aspect_ratio=aspect_ratio,
        ),
        safety_settings=_loosest_safety_settings(),
    )

    try:
        data = _generate_store_background(prompt)
    except AIClientError as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}

    if not data:
        return {"ok": False, "error": "无图像返回"}

    return {"ok": True, "data": data}


def _render_headline_crop(product_id: str, stem: str, meta: dict):
    """纯渲染核心：把标题在透明画布居中渲染、裁到外接框，返回 (crop_image, geo) 或 None。

    geo = {w_frac, h_frac, dx_frac, dy_frac}：crop 占画布比例 + 「裁切图中心」相对
    「文字几何中心（=画布中心）」的偏移。无标题 / 关标题 / 渲染不出可见像素 → None。

    缓存命中与否都走这里，保证「生成时暖缓存」与「懒加载重建」像素一致。纯 PIL，零 AI。
    """
    from . import layers_store as ls
    from .layouts import get_layout
    from .text_style import get_text_style
    from .prompt_builder import PALETTE_ACCENTS

    title = (meta.get("title") or "").strip()
    show_headline = bool(meta.get("show_headline", True))
    if not title or not show_headline:
        return None

    layout_obj = get_layout(meta.get("layout_id"))
    text_style_obj = get_text_style(meta.get("text_style_id"))
    # 字体注入：与 recompose_single 同构——font_id 非空才覆盖 TextStyle，
    # 否则不动（像素零漂移）。保证编辑器预览字体与即时调整重画后一致。
    font_id = meta.get("font_id")
    if font_id:
        import dataclasses
        text_style_obj = dataclasses.replace(text_style_obj, font_id=font_id)
    pi = int(meta.get("palette_index", 0))
    accent = PALETTE_ACCENTS[pi % len(PALETTE_ACCENTS)]
    # 智能配色：从 meta 读回已派生的配色覆盖直接注入（不重新采样/调 LLM），
    # 保证预览文字与合成端标题逐像素一致；缺省时不动（像素零漂移）。
    text_style_obj, text_palette_overrides = _apply_text_palette(
        text_style_obj, meta.get("ai_theme"), None,
        existing=meta.get("text_palette"),
    )

    W, H = config.CANVAS_WIDTH, config.CANVAS_HEIGHT
    # 文字几何中心固定取画布正中渲染（与拖拽位置无关——位置由前端拖拽决定，
    # 这里只要一张「内容/样式正确」的文字图 + 它相对几何中心的偏移）。给定 text_pos 后
    # 渲染只依赖 title / text_style / accent，与布局 title_center 无关（headline_box 直接用 text_pos）。
    center_text_pos = {"x_frac": 0.5, "y_frac": 0.5}

    # 截图原始尺寸（add_headline 用它定文字块；缺失回落与合成端一致的默认）。
    app_layer = ls.app_path(product_id, stem)
    app_size = None
    if app_layer.exists():
        try:
            with Image.open(app_layer) as _a:
                app_size = _a.size
        except Exception:  # noqa: BLE001
            app_size = None

    # 在全透明画布上只渲染文字层（add_headline_im 一进一出，不碰底图像素）。
    transparent = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    rendered = text_overlay.add_headline_im(
        transparent, title, accent_rgb=accent,
        layout_obj=layout_obj, app_size=app_size,
        style=text_style_obj, text_pos=center_text_pos,
        text_palette=text_palette_overrides,
    )

    bbox = rendered.getbbox()
    if bbox is None:
        return None
    bx0, by0, bx1, by1 = bbox
    crop = rendered.crop(bbox)
    crop_w, crop_h = bx1 - bx0, by1 - by0
    crop_cx = (bx0 + bx1) / 2.0
    crop_cy = (by0 + by1) / 2.0
    geo = {
        "w_frac": crop_w / W, "h_frac": crop_h / H,
        "dx_frac": (crop_cx - W / 2.0) / W,
        "dy_frac": (crop_cy - H / 2.0) / H,
    }
    return crop, geo


def build_headline_cache(product_id: str, stem: str, meta: dict) -> dict | None:
    """渲染标题预览图并落盘缓存（{stem}__headline.png）+ 把几何写回 meta["headline_geo"]。

    返回 geo（含落盘后回写）或 None（无标题）。生成时调用 → 暖缓存；编辑器懒加载 miss 时
    也调它重建。落盘失败不抛（缓存是优化，不是正确性依赖）。几何必须随文件持久化——
    裁切后无法从 PNG 反推「文字几何中心相对裁切图中心的偏移」。
    """
    from . import layers_store as ls

    out = _render_headline_crop(product_id, stem, meta)
    hp = ls.headline_path(product_id, stem)
    if out is None:
        # 无标题/不可见 → 清掉可能存在的旧缓存，meta 标记无几何。
        if hp.exists():
            try:
                hp.unlink()
            except OSError:
                pass
        meta["headline_geo"] = None
        return None
    crop, geo = out
    try:
        hp.parent.mkdir(parents=True, exist_ok=True)
        tmp = hp.with_suffix(".png.tmp")
        crop.save(tmp, format="PNG")
        tmp.replace(hp)
    except OSError:
        # 落盘失败 → 缓存缺失，下次仍可懒建；几何仍回写供本次直接用。
        pass
    meta["headline_geo"] = dict(geo)
    return geo


def _render_ai_headline_preview(product_id: str, stem: str, meta: dict) -> dict | None:
    """AI 艺术字图层 → 编辑器预览（裁切 PNG + 几何）。图层缺失/损坏返回 None（回落 PIL）。

    几何镜像 paste_ai_headline_layer：图层按 fit-scale 缩入画布后整体贴到标题几何中心，
    故 marker 尺寸 = 缩放后裁切框占画布比，偏移 dx/dy = 缩放后「裁切框中心 - 图层中心」
    相对画布边。纯 PIL，零 AI。
    """
    import base64
    import io
    from . import layers_store as ls

    layer_path = ls.headline_ai_path(product_id, stem)
    if not layer_path.exists():
        rel_layer = meta.get("headline_ai_layer")
        if rel_layer:
            layer_path = Path(config.OUTPUT_DIR) / str(rel_layer)
    if not layer_path.exists():
        return None
    try:
        W, H = config.CANVAS_WIDTH, config.CANVAS_HEIGHT
        with Image.open(layer_path) as _layer:
            layer = _layer.convert("RGBA")
        lw, lh = layer.size
        if lw <= 0 or lh <= 0:
            return None
        # 超画布 → 等比缩入（与贴回一致）。
        scale = min(1.0, W / lw, H / lh)
        if scale < 1.0:
            lw, lh = max(1, int(round(lw * scale))), max(1, int(round(lh * scale)))
            layer = layer.resize((lw, lh), Image.Resampling.LANCZOS)
        bbox = layer.getbbox()
        if bbox is None:
            return None
        bx0, by0, bx1, by1 = bbox
        crop = layer.crop(bbox)
        crop_w, crop_h = bx1 - bx0, by1 - by0
        # 裁切框中心相对「图层中心」（=标题几何中心）的偏移。
        crop_cx = (bx0 + bx1) / 2.0
        crop_cy = (by0 + by1) / 2.0
        dx_frac = (crop_cx - lw / 2.0) / W
        dy_frac = (crop_cy - lh / 2.0) / H
        buf = io.BytesIO()
        crop.save(buf, format="PNG")
        data_url = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
        return {
            "ok": True, "has_title": True, "title": (meta.get("title") or "").strip(),
            "data_url": data_url, "cached": False, "ai_headline": True,
            "w_frac": crop_w / W, "h_frac": crop_h / H,
            "dx_frac": dx_frac, "dy_frac": dy_frac,
        }
    except Exception as e:  # noqa: BLE001 — 预览失败回落 PIL，不中断编辑
        logger.warning(f"AI 艺术字预览渲染失败，回落 PIL: {type(e).__name__}: {e}")
        return None


def render_headline_preview(rel_path: str, product_id: str) -> dict:
    """返回标题文字预览图（base64 PNG）+ 几何，供前端编辑器所见即所得地拖拽。

    缓存优先：命中（{stem}__headline.png 存在 + meta.headline_geo 有效）→ 直接读盘返回；
    未命中 → 懒渲染并落盘（build_headline_cache）。无标题 / 无图层 → has_title=False。

    缓存在「生成时」由 build_headline_cache 暖好，「recompose 时」被失效（删文件 + 清 geo），
    故改标题/样式后下次点开会重建。纯 PIL，零 AI。
    """
    import base64
    import io
    from . import layers_store as ls

    stem = ls._stem(rel_path)
    if not ls.has_layers(product_id, stem):
        return {"ok": True, "has_title": False}

    meta = ls.load_meta(product_id, stem) or {}
    title = (meta.get("title") or "").strip()
    show_headline = bool(meta.get("show_headline", True))
    if not title or not show_headline:
        return {"ok": True, "has_title": False}

    # AI 艺术字分支：图是 ai_artword 且缓存图层在 → 直接返回**真实艺术字图层**的裁切图 +
    # 几何（所见即所得，编辑器 marker 显示真图而非 PIL 文字）。几何镜像
    # paste_ai_headline_layer 的 fit-scale：图层整体贴在标题几何中心，故 dx/dy 即
    # 「裁切中心 - 图层中心」经 scale 后相对画布的偏移。图层缺失/损坏 → fall through
    # 到下面的 PIL 渲染分支（不破坏普通标题）。纯 PIL，零 AI。
    if (meta.get("headline_mode") or "") == "ai_artword":
        ai_pv = _render_ai_headline_preview(product_id, stem, meta)
        if ai_pv is not None:
            return ai_pv

    hp = ls.headline_path(product_id, stem)
    geo = meta.get("headline_geo")
    geo_ok = isinstance(geo, dict) and all(
        isinstance(geo.get(k), (int, float))
        for k in ("w_frac", "h_frac", "dx_frac", "dy_frac")
    )

    # 缓存命中：文件 + 几何都在 → 读盘。否则懒建（渲染 + 落盘 + 回写 meta）。
    if hp.exists() and geo_ok:
        try:
            png_bytes = hp.read_bytes()
        except OSError:
            png_bytes = None
        if png_bytes is not None:
            data_url = "data:image/png;base64," + base64.b64encode(png_bytes).decode("ascii")
            return {
                "ok": True, "has_title": True, "title": title,
                "data_url": data_url, "cached": True,
                "w_frac": geo["w_frac"], "h_frac": geo["h_frac"],
                "dx_frac": geo["dx_frac"], "dy_frac": geo["dy_frac"],
            }

    # 懒建：渲染并落盘，回写 meta.headline_geo（持久化几何），再读回返回。
    try:
        geo = build_headline_cache(product_id, stem, meta)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}
    if geo is None:
        return {"ok": True, "has_title": False}
    ls.save_meta(product_id, stem, meta)

    try:
        png_bytes = hp.read_bytes()
        data_url = "data:image/png;base64," + base64.b64encode(png_bytes).decode("ascii")
    except OSError:
        # 落盘失败但几何在 → 退化为实时渲染一张返回（不缓存）。
        out = _render_headline_crop(product_id, stem, meta)
        if out is None:
            return {"ok": True, "has_title": False}
        crop, _g = out
        buf = io.BytesIO()
        crop.save(buf, format="PNG")
        data_url = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")

    return {
        "ok": True, "has_title": True, "title": title,
        "data_url": data_url, "cached": False,
        "w_frac": geo["w_frac"], "h_frac": geo["h_frac"],
        "dx_frac": geo["dx_frac"], "dy_frac": geo["dy_frac"],
    }


def regen_ai_headline(
    rel_path: str, product_id: str,
    title_style_id: str | None = None, model: str | None = None,
) -> dict:
    """结果页「换成 AI 艺术字标题 / 换风格」：现调 AI 生成艺术字图层 → 落盘 → 更新 meta
    → 纯 PIL recompose 贴回。**允许调 AI**（异步 job 里跑），故绝不放进 recompose_single。

    幂等复用：若已是 ai_artword 且当前风格 == 目标风格且缓存图层在 → 跳过生成，直接
    recompose 贴回缓存图层（零 AI）。否则从持久图层重建输入现生成一张。

    返回 recompose_single 的结果（{ok, rel_path} / {ok:False, error}）；生成硬失败
    时返回 error 且**不改 meta**（保持原状，前端提示）。
    """
    from . import layers_store as ls
    from .text_style import get_text_style

    stem = ls._stem(rel_path)
    if not ls.has_layers(product_id, stem):
        return {"ok": False, "error": "NO_LAYERS",
                "detail": "该图无持久化图层，请用「重试」重新生成"}
    meta = ls.load_meta(product_id, stem) or {}

    from . import title_gen
    final_style = title_gen.resolve_title_style(override=title_style_id)

    # 幂等：已是同一 AI 风格且图层在 → 只 recompose 贴回缓存（零 AI）。
    layer_path = ls.headline_ai_path(product_id, stem)
    already = (
        (meta.get("headline_mode") or "") == "ai_artword"
        and meta.get("title_style_id") == final_style
        and layer_path.exists()
    )
    if not already:
        # 从持久图层重建生成输入。
        title = (meta.get("title") or "").strip()
        if not title:
            return {"ok": False, "error": "NO_TITLE",
                    "detail": "该图无标题文本，无法生成艺术字"}
        bg_layer = ls.bg_path(product_id, stem)
        if not bg_layer.exists():
            return {"ok": False, "error": "NO_BG",
                    "detail": "该图无背景图层，无法反推主色"}
        try:
            bg_bytes = bg_layer.read_bytes()
        except OSError as e:
            return {"ok": False, "error": f"BG_READ: {type(e).__name__}: {e}"}
        app_layer = ls.app_path(product_id, stem)
        screenshot_path = str(app_layer) if app_layer.exists() else None

        # 文字样式 + 字体注入（与渲染/预览同构），配色复用 meta 已存（零 AI 派生）。
        text_style_obj = get_text_style(meta.get("text_style_id"))
        font_id = meta.get("font_id")
        if font_id:
            import dataclasses
            text_style_obj = dataclasses.replace(text_style_obj, font_id=font_id)
        text_style_obj, palette_overrides = _apply_text_palette(
            text_style_obj, meta.get("ai_theme"), None,
            existing=meta.get("text_palette"), allow_derive=False,
        )

        client = None  # 199清理：config.get_client() 已删除；client 现在只是喂给下游已弃用死参数的占位 None
        model_id = config.resolve_model(model) if model else None
        frag = _generate_ai_headline_layer(
            rel_path=rel_path, product_id=product_id, title=title,
            text_style_obj=text_style_obj, palette_overrides=palette_overrides,
            bg_bytes=bg_bytes, screenshot_path=screenshot_path,
            title_style_id=final_style, client=client, model_id=model_id,
        )
        if not frag:
            return {"ok": False, "error": "AI_HEADLINE_FAILED",
                    "detail": "AI 艺术字标题生成失败，请重试或换个风格"}
        # 写回标题四键（headline_mode + 生成片段），供 recompose 分叉读到。
        meta.update({"headline_mode": "ai_artword", **frag})
        ls.save_meta(product_id, stem, meta)

    # 纯 PIL recompose：读 meta.headline_mode==ai_artword → 贴回刚缓存的图层。
    return recompose_single(rel_path, product_id, {})


def recompose_single(rel_path: str, product_id: str, params: dict) -> dict:
    """纯 PIL 重合成：用持久化图层 + 新参数原位重画该图，零 AI。

    params 可含：layout_id / text_style_id / model_spec_id /
    stickers(on/off) / headline(on/off) / title / model_box(模特自由定位框
    {x_frac,y_frac,w_frac})。缺省项回落 meta 快照。

    返回 {"ok": True, "rel_path": ...} 或 {"ok": False, "error": ...}。
    全程不 import / 不调用任何 AI client——这是 recompose 的核心契约。
    """
    import shutil
    from . import layers_store as ls
    from .layouts import get_layout
    from .text_style import get_text_style
    from .model_spec import get_model_spec
    from .overrides import resolve_toggle
    from .prompt_builder import PALETTE_ACCENTS

    stem = ls._stem(rel_path)
    if not ls.has_layers(product_id, stem):
        return {"ok": False, "error": "NO_LAYERS",
                "detail": "该图无持久化图层，请用「重试」重新生成"}

    meta = ls.load_meta(product_id, stem) or {}

    # 目标产出路径（原位替换）。rel_path 形如 <pid>/<file>.png。
    out_path = config.OUTPUT_DIR / rel_path
    if not out_path.parent.exists():
        return {"ok": False, "error": "OUTPUT_MISSING"}

    tmp_out = out_path.with_suffix(".recompose.tmp.png")

    # 1) 背景层 → tmp 底图。按 background_source 选底图源：
    #    "upload" 且 __bg_user.png 存在 → 用用户上传的覆盖层；
    #    否则（"ai" 或 upload 覆盖层缺失）→ 回退只读的 __bg.png。
    bg_source = (params.get("background_source")
                 or meta.get("background_source") or "ai")
    bg_user = ls.bg_user_path(product_id, stem)
    if bg_source == "upload" and bg_user.exists():
        bg = bg_user
    else:
        bg_source = "ai"
        bg = ls.bg_path(product_id, stem)
    if not bg.exists():
        return {"ok": False, "error": "NO_BG_LAYER"}
    shutil.copyfile(bg, tmp_out)

    # 标题类型「转普通 PIL」覆盖（结果页即时调整二选一里的「普通标题」）：
    # 仅认 "pil"——命中则本次强制走 PIL 标题分支，并把 meta.headline_mode 落回 "pil"
    # （持久化，下次 recompose 不再找艺术字图层）。这是**唯一**会改标题四键的 recompose 路径。
    # 其它值（含 None）→ 不干预，headline_mode 靠 meta.update 不列而天然保留。
    # 「转艺术字 / 换风格」须现调 AI，走 regen_ai_headline（异步 job），不经此参数。
    force_pil_headline = (params.get("headline_mode") or "").strip() == "pil"

    # 2) 解析参数（新参数优先，缺省回落 meta）。
    layout_id = params.get("layout_id") or meta.get("layout_id")
    text_style_id = params.get("text_style_id") or meta.get("text_style_id")
    model_spec_id = params.get("model_spec_id") or meta.get("model_spec_id")
    # 背景描述 id：recompose 不重生背景，仅做快照一致性回填（下次下拉初值）；
    # 缺省回落 meta。要据新描述重画背景属 AI 范畴，走 retry。
    bg_prompt_id = params.get("bg_prompt_id") or meta.get("bg_prompt_id")
    frame_style_id = params.get("frame_style_id") or meta.get("frame_style_id")
    # 字体维度：请求优先 → 回落 meta。与 text_style_id 平级。
    font_id = params.get("font_id") or meta.get("font_id")
    layout_obj = get_layout(layout_id)
    text_style_obj = get_text_style(text_style_id)
    # 字体注入：font_id 非空才覆盖，为空则不动 TextStyle（像素零漂移）。
    if font_id:
        import dataclasses
        text_style_obj = dataclasses.replace(text_style_obj, font_id=font_id)
    model_spec = get_model_spec(model_spec_id)
    # "auto"（跟随背景）透传字符串给合成层：recompose 从无损背景层重建同一 canvas，
    # 重新采样必得同一框色，故无需在 meta 固化具体色，下拉仍回显「自动」。
    from .frame_style import get_frame_style, AUTO_FRAME_STYLE_ID
    frame_style_obj = (
        AUTO_FRAME_STYLE_ID if frame_style_id == AUTO_FRAME_STYLE_ID
        else get_frame_style(frame_style_id)
    )

    # 模特自由定位框（前端拖拽/缩放）：请求带 model_box 优先，缺省回落 meta.model_box。
    # 三个 *_frac 齐全才合并进 model_spec（凌驾预设的 side/scale）；否则 model_spec 走预设。
    # 例外：请求显式选了 model_spec_id（预设）→ 视为「回到预设」，清掉自由定位框，
    # 否则拖拽过一次后预设下拉会被 meta.model_box 永久压制、再选预设无效。
    model_box = params.get("model_box")
    if model_box is None and not params.get("model_spec_id"):
        model_box = meta.get("model_box")
    if isinstance(model_box, dict) and all(
        model_box.get(k) is not None for k in ("x_frac", "y_frac", "w_frac")
    ):
        import dataclasses
        try:
            model_spec = dataclasses.replace(
                model_spec,
                x_frac=float(model_box["x_frac"]),
                y_frac=float(model_box["y_frac"]),
                w_frac=float(model_box["w_frac"]),
            )
        except (TypeError, ValueError):
            model_box = None  # 非法值 → 丢弃，回落预设
    else:
        model_box = None

    # 截图自由定位框（前端拖拽/缩放截图框）：请求带 app_box 优先，缺省回落 meta.app_box。
    # 三个 *_frac 齐全才生效（透传 _finalize_composite 覆盖布局默认）；否则走布局默认。
    # 例外：请求显式选了 layout_id（预设）→ 视为「回到布局默认」，清掉自由定位框，
    # 否则拖拽过一次后选布局预设会被 meta.app_box 永久压制、再选无效。
    app_box = params.get("app_box")
    if app_box is None and not params.get("layout_id"):
        app_box = meta.get("app_box")
    if isinstance(app_box, dict) and all(
        app_box.get(k) is not None for k in ("x_frac", "y_frac", "w_frac")
    ):
        try:
            rebuilt = {
                "x_frac": float(app_box["x_frac"]),
                "y_frac": float(app_box["y_frac"]),
                "w_frac": float(app_box["w_frac"]),
            }
            # angle（前端编辑器旋转，CSS 顺时针为正）：可选，缺省/非法 → 不旋转。
            # 必须随框透传，否则 _composite_app_layer_im 读不到、旋转被丢弃，
            # 且回写 meta 时也会丢失（下次编辑器复原不到角度）。
            if app_box.get("angle") is not None:
                rebuilt["angle"] = float(app_box["angle"])
            app_box = rebuilt
        except (TypeError, ValueError):
            app_box = None  # 非法值 → 丢弃，回落布局默认
    else:
        app_box = None

    # 文字位置覆盖（前端拖拽文字标记）：请求带 text_pos 优先，缺省回落 meta.text_pos。
    # 两个 *_frac 齐全才生效（透传 add_headline 覆盖布局默认 band）；否则走布局默认。
    # 例外：请求显式选了 layout_id（预设）→ 视为「回到布局默认」，清掉文字位置覆盖，
    # 与 app_box 同构（否则拖过一次后选布局预设会被 meta.text_pos 永久压制）。
    text_pos = params.get("text_pos")
    if text_pos is None and not params.get("layout_id"):
        text_pos = meta.get("text_pos")
    if isinstance(text_pos, dict) and all(
        text_pos.get(k) is not None for k in ("x_frac", "y_frac")
    ):
        try:
            text_pos = {
                "x_frac": float(text_pos["x_frac"]),
                "y_frac": float(text_pos["y_frac"]),
            }
        except (TypeError, ValueError):
            text_pos = None  # 非法值 → 丢弃，回落布局默认
    else:
        text_pos = None

    show_headline = resolve_toggle(params.get("headline"), bool(meta.get("show_headline", True)))
    show_stickers = resolve_toggle(params.get("stickers"), bool(meta.get("show_stickers", True)))
    title = params.get("title") if params.get("title") is not None else meta.get("title", "")

    # 贴纸位置数组（前端编辑器拖拽/缩放/增删）：请求带 stickers_array 时按 index 合并进
    # meta.stickers（同 index 覆盖，新增追加），并丢弃前端标记删除的 index。缺省回落 meta。
    sticker_specs = list(meta.get("stickers") or [])
    stickers_array = params.get("stickers_array")
    if isinstance(stickers_array, list):
        by_index = {int(s["index"]): dict(s) for s in sticker_specs
                    if isinstance(s, dict) and s.get("index") is not None}
        for s in stickers_array:
            if isinstance(s, dict) and s.get("index") is not None:
                idx = int(s["index"])
                merged = by_index.get(idx, {"index": idx})
                for k in ("type", "subject", "label", "x_frac", "y_frac", "w_frac", "angle"):
                    if s.get(k) is not None:
                        merged[k] = s[k]
                by_index[idx] = merged
        # 只保留请求里出现的 index（前端删除的不在数组里 → 移除）。
        keep = {int(s["index"]) for s in stickers_array
                if isinstance(s, dict) and s.get("index") is not None}
        sticker_specs = [by_index[i] for i in sorted(keep) if i in by_index]

    app_layer = ls.app_path(product_id, stem)
    app_layer_path = str(app_layer) if app_layer.exists() else None
    model_layer = ls.model_path(product_id, stem)
    has_model_layer = model_layer.exists()

    # 突破式内嵌：从 meta.breakout 读回图层 + 几何，纯 PIL 重贴突破人像（零 AI）。
    # 图层文件缺失或几何不全 → 视为无突破（不叠人像，避免贴半截）。breakout 与角落模特
    # 互斥，生成时已保证——突破图不落 __model.png，故 has_model_layer 天然为 False。
    bo_meta = meta.get("breakout") if isinstance(meta.get("breakout"), dict) else None
    bo_single_path = None
    bo_model_path = None
    bo_box_px = None
    bo_shot_size = None
    bo_overshoot = BREAKOUT_OVERSHOOT
    bo_h_align = "center"
    bo_scale_mul = 1.0
    if bo_meta:
        _box = bo_meta.get("box_px")
        _shot = bo_meta.get("shot_size")
        if (isinstance(_box, (list, tuple)) and len(_box) == 4
                and isinstance(_shot, (list, tuple)) and len(_shot) == 2):
            try:
                bo_box_px = tuple(float(v) for v in _box)
                bo_shot_size = tuple(int(v) for v in _shot)
                bo_overshoot = float(bo_meta.get("overshoot", BREAKOUT_OVERSHOOT))
                bo_h_align = bo_meta.get("h_align", "center")
                bo_scale_mul = float(bo_meta.get("scale_mul", 1.0))
            except (TypeError, ValueError):
                bo_box_px = None
                bo_shot_size = None
        if bo_box_px is not None and bo_shot_size is not None:
            if bo_meta.get("kind") == "single":
                _p = ls.breakout_single_path(product_id, stem)
                bo_single_path = str(_p) if _p.exists() else None
            elif bo_meta.get("kind") == "model":
                _p = ls.breakout_model_path(product_id, stem)
                bo_model_path = str(_p) if _p.exists() else None
    # 模特显隐三态：show_model 参数（on/off/""）优先；空则回落 meta.show_model，
    # 老快照缺该字段时再回落 force_corner_overlay（向后兼容）。最终还需 ∧ 图层存在。
    show_model_default = bool(meta.get("show_model",
                                       meta.get("force_corner_overlay", False)))
    show_model = resolve_toggle(params.get("show_model"), show_model_default)
    force_corner = show_model and has_model_layer
    model_is_user_upload = bool(meta.get("model_is_user_upload"))
    variant = int(meta.get("variant", 1)) - 1
    pi = int(meta.get("palette_index", 0))
    ai_theme = meta.get("ai_theme")
    # 已存的每页智能配色（生成时落定）：有则注入时直接复用，保证重合成像素一致。
    text_palette_existing = meta.get("text_palette")

    # 重建最小 product/page（_finalize_composite 的贴纸路径要读 page.index/title）。
    page = {"index": meta.get("page_index", 1), "title": title}
    product = {"id": product_id}

    try:
        # 3) 贴手机 + 模特 + 贴纸（纯 PIL）。
        #    用户上传的模特图当作 model_ref（保留 alpha 直贴）；
        #    AI 模特图当作 corner_model_path（白底抠图）。
        _finalize_composite(
            str(tmp_out), app_layer_path or "", meta.get("person_mode", PERSON_MODE_OVERLAY),
            str(model_layer) if has_model_layer else None,
            force_corner_overlay=force_corner,
            product=product, page=page, variant=variant,
            corner_model_path=(str(model_layer)
                               if (has_model_layer and not model_is_user_upload) else None),
            ai_theme=ai_theme, layout=layout_obj, show_stickers=show_stickers,
            model_is_user_upload=model_is_user_upload, model_spec=model_spec,
            sticker_specs=sticker_specs, product_id=product_id, stem=stem,
            app_box=app_box, frame_style=frame_style_obj,
            breakout_single_path=bo_single_path,
            breakout_model_path=bo_model_path,
            breakout_box_px=bo_box_px,
            breakout_shot_size=bo_shot_size,
            breakout_overshoot=bo_overshoot,
            breakout_h_align=bo_h_align,
            breakout_scale_mul=bo_scale_mul,
        )
        # 4) 标题（纯 PIL）。
        if show_headline and title:
            app_size = None
            if app_layer_path and Path(app_layer_path).exists():
                try:
                    with Image.open(app_layer_path) as _a:
                        app_size = _a.size
                except Exception:  # noqa: BLE001
                    app_size = None

            # 标题维度分叉（meta.headline_mode，生成时落定）：
            #   缺失 / "pil"（默认、老快照）→ 完全走现状 _apply_text_palette + add_headline，
            #     一行不动（老项目重合成像素零漂移）。
            #   "ai_artword" → 只把生成时缓存的 __headline_ai.png 用 PIL 重新居中贴回：
            #     布局可能变了，故用 resolve_headline_center 按新画布/新截图框重算中心。
            # 零 AI 约束：本分支**绝不** import / 调用 core.title_gen.generate_title_bytes——
            # recompose 全程纯 PIL（与贴纸/模特的 recompose 一致）。图层缺失或贴回异常
            # 一律回退下面的 PIL add_headline（读 meta.text_palette），保证恒有标题。
            # force_pil_headline（结果页选「普通标题」）→ 无视 meta.headline_mode，
            # 直接走下面的 PIL 分支（并在 meta.update 里落 headline_mode='pil'）。
            headline_pasted = False
            if not force_pil_headline and (meta.get("headline_mode") or "") == "ai_artword":
                try:
                    layer_path = ls.headline_ai_path(product_id, stem)
                    if not layer_path.exists():
                        # 兼容 meta 里记的相对路径（<pid>/_layers/<file>）。
                        rel_layer = meta.get("headline_ai_layer")
                        if rel_layer:
                            layer_path = Path(config.OUTPUT_DIR) / str(rel_layer)
                    headline_pasted = paste_ai_headline_layer(
                        str(tmp_out), str(layer_path),
                        layout_obj=layout_obj, app_size=app_size,
                        text_pos=text_pos,
                    )
                except Exception as e:  # noqa: BLE001 — 只回退 PIL，绝不中断重合成
                    logger.warning(
                        f"AI 艺术字图层重贴失败，回退 PIL 标题: {type(e).__name__}: {e}")
                    headline_pasted = False
                if not headline_pasted:
                    logger.warning(f"AI 艺术字图层不可用（{stem}），本次回退 PIL 标题")

            if not headline_pasted:
                accent = PALETTE_ACCENTS[pi % len(PALETTE_ACCENTS)]
                # 每页智能配色：recompose 是「纯 PIL 零 AI」路径——只复用 meta 已存配色
                # （生成时落定），保证重合成像素一致；老快照无配色则回落旧查表 accent（同样
                # 像素零漂移），绝不在此采样/调 LLM。与 font_id 注入同构。
                text_style_obj, text_palette_overrides = _apply_text_palette(
                    text_style_obj, ai_theme, None,
                    existing=text_palette_existing, allow_derive=False,
                )
                text_overlay.add_headline(
                    str(tmp_out), title, accent_rgb=accent,
                    layout_obj=layout_obj, app_size=app_size,
                    style=text_style_obj,
                    text_pos=text_pos,
                    text_palette=text_palette_overrides,
                )
        # 5) 原子替换。
        tmp_out.replace(out_path)
    except Exception as e:  # noqa: BLE001
        if tmp_out.exists():
            try:
                tmp_out.unlink()
            except OSError:
                pass
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}

    # 重合成后更新 meta 快照（下拉初值随之改变）。
    meta.update({
        "layout_id": layout_id, "text_style_id": text_style_id,
        "font_id": font_id,
        "frame_style_id": frame_style_id,
        "model_spec_id": model_spec_id,
        "show_headline": show_headline, "show_stickers": show_stickers,
        "title": title,
        # 即时调整新增：回写本次重画的底图源与模特显隐，作下次 recompose 初值。
        "background_source": bg_source, "show_model": show_model,
        # 背景描述 id 快照回填（recompose 不重生背景，仅供下次下拉初值）。
        "bg_prompt_id": bg_prompt_id,
        # 模特自由定位框：本次用 box 重画则回写，供下次编辑器初值与重画回落。
        # 未用 box（走预设）则置 None，让下次回落预设。
        "model_box": model_box,
        # 截图自由定位框：本次用 box 重画则回写，供下次编辑器复原与重画回落；
        # 未用 box（走布局默认）则置 None，让下次回落布局默认。
        "app_box": app_box,
        # 文字位置覆盖：本次用 text_pos 重画则回写，供下次编辑器初值与重画回落；
        # 未用覆盖（走布局默认 band）则置 None，让下次回落布局默认。
        "text_pos": text_pos,
        # 每页智能配色：原样保留 meta 已存配色（recompose 不重派生，复用以保重合成
        # 像素一致）；老快照无则保持缺省。
        "text_palette": text_palette_existing,
        # 贴纸位置数组：本次合成所用的（含编辑器增删改），回写供下次初值。
        "stickers": sticker_specs,
        # 标题预览缓存失效：recompose 可能改了 title/text_style/show_headline，旧
        # __headline.png 不再可信。清几何（懒加载语义：不在此重渲，下次点开编辑器再懒建）。
        "headline_geo": None,
        # 注：标题维度字段（headline_mode / title_style_id / main_color /
        # headline_ai_layer）**默认故意不出现在这份 update 里**——它们由生成时落定，
        # recompose 既不重生也不改写，靠 meta.update 只覆盖列出的键来天然保留；
        # 若在此写 None 会让下次 recompose 找不到艺术字图层、永久退回 PIL 标题。
        # 例外：force_pil_headline（结果页选「普通标题」）时显式落 headline_mode='pil'，
        # 让「转普通」持久化，下次 recompose 不再找艺术字图层（这是唯一改此键的路径）。
        **({"headline_mode": "pil"} if force_pil_headline else {}),
    })
    # 删除旧缓存文件（与清 geo 配套；缺失不抛）。
    _hp = ls.headline_path(product_id, stem)
    if _hp.exists():
        try:
            _hp.unlink()
        except OSError:
            pass
    ls.save_meta(product_id, stem, meta)

    return {"ok": True, "rel_path": rel_path}
