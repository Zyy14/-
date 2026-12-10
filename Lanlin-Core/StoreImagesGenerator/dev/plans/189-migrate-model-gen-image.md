---
id: 189-migrate-model-gen-image
title: 模特工坊（model_gen 两分支）接入统一入口 + 清理 openai_image_client 旧逻辑
depends_on: [182-ai-providers-image-fallback]
max_retries: 3
---

## 背景 / 目标
`core/model_gen.py` 的两个后端分支（`_gemini_generate_model_variants`/
`_openai_generate_model_variants`，模特工坊）迁移到统一入口；
`core/openai_image_client.py` 中被取代的凭据轮换/重试/响应解析逻辑随之删除。

## 具体改动点
- [1] 改 `core/model_gen.py::_gemini_generate_model_variants`（line ~130）：删除内部
  `client = config.get_client()`/`model_id = config.resolve_model(None)`/`person_gen`/
  `_gen_one` 里的 `generate_content_resilient` 直连，改为并发 `n` 次调
  `generate_image_with_fallback(prompt, target_wh=(按 `_size_to_aspect_ratio` 反推的
  目标像素，沿用现有三档尺寸常量), ref_images=[ref_img], prefer="gemini")`，聚合逻辑
  （全局线程池、失败跳过、`errors_out` 记录）不变。
- [2] 改 `core/model_gen.py::_openai_generate_model_variants`（实际定义在
  `core/openai_image_client.py` line 467，`core/model_gen.py` 只是 import 调用）：改为
  直接调 `openai_image.generate_many(prompt, target_wh, ref_images=[ref_img], n=n)`
  （走 180 的统一入口，不再区分角落模特专属逻辑），`errors_out` 记录规则不变。
- [3] 改 `core/openai_image_client.py`：删除 `_request_once`/`_request_with_retry`/
  `_corner_model_fast_retry`/`_resolve_credentials`/`_is_moderation_blocked`/
  `_prepare_ref_upload`/`_parse_images_response`/`_parse_images_response_all`/
  `_openai_generate_model_variants`（全部逻辑已被 180 的 `core/ai_providers/openai_image.py`
  取代）。对 `_openai_generate_corner_model`：先 `grep -rn
  "_openai_generate_corner_model" core/ demo/ web/` 确认剩余调用点，若已被 187 完全覆盖
  （角落模特 openai 分支）则整个函数一并删除；若仍有独立调用点，改为调
  `openai_image.generate_many` 后保留薄壳。删留决定记入执行摘要。

## 验收标准
- `.venv/bin/python -m pytest tests/test_model_gen.py tests/test_model_variants_client.py tests/test_model_random_pick.py` 全绿
- 无回归：`.venv/bin/python -m pytest tests/test_openai_multi_credential.py tests/test_openai_corner_slow_retry.py tests/test_model_studio_api.py` 全绿（若这两个 openai 专属测试文件因逻辑整体搬走而不再适用，在执行摘要说明并把仍有效的断言迁到 `tests/test_ai_providers_openai_image.py`，不能直接删测试文件了事）

## 执行摘要

### 改动点 [1][2]：`core/model_gen.py`
- `_gemini_generate_model_variants`：删除内部 `config.get_client()`/`resolve_model`/
  `resolve_person_generation`/`generate_content_resilient` 直连及 `GCP_PROJECT_ID`
  前置检查（官方 Vertex 专属前提，随统一入口一起退休），改为并发 `n` 次调
  `generate_image_with_fallback(prompt, target_wh, ref_images=[ref_img],
  temperature=0.85, prefer="gemini")`；聚合逻辑（全局线程池 `_gen_pool()`、失败跳过、
  `errors_out` 记录）不变。新增 `_size_to_wh(size) -> (w, h)` 取代原
  `_size_to_aspect_ratio`（三档 "WxH" 字符串直接反解成像素元组，不再映射到
  aspect_ratio）。
