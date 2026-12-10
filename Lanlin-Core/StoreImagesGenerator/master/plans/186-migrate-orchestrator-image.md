---
id: 186-migrate-orchestrator-image
title: 主管线（core/orchestrator.py）接入统一生图入口 + 退化
depends_on: [182-ai-providers-image-fallback]
max_retries: 3
---

## 背景 / 目标
`core/orchestrator.py` 是主管线核心，多处直连 `config.get_client()`（Vertex 官方）+
`config.resolve_model`/`resolve_person_generation` + `generate_content_resilient` 出图
（背景生成、延伸、换脸、AI 标题层）。本 plan 把这些调用点改为调
`core/ai_providers/fallback.generate_image_with_fallback(prompt, target_wh,
prefer="gemini")`，退化链路由 182 提供，`orchestrator.py` 不再自己持有 Vertex client。

## 具体改动点
- [1] 改 `core/orchestrator.py`：定位现有 7 处 `client = config.get_client()` 及配套的
  `generate_content_resilient` 调用（`_generate_ai_headline_layer`、`generate_single`、
  `generate_corner_model_single`、`generate_breakout_model`、
  `generate_breakout_scene_model`、`generate_bg_image_bytes` 及其内部辅助），逐个改为：
  算出目标像素 `(w, h)`（沿用各函数现有的画布/页面尺寸来源，不改变尺寸计算逻辑本身）→
  `from core.ai_providers.fallback import generate_image_with_fallback` →
  `data = generate_image_with_fallback(prompt, (w, h), ref_images=refs_or_None,
  prefer="gemini")[0]`（取首张）→ 后续裁剪/合成逻辑不变（现有代码怎么处理返回的图像
  字节，改动后原样处理，只是字节来源换了函数）。**不改** prompt 拼装、
  `person_generation`/`temperature` 等业务参数的计算逻辑本身，只改"怎么发起 AI 调用、
  怎么拿到 bytes"这一段。
- [2] 删除 `core/orchestrator.py` 中因此变得多余的 `client = config.get_client()`、
  `model_id = config.resolve_model(model)`、`person_gen =
  config.resolve_person_generation(model_id)` 三行（原 7 处调用点各自的这三行）——
  `fallback.generate_image_with_fallback` 内部的 `gemini_image` provider 自己处理模型名
  与 person_generation。

## 验收标准
- `.venv/bin/python -m pytest tests/test_orchestrator_transmit.py tests/test_breakout_pipeline.py tests/test_breakout_single_pipeline.py tests/test_generate_single_page_plan.py tests/test_model_fallback_flag.py` 全绿（这批测试大量 `monkeypatch.setattr(orch.config, "resolve_model", ...)`，改动后这些 monkeypatch 点失效，需同步改为 `monkeypatch` 新的 `core.ai_providers.fallback.generate_image_with_fallback`）
- 无回归：`.venv/bin/python -m pytest tests/test_recompose.py tests/test_replace_in_box.py tests/test_title_gen.py` 全绿

## 执行摘要

**实际方案与原计划有偏离，已与用户确认**：`core/orchestrator.py` 的 Gemini 生图调用点
历史上只用 `aspect_ratio`（不分 1K/2K/4K 档）、支持用户在 3 个 Gemini 模型间任选、且
下游 `_extract_image`/`_diagnose_no_image` 依赖原始 google-genai response 对象诊断——
与 `generate_image_with_fallback`（面向"精确像素 + 分辨率分档 + 返回 bytes"协议）不兼容。
若强行套用会：(a) forcing 单一 `gemini-3-pro-image` 模型，破坏现有多模型选择；
(b) 给非 pro 模型误发 `image_size` 可能报 API 错误；(c) 跨供应商退化到 OpenAI 时缺少
安全的 `target_wh` 换算依据（历史协议是"比例"而非"像素"）。

征询用户后采纳方案："扩展 `gemini_image` provider：支持 model 覆盖，非
`gemini-3-pro-image` 时不发 `image_size`、不强行 resize，保留现有多模型选择，只把传输
换成 RelayPool 中转站"：

- 新增 `core/ai_providers/gemini_image.py::generate_raw(contents, cfg, *, model=None)`：
  只做"按 `GEMINI_IMAGE_*` 中转站凭据轮换 + 重试"这层传输替换（官方 Vertex → 中转站），
  不解析图像字节、不 resize、不重新构造 `cfg`——`contents`/`cfg` 由调用方自己组好、原样
  透传给 `client.models.generate_content`；`AIGenerationError`（全部凭据耗尽）向上抛，
  正常/被拦截的响应原样返回，调用方用现有 `_extract_image`/`_diagnose_no_image` 诊断。
- `core/orchestrator.py` 三处背景生成调用点（`generate_single`、`preview_bg_image`、
  `generate_bg_image_bytes`）把 `from .ai_resilience import generate_content_resilient` +
  `generate_content_resilient(model=model_id, contents=contents, cfg=cfg, client=client)`
  改为 `from core.ai_providers.gemini_image import generate_raw` +
  `generate_raw(contents, cfg, model=model_id)`。`preview_bg_image` 中因此不再需要
  `client = config.get_client()`，已删除；`generate_single`/`generate_bg_image_bytes` 中
  `client` 仍用于其它辅助调用，予以保留。
- **本 plan 范围内不实现**跨供应商退化（Gemini → OpenAI）：`generate_raw` 是纯传输层
  替换，不接 `fallback.py`；退化需要 `target_wh` 精确像素，而这三处历史上只有
  `aspect_ratio`，缺乏安全的换算依据，留待后续有实测验证后再评估。
- 同步修复：`tests/test_orchestrator_transmit.py`、`test_breakout_pipeline.py`、
  `test_breakout_single_pipeline.py`、`test_generate_single_page_plan.py`、
  `test_model_fallback_flag.py`、`test_title_gen.py` 的 `_base_mocks` 新增
  `monkeypatch.setattr(core.ai_providers.gemini_image, "generate_raw", ...)` 桩，
  避免 `generate_raw` 内部用环境变量组装真实 client 导致 `AIGenerationError`。

验收：`test_orchestrator_transmit.py test_breakout_pipeline.py
test_breakout_single_pipeline.py test_generate_single_page_plan.py
test_model_fallback_flag.py test_title_gen.py` 共 61 项全绿；
`test_ai_providers_*.py` 53 项全绿。
