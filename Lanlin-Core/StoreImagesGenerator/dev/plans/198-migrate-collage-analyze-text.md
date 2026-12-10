---
id: 198-migrate-collage-analyze-text
title: collage 多图分析/审阅（analyze_images/review_images）接入统一文本入口
depends_on: [185-ai-providers-text-fallback]
max_retries: 3
---

## 背景 / 目标
`demo/collage_poster/ai_client.py::analyze_images`/`review_images`
（`_analyze_images_impl`）迁移到 `analyze_with_fallback`，`prefer` 沿用现状默认
`"gemini"`。

## 具体改动点
- [1] 改 `demo/collage_poster/ai_client.py::_analyze_images_impl`（~line 465）：删除
  `from core.ai_resilience import generate_content_resilient` 及内部直连逻辑，改为
  `analyze_with_fallback(images, prompt, response_schema, model=model or
  config.COLLAGE_ANALYZE_MODEL, prefer="gemini")`。`analyze_images`/`review_images`
  两个对外函数签名与并发槽（`_ANALYSIS_SEMAPHORE`/`_REVIEW_SEMAPHORE`）逻辑不变，只换
  内部实现来源。

## 验收标准
- `.venv/bin/python -m pytest demo/collage_poster/tests/test_ai_client_analyze.py` 全绿
- 无回归：`.venv/bin/python -m pytest demo/collage_poster/tests/test_ai_client.py` 全绿

## 执行摘要

### 改动
- `demo/collage_poster/ai_client.py::_analyze_images_impl`：删除
  `from core.ai_resilience import generate_content_resilient` 直连、手工判
  moderation 关键词（`openai_image._is_moderation_blocked`）、手工
  `json.loads`/结构校验，整体压缩为一行委托：
  `analyze_with_fallback(images, prompt, response_schema, model=use_model,
  prefer="gemini")`——`gemini_text.analyze`/`openai_text.analyze` 内部已经产出
  与本模块历史上完全一致的 `ModerationBlocked`/`AIGenerationError` 两个异常
  类型，且已完成单图/多图归一化 + `convert("RGB")` + JSON 解析 + 非 dict 校验，
  不再需要在这一层重复。
- `analyze_images`/`review_images` 两个对外函数签名、并发槽（`_ANALYSIS_SEMAPHORE`/
  `_REVIEW_SEMAPHORE`）逻辑按 plan 要求原样未动，只是 `_analyze_images_impl`
  内部实现来源换成统一入口。
- 清理死代码：`import json`、`from google.genai import types` 不再被本文件任何
  函数使用，一并删除。`AIClientError`/`ModerationBlocked`/`AIGenerationError`
  三个名字的 import 保留（文件顶部注释明确说明是为了让 `except
  ai_client.ModerationBlocked` 等既有调用方写法零改动继续工作，即便本文件内部
  不再直接 raise 这些类型）。

### 测试改写
`demo/collage_poster/tests/test_ai_client_analyze.py` 全量重写：原实现里的
「单图/多图归一化」「RGB 转换」「JSON 解析失败/非 dict/moderation 关键词判断」等
断言测的是已下沉到 provider 层的逻辑（对应覆盖见
`tests/test_ai_providers_gemini_text.py`/`tests/test_ai_providers_openai_text.py`/
`tests/test_ai_providers_fallback.py`），本文件改为 monkeypatch
`ai_client.analyze_with_fallback`，只验证 `ai_client` 这一层自己的职责：
- 并发槽选择（`review_images`/`analyze_images` 各走各自的 semaphore，不变）；
- `images`/`prompt`/`schema`/`prefer="gemini"` 原样转发给 `analyze_with_fallback`
  （单图/多图均不再在本层做归一化，直接透传对象恒等性验证 `is`）；
- `model` 缺省/覆盖逻辑（`use_model = model or config.COLLAGE_ANALYZE_MODEL or
  _ANALYZE_MODEL`）保持不变；
- `AIGenerationError`/`ModerationBlocked` 原样透传（不再由本层重新分类/包装）。

### 验收结果
- `.venv/bin/python -m pytest demo/collage_poster/tests/test_ai_client_analyze.py` → 12 passed。
- 无回归：`.venv/bin/python -m pytest demo/collage_poster/tests/test_ai_client.py` → 全绿
  （与上面合计 38 passed）。
- 额外验证（本次改动触及 `analyze_images`/`review_images` 的多个调用方 handler，
  超出 plan 列出的验收范围但顺手跑了一遍）：
  `.venv/bin/python -m pytest demo/collage_poster/tests/test_engine.py
  demo/collage_poster/tests/test_handler_analyze_theme.py
  demo/collage_poster/tests/test_engine_parallel_quality_refs.py
  demo/collage_poster/tests/test_template_card_fan.py
  demo/collage_poster/tests/test_server_projects_api.py
  demo/collage_poster/tests/test_handler_replace_screen_photo.py
  demo/collage_poster/tests/test_handler_screenshot_focus.py
  demo/collage_poster/tests/test_engine_quality_gate.py
  demo/collage_poster/tests/test_handler_gen_badge.py
  demo/collage_poster/tests/test_engine_parallel.py` → 163 passed（均直接 mock
  `analyze_images`/`review_images` 本身，未触达内部实现，不受影响）。
