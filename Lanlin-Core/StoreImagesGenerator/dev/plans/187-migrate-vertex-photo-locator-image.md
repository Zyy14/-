---
id: 187-migrate-vertex-photo-locator-image
title: 角落模特（vertex_client）+ 屏内换图生成部分接入统一入口
depends_on: [182-ai-providers-image-fallback]
max_retries: 3
---

## 背景 / 目标
`core/vertex_client.py::_ai_generate_corner_model`（右下角模特生成的 gemini 分支）与
`core/photo_locator.py` 的 `_gen_photo_bytes`/`_gen_scene_bytes`（屏内换图 REPLACE 模式的
生成部分）迁移到 182 的统一入口。

## 具体改动点
- [1] 改 `core/vertex_client.py::_ai_generate_corner_model`：内部改为调
  `generate_image_with_fallback(prompt, target_wh=(边长, 边长)（沿用现有 aspect_ratio="1:1"
  折算出的正方形目标像素，具体边长取调用方现有画布/页面尺寸折算逻辑，不引入新的尺寸计算）,
  ref_images=[load_img(p) for p in model_refs[:max(1, config.CORNER_MODEL_REF_COUNT)]],
  temperature=config.CORNER_MODEL_TEMPERATURE, prefer="gemini")[0]`。保持函数签名
  `_ai_generate_corner_model(client, model_id, cfg, model_refs, product, page, load_img,
  max_retries=2, prompt_override=None, grade_hint="") -> str | None` 不变（`client`/
  `model_id`/`cfg` 形参保留但内部不再使用，加一行注释说明这三个形参因迁移变为死参数，
  下次清理时可删，本 plan 不做形参签名瘦身以控制改动面）。返回值不变：生成结果落临时
  文件 `bsi_corner_model_*.png` 后返回路径字符串。
- [2] 改 `core/photo_locator.py::_gen_photo_bytes`（line 234）与 `_gen_scene_bytes`
  （line 335）：把内部 `generate_content_resilient` 调用改为
  `generate_image_with_fallback(prompt, target_wh, ref_images=[ref],
  prefer="gemini")[0]`，函数返回类型仍是 `bytes`。`ar`（aspect ratio）参数改用其对应的
  目标像素换算（沿用调用方现有的画布尺寸计算方式）。
- [3] `core/photo_locator.py::locate_largest_embedded_photo` 中与生成无关的分析部分
  **本 plan 不动**（留给 194 迁移文本部分）。

## 验收标准
- `.venv/bin/python -m pytest tests/test_corner_model_theme.py` 全绿
- 无回归：`.venv/bin/python -m pytest tests/test_recompose.py tests/test_orchestrator_transmit.py` 全绿（用 `grep -rln "_gen_photo_bytes\|_gen_scene_bytes\|_ai_generate_corner_model" tests/` 反查确认全部命中文件都纳入执行）

## 执行摘要

- `core/vertex_client.py::_ai_generate_corner_model`：内部改为调
  `core.ai_providers.fallback.generate_image_with_fallback(prompt,
  target_wh=(_CORNER_MODEL_EDGE, _CORNER_MODEL_EDGE), ref_images=[...],
  temperature=config.CORNER_MODEL_TEMPERATURE, prefer="gemini")[0]`。新增模块级常量
  `_CORNER_MODEL_EDGE = 1024`（边长沿用历史默认档位：Gemini 侧 `image_size` 缺省 1K、
  OpenAI 侧 `config.OPENAI_IMAGE_SIZE` 默认同为 `"1024x1024"`，不引入新的尺寸计算）。
  函数签名不变，`client`/`model_id`/`cfg`/`max_retries` 变为死参数（注释说明）。
  `ModerationBlocked` → 返回 `None`；`AIGenerationError`（全部供应商/凭据耗尽）→
  返回 `None`。移除了函数内部自建的快/慢重试与 429 退避（改由 provider 层的
  `RelayPool` 统一处理），连带清掉本文件顶部因此变为死代码的 `import random`/
  `import time`。
- `core/photo_locator.py::_gen_photo_bytes` / `_gen_scene_bytes`：同样改调
  `generate_image_with_fallback(prompt, target_wh, ref_images=[...]或不传,
  prefer="gemini")[0]`。原 `ar`（纵横比字符串）形参改为 `target_wh: tuple[int, int]`
  ——两个调用点 `replace_photo_in_box`/`fill_scene_in_box` 本就已按框像素算出
  `box_w`/`box_h`（`_nearest_ar` 仍保留用于日志展示），直接把 `(box_w, box_h)` 作为
  精确目标像素传入，不再经过"折成纵横比字符串"这一层，也不新增尺寸计算。
  `client`/`model_id`/`max_retries` 同样变为死参数；函数体内自建的重试/退避/
  `_extract_image`/`_diagnose_no_image` 调用一并移除（provider 层已含等价逻辑）。
  `_gen_photo_bytes` 的参考图读取从 `types.Part.from_bytes(...)` 改为
  `Image.open(model_ref).convert("RGB")`（`ref_images` 现在要 PIL Image 而非
  `google.genai.types.Part`）。
- `locate_largest_embedded_photo`/`_locate_once` 等纯分析（VLM 定位）部分未动，
  按计划留给 194。
- 同步修复 `tests/test_corner_model_theme.py` 里 3 个直接检查
  `client.captured["config"/"contents"]` 的低层单测（`test_corner_model_*`
  系列）：改为 monkeypatch `core.vertex_client.generate_image_with_fallback`，
  断言透传给它的 `temperature`/`ref_images` 数量，而非旧的 FakeClient 抓包。
  `test_replace_in_box.py`/`test_breakout_fill_scene.py`/
  `test_breakout_scene_model.py`/`test_model_backend.py` 等文件本就 mock 在更高层
  （`replace_photo_in_box`/`_gen_photo_bytes`/`_gen_scene_bytes` 本体或更外层），
  未受影响，无需改动。

验收：`test_corner_model_theme.py` 13 项全绿；无回归
`test_recompose.py test_orchestrator_transmit.py` 61 项全绿；grep 反查命中的
`test_breakout_single_pipeline.py test_breakout_halfbody_prompt.py
test_model_fallback_flag.py test_breakout_pipeline.py
test_generate_single_page_plan.py test_title_gen.py` 共 64 项全绿。
