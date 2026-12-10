"""本地精选文字配色库（plan 74）。

三层解耦架构里的「数据层」：读 assets/text_palettes.json（9 套手工调好的三色组），
把每套映射成 core.text_palette.TextPalette（含 shadow 字段）。选择层（pick_palette）
只吐一个 index，渲染层消费 TextPalette.to_style_overrides()。

约定：
- 只依赖标准库 + core.text_palette，不 import orchestrator / 网络客户端；
- JSON 缺失 / 损坏 / 空 → 回落一套内置默认（绝不抛，不炸生成）；
- get_palette(index) 对越界 index 取模回绕，永远返回一个合法 TextPalette。
"""

from __future__ import annotations

import json
import logging
from dataclasses import replace
from functools import lru_cache
from pathlib import Path

from .text_palette import TextPalette, derive_banner_fill

logger = logging.getLogger(__name__)

# JSON 库位置：仓库根下的 assets/text_palettes.json（core/ 的上一级）。
_PALETTES_PATH = Path(__file__).resolve().parent.parent / "assets" / "text_palettes.json"

# JSON 缺失 / 损坏时的内置兜底：一套白填充 + 深描边 + 暖橙投影（必好看、必可读）。
# 只承载颜色；描边宽度 sub_stroke_frac 由模板/预设提供，配色库不产出。
_FALLBACK_PALETTE = TextPalette(
    main_fill=((255, 255, 255), (255, 240, 232)),
    main_stroke_rgba=(40, 20, 10, 255),
    sub_color_rgb=(255, 255, 255),
    sub_stroke_rgba=(40, 20, 10, 255),
    shadow_rgb=(255, 107, 53),
)
_FALLBACK_PALETTE = replace(
    _FALLBACK_PALETTE, banner_fill_rgba=derive_banner_fill(_FALLBACK_PALETTE),
)


def _rgb(seq, n: int):
    """把颜色数组钳成 n 元整数元组（每通道 [0,255]）。非法返回 None。"""
    try:
        vals = [max(0, min(255, int(round(float(c))))) for c in seq[:n]]
    except Exception:
        return None
    if len(vals) < n:
        return None
    return tuple(vals)


def _palette_from_entry(entry: dict) -> TextPalette | None:
    """把一条 JSON 配色映射成 TextPalette；结构非法返回 None（由加载器跳过）。"""
    try:
        main = entry.get("main") or {}
        sub = entry.get("sub") or {}

        raw_fill = main.get("fill") or []
        if not isinstance(raw_fill, list) or not raw_fill:
            return None
        top = _rgb(raw_fill[0], 3)
        bottom = _rgb(raw_fill[1], 3) if len(raw_fill) > 1 else top
        if top is None:
            return None
        if bottom is None:
            bottom = top
        main_fill = (top, bottom)

        main_stroke = _rgb(main.get("stroke"), 4) or (0, 0, 0, 255)
        main_shadow = _rgb(main.get("shadow"), 3)

        sub_fill = _rgb(sub.get("fill"), 3) or top
        raw_sub_stroke = sub.get("stroke")
        sub_stroke = _rgb(raw_sub_stroke, 4) if raw_sub_stroke else None
        # 投影色主/副共用；优先取 main.shadow，缺省回落 sub.shadow。
        shadow = main_shadow or _rgb(sub.get("shadow"), 3)

        palette = TextPalette(
            main_fill=main_fill,
            main_stroke_rgba=main_stroke,
            sub_color_rgb=sub_fill,
            sub_stroke_rgba=sub_stroke,
            shadow_rgb=shadow,
        )
        # 横幅底色：JSON 显式写 main.banner（RGB/RGBA）则优先取，否则从本套派生
        #（「深底横幅 + 白字」口径）。显式值只给 RGB 时补满 alpha=255。
        raw_banner = main.get("banner")
        banner = _rgb(raw_banner, 4) if raw_banner else None
        if banner is None and isinstance(raw_banner, (list, tuple)) and len(raw_banner) == 3:
            rgb3 = _rgb(raw_banner, 3)
            banner = (*rgb3, 255) if rgb3 else None
        if banner is None:
            banner = derive_banner_fill(palette)
        return replace(palette, banner_fill_rgba=banner)
    except Exception:  # noqa: BLE001 — 单条非法只跳过，不炸整库。
        return None


@lru_cache(maxsize=1)
def load_palette_library() -> tuple:
    """加载并缓存配色库，返回 (palettes: tuple[TextPalette], default_index: int)。

    JSON 缺失 / 解析失败 / palettes 数组空 → 回落内置默认单套，default_index=0。
    单条配色结构非法则跳过；全部非法时同样回落内置默认。
    """
    try:
        data = json.loads(_PALETTES_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        logger.warning("text_palettes.json 不存在，回落内置默认配色: %s", _PALETTES_PATH)
        return ((_FALLBACK_PALETTE,), 0)
    except Exception:  # noqa: BLE001 — 损坏 JSON 也回落，绝不炸。
        logger.warning("text_palettes.json 解析失败，回落内置默认配色", exc_info=True)
        return ((_FALLBACK_PALETTE,), 0)

    raw_list = data.get("palettes") if isinstance(data, dict) else None
    if not isinstance(raw_list, list) or not raw_list:
        logger.warning("text_palettes.json 无有效 palettes 数组，回落内置默认配色")
        return ((_FALLBACK_PALETTE,), 0)

    palettes: list[TextPalette] = []
    for entry in raw_list:
        if not isinstance(entry, dict):
            continue
        p = _palette_from_entry(entry)
        if p is not None:
            palettes.append(p)

    if not palettes:
        logger.warning("text_palettes.json 所有配色均非法，回落内置默认配色")
        return ((_FALLBACK_PALETTE,), 0)

    default_index = 0
    if isinstance(data, dict):
        try:
            default_index = int(data.get("default", 0)) % len(palettes)
        except Exception:
            default_index = 0
    return (tuple(palettes), default_index)


def palette_count() -> int:
    """库里配色套数（至少 1，因有内置兜底）。"""
    return len(load_palette_library()[0])


def default_index() -> int:
    """库默认 index。"""
    return load_palette_library()[1]


def get_palette(index: int) -> TextPalette:
    """按 index 取一套 TextPalette；越界取模回绕，永远返回合法配色（绝不抛）。"""
    palettes, _ = load_palette_library()
    try:
        idx = int(index) % len(palettes)
    except Exception:
        idx = 0
    return palettes[idx]
