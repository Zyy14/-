---
id: 199-cleanup-legacy-vertex-config
title: 清理官方 Vertex 直连配置与旧 ai_resilience 模块
depends_on: [186-migrate-orchestrator-image, 187-migrate-vertex-photo-locator-image, 188-migrate-title-sticker-image, 189-migrate-model-gen-image, 190-migrate-logo-prompt-v2-image, 191-migrate-collage-providers-image, 192-migrate-designer-generator-image, 193-migrate-style-palette-profile-text, 194-migrate-photo-locator-bg-infer-text, 195-migrate-prompt-polish-slogan-text, 196-migrate-logo-prompt-v2-text, 197-migrate-designer-analyzer-text, 198-migrate-collage-analyze-text]
max_retries: 3
---

## 背景 / 目标
全部 21 个调用点迁移完成后，官方 Vertex 直连与旧的 `ai_resilience.py`/单一 OpenAI 凭据
配置已无任何调用方，本 plan 做最终清理，确认无残留引用后删除。

## 具体改动点
- [1] 全局确认无残留：`grep -rn "config\.get_client()\|config\.get_fallback_client()\|GCP_PROJECT_ID\|GOOGLE_APPLICATION_CREDENTIALS\|generate_content_resilient" core/ demo/ web/ app.py`，逐条核对命中处均属于"已计划保留"的例外；若仍有命中，先补齐对应迁移，不在本 plan 里绕过检查直接删配置。
- [2] 改 `config.py`：确认 [1] 无残留后，删除 `GCP_PROJECT_ID`/`GCP_LOCATION`/
  `GOOGLE_APPLICATION_CREDENTIALS` 路径解析、`DMXAPI_API_KEY`/`DMXAPI_API_BASE`/
  `get_fallback_client()`、`get_client()`；`GEMINI_TIMEOUT` 若仍被 181/183 的
  `_client_for` 用到则保留，改写用途注释；删除旧的单一 `OPENAI_IMAGE_API_KEY`/
  `_API_BASE`/`_2`/`_3`（已被 180 的 `OPENAI_IMAGE_{1K,HD}_*` 取代）；删除
  `COLLAGE_GEMINI_MAX_TIER`（已被 181 的 `GEMINI_IMAGE_MAX_TIER` 取代，若 191 尚未清理
  引用则本 plan 顺带清理）。
- [3] 删除 `core/ai_resilience.py` 整个文件（逻辑已拆入 179 的 `RelayPool` + 182/185 的
  `fallback.py`）；删除对应的 `tests/test_ai_resilience.py`、
  `tests/test_config_fallback_client.py`（若其中仍有仅测试"配置解析本身"而非
  "resilience 逻辑"的用例，先迁移到 `tests/test_ai_providers_relay_pool.py` 再删，
  不能直接连带删除有效覆盖）。
- [4] 确认 `core/model_backend.py` 语义：`"chatgpt_image"`/`"gemini"` 两个 id 现在只
  决定「场景默认 provider 选谁」（对应 `fallback.py` 的 `prefer` 参数），不再决定
  1K/HD（那由 180 内部按尺寸自动分流）；更新其 docstring 说明这一点，
  `_MODEL_BACKENDS` 字典本身不需要改数据（`kind` 字段值不变）。

## 验收标准
- `.venv/bin/python -m pytest tests/test_ai_providers_relay_pool.py tests/test_model_backend.py` 全绿
- `grep -rn "config\.get_client()\|config\.get_fallback_client()\|GCP_PROJECT_ID" core/ demo/ web/ app.py` 无命中（不含 `.env.example` 等文档性文件；若文档提及则本 plan 顺带更新 `.env.example` 移除对应说明）
- 全仓库导入健康检查：`.venv/bin/python -c "import app"` 无异常（确认删除配置项后应用仍能正常启动到导入阶段）

## 执行摘要

全部 4 个改动点按计划完成，另发现并修复了计划外的测试回归：

- [1] 全局残留确认：`grep -rn "config\.get_client()\|config\.get_fallback_client()\|GCP_PROJECT_ID\|GOOGLE_APPLICATION_CREDENTIALS\|generate_content_resilient" core/ demo/ web/ app.py` 命中处逐条核对，均为注释/docstring（记录迁移历史），无真实代码调用。另外扫了 `scripts/`、`script/`（未在原 grep 范围内，但同属仓库维护代码）：
  - `scripts/probe_edits.py`、`script/gpt_img2img.py`：重写为走 `core.ai_providers.openai_image.generate`，凭据判据换成 `OPENAI_IMAGE_{1K,HD}_API_KEY`。
  - `scripts/test_corner_model_gen.py`：`_generate_image` 的 gemini 分支不再 `config.get_client()`，`_ai_generate_corner_model` 的 client/model_id/cfg 已是死参数直接传 None/占位；`derive_profile` 不再需要外部 client；移除了基于 `client is None` 的「无 GCP 凭证跳过」旁路判断（改由内层 provider 调用失败时的 try/except 兜底）。
  - `scripts/test_sticker_gen.py`、`scripts/test_sticker_styles.py`：`_generate_raw_green`/`_gen_green` 调试用的「抠图前原图」改走 `generate_image_with_fallback`（与线上 `generate_sticker_bytes` 同一入口，返回的正是抠图前字节），不再自己 `client.models.generate_content` 裸调 Vertex。
  - `scripts/extract_text_style.py`：`_analyze_one` 改走 `core.ai_providers.fallback.analyze_with_fallback`（PIL Image 入参，Gemini 优先/OpenAI 退化），移除死代码 `_mime_of`/`mimetypes` 依赖；同步重写 `tests/test_extract_text_style.py` 的 mock 目标（`ets.config.get_client` → `ets.analyze_with_fallback`），17 个用例全绿。
  - `scratch/*.py` 中的 `config.get_client()` 引用：确认 `scratch/` 已在 `.gitignore` 中整体排除、非 git 跟踪文件，不属于本项目维护代码，未改动。
  - `README.md` 中的 `GCP_PROJECT_ID`/`OPENAI_IMAGE_API_KEY` 等旧配置说明：按验收标准原文「不含 `.env.example` 等文档性文件」的豁免范围，本 plan 不处理，留给用户后续单独排期做文档更新。
