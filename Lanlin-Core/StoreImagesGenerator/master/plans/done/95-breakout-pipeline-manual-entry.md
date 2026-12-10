---
id: 95-breakout-pipeline-manual-entry
title: 串联突破流程（locate→fill_scene→半身人像→叠加合成）+ 独立手动触发入口（不进 planner）
depends_on: [92-breakout-fill-scene-in-box, 93-breakout-halfbody-prompt, 94-breakout-compose-geometry]
max_retries: 3
---

## 背景 / 目标

把 92/93/94 三块拼成完整的「突破式内嵌」流程，并按设计的**阶段一**要求提供一个**独立、手动触发**的入口：不进 planner（`page.person`）/ override 自动决策，只在显式开启突破时走这条路，目的是先跑通并肉眼验证视觉效果。

铁律：任一环节失败都不硬合成毁版式，回退普通 OVERLAY / 不叠人像。

设计文档：`docs/superpowers/specs/2026-07-07-突破式内嵌人像-design.md`（数据流 / 错误处理 / 阶段一）。

## 具体改动点

- [1] 在 `core/orchestrator.py` `generate_single` 末位新增可选入参 `breakout: bool = False`
  （字符串/默认值，零回归：不传 → 完全走旧逻辑）。docstring 补一句「显式开启突破式内嵌，
  独立手动路径，不由 planner/override 触发」。
- [2] 在 `generate_single` 里新增突破分支（仅当 `breakout` 为真且 `model_ref` 存在且截图存在时进入），
  在现有 replace 预处理段附近，但与之互斥（突破开启时不走普通 replace）：
  - `loc = locate_largest_embedded_photo(client, shot)`；失败 / 占比不足 → 关闭突破、回退 OVERLAY（记日志）。
  - 框内背景：调 92 的 `fill_scene_in_box(client, model_id, shot, loc["box_px"], product, page, ai_theme)`
    出**无人纯场景**并回填；成功则 `app_layer_path = 回填文件`，失败 → 回退 OVERLAY。
  - 出半身人像：调 93 的入口生成半身透明 PNG（依赖 `model_ref`），拿到 `breakout_model_path`；
    失败 → 保留已回填的框内场景，不叠人像（不回退整图，记日志）。
  - 把 `loc["box_px"]`、截图尺寸、`breakout_model_path` 透传到合成阶段（存局部变量，供 `_finalize_composite` 用）。
- [3] 改 `_finalize_composite`（`core/image_utils.py`）：新增可选入参承载突破所需数据
  （`breakout_model_path`、`breakout_box_px`、`breakout_shot_size`）。贴完 app 截图层、拿到 `app_frame` 后，
  若三者齐全，调 94 的 `_paste_breakout_model_im(canvas, breakout_model_path, breakout_box_px,
  breakout_shot_size, app_frame)` 把半身人像叠到最终画布（在角落模特 / 贴纸之前或之后按视觉需要定，
  默认在角落模特分支之后、贴纸之前）。突破开启时不再走 `force_corner_overlay` 角落模特（互斥）。
  全部为 None 时该段不触发（零回归）。
- [4] 打通 `generator.generate_single` 到 `core.orchestrator.generate_single` 的 `breakout` 参数透传
  （若 `generator.py` 只是薄转发，确认 `**kwargs` 或显式补参）。
- [5] 新增 `tests/test_breakout_pipeline.py`（monkeypatch 掉真实生图 / VLM / 合成落盘，只验证串联与兜底）：
  (a) `breakout=False` → 不进突破分支、不调 `fill_scene_in_box`（零回归）。
  (b) `breakout=True` 且定位成功 + 场景成功 + 人像成功 → `fill_scene_in_box` 被调、
      `_paste_breakout_model_im` 被调、`app_layer_path` 被替换为回填文件、不走 `force_corner_overlay`。
  (c) 定位失败 → 回退 OVERLAY（不调 `fill_scene_in_box`、不调突破叠加）。
  (d) 场景成功但人像失败 → 保留回填场景、不调突破叠加、不抛。
  (e) 无 `model_ref` → 突破不触发。
  （验收：`.venv/bin/python -m pytest tests/test_breakout_pipeline.py`）
