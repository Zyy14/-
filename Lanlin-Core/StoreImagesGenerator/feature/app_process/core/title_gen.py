"""AI 艺术字标题生成：用 Gemini 按参考图风格画一整块艺术字（绿底 chroma-key）+
纯色 BFS 抠图，产出固定宽高的透明 PNG 字节。

与 core/sticker_gen.py 同构：prompt 外置到 title_gen_prompt.json，风格库外置到
title_styles.json，本模块只薄封装「反推主色 → 拼 prompt → 调 Gemini（可带参考图）→
抠绿底 → 归一到固定宽高」。艺术字是「替代 PIL 标题的透明图层」，由上游合成贴回。

约定：
- 只走 Gemini：IMAGE 模态、绿底，下游 _remove_solid_background 抠图。
- 失败（拦截/无图/抠图后全透明/异常）返回 None，调用方据此回退 PIL 标题。
"""
from __future__ import annotations

import io
import json
import logging
from functools import lru_cache
from pathlib import Path

from PIL import Image
from google.genai import types

import config
from . import text_palette
from .image_utils import _remove_solid_background
from .prompt_builder import _loosest_safety_settings

logger = logging.getLogger(__name__)

_PROMPT_PATH = Path(__file__).resolve().parent / "title_gen_prompt.json"
_STYLES_PATH = Path(__file__).resolve().parent / "title_styles.json"
_REFS_DIR = Path(__file__).resolve().parent.parent / "assets" / "title_refs"

# 艺术字图层固定宽高（横向长条，覆盖主标题 + 副标题一个 lockup）。
# 1290x543：与上架图标题带的目标像素一致。此比例(~2.38:1)无对应 Gemini 宽高比档位，
# 故实际出图走 _aspect_ratio_for 就近匹配到最宽的 21:9，再由 _fit_to_size 等比缩放
# 居中落到该固定宽高（等比不拉伸，横向留白透明）。
DEFAULT_OUT_SIZE = (1290, 543)

# 艺术字实际占固定画布的比例：抠图后等比缩放时按此比例留出四周透明间隙，
# 使贴回底图后有呼吸留白（与参考图一致，避免撑满整块画布显得过大）。
# 图层仍恒为 DEFAULT_OUT_SIZE，间隙以透明像素形式包在内容四周，居中贴回不改锚点。
_CONTENT_FILL_FRAC = 0.82

# 主色 vs 背景的最低对比：既保「与背景一体」又保「够突出」，取主标题那档阈值。
DEFAULT_MAIN_MIN_CONTRAST = text_palette._MAIN_MIN_CONTRAST
# 采样彻底失败时的中性主色兜底。
_NEUTRAL_MAIN = (32, 32, 40)

# 文案净化上限：防注入/超长。
_MAX_TEXT_LEN = 80

# 默认风格 id：风格库文件读不到 / default 非法时回落到它。
_DEFAULT_STYLE = "chat_bubble_gradient"
# 内置最小风格库：风格库文件缺失/解析失败时兜底，至少含默认风格的片段。
_FALLBACK_STYLES: dict[str, dict] = {
    _DEFAULT_STYLE: {
        "label_cn": "渐变气泡字",
        "prompt_fragment": (
            "follow the reference image style exactly: heavy extra-bold rounded "
            "bubble letters with a smooth vertical gradient fill, thick black "
            "outline, a soft offset echo shadow behind the word, playful cute "
            "chat-app lettering"
        ),
        "ref_image": "chat_bubble_gradient.png",
        "fill_frac": 0.87,
    },
}

# Gemini 支持的宽高比档位（value 为数值比，用于就近匹配 out_size）。
_ASPECT_RATIOS: tuple[tuple[str, float], ...] = (
    ("9:16", 9 / 16), ("4:5", 4 / 5), ("3:4", 3 / 4), ("1:1", 1.0),
    ("4:3", 4 / 3), ("5:4", 5 / 4), ("3:2", 3 / 2), ("16:9", 16 / 9),
    ("21:9", 21 / 9),
)


# ---------- 主色反推 ----------

