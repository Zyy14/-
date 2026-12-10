"""OpenAI 生图（`gpt-image-2`）provider 薄壳：191 迁移后本文件不再自己实现 HTTP 直连 /
凭据轮换 / 退避重试，整体委托给 `core.ai_providers.openai_image`（180 统一入口：按目标
像素自动路由 1K/HD 两池，出图后 resize 回精确 `target_wh`）。

对外原语与 core 完全一致（`ai_client.py` 现在直接调
`core.ai_providers.fallback.generate_image_with_fallback`，不再经本文件的 `generate`/
`generate_many`；保留它们只是为了兼容还可能直接 import 本模块的旧引用与测试）：

- `generate(prompt, target_wh, *, ref_images=None, ref_bg=None, on_wire_request=None) -> bytes`
- `generate_many(prompt, target_wh, *, ref_images=None, ref_bg=None, n=1,
  on_wire_request=None) -> list[bytes]`
- `canvas_to_size(w, h, max_edge=3152, max_ratio=3.0, max_pixels=8_294_400) -> str`

191 迁移落实的既有决定（见 `plans/180-ai-providers-openai-image.md`）：**不再支持**
collage 特有的 relay 比例兼容开关（`COLLAGE_OPENAI_RELAY_ASPECT_COMPAT`）——180 设计
统一入口时已明确该开关是历史兼容手段、不继承进 core；本文件退休自己的 HTTP 实现后，
这个开关自然失效（config 项与 `.env.example` 里的注释保留，仅是文档意义上的历史记录，
不再有任何代码路径读取它）。

`_flatten_ref`/`_compress_ref`/`_pil_to_upload`/`_extract_image_bytes_list`/
`_is_moderation_blocked` 一并 re-export：
- `_flatten_ref`/`_compress_ref` 供 `providers/gemini_image.py`（参考图预处理，历史即复用
  本模块）与既有单测继续引用同名符号；
- `_is_moderation_blocked` 供 `ai_client._analyze_images_impl`（文本分析路径的 moderation
  识别，与生图 provider 无关但历史上共用这个关键词判定）继续引用；
- `_pil_to_upload`/`_extract_image_bytes_list` 供既有单测覆盖 multipart 编码 / 响应解析
  细节，避免这部分测试随迁移一并丢失。

`_extract_image_bytes`（取首张的薄封装）是本文件在 core 基础上补的小兼容函数——core 只有
`_extract_image_bytes_list`，历史上 collage 侧多一个「取首张」的便捷别名，供既有测试与
可能的调用方继续用。
"""
from __future__ import annotations

from core.ai_providers.openai_image import (  # noqa: F401
    _compress_ref,
    _extract_image_bytes_list,
    _flatten_ref,
    _is_moderation_blocked,
    _pil_to_upload,
    canvas_to_size,
    generate,
    generate_many,
)


def _extract_image_bytes(data: dict) -> bytes | None:
    """取响应里的第一张图字节（单图调用方用），没有则 `None`。"""
    items = _extract_image_bytes_list(data)
    return items[0] if items else None
