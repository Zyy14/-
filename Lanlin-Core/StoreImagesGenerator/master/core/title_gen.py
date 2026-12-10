"""AI 艺术字标题生成：用 Gemini 按参考图风格画一整块艺术字（绿底 chroma-key）+
纯色 BFS 抠图，产出固定宽高的透明 PNG 字节。

与 core/sticker_gen.py 同构：prompt 外置到 title_gen_prompt.json，风格库外置到
title_styles.json，本模块只薄封装「反推主色 → 拼 prompt → 调 Gemini（可带参考图）→
抠绿底 → 归一到固定宽高」。艺术字是「替代 PIL 标题的透明图层」，由上游合成贴回。

约定：
- 底层生图走 core.ai_providers.fallback.generate_image_with_fallback（首选
  gemini_image，全站失败退化 openai_image）：IMAGE 模态、绿底，下游
  _remove_solid_background 抠图。
- 失败（拦截/全部供应商耗尽/抠图后全透明）返回 None，调用方据此回退 PIL 标题。
"""
from __future__ import annotations

import hashlib
import io
import json
import logging
import re
from functools import lru_cache
from pathlib import Path

from PIL import Image

from . import text_palette
from .image_utils import _remove_solid_background
from core.ai_providers.fallback import generate_image_with_fallback
from core.ai_providers.errors import AIClientError

logger = logging.getLogger(__name__)

_PROMPT_PATH = Path(__file__).resolve().parent / "title_gen_prompt.json"
_STYLES_PATH = Path(__file__).resolve().parent / "title_styles.json"
_REFS_DIR = Path(__file__).resolve().parent.parent / "assets" / "title_refs"

# 艺术字图层固定宽高（横向长条，覆盖主标题 + 副标题一个 lockup）。
# 1290x543：与上架图标题带的目标像素一致，作为 target_wh 原样交给
# core.ai_providers.fallback.generate_image_with_fallback（188 迁移后由 provider
# 层负责折成就近宽高比档位 + resize 回精确像素），再由 _fit_to_size 等比缩放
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


_STYLE_ID_RE = re.compile(r"^[a-z][a-z0-9_]{1,47}$")
_ALLOWED_REF_EXT = {".png", ".jpg", ".jpeg", ".webp"}
_MAX_LABEL_LEN = 40
_MAX_FRAGMENT_LEN = 800


def _normalize_ref_ext(ext: str) -> str:
    e = (ext or "").strip().lower()
    if not e.startswith("."):
        e = f".{e}"
    if e not in _ALLOWED_REF_EXT:
        raise ValueError(f"不支持的格式：{ext}")
    return e


def _validate_style_id(style_id: str) -> str:
    sid = (style_id or "").strip()
    if not _STYLE_ID_RE.match(sid):
        raise ValueError(f"非法风格 id：{style_id!r}")
    return sid


def make_style_id(label: str) -> str:
    """由中文名生成稳定英文 id：能 slug 则 slug，否则 style_ + hash。"""
    slug = re.sub(r"[^a-z0-9]+", "_", (label or "").lower()).strip("_")
    if _STYLE_ID_RE.match(slug):
        return slug[:48]
    digest = hashlib.md5((label or "").encode("utf-8")).hexdigest()[:10]
    return f"style_{digest}"


