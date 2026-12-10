---
id: 188-migrate-title-sticker-image
title: AI 标题图层（title_gen）+ 贴纸生成（sticker_gen）接入统一入口
depends_on: [182-ai-providers-image-fallback]
max_retries: 3
---

## 背景 / 目标
`core/title_gen.py::generate_title_bytes`（AI 艺术字标题图层）与
`core/sticker_gen.py::generate_sticker_bytes`（贴纸生成，绿幕）迁移到 182 统一入口。

## 具体改动点
- [1] 改 `core/title_gen.py::generate_title_bytes`（line 646 起）：删除
  `client = config.get_client()`（含 try/except 软失败回退）与内部
  `generate_content_resilient` 调用，改为
  `try: data = generate_image_with_fallback(prompt, target_wh, ref_images=refs,
  prefer="gemini")[0]` / `except AIClientError as e: logger.warning(...); return None`
  （原函数遇到无 client/生成失败即软失败返回 `None` 回退 PIL 渲染，此行为保留，只是
  异常来源从"拿不到 client"变成"provider 抛 `AIClientError`"）。
- [2] 改 `core/sticker_gen.py::generate_sticker_bytes`（line 179 起）：删除
  `client = config.get_client()`、`model_id = model_id or config.IMAGE_MODEL`，改为
  `generate_image_with_fallback(prompt, target_wh=(边长, 边长)（贴纸固定 1:1，沿用调用方
  现有输出边长常量）, prefer="gemini")[0]`；模块 docstring"只走 Gemini（按用户要求）"
  这句改为"默认走 Gemini，中转站/供应商全挂时按 182 退化到 openai"（反映跨供应商退化
  能力，措辞更新即可，不改贴纸本身的绿幕/1:1 约束）。失败仍返回 `None`（调用方据此
  跳过该张，行为不变）。

## 验收标准
- `.venv/bin/python -m pytest tests/test_title_gen.py` 全绿
- 无回归：`.venv/bin/python -m pytest tests/test_recompose.py` 全绿；用 `grep -rln "generate_sticker_bytes" tests/` 反查贴纸测试实际文件名并全绿执行，实际文件名记入执行摘要

## 执行摘要

- `core/title_gen.py::generate_title_bytes`：改为
  `generate_image_with_fallback(prompt, out_size, ref_images=[ref_img]或None,
  prefer="gemini")[0]`，用 `try/except AIClientError` 包裹（覆盖 `ModerationBlocked`
  与 `AIGenerationError` 两个子类），失败即返回 `None` 让上游回退 PIL，行为与历史
  "无 client / 生成失败即软失败" 一致。`client`/`model_id`/`max_retries` 变为死参数。
  连带清掉因此变为死代码的 `_extract_image_bytes`/`_aspect_ratio_for`/
  `_ASPECT_RATIOS`（宽高比就近匹配现由 provider 层的 `gemini_image._pick_aspect_ratio`
  负责）、未再使用的 `config`/`google.genai.types`/`prompt_builder._loosest_safety_settings`
  三个导入，并更新模块与函数 docstring 反映新协议。
- `core/sticker_gen.py::generate_sticker_bytes`：改为
  `generate_image_with_fallback(prompt, (_STICKER_EDGE, _STICKER_EDGE),
  prefer="gemini")[0]`。新增模块常量 `_STICKER_EDGE = 1024`（沿用
  `core/vertex_client.py._CORNER_MODEL_EDGE` 同一"方形 AI 出图边长"约定，不引入新的
  尺寸计算）。模块 docstring "只走 Gemini（按用户要求）" 改为"默认走
  Gemini，中转站/供应商全挂时按 core.ai_providers.fallback 退化到 openai"，措辞更新，
  不改贴纸本身的绿幕/1:1 约束。同样移除 `_extract_image_bytes` 死代码与
  `config`/`google.genai.types`/`prompt_builder._loosest_safety_settings` 三个不再使用的导入。
- 同步修复以下用低层 FakeClient（模拟 `client.models.generate_content`）的测试，改为
  monkeypatch 各模块的 `generate_image_with_fallback`：
  - `tests/test_title_gen.py`：`generate_title_bytes` 测试块整体重写，新增
    `stub_generate_with_fallback` fixture（`_Calls(list)` 子类，额外挂 `state` 字典
    控制返回数据/异常）；"无 client"场景改为"`ModerationBlocked`/`AIGenerationError`
    两条独立测试"。
  - `tests/test_sticker_gen.py`：`generate_sticker_bytes` 两个测试改为
    monkeypatch `sticker_gen.generate_image_with_fallback`。
  - `demo/collage_poster/tests/test_handler_gen_title.py::test_artword_with_real_title_gen_but_no_client_falls_back`：
    走真实 `generate_title_bytes` 但改为 monkeypatch `title_gen.generate_image_with_fallback`
    抛 `AIGenerationError`（原先靠 `title_gen.config.get_client` 已不存在），保证"不联网
    不真实出图"的测试契约不变。
  - `tests/test_sticker_api.py`：本就 mock 在更高层 `core.sticker_gen.generate_sticker_bytes`，
    未受影响，无需改动。

验收：`test_title_gen.py`（58 项，含非 title_gen 用例）、
`demo/collage_poster/tests/test_handler_gen_title.py`（86 项）、
`test_sticker_gen.py`+`test_sticker_api.py`（反查命中的实际文件名）全绿；
无回归 `test_recompose.py`（58 项）全绿。
