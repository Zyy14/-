---
id: 192-migrate-designer-generator-image
title: 模板设计台出图（designer/generator.py）接入统一入口
depends_on: [182-ai-providers-image-fallback]
max_retries: 3
---

## 背景 / 目标
`core/designer/generator.py::generate_store_image` 是全仓库唯一裸 httpx、无凭据轮换、无
重试的实现，迁移收益最直接——直接换成调 180 的统一入口即可白捡凭据轮换。

## 具体改动点
- [1] 改 `core/designer/generator.py::generate_store_image`：删除 `api_base`/`api_key`/
  `image_model` 的 `os.environ`/`config` 混读、`httpx.Client` 直连、`files`/`payload`
  手工拼装，改为：`refs = [reference_image, screenshot] + ([model_image] if model_image
  else []) + ([bg_image] if bg_image else [])`；
  `data = generate_image_with_fallback(prompt, target_wh=(1024, 1536)（沿用现有硬编码
  "1024x1536" 解析出的像素值，不引入新的尺寸计算逻辑）, ref_images=refs,
  prefer="openai")[0]`（该场景现状默认 OpenAI，不改变）；
  `return Image.open(io.BytesIO(data)).convert("RGBA")`。原有 `httpx.TimeoutException`/
  `ConnectError` 特化捕获删除，改为
  `except AIClientError as e: raise RuntimeError(str(e)) from e`（该函数对外契约目前是
  抛 `RuntimeError`，本 plan 不扩大改动面去改调用方的异常处理）。

## 验收标准
- `.venv/bin/python -m pytest tests/test_designer_generator.py` 全绿

## 执行摘要

- `core/designer/generator.py::generate_store_image`：删除了 `api_base`/`api_key`/
  `image_model` 的 `os.environ`/`config` 混读、`headers`/`url`/`files`/`payload` 手工拼装、
  `httpx.Client` 直连（含内部 `_post_once` 重试封装 `_GENERATE_MAX_RETRIES`/
  `_GENERATE_RETRY_BACKOFF`/`_is_retryable_http_error`），改为：
  `refs = [reference_image] + ([screenshot] if screenshot else []) + ([model_image] if
  model_image else []) + ([bg_image] if bg_image else [])`；
  `data = generate_image_with_fallback(prompt, _TARGET_WH, ref_images=refs,
  prefer="openai")[0]`；`return Image.open(io.BytesIO(data)).convert("RGBA")`。
  `except httpx.TimeoutException/ConnectError`/`RuntimeError` 的特化重试判断整段删除，
  改为 `except AIClientError as e: raise RuntimeError(str(e)) from e`（函数对外契约仍是
  抛 `RuntimeError`，未扩大改动面到调用方）。
- **偏离计划之处（`target_wh` 取值）**：计划文档写的是
  `target_wh=(1024, 1536)`（沿用"现有硬编码 1024x1536"的假设），但实际检查
  `git show HEAD:core/designer/generator.py` 发现原实现里 OpenAI 请求体是
  `"size": "auto"`，真正硬编码的是**生成后的 resize 目标** `TARGET_W, TARGET_H =
  1290, 2796`（App Store 竖版截图标准尺寸，`build_generation_prompt` 的 prompt 文案里
  也这样告诉模型）。计划描述与实际代码不符，因此改为传
  `_TARGET_WH = (1290, 2796)` 给 `generate_image_with_fallback`——provider 内部会路由到
  能覆盖该尺寸的池并直接 resize 回该精确尺寸，效果等价于原来「size=auto 出图再强行拉伸到
  1290×2796」的两步走法，但更直接、最终像素尺寸完全不变（对下游合成逻辑零影响）。
- 移除了不再使用的 `_image_to_bytes` 辅助函数（其唯一调用点就是被重写的
  `generate_store_image`）；`_image_to_base64` 未被本 plan 触及的代码路径使用，属于既有
  死代码，保持原样未删（超出本次改动范围）。
- 移除了不再需要的 `httpx`、`os`、`random`（保留，仍被 `pick_model_image` 使用）、`time`
  导入；新增 `from core.ai_providers.errors import AIClientError` 与
  `from core.ai_providers.fallback import generate_image_with_fallback`。
- 同步重写 `tests/test_designer_generator.py`：原先基于 mock `httpx.Client` 验证瞬时网络
  错误重试/4xx 不重试的用例已不适用（重试逻辑已下沉到 provider 层的 178/179/180/182，
  在 `tests/test_ai_providers_*.py` 中已有覆盖），改为直接 monkeypatch
  `gen.generate_image_with_fallback`，验证：① 调用参数（`prompt`/`target_wh=(1290,
  2796)`/`ref_images` 拼装顺序/`prefer="openai"`）；②
  `AIGenerationError`/`ModerationBlocked` 都会被正确映射为 `RuntimeError`（两者是
  `AIClientError` 子类）；③ 非 `AIClientError` 的异常（如 `ValueError`）不会被误吞/误改写。
  `build_generation_prompt`/`replace_device_screens` 的既有用例保持不变。
- 验收：`.venv/bin/python -m pytest tests/test_designer_generator.py
  tests/test_designer_task_worker.py tests/test_designer_generate_api.py
  tests/test_task_store.py -q` → 20 passed（后三个是直接/间接依赖
  `core/designer/generator.py` 的上游测试，均以 `monkeypatch.setattr(generator,
  "generate_store_image", ...)` 方式 mock，不受内部实现变化影响）。