def _read_raw_library() -> dict:
    try:
        raw = json.loads(_STYLES_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raw = {}
    if not isinstance(raw, dict):
        raw = {}
    styles = raw.get("styles")
    if not isinstance(styles, list):
        styles = []
    raw["styles"] = styles
    return raw


def _write_raw_library(raw: dict) -> None:
    _STYLES_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = _STYLES_PATH.with_name(_STYLES_PATH.name + ".tmp")
    tmp.write_text(
        json.dumps(raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
    )
    tmp.replace(_STYLES_PATH)
    load_style_library.cache_clear()


def _style_public(entry: dict, default_id: str) -> dict:
    sid = entry.get("id") or ""
    return {
        "id": sid,
        "label_cn": entry.get("label_cn") or sid,
        "prompt_fragment": entry.get("prompt_fragment") or "",
        "ref_image": entry.get("ref_image") or "",
        "main_words": _coerce_main_words(entry.get("main_words")),
        "fill_frac": _coerce_fill_frac(entry.get("fill_frac")),
        "is_default": sid == default_id,
    }


def refs_dir() -> Path:
    """艺术字参考图目录（assets/title_refs）。"""
    return _REFS_DIR


def list_styles_full() -> dict:
    """管理页用：带 prompt / 参考图名 / 是否默认。"""
    raw = _read_raw_library()
    default_id = style_default()
    styles = [
        _style_public(s, default_id)
        for s in raw["styles"]
        if isinstance(s, dict) and s.get("id")
    ]
    return {"default": default_id, "styles": styles}


def add_style(
    *,
    label_cn: str,
    prompt_fragment: str,
    image_bytes: bytes,
    ext: str = ".png",
    style_id: str | None = None,
    main_words: int | None = 1,
    fill_frac: float | None = None,
) -> dict:
    """新增一条风格：必须带参考图字节，写 JSON + assets/title_refs，并清缓存。"""
    label = (label_cn or "").strip()
    frag = (prompt_fragment or "").strip()
    if not label:
        raise ValueError("名称不能为空")
    if not frag:
        raise ValueError("风格描述不能为空")
    if not image_bytes:
        raise ValueError("必须上传参考图")
    e = _normalize_ref_ext(ext)
    sid = _validate_style_id((style_id or "").strip() or make_style_id(label))
    raw = _read_raw_library()
    if any(isinstance(s, dict) and s.get("id") == sid for s in raw["styles"]):
        raise ValueError(f"风格 id 已存在：{sid}")
    _REFS_DIR.mkdir(parents=True, exist_ok=True)
    ref_name = f"{sid}{e}"
    (_REFS_DIR / ref_name).write_bytes(image_bytes)
    mw = _coerce_main_words(main_words)
    if mw is None:
        mw = 1
    ff = _coerce_fill_frac(fill_frac)
    if ff is None:
        ff = _CONTENT_FILL_FRAC
    entry = {
        "id": sid,
        "label_cn": label[:_MAX_LABEL_LEN],
        "prompt_fragment": frag[:_MAX_FRAGMENT_LEN],
        "ref_image": ref_name,
        "main_words": mw,
        "fill_frac": ff,
    }
    raw["styles"].append(entry)
    if not (raw.get("default") or "").strip():
        raw["default"] = sid
    _write_raw_library(raw)
    return _style_public(entry, style_default())


def update_style(
    style_id: str,
    *,
    label_cn: str | None = None,
    prompt_fragment: str | None = None,
    main_words=None,
    fill_frac=None,
    image_bytes: bytes | None = None,
    ext: str | None = None,
) -> dict:
    """改元数据，可选换参考图。"""
    sid = (style_id or "").strip()
    raw = _read_raw_library()
    entry = next(
        (s for s in raw["styles"] if isinstance(s, dict) and s.get("id") == sid),
        None,
    )
    if entry is None:
        raise ValueError(f"未找到风格：{sid}")
    if label_cn is not None:
        label = label_cn.strip()
        if not label:
            raise ValueError("名称不能为空")
        entry["label_cn"] = label[:_MAX_LABEL_LEN]
    if prompt_fragment is not None:
        frag = prompt_fragment.strip()
        if not frag:
            raise ValueError("风格描述不能为空")
        entry["prompt_fragment"] = frag[:_MAX_FRAGMENT_LEN]
    if main_words is not None:
        mw = _coerce_main_words(main_words)
        if mw is None:
            raise ValueError("非法 main_words")
        entry["main_words"] = mw
    if fill_frac is not None:
        ff = _coerce_fill_frac(fill_frac)
        if ff is None:
            raise ValueError("非法 fill_frac")
        entry["fill_frac"] = ff
    if image_bytes:
        e = _normalize_ref_ext(ext or Path(entry.get("ref_image") or "x.png").suffix or ".png")
        _REFS_DIR.mkdir(parents=True, exist_ok=True)
        ref_name = f"{sid}{e}"
        (_REFS_DIR / ref_name).write_bytes(image_bytes)
        entry["ref_image"] = ref_name
    _write_raw_library(raw)
    return _style_public(entry, style_default())


def delete_style(style_id: str) -> None:
    """删除一条风格。不能删最后一条；不能删当前 default（须先改默认）。"""
    sid = (style_id or "").strip()
    raw = _read_raw_library()
    styles = [s for s in raw["styles"] if isinstance(s, dict) and s.get("id")]
    found = next((s for s in styles if s.get("id") == sid), None)
    if found is None:
        raise ValueError(f"未找到风格：{sid}")
    if len(styles) <= 1:
        raise ValueError("不能删除库中最后一条风格")
    if sid == raw.get("default"):
        raise ValueError("不能删除当前默认风格，请先改默认")
    raw["styles"] = [
        s for s in raw["styles"]
        if not (isinstance(s, dict) and s.get("id") == sid)
    ]
    _write_raw_library(raw)
    ref = (found.get("ref_image") or "").strip()
    if ref and Path(ref).name == ref:
        p = _REFS_DIR / ref
        try:
            if p.is_file():
                p.unlink()
        except OSError:
            pass


def set_default(style_id: str) -> str:
    sid = (style_id or "").strip()
    raw = _read_raw_library()
    ids = {s.get("id") for s in raw["styles"] if isinstance(s, dict)}
    if sid not in ids:
        raise ValueError(f"未找到风格：{sid}")
    raw["default"] = sid
    _write_raw_library(raw)
    return sid


# 标题维度加权池：开关「AI 艺术字标题」开启后，批量 / 单项目多套逐套按此池抽标题
# 模式（仿 prompt_builder.BG_PATTERN_WEIGHTED_POOL 的加权设计）。池内只有 ai_artword，
# 即开关开时整批恒 AI 艺术字，普通标题（pil）不参与随机——要普通标题请直接关开关。
# 想调频率就改这里的成员配比（唯一真源，app._pick_variant_styles 引用）。
# 注：开关关（headline_mode=="pil"）时 app 侧根本不抽这个池，恒 pil、零漂移。
HEADLINE_MODE_WEIGHTED_POOL = ["ai_artword"]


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


_DEFAULT_MIMIC_NOTE = "Match the reference image's title style exactly."


def _hide_empty_subtitle_instruction(prompt: str, has_sub: bool) -> str:
    """空副标题时不要把说明句放进引号，否则出图模型会把这句话画出来。"""
    if has_sub:
        return prompt
    return (
        prompt
        .replace(
            'with the smaller subtitle text "no subtitle line at all" placed directly under it as part of the same lockup',
            "as one headline only. Do not add a second line, and do not write any words about a missing subtitle",
        )
        .replace(
            'with the smaller subtitle text "no subtitle line at all" placed directly beneath it as part of the same lockup, matching the reference\'s proportions, layout and decorations',
            "as one headline only, matching the reference's proportions and decorations. Do not add a second line, and do not write any words about a missing subtitle",
        )
    )


def build_title_prompt(
    title: str,
    sub: str = "",
    main_color=None,
    stroke=None,
    sub_color=None,
    shadow=None,
    style_id: str | None = None,
    style_note: str | None = None,
) -> str:
    """拼出 Gemini 提示词：基底模板 + 风格片段 + 文案/配色槽位替换。

    style_id 经 resolve_title_style 归一（非法/缺省回落库 default）。
    副标题/阴影缺省时用模板的 no_sub / no_shadow 说明填槽，避免留下空槽位。
    模板缺某槽位时 replace 找不到原样跳过，不报错。
    {spelling} 槽位注入逐字母拼写约束，防止图像模型把短词字母画乱序。

    style_note 非空时（title_style_source="ai_mimic_reference" 场景）：不查本地
    风格库，直接走 base_ref 模板——字体/配色/装饰全部照调用方随后附带的参考图
    （generate_title_bytes 的 ref_image_override），本函数只负责拼「补充说明」
    文案本身，不涉及具体图片。style_id 此时被忽略。
    """
    has_sub = bool(_sanitize_text(sub))
    cfg = _load_prompt_config()
    sub_text = _sanitize_text(sub, fallback=cfg.get("no_sub") or "")
    # 拼写约束用净化后的原始文案（sub_text 可能已被 no_sub 兜底替换成说明句，
    # 那种情况下 sub 本就为空，_spelling_clause 会自然跳过副标题段）。
    spelling = _spelling_clause(_sanitize_text(title), _sanitize_text(sub))

    if style_note is not None and (cfg.get("base_ref") or "").strip():
        return _hide_empty_subtitle_instruction(
            cfg["base_ref"].strip()
            .replace("{style}", style_note or _DEFAULT_MIMIC_NOTE)
            .replace("{title}", _sanitize_text(title))
            .replace("{sub}", sub_text)
            .replace("{spelling}", spelling),
            has_sub,
        )

    final_style = resolve_title_style(override=style_id)
    lib_entry = load_style_library().get(final_style, {})
    fragment = lib_entry.get("prompt_fragment", "")

    # 参考图主导分叉：风格配了 ref_image → 用 base_ref 模板，字体/配色/装饰全照参考图，
    # 只替换文案；**不注入运行时反推的配色**（那会覆盖参考图的固有配色，正是「效果与图
    # 不符」的根因）。无参考图 → 回落原 base 模板（文字描述 + 动态反推配色，行为不变）。
    has_ref = bool((lib_entry.get("ref_image") or "").strip())
    if has_ref and (cfg.get("base_ref") or "").strip():
        # 参考图模式下 {style} 只作补充说明，去掉冗余的「follow the reference...」前缀。
        note = fragment.split(":", 1)[-1].strip() if ":" in fragment else fragment
        return _hide_empty_subtitle_instruction(
            cfg["base_ref"].strip()
            .replace("{style}", note)
            .replace("{title}", _sanitize_text(title))
            .replace("{sub}", sub_text)
            .replace("{spelling}", spelling),
            has_sub,
        )

    base = (cfg.get("base") or "").strip()
    shadow_text = _color_text(shadow) or (cfg.get("no_shadow") or "")
    return _hide_empty_subtitle_instruction(
        base
        .replace("{style}", fragment)
        .replace("{title}", _sanitize_text(title))
        .replace("{sub}", sub_text)
        .replace("{spelling}", spelling)
        .replace("{main_color}", _color_text(main_color))
        .replace("{stroke}", _color_text(stroke))
        .replace("{sub_color}", _color_text(sub_color))
        .replace("{shadow}", shadow_text),
        has_sub,
    )


# ---------- 生成 ----------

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
    ref_image_override: Image.Image | None = None,
    style_note: str | None = None,
) -> bytes | None:
    """生成一整块 AI 艺术字标题：Gemini 出绿底图 → 抠图 → 归一到固定宽高的透明 PNG。

    风格有参考图时带一张参考图，缺失则 prompt-only。
    失败（供应商全站失败/被拦截 / 抠图后全透明）返回 None，调用方回退 PIL 标题。

    188 迁移：底层生成改走 core.ai_providers.fallback.generate_image_with_fallback
    （首选 gemini_image，全站失败退化 openai_image），凭据轮换/重试都在 provider 层
    完成。`client`/`model_id`/`max_retries` 因此变为死参数（历史调用方还在传，保留
    签名不做瘦身，控制改动面）。

    ref_image_override 非空时（title_style_source="ai_mimic_reference" 场景）：
    完全不查本地风格库，直接把这张图当参考图仿照生成——`style_id` 被忽略，
    `fill_frac` 用模块默认 _CONTENT_FILL_FRAC（没有库条目可查专属配比）。
    """
    if ref_image_override is not None:
        prompt = build_title_prompt(
            title, sub, main_color, stroke, sub_color, shadow,
            style_note=style_note or _DEFAULT_MIMIC_NOTE,
        )
        ref_img = ref_image_override
        fill_frac_used = _CONTENT_FILL_FRAC
        style_label = "ai_mimic_reference"
    else:
        final_style = resolve_title_style(override=style_id)
        prompt = build_title_prompt(
            title, sub, main_color, stroke, sub_color, shadow, final_style,
        )
        ref_img = _load_ref_image(final_style)
        fill_frac_used = style_fill_frac(final_style)
        style_label = final_style

    refs = [ref_img] if ref_img is not None else None

    try:
        data = generate_image_with_fallback(
            prompt, out_size, ref_images=refs, prefer="openai",
        )[0]
    except AIClientError as e:
        logger.warning(f"艺术字标题生成失败（{title!r}）: {type(e).__name__}: {e}")
        return None

    # 绿底 → 透明：BFS 抠图，再裁掉透明留白。
    with Image.open(io.BytesIO(data)) as raw:
        cut = _remove_solid_background(raw.convert("RGBA"))
    bbox = cut.getbbox()
    if not bbox:
        # 整图被判为背景（纯绿底/无字），硬失败让上游回退 PIL。
        logger.warning(f"艺术字标题抠图后为空（{title!r}）")
        return None
    out_img = _fit_to_size(cut.crop(bbox), out_size, fill_frac=fill_frac_used)
    out = io.BytesIO()
    out_img.save(out, format="PNG")
    logger.info(
        f"艺术字标题生成成功（{title!r}, style={style_label}, "
        f"ref={'yes' if ref_img is not None else 'no'}）尺寸={out_img.size}"
    )
    return out.getvalue()
