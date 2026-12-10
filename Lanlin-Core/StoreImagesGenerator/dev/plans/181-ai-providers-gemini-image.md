---
id: 181-ai-providers-gemini-image
title: Gemini 生图转中转站（协议沿用 aspect_ratio + image_size 分档）
depends_on: [178-ai-providers-errors, 179-ai-providers-relay-pool]
max_retries: 3
---

## 背景 / 目标
把现有 `demo/collage_poster/providers/gemini_image.py` 的协议实现（`aspect_ratio` 8 档 +
`image_size` 1K/2K/4K 分档、按 `MAX_TIER` 封顶）搬到 `core/ai_providers/gemini_image.py`，
但客户端构造方式改变：不再用 `config.get_client()`（`vertexai=True` + 官方
`GCP_PROJECT_ID`），而是仿现有 `config.get_fallback_client()`（DMXAPI）的构造方式——
`genai.Client(vertexai=False, api_key=cred.api_key, http_options=types.HttpOptions(
base_url=cred.api_base, timeout=...))`，走中转站。凭据轮换改用 179 的 `RelayPool`。对外
签名与 180 对齐：`generate(prompt, target_wh, *, ref_images=None, ref_bg=None) -> bytes`、
`generate_many(..., n=1) -> list[bytes]`，同样在返回前 resize 回精确 `target_wh`（沿用现有
已验证的 resize 逻辑，只是从门面挪进 provider 内部，与 180 保持一致契约）。

## 具体改动点
- [1] 改 `config.py`：新增 `GEMINI_IMAGE_API_KEY`/`_API_BASE`/`_API_KEY_2`/`_API_BASE_2`/
  `_API_KEY_3`/`_API_BASE_3`（无默认值）；新增 `GEMINI_IMAGE_MODEL =
  os.environ.get("GEMINI_IMAGE_MODEL", "gemini-3-pro-image").strip()`；新增
  `GEMINI_IMAGE_MAX_TIER = os.environ.get("GEMINI_IMAGE_MAX_TIER", "2K").strip()`（沿用
  现有 `COLLAGE_GEMINI_MAX_TIER` 语义，改名去掉 `COLLAGE_` 前缀；**暂不删除**
  `COLLAGE_GEMINI_MAX_TIER`，191 迁移 collage 时再清理）。
- [2] 新增 `core/ai_providers/gemini_image.py`：逐字搬入现有
  `demo/collage_poster/providers/gemini_image.py` 的 `_ASPECT_RATIOS`、`_TIERS`、
  `_TIER_NAMES`、`_extract_image`、`_enum_name`、`_diagnose_no_image`、
  `_loosest_safety_settings`、`_pick_aspect_ratio`、`_cap_tier`（改读
  `config.GEMINI_IMAGE_MAX_TIER` 而非 `COLLAGE_GEMINI_MAX_TIER`）、`_pick_image_size`、
  `_target_to_gemini`。模型名改读 `config.GEMINI_IMAGE_MODEL`（原实现硬编码
  `"gemini-3-pro-image"` 不读 config——本次改成可配置，因为不同中转站可能对应不同模型
  名）。
  - `def _client_for(cred: RelayCredential)`：仿 `config.get_fallback_client()` 构造：
    `from google import genai; from google.genai import types; return
    genai.Client(vertexai=False, api_key=cred.api_key,
    http_options=types.HttpOptions(base_url=cred.api_base,
    timeout=int(config.GEMINI_TIMEOUT * 1000)))`。
  - `_pool()`：同 180 的懒加载模式，`RelayPool(load_credentials_from_env("GEMINI_IMAGE"))`，
    每次调用重新读取。
  - `_prepare_refs`、`_request_once(cred, prompt, target_wh, ref_images, ref_bg,
    temperature)`：仿现有 `generate()` 内部逻辑（`_target_to_gemini` 折算 `aspect/tier`
    → 组 `GenerateContentConfig` → `client.models.generate_content(
    model=config.GEMINI_IMAGE_MODEL, contents=..., config=cfg)` → `_extract_image` 取图，
    无图时 `_diagnose_no_image` 判 `blocked` → `ModerationBlocked` 或普通 `Exception`）。
  - `def generate_many(prompt, target_wh, *, ref_images=None, ref_bg=None, n=1,
    temperature=None) -> list[bytes]`：`pool.run(...)` 单张取图逻辑仿现有并发
    `generate_many`（gemini 单次只出 1 张，故并发逐张调用 `n` 次，仿 `ThreadPoolExecutor`
    形态），每张成功后 `Image.open(...).convert("RGBA")`，若尺寸不等于 `target_wh` 则
    `resize` 后重新编码 PNG bytes 返回。一张都没有才抛 `AIGenerationError`。
  - `def generate(prompt, target_wh, *, ref_images=None, ref_bg=None, temperature=None) ->
    bytes`：`generate_many(..., n=1)[0]` 薄封装。
