---
id: 185-ai-providers-text-fallback
title: 文本跨供应商退化（gemini_text 全站失败退 openai_text）
depends_on: [183-ai-providers-gemini-text, 184-ai-providers-openai-text]
max_retries: 3
---

## 背景 / 目标
文本跨供应商退化：`gemini_text` 全站失败后转 `openai_text`；`ModerationBlocked` 不退化。
与 182 是同构的编排逻辑，写在同一个 `fallback.py` 里（182 已新增该文件）。

## 具体改动点
- [1] 改 `core/ai_providers/fallback.py`（182 已新增此文件）：新增
  `def analyze_with_fallback(images, prompt, response_schema, *, model: str | None = None,
  prefer: str = "gemini") -> dict`：
  - `prefer == "gemini"` 时 `try: return gemini_text.analyze(images, prompt,
    response_schema, model=model)`；`except ModerationBlocked: raise`；
    `except AIGenerationError: return openai_text.analyze(images, prompt,
    response_schema, model=None)`（`model` 不透传——两供应商模型名不通用，透传会导致
    openai 侧收到无效模型名，故显式传 `model=None` 走 openai 缺省 `config.OPENAI_TEXT_MODEL`）。
  - `prefer == "openai"` 直接调 `openai_text.analyze(images, prompt, response_schema,
    model=model)`，不退化。
  - 其它值抛 `ValueError(f"未知 prefer: {prefer}")`。
- [2] 把 `tests/test_ai_providers_image_fallback.py` 重命名为
  `tests/test_ai_providers_fallback.py`（182 建的文件在此 plan 里扩容覆盖文本部分，
  改名反映"图像+文本退化"都在同一模块）：新增覆盖——
  1. `prefer="gemini"` 成功只调 gemini。
  2. gemini 抛 `AIGenerationError` 转 openai 成功，且传给 `openai_text.analyze` 的
     `model` 参数为 `None`（不透传 gemini 模型名）。
  3. gemini 抛 `ModerationBlocked` 直接向上抛。
  4. `prefer="openai"` 直接走 openai。
  5. `prefer="bogus"` 抛 `ValueError`。

## 验收标准
- `.venv/bin/python -m pytest tests/test_ai_providers_fallback.py` 全绿（含图像 182 的用例与本 plan 新增的文本用例）
- 无回归：`.venv/bin/python -m pytest tests/test_ai_providers_openai_image.py tests/test_ai_providers_gemini_image.py tests/test_ai_providers_gemini_text.py tests/test_ai_providers_openai_text.py tests/test_ai_providers_fallback.py` 全绿

## 执行摘要
改 `core/ai_providers/fallback.py`：追加
`analyze_with_fallback(images, prompt, response_schema, *, model=None,
prefer="gemini")`——`prefer="gemini"` 先试 `gemini_text.analyze`，
`ModerationBlocked` 直接上抛，`AIGenerationError` 时转 `openai_text.analyze` 且
显式传 `model=None`（不透传 gemini 侧模型名）；`prefer="openai"` 直连
`openai_text`，不退化；其它值抛 `ValueError`。

把 `tests/test_ai_providers_image_fallback.py` 重命名为
`tests/test_ai_providers_fallback.py`，追加 5 例文本退化测试（成功只调
gemini、`AIGenerationError` 退化到 openai 且 `model` 参数为 `None`、
`ModerationBlocked` 不退化、`prefer="openai"` 直连、未知 `prefer` 抛
`ValueError`），与原 5 例生图退化测试合计 10 例。

验收结果：`tests/test_ai_providers_fallback.py` 10 passed；无回归五件套
（openai_image+gemini_image+gemini_text+openai_text+fallback）合计 40 passed。
