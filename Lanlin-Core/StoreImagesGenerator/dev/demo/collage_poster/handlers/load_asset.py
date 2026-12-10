"""load_asset handler：把一个固定素材 / shared 列表里的第 index 项读成 RGBA 图。

两种取址方式（二选一，互斥）：
  - `params.path`：直接给固定素材相对名（如 "phones/mockup.png"）。
  - `params.from` + `params.index`：从 `ctx.shared` 的某个列表字段（如 screenshots）
    按下标取相对名——迁移期最常用的是 `from="screenshots", index=0`。
路径一律经 `ctx.resolve_asset` 解析成可 `Image.open` 的路径/字节，缺文件抛清晰错误。
产出 RGBA `Image`（后续 handler 统一按 RGBA 处理，避免模式漂移）。
"""
from __future__ import annotations

from typing import Any

from PIL import Image, UnidentifiedImageError


def handle_load_asset(ctx, inputs: Any, params: dict) -> Image.Image:
    """按 params 取一个素材相对名，经 ctx.resolve_asset 解析后读成 RGBA 图。"""
    rel = _resolve_rel_name(ctx, params)
    resolved = ctx.resolve_asset(rel)
    try:
        with Image.open(resolved) as im:
            return im.convert("RGBA")
    except FileNotFoundError as e:
        raise FileNotFoundError(f"load_asset 找不到素材文件：{rel!r} → {resolved!r}") from e
    except (UnidentifiedImageError, OSError) as e:
        raise ValueError(f"load_asset 无法读取素材 {rel!r} → {resolved!r}：{e}") from e


def _resolve_rel_name(ctx, params: dict) -> str:
    """从 params 得到素材相对名：优先 path，其次 from+index。"""
    path = params.get("path")
    if isinstance(path, str) and path.strip():
        return path

    field = params.get("from")
    if not isinstance(field, str) or not field.strip():
        raise ValueError("load_asset 需 params.path 或 params.from(+index)")
    if not hasattr(ctx.shared, field):
        raise ValueError(f"load_asset params.from={field!r} 不是 shared 的字段")

    seq = getattr(ctx.shared, field)
    if not isinstance(seq, (list, tuple)):
        raise ValueError(f"load_asset shared.{field} 不是列表字段，无法按 index 取")

    idx = params.get("index", 0)
    if not isinstance(idx, int) or isinstance(idx, bool):
        raise ValueError(f"load_asset params.index 必须为整数，得到 {idx!r}")
    if not -len(seq) <= idx < len(seq):
        raise IndexError(
            f"load_asset params.index={idx} 越界（shared.{field} 共 {len(seq)} 项）"
        )
    return seq[idx]