- `_openai_generate_model_variants`：原定义在 `core/openai_image_client.py`（line
  467），`core/model_gen.py` 只 import 调用；现改为在 `model_gen.py` 本地重新实现，
  直接调 `openai_image.generate_many(prompt, target_wh, ref_images=[ref_img], n=n)`
  （180 的 1K/HD 池路由），不再区分角落模特专属逻辑；`errors_out` 记录规则不变
  （`AIClientError` 兜底捕获两种失败）。

### 改动点 [3]：`core/openai_image_client.py`
- 已删除：`_corner_model_fast_retry`、`_summarize_json_shape`、
  `_parse_images_response_all`、`_openai_generate_model_variants`（全部逻辑已被
  180 的 `core/ai_providers/openai_image.py` 取代，等价覆盖见
  `tests/test_ai_providers_openai_image.py`）。
- **偏离计划之处（记录原因）**：计划原文列出还要删除
  `_request_once`/`_request_with_retry`/`_resolve_credentials`/
  `_is_moderation_blocked`/`_prepare_ref_upload`/`_parse_images_response`，理由是
  "全部逻辑已被 180 取代"。执行时 `grep -rn` 发现这个前提在当前代码库不成立：
  `core/logo_prompt_v2/provider.py::OpenAILogoProvider.generate` 仍在直接调用
  `openai_image_client._request_with_retry`（该模块的**唯一**生图路径），是
  **plan 190**（尚未执行）的迁移目标，不是本 189 的范围。若按计划删除这 6 个函数，
  会当场打断 logo 生产页现有功能且无替代实现。因此本次**保留**这 6 个函数不删，
  仅删掉上面 4 个确认无外部依赖、纯粹被模特工坊两分支取代的函数；`core/openai_image_client.py`
  的模块 docstring 已更新说明现状与保留原因，待 190 完成 logo_prompt_v2 迁移后
  本文件可整体退休。
- `_openai_generate_corner_model`：`grep -rn "_openai_generate_corner_model" core/
  demo/ web/` 确认仍有独立调用点（`core/orchestrator.py` 的角落模特分支与两处突破式
  单图管线，共 3 处），未被 187 覆盖（187 只处理了 Gemini 分支
  `_ai_generate_corner_model`）。因此改为薄壳：保留原签名
  `(model_refs, product, page, max_retries=2, prompt_override=None, grade_hint="")`，
  内部改调 `core.ai_providers.openai_image.generate_many(prompt, (_CORNER_MODEL_EDGE,
  _CORNER_MODEL_EDGE), ref_images=...)`（新增本地 `_CORNER_MODEL_EDGE = 1024` 常量，
  与 `core/vertex_client.py` 同名常量各自独立维护，不引入跨模块依赖）；命中
  `ModerationBlocked` 时仍对 `picked[0]`（本页锚点参考图）调
  `record_moderation_hit`，与历史行为一致；命中 `AIGenerationError`（全部凭据/池
  耗尽）返回 `None`。原自建的「秒级快重试 + 180s 慢重试轮」逻辑整体移除（下沉到
  `RelayPool`），`max_retries`/`CORNER_MODEL_SLOW_RETRY*` 配置对该函数变为死参数
  （历史调用方还在传 `max_retries`，保留签名不做瘦身）。

### 测试改动
- `tests/test_model_gen.py`：`test_size_to_aspect_ratio_mapping` → 改测
  `mg._size_to_wh`；`test_gemini_variants_no_project_returns_empty`（依赖已删除的
  `GCP_PROJECT_ID` 前置检查）→ 替换为 `test_gemini_variants_missing_ref_returns_empty`
  （覆盖仍然存在的「参考图缺失→安全返回 []」路径）；
  `test_gemini_variants_run_concurrently`/`test_gemini_variants_aggregate_failures`
  → 从桩 `_FakeClient`/`vc._extract_image`/`vc._diagnose_no_image` 改为直接桩
  `mg.generate_image_with_fallback`（用 `Barrier(3)` 证明并发、用
  `AIGenerationError` 表达失败），删掉不再需要的 `_FakeModels`/`_FakeClient` 类。
  其余 `_gemini_generate_model_variants`/`_openai_generate_model_variants`
  相关测试因原本就是桩模块级函数引用（未探入内部实现），未受影响、原样通过。