- [6] 跑相关回归确认零漂移：
  （验收：`.venv/bin/python -m pytest tests/test_breakout_pipeline.py tests/test_batch_generate.py tests/test_generate_single_page_plan.py`）

## 验收标准
- `.venv/bin/python -m pytest tests/test_breakout_pipeline.py tests/test_batch_generate.py tests/test_generate_single_page_plan.py` 全绿
- 代码核对：`breakout=False`（默认）路径 diff 仅为新增可选参数与守卫条件，未改既有语句（零回归）
- 突破流程各失败点均回退，不产出毁版式图；突破与普通 replace / 角落模特互斥

## 执行摘要
All 28 pass. All change points are implemented and verified.


## 执行摘要

按 plan 95「具体改动点」全部落地，把组件 92（框内无人场景回填）、93（半身透明人像）、94（合成几何）拼成完整的「突破式内嵌」独立手动流程。改动 2 个源文件 + 新增 1 个测试文件。

**改了哪些文件**

- **`core/orchestrator.py`**：
  - **[1]** `generate_single` 末位新增可选入参 `breakout: bool = False`，docstring 补说明「显式开启突破式内嵌，独立手动路径，不由 planer/override 触发；任一环失败回退 OVERLAY」。
  - **[2]** import 补`fill_scene_in_box`；给普通 replace 块首行加 `not breakout` 守卫（与突破互斥）；在 `ai_theme` 计算后新增突破分支——仅 `breakout ∧ shot ∧ model_ref` 齐全才进入：`locate_largest_embedded_photo` 定位失败/占比不足 → 回退 OVERLAY；`fill_scene_in_box` 出无人场景回填成功则替换 `app_layer_path`、强制 `force_corner_overlay=False`（与角落模特互斥）；再调 `generate_breakout_model` 出半身透明人像，成功则把 `box_px`/截图尺寸/半身像路径存进 3 个局部变量透传合成，失败仅保留框内场景不叠人像（不回退整图）。
  - 把 `breakout_model_path`/`breakout_box_px`/`breakout_shot_size` 透传进 `_finalize_composite`。

- **`core/image_utils.py`**：
  - **[3]** `_finalize_composite` 新增 3 个可选入参承载突破数据；贴完 app 截图层拿到 `app_frame` 后，在角落模特之后、贴纸之前，三者齐全 + `app_frame` 非 None 才调 `_paste_breakout_model_im` 叠半身人像（try/except 包裹，失败仅保留框内场景）。全为 None 时该段不触发（零回归）。

- **[4]** `generator.generate_single` 是对 `core.orchestrator.generate_single` 的直接 re-export（非 wrapper），`breakout` 参数自动透传，无需改。

- **[5]** 新增 `tests/test_breakout_pipeline.py`（5 用例）：(a) `breakout=False` 不进突破分支、不调 `fill_scene_in_box`；(b) 全成功 → `fill_scene_in_box` + `_paste_breakout_model_im` 均被调、`app_layer_path` 换成回填文件、不走 `force_corner_overlay`；(c) 定位失败 → 回退 OVERLAY 不叠加；(d) 场景成功但人像失败 → 保留回填场景不叠加不抛；(e) 无 `model_ref` → 突破不触发。

**验收结果**
- `tests/test_breakout_pipeline.py` → 5 passed
- `tests/test_breakout_pipeline.py tests/test_batch_generate.py tests/test_generate_single_page_plan.py` → **28 passed**
- 代码核对：`breakout=False`（默认）路径 diff 仅为新增可选参数与 `not breakout` 守卫条件，未改既有语句（零回归）；突破各失败点均回退，不产出毁版式；突破与普通 replace / 角落模特互斥。