def _usable_sample(source) -> tuple[int, int, int] | None:
    """采样一张图的主色；不可用（空输入/解码失败/命中中性兜底）返回 None。

    text_palette.sample_bg_dominant 从不抛异常，失败时返回 _NEUTRAL_BG 兜底色，
    故这里把「返回值恰为该兜底色」也视为采样失败，交给下一级兜底。
    """
    if not source:
        return None
    try:
        rgb = text_palette.sample_bg_dominant(source)
    except Exception:  # noqa: BLE001 — 取色绝不该中断标题生成
        logger.warning("title_gen 主色采样异常，回落下一级兜底", exc_info=True)
        return None
    if not rgb or tuple(rgb[:3]) == tuple(text_palette._NEUTRAL_BG):
        return None
    return tuple(int(c) for c in rgb[:3])


def derive_main_color(
    bg_bytes,
    screenshot_bytes=None,
    min_ratio: float = DEFAULT_MAIN_MIN_CONTRAST,
) -> tuple[int, int, int]:
    """从背景反推艺术字主色：背景主色出发，再朝黑/白推开到与背景对比≥min_ratio。

    「从背景出发」保证与画面一体，「推开对比」保证文字突出。
    背景采样失败 → 截图主色兜底（同样推开对比）→ 仍失败 → 中性主色。
    """
    bg_rgb = _usable_sample(bg_bytes)
    if bg_rgb is not None:
        return text_palette._push_for_contrast(bg_rgb, bg_rgb, min_ratio)

    shot_rgb = _usable_sample(screenshot_bytes)
    if shot_rgb is not None:
        return text_palette._push_for_contrast(shot_rgb, shot_rgb, min_ratio)

    return _NEUTRAL_MAIN


# ---------- prompt / 风格库 ----------

@lru_cache(maxsize=1)
def _load_prompt_config() -> dict:
    try:
        return json.loads(_PROMPT_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"base": ""}


def _coerce_main_words(value) -> int | None:
    """把风格库里的 main_words 归一成非负 int；缺省/非法/负数 → None（表示不指定）。"""
    if value is None:
        return None
    try:
        n = int(value)
    except (TypeError, ValueError):
        return None
    return n if n >= 0 else None


def _coerce_fill_frac(value) -> float | None:
    """把风格库里的 fill_frac 归一成 (0, 1] 的 float；缺省/非法/越界 → None（用模块默认）。

    fill_frac 是该风格艺术字占固定画布的比例（越小四周透明留白越大），
    按各自参考图墨迹占比单配；缺省回落 _CONTENT_FILL_FRAC。
    """
    if value is None:
        return None
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return f if 0.0 < f <= 1.0 else None


@lru_cache(maxsize=1)
def load_style_library() -> dict:
    """加载艺术字风格库，返回 {id: {label_cn, prompt_fragment, ref_image}}。

    文件缺失/解析失败时记 warning 并回落 _FALLBACK_STYLES；
    无论如何返回值里一定包含 _DEFAULT_STYLE。
    """
    try:
        raw = json.loads(_STYLES_PATH.read_text(encoding="utf-8"))
        styles = raw.get("styles") or []
        lib: dict[str, dict] = {}
        for item in styles:
            if not isinstance(item, dict):
                continue
            sid = item.get("id")
            if not sid:
                continue
            lib[sid] = {
                "label_cn": item.get("label_cn", sid),
                "prompt_fragment": item.get("prompt_fragment", ""),
                "ref_image": item.get("ref_image", ""),
                # 该风格「主标题取前几个词」的偏好；缺省/非法留 None，由上游回落
                # PIL 文字模板的 emphasis_mode/emphasis_n（零行为漂移）。
                "main_words": _coerce_main_words(item.get("main_words")),
                # 该风格艺术字占固定画布的比例；缺省/非法留 None，由 _fit_to_size
                # 回落 _CONTENT_FILL_FRAC。按各自参考图墨迹占比单配。
                "fill_frac": _coerce_fill_frac(item.get("fill_frac")),
            }
        if not lib:
            raise ValueError("风格库为空")
    except (OSError, ValueError) as e:
        logger.warning(f"艺术字风格库加载失败，回落内置兜底：{type(e).__name__}: {e}")
        lib = {k: dict(v) for k, v in _FALLBACK_STYLES.items()}
    # 保证默认风格一定在库内。
    if _DEFAULT_STYLE not in lib:
        lib[_DEFAULT_STYLE] = dict(_FALLBACK_STYLES[_DEFAULT_STYLE])
    return lib


