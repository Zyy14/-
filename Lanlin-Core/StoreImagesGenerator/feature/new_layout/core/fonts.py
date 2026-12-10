"""字体注册表（文字效果系统的最底层依赖）。

把字体从写死在 TextStyle.font_candidates 的 macOS 绝对路径，抽成一个可复用的
独立维度：扫描仓库内 assets/fonts/ 下的字体文件，建立 font_id → 绝对路径 的注册表，
让「用哪个字体」变成 font_id 这一个可序列化、跨机器稳定的标识。

约定：
- 本模块只依赖标准库 + pathlib，不 import PIL / image_utils（保持纯数据 + 查找）。
- font_id = 字体文件名去掉扩展名（如 assets/fonts/Smiley.ttf → "Smiley"）。
- 查找绝不抛异常：缺失只记 warning，逐级降级到 fallback，最终回落系统默认字体。
"""

from __future__ import annotations

import json
import logging
from functools import lru_cache
from pathlib import Path

logger = logging.getLogger(__name__)

# core/fonts.py → 仓库根 → assets/fonts/
_FONTS_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"

# 支持的字体扩展名（TrueType / OpenType / TrueType Collection）。
_FONT_SUFFIXES = (".ttf", ".otf", ".ttc")

# 系统默认字体兜底链：font_id 与模板自带 fallback 都落空时的最后一档。
# 逐平台罗列圆体/粗体候选，查找时按 Path.exists() 取第一个存在的（见
# text_overlay._font_path），不存在的自动跳过，故多平台路径混列完全安全。
# 首选仍是 assets/fonts/ 自带字体（跨平台一致）；系统字体仅作缺字兜底，
# 全部落空也只回落 PIL 内置位图字体，不会抛异常。
_SYSTEM_FALLBACK = (
    # macOS（圆体）
    "/System/Library/Fonts/Supplemental/Arial Rounded Bold.ttf",
    "/System/Library/Fonts/SFCompactRounded.ttf",
    "/System/Library/Fonts/SFNSRounded.ttf",
    # Windows（无圆体，退而选粗黑体）
    r"C:\Windows\Fonts\ariblk.ttf",   # Arial Black
    r"C:\Windows\Fonts\arialbd.ttf",  # Arial Bold
    r"C:\Windows\Fonts\segoeuib.ttf", # Segoe UI Bold
    # Linux
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
)


def _scan_registry() -> dict[str, str]:
    """扫描 assets/fonts/ 建立 font_id → 绝对路径 注册表。

    目录不存在 / 为空都返回 {}，不抛异常。同名（不同扩展名）后扫描者覆盖前者，
    顺序按文件名排序保证稳定可复现。
    """
    registry: dict[str, str] = {}
    if not _FONTS_DIR.is_dir():
        return registry
    for p in sorted(_FONTS_DIR.iterdir()):
        if p.is_file() and p.suffix.lower() in _FONT_SUFFIXES:
            registry[p.stem] = str(p.resolve())
    return registry


# 启动时扫描一次（注册表在进程内稳定；新增字体需重启进程）。
_REGISTRY: dict[str, str] = _scan_registry()


def get_font_candidates(
    font_id: str | None,
    fallback_candidates=None,
) -> tuple[str, ...]:
    """返回按优先级排好的字体路径候选元组，供 PIL 逐个尝试加载。

    降级链（绝不抛异常）：
      1. font_id 命中仓库注册字体 → 该绝对路径置于最前；
      2. fallback_candidates（模板自带 font_candidates）→ 依序接在后面；
      3. 系统默认字体兜底链 → 最后一档。

    font_id 给定但未命中注册表时记 warning（拼写/未放字体），仍继续降级。
    """
    out: list[str] = []

    if font_id:
        path = _REGISTRY.get(font_id)
        if path:
            out.append(path)
        else:
            logger.warning(
                "font_id %r 未在 assets/fonts/ 注册表命中，降级到 fallback", font_id
            )

    if fallback_candidates:
        out.extend(str(c) for c in fallback_candidates)

    out.extend(_SYSTEM_FALLBACK)

    # 去重保序，避免同一路径重复出现（如 fallback 与系统兜底重叠）。
    seen: set[str] = set()
    deduped: list[str] = []
    for c in out:
        if c not in seen:
            seen.add(c)
            deduped.append(c)
    return tuple(deduped)


