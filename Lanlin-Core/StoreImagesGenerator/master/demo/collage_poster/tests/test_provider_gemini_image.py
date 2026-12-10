"""gemini_image provider 薄壳单测（191 迁移后）。

191 起 `demo/collage_poster/providers/gemini_image.py` 不再自己持有官方 Vertex client，
整体委托给 `core.ai_providers.gemini_image`（181 已把这条链路换成 `GEMINI_IMAGE_*`
中转站凭据轮换）。尺寸映射（`_pick_aspect_ratio`/`_pick_image_size`/`_target_to_gemini`）、
出图/失败映射（moderation/无图/客户端异常）、`generate_many` 并发聚合等内部逻辑已经在
`tests/test_ai_providers_gemini_image.py` 覆盖，本文件不再重复，只验证「薄壳确实转调
到了 core 对应函数」这一接线契约，以及门面复用的 `_target_to_gemini` 仍可用（
`ai_client._trace_entry` 依赖它写调试字段）。

运行：.venv/bin/python -m pytest demo/collage_poster/tests/test_provider_gemini_image.py
"""
from __future__ import annotations

import core.ai_providers.gemini_image as core_gemini_image
from demo.collage_poster.providers import gemini_image


def test_generate_is_core_generate():
    """`generate` 就是 core 的同名函数对象（纯 re-export，不是同签名的另一份实现）。"""
    assert gemini_image.generate is core_gemini_image.generate


def test_generate_many_is_core_generate_many():
    assert gemini_image.generate_many is core_gemini_image.generate_many


def test_target_to_gemini_is_core_target_to_gemini():
    """`ai_client._trace_entry` 依赖这个符号写调试字段，191 迁移后仍需可用。"""
    assert gemini_image._target_to_gemini is core_gemini_image._target_to_gemini
    assert gemini_image._target_to_gemini(1290, 2796) == ("9:16", "2K")
