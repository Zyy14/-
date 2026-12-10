---
id: 99-breakout-single-image-pipeline
title: 串联单图突破路径——generate_single 加 breakout_mode 开关（默认走新单图路径）+ 管线测试
depends_on: [97-breakout-single-image-compose, 98-breakout-single-image-model-gen]
max_retries: 3
---

## 背景 / 目标

把 97（单图合成叠加）+ 98（单图人像生成 + 半图抠图）拼进 `generate_single` 的突破分支，作为一条**新路径**，与旧的两图路径（`fill_scene_in_box` + `generate_breakout_model` + `_paste_breakout_model_im`）并存、由开关选择。

按用户要求：**新路径设为默认**（先跑通验证效果，后续再决定是否保留两条）。单页测试页 `/test` 的突破开关（plan 96 已接 `breakout=True`）随之自动走新路径，无需改前端。铁律不变：任一环失败回退普通 OVERLAY / 不叠人像，绝不硬合成毁版式。

设计文档：`docs/superpowers/specs/2026-07-07-突破式内嵌人像-design.md`（阶段一）。

## 具体改动点

- [1] 在 `core/orchestrator.py` `generate_single` 新增可选入参 `breakout_mode: str = "single"`：
  `"single"` = 新单图半图抠图路径（默认）；`"two_image"` = 旧两图路径。docstring 说明取值与默认。零回归保障：**仅当 `breakout=True` 时该参数才有意义**，`breakout=False` 走旧逻辑完全不受影响。
- [2] 改 `generate_single` 的突破分支（当前在定位成功后调 `fill_scene_in_box` + `generate_breakout_model`）：按 `breakout_mode` 分叉。
  - `two_image`（旧）：完全保持现有逻辑不变（`fill_scene_in_box` 回填 → `generate_breakout_model` → 存 `breakout_model_path`/`breakout_box_px`/`breakout_shot_size`）。
  - `single`（新，默认）：**跳过 `fill_scene_in_box`**（框内场景由单图下半提供，不需要单独回填，`app_layer_path` 保持原截图）；调 98 的 `generate_breakout_scene_model(product, page, [model_ref], model=..., model_backend_id=...)` 出单图人像；成功则把路径存进**新的局部变量**（如 `breakout_single_path`）+ `breakout_box_px` + `breakout_shot_size`；失败则不叠人像、保留原截图（不回退整图，记日志）。定位失败仍回退 OVERLAY（与现状一致）。
- [3] 把单图路径的数据透传进 `_finalize_composite`：新增可选入参（如 `breakout_single_path`）。在贴完 app 截图层、拿到 `app_frame` 后，若 `breakout_single_path` + `breakout_box_px` + `breakout_shot_size` + `app_frame` 齐全，调 97 的 `_paste_breakout_single_im(canvas, breakout_single_path, breakout_box_px, breakout_shot_size, app_frame, angle=_resolve_phone_angle(app_box, layout, pi))`（try/except 包裹，失败仅保留框内截图）。与旧的 `_paste_breakout_model_im` 分支**互斥**（同一时刻只有一条路径提供数据）。全为 None 时不触发（零回归）。
- [4] 新增 `tests/test_breakout_single_pipeline.py`（monkeypatch 生图/VLM/合成落盘，只验证串联与兜底）：
  (a) `breakout=True` 默认（`breakout_mode` 不传）→ 走单图路径：**不调 `fill_scene_in_box`**、调 `generate_breakout_scene_model`、调 `_paste_breakout_single_im`、`app_layer_path` 仍为原截图（未被回填替换）。
  (b) `breakout=True, breakout_mode="two_image"` → 走旧路径：调 `fill_scene_in_box` + `generate_breakout_model` + `_paste_breakout_model_im`（不调单图函数）。
  (c) `breakout=True` 单图路径下人像生成失败 → 不调 `_paste_breakout_single_im`、不抛、保留原截图。
  (d) 定位失败 → 回退 OVERLAY（两种 mode 都不叠加）。
  (e) `breakout=False` → 不进突破分支（零回归，单图/两图函数均不调）。
  （验收：`.venv/bin/python -m pytest tests/test_breakout_single_pipeline.py`）
- [5] 跑回归确认零漂移：
  （验收：`.venv/bin/python -m pytest tests/test_breakout_single_pipeline.py tests/test_breakout_pipeline.py tests/test_breakout_single_compose.py tests/test_breakout_scene_model.py`）

## 验收标准
- `.venv/bin/python -m pytest tests/test_breakout_single_pipeline.py tests/test_breakout_pipeline.py tests/test_breakout_single_compose.py tests/test_breakout_scene_model.py` 全绿
- `breakout=False`（默认）路径 diff 仅为新增可选参数与分叉守卫，未改既有语句（零回归）
- `breakout=True` 默认走单图路径（不调 `fill_scene_in_box`）；`breakout_mode="two_image"` 走旧路径；两条路径互斥
- 单图路径各失败点均回退，不产出毁版式图
- `/test` 勾选突破开关即走单图新路径（无需改前端；plan 96 已接 `breakout=True`）

## 执行摘要
All change points are implemented and verified.


## 执行摘要

按 plan 99 把组件 97（单图合成叠加）+ 98（单图人像生成 + 半图抠图）拼进 `generate_single` 的突破分支，作为**默认的新单图路径**，与旧两图路径并存、由 `breakout_mode` 开关选择。

**改了哪些文件**
- `core/orchestrator.py`：`generate_single` 新增 `breakout_mode: str = "single"` 入参 + `breakout_single_path` 局部变量；突破分支按 `breakout_mode` 分叉——`single`（默认）跳过 `fill_scene_in_box`、调 `generate_breakout_scene_model` 出单图人像（`app_layer_path` 保持原截图），`two_image` 完全保持旧逻辑；把 `breakout_single_path` 透传进 `_finalize_composite`。
- `core/image_utils.py`：`_finalize_composite` 新增 `breakout_single_path` 入参，用 `elif` 与旧 `_paste_breakout_model_im` 分支互斥地调 `_paste_breakout_single_im`（try/except 兜底）。
- `tests/test_breakout_single_pipeline.py`（新增 5 用例）+ `tests/test_breakout_pipeline.py`（两个期望旧路径的用例显式补 `breakout_mode="two_image"`）。

**验收结果**
- `pytest tests/test_breakout_single_pipeline.py` → 5 passed
- `pytest tests/test_breakout_single_pipeline.py tests/test_breakout_pipeline.py tests/test_breakout_single_compose.py tests/test_breakout_scene_model.py` → 27 passed，无回归
- `import core.orchestrator, core.image_utils` → IMPORT_OK
- `breakout=False`（默认）零回归；两条突破路径在 orchestrator（数据来源）与 `_finalize_composite`（`elif`）双层保证互斥；`/test` 勾选开关即走单图新路径（无需改前端）。