- `tests/test_model_variants_client.py`：删除 `test_parse_all_returns_every_image`/
  `test_parse_all_skips_bad_items`（测 `_parse_images_response_all`，已删除）、
  `test_variants_posts_edits_opaque_n3`/`test_variants_no_key_returns_empty`/
  `test_variants_moderation_blocked_no_retry`（测 `_openai_generate_model_variants`，
  已删除，等价覆盖见 `tests/test_ai_providers_openai_image.py`）；保留
  `_request_once`/`_prepare_ref_upload`/`_is_moderation_blocked` 相关测试（函数仍在，
  供 logo_prompt_v2 使用）。文件头 docstring 更新说明现状。
- `tests/test_openai_multi_credential.py`：只保留 `_resolve_credentials` 的 4 个
  测试（函数仍在）；删除角落模特「连续失败切换/三对失败慢重试/moderation 停止」
  与模特工坊「切换凭据/全部失败返回 []」共 5 个测试（对应旧实现已删除，等价覆盖见
  `tests/test_ai_providers_relay_pool.py` + `tests/test_ai_providers_openai_image.py`）。
- `tests/test_openai_corner_slow_retry.py`：按计划"重新用途化"整体重写，从测「秒级
  快重试 + 180s 慢重试轮」改为测新薄壳 `_openai_generate_corner_model` 的业务契约：
  成功落盘、moderation 命中只计 picked[0]、供应商耗尽不计 moderation、锚点张数随
  `CORNER_MODEL_REF_COUNT` 截断（默认 2 与显式 3 两档）。全程桩
  `oic.openai_image.generate_many`。
- `tests/test_prompt_builder.py`：`test_moderation_hit_counts_only_picked0`/
  `test_gateway_error_not_counted` 从桩 `oic._request_once`（抛 `RuntimeError`）改为
  桩 `oic.openai_image.generate_many`（分别抛 `ModerationBlocked`/
  `AIGenerationError`）；`_key_set` fixture 精简为只保留 `CORNER_MODEL_REF_COUNT`
  （凭据/慢重试相关配置已与新实现无关）。

### 验收结果
- `.venv/bin/python -m pytest tests/test_model_gen.py tests/test_model_variants_client.py
  tests/test_model_random_pick.py` → 全绿。
- 无回归：`.venv/bin/python -m pytest tests/test_openai_multi_credential.py
  tests/test_openai_corner_slow_retry.py tests/test_model_studio_api.py
  tests/test_prompt_builder.py` → 全绿（`test_openai_multi_credential.py`/
  `test_openai_corner_slow_retry.py` 按上述"改动说明"重新用途化，未直接删除测试
  文件）。
- 额外跑了下游可能受影响的 orchestrator 相关回归（`_openai_generate_corner_model`
  的调用方）：`tests/test_orchestrator_transmit.py tests/test_breakout_pipeline.py
  tests/test_breakout_single_pipeline.py tests/test_generate_single_page_plan.py
  tests/test_model_fallback_flag.py tests/test_corner_model_theme.py
  tests/test_breakout_scene_model.py tests/test_breakout_halfbody_prompt.py` →
  53 passed，无回归。

### 事后修正（发现于 190 执行时）
- 删除 `_corner_model_fast_retry`/`_openai_generate_model_variants` 后，判定
  `import time`/`import random` 在 `core/openai_image_client.py` 内部已无引用而
  删除，但漏查了 `tests/test_logo_prompt_v2_generation_retry.py`（189 验收范围外、
  190 才会跑到）仍引用 `oic.time.sleep`，导致该文件 4 个测试报
  `AttributeError: module 'core.openai_image_client' has no attribute 'time'`。
  已在 190 的执行中修复（`no_sleep` fixture 改为直接返回空列表，不再 monkeypatch
  不存在的模块属性），详见 190 的执行摘要。教训：模块级删除 import 前，除了搜索
  本模块和"计划涉及的测试文件"，还应搜索全仓库对 `模块名.符号名` 形式的引用
  （如 `oic.time`），因为这类引用不会在符号本身的 grep 里现形。