def valid_style_ids() -> list[str]:
    """返回库内全部艺术字风格 id。"""
    return list(load_style_library().keys())


# 标题维度加权池：开关「AI 艺术字标题」开启后，批量 / 单项目多套逐套按此池抽标题
# 模式（仿 prompt_builder.BG_PATTERN_WEIGHTED_POOL 的加权设计）。pil 多、ai_artword
# 少 → 一批里 AI 艺术字约占 1/3，其余仍走现状纯 PIL 标题，避免整批全是 AI 艺术字。
# 想调频率就改这里的成员配比（唯一真源，app._pick_variant_styles 引用）。
# 注：开关关（headline_mode=="pil"）时 app 侧根本不抽这个池，恒 pil、零漂移。
HEADLINE_MODE_WEIGHTED_POOL = ["pil", "pil", "ai_artword"]


def style_main_words(style_id: str | None) -> int | None:
    """返回该风格「主标题取前几个词」的偏好；未配置返回 None。

    None 表示该风格不覆盖拆分，主/副标题词数仍沿用 PIL 文字模板的
    emphasis_mode/emphasis_n（见 orchestrator._split_headline_text）。
    """
    return load_style_library().get(style_id or "", {}).get("main_words")


def style_fill_frac(style_id: str | None) -> float:
    """返回该风格艺术字占固定画布的比例；未配置/非法回落 _CONTENT_FILL_FRAC。"""
    val = load_style_library().get(style_id or "", {}).get("fill_frac")
    return val if val is not None else _CONTENT_FILL_FRAC


def style_default() -> str:
    """返回风格库 default；非法/缺失回落 _DEFAULT_STYLE。"""
    try:
        raw = json.loads(_STYLES_PATH.read_text(encoding="utf-8"))
        d = raw.get("default")
    except (OSError, ValueError):
        d = None
    if d and d in load_style_library():
        return d
    return _DEFAULT_STYLE


def resolve_title_style(override: str | None = None) -> str:
    """归一最终风格 id：override > 库 default。非法值回落库 default。"""
    if override and override in set(valid_style_ids()):
        return override
    return style_default()


def _load_ref_image(style_id: str) -> Image.Image | None:
    """按风格的 ref_image 从 assets/title_refs/ 读透明 PNG；缺失/损坏返回 None。

    返回 None 时上游走 prompt-only 兜底（不传参考图），不报错。
    """
    name = (load_style_library().get(style_id, {}).get("ref_image") or "").strip()
    if not name:
        return None
    # 只认目录内的纯文件名，挡掉 ../ 之类的路径穿越。
    if Path(name).name != name:
        logger.warning(f"艺术字参考图名非法，忽略：{name!r}")
        return None
    path = _REFS_DIR / name
    try:
        with Image.open(path) as im:
            return im.convert("RGBA")
    except (OSError, ValueError) as e:
        logger.warning(
            f"艺术字参考图读取失败（{style_id}, {name}），走 prompt-only："
            f"{type(e).__name__}: {e}"
        )
        return None


def _color_text(value) -> str:
    """把颜色归一成 prompt 里可读的文本。

    (r,g,b[,a]) → #RRGGBB；已是字符串则原样清洗；空/非法 → 空串。
    """
    if value is None:
        return ""
    if isinstance(value, str):
        return " ".join(value.split())
    try:
        r, g, b = (max(0, min(255, int(c))) for c in tuple(value)[:3])
    except (TypeError, ValueError):
        return ""
    return f"#{r:02X}{g:02X}{b:02X}"


def _sanitize_text(raw: str, fallback: str = "") -> str:
    """净化文案：去花括号占位符/换行，压空白，截断。空则回退 fallback。"""
    s = (raw or "").strip()
    if not s:
        return fallback
    s = s.replace("{", " ").replace("}", " ").replace("\n", " ").replace("\r", " ")
    s = " ".join(s.split())
    return s[:_MAX_TEXT_LEN] or fallback