- [2] `config.py` 清理已在本 plan 执行前的会话中完成（见 git diff：移除 GCP_PROJECT_ID/GCP_LOCATION/GOOGLE_APPLICATION_CREDENTIALS、DMXAPI_API_KEY/_API_BASE/get_fallback_client()、get_client()、旧版不分池 OPENAI_IMAGE_API_KEY/_API_BASE/_2/_3；GEMINI_TIMEOUT 保留并改写注释为供 gemini_image.py/gemini_text.py 构造中转站客户端用）。`COLLAGE_GEMINI_MAX_TIER` 经确认 191 已清理引用，config.py 中未见残留。
- [3] 删除 `core/ai_resilience.py`（确认零生产调用方后）与 `tests/test_ai_resilience.py`；`tests/test_config_fallback_client.py` 两个用例均为 `get_fallback_client()` 本身的行为测试（非「配置解析」测试），无可迁移的独立覆盖，直接删除。
- [4] `core/model_backend.py`：docstring 与 `kind` 字段注释更新，说明 `"chatgpt_image"`/`"gemini"` 现在只决定 `generate_image_with_fallback(prefer=...)` 的首选供应商，不再决定 OpenAI 侧 1K/HD（那由 `openai_image.generate()` 按目标像素自动路由，与 kind 选择正交）；`_MODEL_BACKENDS` 字典数据未改。
- 顺带更新 `.env.example`：完全重写为新架构分组（生图 Gemini / 生图 OpenAI 1K / 生图 OpenAI HD / 文本 Gemini / 文本 OpenAI + 两两退化说明），移除 GCP_PROJECT_ID/GOOGLE_APPLICATION_CREDENTIALS/DMXAPI_*/旧版 OPENAI_IMAGE_API_KEY 等全部已废弃项。

**计划外回归修复**（本 plan 改动 `config.py` 删除 `get_client`/`get_fallback_client` 后暴露，按项目「改到哪测到哪」规则一并修复，否则验收标准 [1] 的 grep 会漏掉 `monkeypatch.setattr(..., "get_client", ...)` 这类只在测试运行时才报错的引用）：
`monkeypatch.setattr(orch.config, "get_client", ...)`（`raising=True` 默认）在属性已不存在时会在 setup 阶段抛 `AttributeError`，而非等到真正被调用才失败——这类死掉的「防触达 AI」guard 遍布多个 orchestrator 相关测试文件。逐个移除已失效的 `get_client` monkeypatch（其防护的调用点早已被 178-198 迁移到 `core.ai_providers`，`client` 现在是死参数/`None`，`get_client` 物理上不可能再被调用，guard 已多余），涉及：
`tests/test_recompose.py`（18 处）、`tests/test_orchestrator_transmit.py`、`tests/test_breakout_pipeline.py`、`tests/test_breakout_single_pipeline.py`、`tests/test_generate_single_page_plan.py`、`tests/test_model_fallback_flag.py`、`tests/test_title_gen.py`、`tests/test_bg_preview_cache.py`、`tests/test_breakout_recompose.py`、`tests/test_preview_bg_prompt.py`、`tests/test_breakout_scene_model.py`（4 处）、`tests/test_palette_e2e.py`、`tests/test_model_random_pick.py`。同步清理随之变成未使用的 `from unittest import mock` 导入。

**验收结果**：
- `.venv/bin/python -m pytest tests/test_ai_providers_relay_pool.py tests/test_model_backend.py` → 23 passed
- `grep -rn "config\.get_client()\|config\.get_fallback_client()\|GCP_PROJECT_ID" core/ demo/ web/ app.py` → 仅注释命中，无真实代码引用
- `.venv/bin/python -c "import app"` → 无异常
- 额外补充验证（超出验收标准，覆盖本次回归修复面）：`tests/test_recompose.py`（58 passed）、`tests/test_orchestrator_transmit.py`/`test_breakout_pipeline.py`/`test_breakout_single_pipeline.py`/`test_generate_single_page_plan.py`/`test_model_fallback_flag.py`/`test_title_gen.py`/`test_bg_preview_cache.py`/`test_breakout_recompose.py`/`test_preview_bg_prompt.py`/`test_breakout_scene_model.py`/`test_palette_e2e.py`/`test_model_random_pick.py`（109 passed）、`tests/test_extract_text_style.py`（17 passed）、`demo/collage_poster/tests/`（739 passed, 1 skipped）

**遗留事项**（非本 plan 范围，供后续排期）：
1. `README.md` 中仍有大段 `GCP_PROJECT_ID`/`GOOGLE_APPLICATION_CREDENTIALS`/`OPENAI_IMAGE_API_KEY` 部署说明与旧架构描述，需要单独一次文档重写。
2. 用户本机真实 `.env` 尚未填入新版 `GEMINI_IMAGE_*`/`OPENAI_IMAGE_{1K,HD}_*`/`GEMINI_TEXT_*`/`OPENAI_TEXT_*` 凭据（此前会话已发现并提示），部署前需按新 `.env.example` 补齐，否则所有 AI 功能会在运行期报「未配置任何中转站凭据」。
