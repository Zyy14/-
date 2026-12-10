---
id: 190-migrate-logo-prompt-v2-image
title: Logo Prompt v2 出图（OpenAILogoProvider）接入统一入口
depends_on: [182-ai-providers-image-fallback]
max_retries: 3
---

## 背景 / 目标
`core/logo_prompt_v2/provider.py::OpenAILogoProvider` 目前调
`core/openai_image_client._request_with_retry`（189 已删除该函数），改为调 180 的统一
入口。

## 具体改动点
- [1] 改 `core/logo_prompt_v2/provider.py::OpenAILogoProvider.generate`：删除
  `size not in {"1024x1024","1024x1536","1536x1024"}` 的硬性校验（统一入口按目标像素
  自动路由，不再要求调用方只能传三档字符串），内部改为按 `count` 张循环调
  `openai_image.generate(prompt, target_wh, ref_images=[Image.open(p) for p in
  reference_paths])`（`target_wh` 由原 `size: str` 参数 `split("x")` 解析为 `(w, h)`
  元组，保持对外方法签名 `generate(self, prompt, reference_paths, size, count) ->
  list[GeneratedImage]` 不变）。`GeneratedImage.provider`/`model` 字段值不变
  （`"chatgpt_image"`/`"configured"`）。

## 验收标准
- 用 `grep -rln "OpenAILogoProvider" tests/` 反查确认实际测试文件名，对该文件运行 `.venv/bin/python -m pytest <该文件>` 全绿
- 无回归：`.venv/bin/python -m pytest tests/test_logo_prompt_v2_generation.py tests/test_logo_prompt_v2_generation_retry.py tests/test_logo_prompt_v2_generation_contract.py` 全绿

## 执行摘要

### 改动点 [1]：`core/logo_prompt_v2/provider.py::OpenAILogoProvider.generate`
- 删除了 `size not in {"1024x1024","1024x1536","1536x1024"}` 的硬性白名单校验；
  新增 `_parse_size(size) -> (w, h)` 把 "WxH" 字符串解析成像素元组（格式非法时仍
  `raise ValueError("unsupported size")`，对外错误文案不变，只是判定条件从「限定
  三档」放宽为「格式合法即可」）。
- 内部改为按 `count` 张循环调 `core.ai_providers.openai_image.generate(prompt,
  target_wh, ref_images=...)`（180 的 1K/HD 池路由 + RelayPool 凭据轮换/重试），
  取代原 `core.openai_image_client._request_with_retry` 直连；`AIClientError`
  统一兜底转译成 `RuntimeError("image provider returned no image")`，与历史「无图
  即报错」的对外契约一致。`reference_paths` 改为在函数入口一次性用
  `Image.open(...).convert("RGB")` 读成 PIL 图列表再转发（而非把路径字符串转发给
  底层做 multipart 上传），因为统一入口的参数契约是 `ref_images: list[Image.Image]`。
  对外方法签名 `generate(self, prompt, reference_paths, size, count) ->
  list[GeneratedImage]` 与 `GeneratedImage.provider`/`model` 字段值均未变
  （`"chatgpt_image"`/`"configured"`）。
- `web/logo_prompt_v2.py` 的 API 层还有一处独立的 `size not in {...}` 校验（在调用
  `provider.generate` 之前，属应用层输入校验，非 `OpenAILogoProvider` 内部逻辑），
  计划未要求改动，本次未动——它与 provider 内部校验是两个独立层次，保留它不影响
  已放宽的 provider 契约（只是该 HTTP 端点目前仍只接受官方三档，其余调用方
  `LogoGenerationService`、测试等不受影响）。

### 关联修复（189 遗留的回归，非 190 计划范围但顺带修复）
- `tests/test_logo_prompt_v2_generation_retry.py` 的 `no_sleep` fixture 原本
  `monkeypatch.setattr(oic.time, "sleep", ...)`；189 迁移时因确认
  `_corner_model_fast_retry`/`_openai_generate_model_variants`（僅有的 `time.sleep`
  调用点）已删除而顺手删掉了 `core/openai_image_client.py` 的 `import time`，但漏查
  了这个属于 190 范围、189 执行时未运行的测试文件仍引用 `oic.time`，导致
  `AttributeError`。本次执行 190 时跑通「无回归」列表才发现，已修：`no_sleep`
  fixture 改为直接返回空列表（`_request_once`/`_request_with_retry` 本就没有任何
  sleep/退避逻辑，原 monkeypatch 只是防御性占位，现按注释说明为何去掉）。

### 是否顺带清理 `core/openai_image_client.py` 遗留函数
- 迁移 `provider.py` 后 `_request_once`/`_request_with_retry`/`_resolve_credentials`/
  `_is_moderation_blocked`/`_prepare_ref_upload`/`_parse_images_response` 在生产
  代码路径中已无调用方，但 `grep -rn` 发现 `scripts/probe_edits.py`（手动调试脚本）
  仍直接 `from core.openai_image_client import _request_once` 探测中转渠道。计划
  未列出清理 `openai_image_client.py`（只在 189 的执行摘要里提到"待 190 完成后本
  文件可整体退休"，190 本身的改动点只针对 `provider.py`），且删除会破坏这个调试
  脚本、并让仍存在的对应单测（`tests/test_model_variants_client.py`/
  `tests/test_openai_multi_credential.py`/`tests/test_logo_prompt_v2_generation_retry.py`）
  失去测试对象。因此本次**不清理**，已更新 `openai_image_client.py` 模块 docstring
  记录现状（唯一剩余调用方是 `scripts/probe_edits.py` + 对应单测），留给后续专门
  的清理任务处理。

### 测试改动
- `tests/test_logo_prompt_v2_provider.py`：重写为桩
  `core.ai_providers.openai_image.generate`（而非 `oic._request_once`）；删除
  `test_provider_rejects_invalid_count_and_size` 中「size="512x512" 应报错」的
  断言（新契约下这是合法尺寸），拆成 3 个新测试：
  `test_provider_raises_runtime_error_when_provider_exhausted`（`AIGenerationError`
  → `RuntimeError`）、`test_provider_rejects_invalid_count`（保留 count 校验）、
  `test_provider_rejects_malformed_size`（格式非法如 "not-a-size" 才报错）、
  `test_provider_accepts_non_official_size`（"512x512" 等非官方三档现在可用）。
- `tests/test_logo_prompt_v2_generation_retry.py`：仅修复上述 189 遗留的 `no_sleep`
  fixture 回归，测试内容（`_request_with_retry` 的重试/换凭据契约）未变——该函数
  仍在，行为未受本次迁移影响。

### 验收结果
- `grep -rln "OpenAILogoProvider" tests/` → 命中 `tests/test_logo_prompt_v2_provider.py`；
  `.venv/bin/python -m pytest tests/test_logo_prompt_v2_provider.py` → 全绿（6 passed）。
- 无回归：`.venv/bin/python -m pytest tests/test_logo_prompt_v2_generation.py
  tests/test_logo_prompt_v2_generation_retry.py tests/test_logo_prompt_v2_generation_contract.py`
  → 全绿（21 passed）。
- 额外跑了 `tests/` 下全部 `logo_prompt_v2` 相关测试（`-k logo_prompt_v2`）→
  70 passed，无回归。