def _spelling_clause(title: str, sub: str) -> str:
    """把每个词逐字母拆开，明确告诉模型字母顺序，防止把 Chat 画成 Caht。

    图像模型对短英文词常出现字母乱序/漏字，通用的「spelled exactly」约束不够强。
    这里为每个词附上 letter-by-letter 拼写（如 "Chat" spelled C-h-a-t），给模型一个
    可对齐的字符序列。空词跳过；两段都空则返回空串（模板里该槽位留白，不残留占位）。
    """
    def _spell(text: str) -> str:
        parts = []
        for word in (text or "").split():
            # 只对含字母的词拼写，纯符号/数字词略过（拆开反而误导）。
            if any(ch.isalpha() for ch in word):
                parts.append(f'"{word}" spelled ' + "-".join(word))
        return "; ".join(parts)

    clauses = []
    main_spell = _spell(title)
    if main_spell:
        clauses.append(f"The headline is: {main_spell}.")
    sub_spell = _spell(sub)
    if sub_spell:
        clauses.append(f"The subtitle is: {sub_spell}.")
    if not clauses:
        return ""
    return (
        "Spell each word letter by letter, in this exact order: "
        + " ".join(clauses)
    )


def build_title_prompt(
    title: str,
    sub: str = "",
    main_color=None,
    stroke=None,
    sub_color=None,
    shadow=None,
    style_id: str | None = None,
) -> str:
    """拼出 Gemini 提示词：基底模板 + 风格片段 + 文案/配色槽位替换。

    style_id 经 resolve_title_style 归一（非法/缺省回落库 default）。
    副标题/阴影缺省时用模板的 no_sub / no_shadow 说明填槽，避免留下空槽位。
    模板缺某槽位时 replace 找不到原样跳过，不报错。
    {spelling} 槽位注入逐字母拼写约束，防止图像模型把短词字母画乱序。
    """
    final_style = resolve_title_style(override=style_id)
    lib_entry = load_style_library().get(final_style, {})
    fragment = lib_entry.get("prompt_fragment", "")
    cfg = _load_prompt_config()

    sub_text = _sanitize_text(sub, fallback=cfg.get("no_sub") or "")
    # 拼写约束用净化后的原始文案（sub_text 可能已被 no_sub 兜底替换成说明句，
    # 那种情况下 sub 本就为空，_spelling_clause 会自然跳过副标题段）。
    spelling = _spelling_clause(_sanitize_text(title), _sanitize_text(sub))

    # 参考图主导分叉：风格配了 ref_image → 用 base_ref 模板，字体/配色/装饰全照参考图，
    # 只替换文案；**不注入运行时反推的配色**（那会覆盖参考图的固有配色，正是「效果与图
    # 不符」的根因）。无参考图 → 回落原 base 模板（文字描述 + 动态反推配色，行为不变）。
    has_ref = bool((lib_entry.get("ref_image") or "").strip())
    if has_ref and (cfg.get("base_ref") or "").strip():
        # 参考图模式下 {style} 只作补充说明，去掉冗余的「follow the reference...」前缀。
        note = fragment.split(":", 1)[-1].strip() if ":" in fragment else fragment
        return (
            cfg["base_ref"].strip()
            .replace("{style}", note)
            .replace("{title}", _sanitize_text(title))
            .replace("{sub}", sub_text)
            .replace("{spelling}", spelling)
        )

    base = (cfg.get("base") or "").strip()
    shadow_text = _color_text(shadow) or (cfg.get("no_shadow") or "")
    return (
        base
        .replace("{style}", fragment)
        .replace("{title}", _sanitize_text(title))
        .replace("{sub}", sub_text)
        .replace("{spelling}", spelling)
        .replace("{main_color}", _color_text(main_color))
        .replace("{stroke}", _color_text(stroke))
        .replace("{sub_color}", _color_text(sub_color))
        .replace("{shadow}", shadow_text)
    )


# ---------- 生成 ----------

def _extract_image_bytes(resp) -> bytes | None:
    """从 Gemini 响应取第一段图像字节。"""
    if not resp or not getattr(resp, "candidates", None):
        return None
    content = getattr(resp.candidates[0], "content", None)
    parts = getattr(content, "parts", None) or []
    for part in parts:
        inline = getattr(part, "inline_data", None)
        if inline and inline.data:
            return inline.data
    return None


def _aspect_ratio_for(size: tuple[int, int]) -> str:
    """把目标宽高映射到 Gemini 支持的就近宽高比档位。"""
    w, h = size
    if w <= 0 or h <= 0:
        return "1:1"
    target = w / h
    return min(_ASPECT_RATIOS, key=lambda kv: abs(kv[1] - target))[0]


