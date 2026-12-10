"""Gemini（`gemini-3-pro-image`）生图 provider 薄壳：191 迁移后本文件不再自己持有官方
Vertex client（`config.get_client()`），整体委托给 `core.ai_providers.gemini_image`
（181 已把这条链路换成 `GEMINI_IMAGE_*` 中转站凭据轮换 + 退避重试；出图后统一 resize 回
精确 `target_wh`，与 `openai_image` 同一返回契约）。

对外原语与 core 完全一致（`ai_client.py` 现在直接调
`core.ai_providers.fallback.generate_image_with_fallback`，不再经本文件的 `generate`/
`generate_many`；保留它们只是为了兼容还可能直接 import 本模块的旧引用与测试）：

- `generate(prompt, target_wh, *, ref_images=None, ref_bg=None, temperature=None) -> bytes`
- `generate_many(prompt, target_wh, *, ref_images=None, ref_bg=None, n=1,
  temperature=None) -> list[bytes]`

`_target_to_gemini`（把精确像素目标折成 `(aspect_ratio, image_size)` 两档）一并
re-export：`ai_client._trace_entry` 借它把折算结果写进调试追踪，供人工排查「这张图
实际用了哪个宽高比/分辨率档」。

注意历史上本文件的 `ref_ims` 关键字参数名，core 统一改成了 `ref_images`（180/181 定的
命名，与 `openai_image` 对齐）；调用方按新名字传参。
"""
from __future__ import annotations

from core.ai_providers.gemini_image import (  # noqa: F401
    _target_to_gemini,
    generate,
    generate_many,
)
