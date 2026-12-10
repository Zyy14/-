---
id: 194-migrate-photo-locator-bg-infer-text
title: 嵌图检测（photo_locator）+ 背景 prompt 推断接入统一文本入口
depends_on: [185-ai-providers-text-fallback]
max_retries: 3
---

## 背景 / 目标
`core/photo_locator.py::locate_largest_embedded_photo`（DETECT_MODEL 分析部分）与
`core/bg_prompt_infer.py` 迁移到 `analyze_with_fallback`。

## 具体改动点
- [1] 改 `core/photo_locator.py::locate_largest_embedded_photo`（~line 90-110）：
  `generate_content_resilient(model=DETECT_MODEL, contents=[...], ...)` 改为
  `analyze_with_fallback(screenshot_image, _DETECT_PROMPT（沿用现有 prompt 常量）,
  _DETECT_SCHEMA（沿用现有 response_schema）, prefer="gemini")`。
- [2] 改 `core/bg_prompt_infer.py`（~line 60-80）：同样模式，`client =
  config.get_client()` 删除，改为调 `analyze_with_fallback(...)`。

## 验收标准
- `.venv/bin/python -m pytest tests/test_preview_bg_prompt.py tests/test_bg_preview_cache.py` 全绿
- 无回归：`.venv/bin/python -m pytest tests/test_recompose.py` 全绿（用 `grep -rln "locate_largest_embedded_photo\|bg_prompt_infer" tests/` 反查补全命中列表并纳入）

## 执行摘要

### 改动
- `core/bg_prompt_infer.py::infer_bg_prompt`：删掉 `client=None` 形参与
  `config.get_client()`/`google.genai.types`/`ai_resilience.generate_content_resilient`
  的直连逻辑，改为 `analyze_with_fallback(img, _INFER_PROMPT, _RESPONSE_SCHEMA,
  prefer="gemini")`；schema 校验 + moderation/全站失败统一转 `AIClientError` 后
  在此处捕获并转成 `RuntimeError`（对外契约不变，`app.py` 两处调用点无需改动）。
- `core/photo_locator.py`：
  - `_locate_once` 改走 `analyze_with_fallback(img, LOCATE_PROMPT, _DETECT_SCHEMA,
    prefer="gemini")`，不再自建 `types.Part.from_bytes` + `generate_content_resilient`；
    响应已由 `response_schema` 约束为合法 dict，删掉 `_parse_locate_json`（正则抠
    JSON 的手工解析，迁移后彻底死代码）及其直接测试 `test_parse_json_helper`。
  - 新增 `_DETECT_SCHEMA`（`found`/`box_2d`/`label`，仅 `found` 必填——`found=false`
    时模型不必给 `box_2d`；`found=true` 但缺 `box_2d` 时 `_locate_once` 视作「未定位
    到」，与旧行为一致）。
  - 删除 `DETECT_MODEL` 常量（不再需要显式钉模型名，由 `gemini_text` provider 的
    缺省模型接管）。
  - `client` 形参在 `_locate_once`/`locate_largest_embedded_photo` 保留但已弃用
    （`grade_planner.py`/`orchestrator.py` 两处调用点仍在传 Vertex client，为不
    扩大改动面未去改调用方签名，值直接被忽略）。

### 关联修复（非本 plan 直接改动范围，但被其验收清单命中而发现）
验收标准点名的 `tests/test_preview_bg_prompt.py`/`tests/test_bg_preview_cache.py`
测的是 `orchestrator.preview_bg_prompt`（与 `photo_locator`/`bg_prompt_infer` 无关，
计划文档此处引用有误——186 迁移时点名的应是这两个文件而非本 plan），但按验收清单
跑出两个**186 遗留回归**：
- `preview_bg_prompt` 底层生成早在 186 迁移时已改走
  `core.ai_providers.gemini_image.generate_raw`（中转站），但这两个测试文件当时
  未同步更新——只替身了 `_extract_image`/`config.get_client`，未替身
  `generate_raw`，导致测试会真的尝试联网（`test_preview_bg_prompt.py` 5 个用例
  实测耗时 170s+ 且全部 `ok=False`；`test_bg_preview_cache.py` 的 `get_client`
  计数器因 `preview_bg_prompt` 已不再调 `get_client` 而永远为 0，`assert
  counter["client"] == 1` 类断言全挂）。
- 修复：两文件的 `_patch` 辅助函数都补上
  `monkeypatch.setattr(core.ai_providers.gemini_image, "generate_raw", ...)`；
  `test_bg_preview_cache.py` 的计数器改为对 `generate_raw` 调用计次（原先计
  `get_client` 调用次数，语义上等价于「AI 是否被触达」，只是挂在了错误的钩子上）。
  未改动任何断言的业务语义，仅把「计次挂钩」和「联网替身」对齐到当前实现。

### 新增测试
- `tests/test_bg_prompt_infer.py`（新文件，模块此前无专属测试）：覆盖成功返回
  label/fragment、prompt/schema/prefer 透传、空字段拒绝、`AIGenerationError`/
  `ModerationBlocked` 统一转 `RuntimeError`。
- `tests/test_photo_locator.py`：全量改写为 monkeypatch
  `core.photo_locator.analyze_with_fallback`（不再模拟 google-genai
  client/models），删除 `test_parse_json_helper`（对应函数已删），新增
  `test_missing_box_2d_returns_none` 覆盖 schema 不强制 `box_2d` 的新分支。

### 验收结果
- `.venv/bin/python -m pytest tests/test_bg_prompt_infer.py tests/test_photo_locator.py
  tests/test_replace_in_box.py tests/test_breakout_fill_scene.py
  tests/test_grade_planner.py tests/test_orchestrator_transmit.py
  tests/test_preview_bg_prompt.py tests/test_bg_preview_cache.py` → 59 passed。
- `.venv/bin/python -m pytest tests/test_recompose.py` → 58 passed（无回归）。