- [3] 新增 `tests/test_ai_providers_gemini_image.py`：覆盖——
  1. `_client_for` 用假 `genai.Client` 验证 `vertexai=False` + `api_key`/`base_url` 来自
     凭据（不再是 `config.get_client()` 那套）。
  2. 尺寸映射沿用既有验证（`_pick_aspect_ratio`/`_pick_image_size`/`_target_to_gemini`，
     用例参照 `demo/collage_poster/tests/test_provider_gemini_image.py`，改 import
     路径）。
  3. 站内多凭据轮换：第 1 凭据失败切第 2 凭据成功。
  4. moderation 命中立即抛 `ModerationBlocked`。
  5. `generate_many(n=3)` 并发聚合 3 张，resize 回 `target_wh`。

## 验收标准
- `.venv/bin/python -m pytest tests/test_ai_providers_gemini_image.py` 全绿
- `.venv/bin/python -m pytest tests/test_ai_providers_errors.py tests/test_ai_providers_relay_pool.py tests/test_ai_providers_gemini_image.py` 全绿
- `.venv/bin/python -c "import config; assert config.GEMINI_IMAGE_MODEL == 'gemini-3-pro-image' and config.GEMINI_IMAGE_MAX_TIER == '2K'"` 通过

## 执行摘要
`config.py`：新增 `GEMINI_IMAGE_API_KEY[_2|_3]`/`_API_BASE[_2|_3]`（无默认值）、
`GEMINI_IMAGE_MODEL`（默认 `gemini-3-pro-image`）、`GEMINI_IMAGE_MAX_TIER`（默认
`2K`）；旧 `COLLAGE_GEMINI_MAX_TIER` 原样保留（注释标注"191 迁移时清理"）。

新增 `core/ai_providers/gemini_image.py`：逐字搬入
`demo/collage_poster/providers/gemini_image.py` 的 `_ASPECT_RATIOS`/`_TIERS`/
`_TIER_NAMES`/`_extract_image`/`_enum_name`/`_diagnose_no_image`/
`_loosest_safety_settings`/`_pick_aspect_ratio`/`_pick_image_size`/`_target_to_gemini`，
`_cap_tier` 改读 `config.GEMINI_IMAGE_MAX_TIER`；模型名改读
`config.GEMINI_IMAGE_MODEL`（原硬编码字符串）。新增 `_client_for(cred)` 仿
`config.get_fallback_client()` 的中转构造方式（`api_key=cred.api_key` +
`http_options=HttpOptions(base_url=cred.api_base, timeout=...)`，不含 `vertexai=True`/
project/location）。`_pool()` 每次调用重新读取环境变量（懒加载，同 180）。
`_prepare_refs` 复用 `core.ai_providers.openai_image._flatten_ref`/`_compress_ref`
（未重复实现）。`_request_once`（单次调用，无图时判 blocked 抛 `ModerationBlocked`
否则 `RuntimeError` 交 `RelayPool` 判重试）+ `generate`（`_pool().run(...)` 后
`_resize` 回精确 `target_wh`）+ `generate_many`（并发 n 次调 `generate`，逐张失败即
跳过，一张都没有才抛 `AIGenerationError`——`ModerationBlocked`/`AIGenerationError`
在 `generate_many` 内被统一捕获跳过，与历史 collage 版本行为一致，未改变此语义）。

新增 `tests/test_ai_providers_gemini_image.py`（8 例：尺寸映射三件套、
`_client_for` 验证走中转不走 Vertex、站内多凭据轮换、moderation 立即抛、
`generate_many(n=3)` 并发聚合并 resize、全部失败抛 `AIGenerationError`）。

验收结果：`tests/test_ai_providers_gemini_image.py` 8 passed；无回归三件套合计
21 passed；`config.GEMINI_IMAGE_MODEL`/`GEMINI_IMAGE_MAX_TIER` 断言通过。