def _fit_to_size(
    img: Image.Image,
    out_size: tuple[int, int],
    fill_frac: float = _CONTENT_FILL_FRAC,
) -> Image.Image:
    """把抠好的艺术字等比缩放后居中放到 out_size 的透明画布上。

    输出恒为 out_size 固定宽高（上游按固定尺寸居中贴回），等比缩放避免字形拉伸变形。
    fill_frac 控制内容占画布的比例（越小四周透明留白越大），按风格单配。
    """
    ow, oh = out_size
    ow, oh = max(1, int(ow)), max(1, int(oh))
    w, h = img.size
    # 只填画布的 fill_frac，四周留透明间隙（呼吸留白），避免撑满显得过大。
    frac = fill_frac if 0.0 < fill_frac <= 1.0 else _CONTENT_FILL_FRAC
    scale = min(ow / w, oh / h) * frac
    new_w, new_h = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
    resized = img.resize((new_w, new_h), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (ow, oh), (0, 0, 0, 0))
    canvas.paste(resized, ((ow - new_w) // 2, (oh - new_h) // 2))
    return canvas


def generate_title_bytes(
    title: str,
    sub: str = "",
    main_color=None,
    stroke=None,
    sub_color=None,
    shadow=None,
    style_id: str | None = None,
    client=None,
    model_id: str | None = None,
    max_retries: int = 1,
    out_size: tuple[int, int] = DEFAULT_OUT_SIZE,
) -> bytes | None:
    """生成一整块 AI 艺术字标题：Gemini 出绿底图 → 抠图 → 归一到固定宽高的透明 PNG。

    风格有参考图时 contents=[prompt, ref_img]，缺失则 prompt-only。
    失败（无 client / 无图 / 抠图后全透明 / 异常）返回 None，调用方回退 PIL 标题。
    client/model_id 缺省时按 config 取默认。
    """
    if client is None:
        try:
            client = config.get_client()
        except Exception as e:  # noqa: BLE001 — 无凭据等，视为软失败回退 PIL
            logger.warning(f"艺术字生成拿不到 client：{type(e).__name__}: {e}")
            return None
    if client is None:
        return None
    if model_id is None:
        model_id = config.IMAGE_MODEL

    final_style = resolve_title_style(override=style_id)
    prompt = build_title_prompt(
        title, sub, main_color, stroke, sub_color, shadow, final_style,
    )
    ref_img = _load_ref_image(final_style)
    contents = [prompt, ref_img] if ref_img is not None else [prompt]
    cfg = types.GenerateContentConfig(
        response_modalities=["IMAGE"],
        # 低温收敛：让出图更贴参考图、减少随机漂移，提升同一套 4 张标题的风格一致性。
        temperature=0.3,
        image_config=types.ImageConfig(aspect_ratio=_aspect_ratio_for(out_size)),
        safety_settings=_loosest_safety_settings(),
    )

    for attempt in range(max_retries + 1):
        try:
            resp = client.models.generate_content(
                model=model_id, contents=contents, config=cfg,
            )
            data = _extract_image_bytes(resp)
            if not data:
                logger.warning(
                    f"艺术字标题未返回图片（{title!r}, attempt {attempt + 1}）"
                )
                continue
            # 绿底 → 透明：BFS 抠图，再裁掉透明留白。
            with Image.open(io.BytesIO(data)) as raw:
                cut = _remove_solid_background(raw.convert("RGBA"))
            bbox = cut.getbbox()
            if not bbox:
                # 整图被判为背景（纯绿底/无字），当硬失败让上游回退 PIL。
                logger.warning(
                    f"艺术字标题抠图后为空（{title!r}, attempt {attempt + 1}）"
                )
                continue
            out_img = _fit_to_size(
                cut.crop(bbox), out_size, fill_frac=style_fill_frac(final_style)
            )
            out = io.BytesIO()
            out_img.save(out, format="PNG")
            logger.info(
                f"艺术字标题生成成功（{title!r}, style={final_style}, "
                f"ref={'yes' if ref_img is not None else 'no'}）尺寸={out_img.size}"
            )
            return out.getvalue()
        except Exception as e:  # noqa: BLE001
            logger.warning(
                f"艺术字标题生成失败（{title!r}, attempt {attempt + 1}）: "
                f"{type(e).__name__}: {e}"
            )
    return None