def list_fonts() -> list[dict[str, str]]:
    """返回 [{id, label}, ...]，供前端 / 模板下拉用。

    数据源以 font_styles.json 登记为准（与随机底座 valid_font_ids / AI 抉择 /
    resolve_font 同一份），label 取库内 label_cn（缺失回落 id）。顺序按 json
    登记顺序，便于编辑层控制下拉排序。库为空时返回 []。
    """
    lib = load_font_library()
    return [
        {"id": fid, "label": meta.get("label_cn") or fid}
        for fid, meta in lib.items()
    ]


# ---------------------------------------------------------------------------
# 字体描述库 + 解析层
#
# 与 core/sticker_gen.py 的 load_style_library / valid_style_ids / style_default
# / resolve_sticker_style 完全同构：外置每个字体的语义描述（供 LLM 抉择用），并把
# 「用户 override / AI 选择 / 库默认」归一成最终 font_id。这是后续「随机底座」与
# 「AI 抉择」共用的纯数据底座，只依赖 stdlib + pathlib，绝不抛异常。
#
# 与 _REGISTRY（实际扫到的字体文件）解耦：本层只认库里登记过的 font_id，不校验
# 文件是否存在——渲染期 get_font_candidates 已有 warning + 降级兜底。
# ---------------------------------------------------------------------------

# core/fonts.py 同目录下的字体描述库。
_FONT_STYLES_PATH = Path(__file__).resolve().parent / "font_styles.json"


@lru_cache(maxsize=1)
def load_font_library() -> dict:
    """加载字体描述库，返回 {font_id: {label_cn, description}}。

    文件缺失 / 解析失败 / 字段缺失都记 warning 并返回 {}，绝不抛异常。
    顶层 fonts 数组里缺 id 的条目被跳过；label_cn / description 缺失时各自空串兜底。
    """
    try:
        raw = json.loads(_FONT_STYLES_PATH.read_text(encoding="utf-8"))
        fonts = raw.get("fonts") or []
        lib: dict[str, dict] = {}
        for item in fonts:
            if not isinstance(item, dict):
                continue
            fid = item.get("id")
            if not fid:
                continue
            lib[fid] = {
                "label_cn": item.get("label_cn", fid),
                "description": item.get("description", ""),
            }
        return lib
    except (OSError, ValueError) as e:
        logger.warning(f"字体描述库加载失败，回落空库：{type(e).__name__}: {e}")
        return {}


def valid_font_ids() -> list[str]:
    """返回库内全部 font_id。"""
    return list(load_font_library().keys())


def font_default() -> str | None:
    """返回字体描述库 default 字段；须在 valid_font_ids() 内，否则 None。"""
    try:
        raw = json.loads(_FONT_STYLES_PATH.read_text(encoding="utf-8"))
        d = raw.get("default")
    except (OSError, ValueError):
        d = None
    if d and d in load_font_library():
        return d
    return None


def resolve_font(
    ai_theme: dict | None = None, override: str | None = None
) -> str | None:
    """归一最终 font_id：override > ai_theme['font_id'] > font_default()。

    任何不在 valid_font_ids() 里的值都忽略；全落空返回 None
    （= 不指定字体，交给随机兜底 / 渲染期 font_candidates 降级）。
    """
    valid = set(valid_font_ids())
    if override and override in valid:
        return override
    if ai_theme:
        cand = ai_theme.get("font_id")
        if cand and cand in valid:
            return cand
    return font_default()
