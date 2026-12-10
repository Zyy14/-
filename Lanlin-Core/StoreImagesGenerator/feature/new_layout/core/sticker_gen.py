"""AI 贴纸生成：用 Gemini 生图（绿底 chroma-key）+ 纯色 BFS 抠图，产出透明 PNG 字节。

与 core/model_gen.py 同构：prompt 外置到 sticker_gen_prompt.json，本模块薄封装
Gemini 调用 + 抠图。贴纸是「机外悬浮装饰」，由代码合成贴入（见 image_utils
._composite_sticker_layers），位置/大小走 meta["stickers"] 的 *_frac。

约定：
- 只走 Gemini（按用户要求）：1:1、IMAGE 模态、绿底，下游 _remove_solid_background 抠图。
- 失败（拦截/无图/异常）返回 None，调用方据此跳过该张，不影响整图产出。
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
from .image_utils import _remove_solid_background
from .prompt_builder import _loosest_safety_settings

logger = logging.getLogger(__name__)

_PROMPT_PATH = Path(__file__).resolve().parent / "sticker_gen_prompt.json"
_STYLES_PATH = Path(__file__).resolve().parent / "sticker_styles.json"

# 兜底主体（主题主体缺失/为空时用）。预设 type id（star 等）仍可经 subjects 字典展开。
DEFAULT_SUBJECT = "a glossy sparkle star"
# 主体文本净化上限：防注入/超长（自由文本可由 LLM 或用户输入）。
_MAX_SUBJECT_LEN = 120

# 默认风格 id：风格库文件读不到 / default 非法时回落到它。
_DEFAULT_STYLE = "glossy_3d"
# 内置最小风格库：风格库文件缺失/解析失败时兜底，至少含默认风格的片段。
_FALLBACK_STYLES: dict[str, dict] = {
    _DEFAULT_STYLE: {
        "label_cn": "光泽3D",
        "prompt_fragment": (
            "a cute glossy 3D-rendered icon with soft studio reflections, smooth rim "
            "lighting, premium app-marketing sticker style, vibrant saturated colors"
        ),
    },
}


@lru_cache(maxsize=1)
def _load_prompt_config() -> dict:
    try:
        return json.loads(_PROMPT_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"base": "", "subjects": {}}


@lru_cache(maxsize=1)
def load_style_library() -> dict:
    """加载风格库，返回 {id: {label_cn, prompt_fragment}}。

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
            }
        if not lib:
            raise ValueError("风格库为空")
    except (OSError, ValueError) as e:
        logger.warning(f"贴纸风格库加载失败，回落内置兜底：{type(e).__name__}: {e}")
        lib = dict(_FALLBACK_STYLES)
    # 保证默认风格一定在库内。
    if _DEFAULT_STYLE not in lib:
        lib[_DEFAULT_STYLE] = dict(_FALLBACK_STYLES[_DEFAULT_STYLE])
    return lib


def valid_style_ids() -> list[str]:
    """返回库内全部风格 id。"""
    return list(load_style_library().keys())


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


def resolve_sticker_style(
    ai_theme: dict | None = None, override: str | None = None
) -> str:
    """归一最终风格 id：override > ai_theme['sticker_style'] > 库 default。

    任何不在 valid_style_ids() 里的值都回落库 default。
    """
    valid = set(valid_style_ids())
    if override and override in valid:
        return override
    if ai_theme:
        cand = ai_theme.get("sticker_style")
        if cand and cand in valid:
            return cand
    return style_default()


def sanitize_subject(raw: str) -> str:
    """净化自由主体文本：去换行/花括号占位符、压空白、截断。空则回退默认主体。"""
    s = (raw or "").strip()
    if not s:
        return DEFAULT_SUBJECT
    s = s.replace("{", " ").replace("}", " ").replace("\n", " ").replace("\r", " ")
    s = " ".join(s.split())
    return s[:_MAX_SUBJECT_LEN] or DEFAULT_SUBJECT


def resolve_subject(subject: str | None) -> str:
    """把主体解析成可用于 prompt 的英文描述。

    优先把它当成预设 type id 查 subjects 字典（向后兼容 star/heart 等）；
    否则当成自由主体文本净化后直接用。
    """
    raw = (subject or "").strip()
    if not raw:
        return DEFAULT_SUBJECT
    subjects = (_load_prompt_config().get("subjects") or {})
    key = raw.lower().replace("-", "_").replace(" ", "_")
    if key in subjects:
        return subjects[key]
    return sanitize_subject(raw)


def build_sticker_prompt(subject: str, style_id: str | None = None) -> str:
    """拼出 Gemini 提示词：基底模板 + 风格片段 + 主体描述（预设 id 或自由文本均可）。

    style_id 经 resolve_sticker_style 归一（非法/缺省回落库 default）；
    base 模板里 {style} 替换成该风格片段，{subject} 替换成主体描述。
    模板缺 {style} 槽位时 replace 找不到原样跳过，不报错。
    """
    final_style = resolve_sticker_style(override=style_id)
    fragment = load_style_library().get(final_style, {}).get("prompt_fragment", "")
    cfg = _load_prompt_config()
    base = (cfg.get("base") or "").strip()
    return (
        base.replace("{style}", fragment).replace("{subject}", resolve_subject(subject))
    )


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


def generate_sticker_bytes(
    subject: str,
    client=None,
    model_id: str | None = None,
    max_retries: int = 1,
    style_id: str | None = None,
) -> bytes | None:
    """生成单张贴纸：Gemini 出绿底图 → _remove_solid_background 抠图 → 返回透明 PNG 字节。

    subject 为主体描述：预设 type id（star/heart…）或自由文本（中/英，如 "a cute lizard"）。
    style_id 为风格 id（缺省/非法回落库 default）。
    失败（无图/拦截/异常）返回 None。client/model_id 缺省时按 config 取默认。
    """
    if client is None:
        client = config.get_client()
    if model_id is None:
        model_id = config.IMAGE_MODEL

    final_style = resolve_sticker_style(override=style_id)
    prompt = build_sticker_prompt(subject, final_style)
    cfg = types.GenerateContentConfig(
        response_modalities=["IMAGE"],
        temperature=0.7,
        image_config=types.ImageConfig(aspect_ratio="1:1"),
        safety_settings=_loosest_safety_settings(),
    )

    for attempt in range(max_retries + 1):
        try:
            resp = client.models.generate_content(
                model=model_id, contents=[prompt], config=cfg,
            )
            data = _extract_image_bytes(resp)
            if not data:
                logger.warning(f"贴纸生成未返回图片（{subject!r}, attempt {attempt + 1}）")
                continue
            # 绿底 → 透明：BFS 抠图，再裁掉透明留白。
            with Image.open(io.BytesIO(data)) as raw:
                cut = _remove_solid_background(raw.convert("RGBA"))
            bbox = cut.getbbox()
            if bbox:
                cut = cut.crop(bbox)
            out = io.BytesIO()
            cut.save(out, format="PNG")
            logger.info(f"贴纸生成成功（{subject!r}, style={final_style}）尺寸={cut.size}")
            return out.getvalue()
        except Exception as e:  # noqa: BLE001
            logger.warning(
                f"贴纸生成失败（{subject!r}, attempt {attempt + 1}）: "
                f"{type(e).__name__}: {e}"
            )
    return None
