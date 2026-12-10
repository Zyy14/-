---
id: 182-ai-providers-image-fallback
title: 生图跨供应商退化（gemini_image 全站失败退 openai_image）
depends_on: [180-ai-providers-openai-image, 181-ai-providers-gemini-image]
max_retries: 3
---

## 背景 / 目标
生图跨供应商退化——`gemini_image` 全站失败（`AIGenerationError`）后，按目标尺寸自动转
`openai_image` 统一入口重试；`ModerationBlocked` 不触发任何退化。业务代码只调
`core/ai_providers/fallback.py` 暴露的函数，不自己 try/except 串两个 provider。

## 具体改动点
- [1] 新增 `core/ai_providers/fallback.py`：
  - `def generate_image_with_fallback(prompt: str, target_wh: tuple[int,int], *,
    ref_images=None, ref_bg=None, n: int = 1, temperature: float | None = None,
    prefer: str = "gemini") -> list[bytes]`：`prefer` 决定首选供应商，缺省 `"gemini"`
    （对应"主管线默认 Gemini"场景）。
    - `prefer == "gemini"`：`try: return gemini_image.generate_many(prompt, target_wh,
      ref_images=ref_images, ref_bg=ref_bg, n=n, temperature=temperature)`；
      `except ModerationBlocked: raise`；`except AIGenerationError: return
      openai_image.generate_many(prompt, target_wh, ref_images=ref_images,
      ref_bg=ref_bg, n=n)`（openai 无 temperature 参数，忽略该入参）。
    - `prefer == "openai"`：直接调 `openai_image.generate_many(...)`，不退化（openai
      生图目前没有"更上游"的供应商可退，本 plan 只实现 gemini→openai 单向）。
    - 其它值抛 `ValueError(f"未知 prefer: {prefer}")`。
- [2] 新增 `tests/test_ai_providers_image_fallback.py`：覆盖——
  1. `prefer="gemini"` 且 gemini 成功：只调 gemini，不碰 openai（mock 断言 openai 未被
     调用）。
  2. gemini 抛 `AIGenerationError` 后自动转 openai 成功。
  3. gemini 抛 `ModerationBlocked` 直接向上抛，openai 未被调用。
  4. `prefer="openai"` 直接走 openai，gemini 未被调用。
  5. `prefer="bogus"` 抛 `ValueError`。

## 验收标准
- `.venv/bin/python -m pytest tests/test_ai_providers_image_fallback.py` 全绿
- 无回归：`.venv/bin/python -m pytest tests/test_ai_providers_openai_image.py tests/test_ai_providers_gemini_image.py tests/test_ai_providers_image_fallback.py` 全绿

## 执行摘要
新增 `core/ai_providers/fallback.py`：`generate_image_with_fallback(prompt, target_wh,
*, ref_images=None, ref_bg=None, n=1, temperature=None, prefer="gemini")`——
`prefer="gemini"` 先试 `gemini_image.generate_many`，`ModerationBlocked` 直接
向上抛，`AIGenerationError` 时转 `openai_image.generate_many`（不传 temperature）；
`prefer="openai"` 直连 `openai_image`，不退化；其它值抛 `ValueError`。（本文件同时
预留了 185 要用的 `analyze_with_fallback` 的模块级 import 位——185 执行时在同一
文件里追加该函数，不新建文件。）

新增 `tests/test_ai_providers_image_fallback.py`（5 例：`prefer="gemini"` 成功只调
gemini、gemini `AIGenerationError` 退化到 openai、gemini `ModerationBlocked` 不
退化、`prefer="openai"` 直连不碰 gemini、未知 `prefer` 抛 `ValueError`）。

验收结果：`tests/test_ai_providers_image_fallback.py` 5 passed；无回归三件套
（`test_ai_providers_openai_image.py`+`test_ai_providers_gemini_image.py`+本文件）
合计 23 passed。
