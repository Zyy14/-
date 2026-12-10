---
id: 94-breakout-compose-geometry
title: 突破合成几何——常量 + 坐标映射（截图系→画布屏区）+ 框底对齐/水平居中/顶部冲出叠加
depends_on: []
max_retries: 3
---

## 背景 / 目标

突破式内嵌人像的第三块拼图：把半身透明人像按「框底对齐 + 水平居中 + 顶部冲出 30%」叠到最终大画布上（选项 B，允许越过机身边框）。

难点是坐标映射：VLM 给的 `box_px` 是**原始截图**像素坐标，而截图被 `_composite_app_layer_im` 缩放贴到画布屏区 `app_frame=(ax, ay, target_w, target_h)`（`inner_off` 内偏移后的屏幕区，不含机身黑边）。本 plan 只做**纯几何 + 映射 + 叠加函数**与其单测，不接入主流程（下一 plan 串联）。

设计文档：`docs/superpowers/specs/2026-07-07-突破式内嵌人像-design.md`（组件 3）。

## 具体改动点

- [1] 在 `core/image_utils.py` 新增模块级几何常量：`BREAKOUT_OVERSHOOT = 0.30`（顶部冲出比例）。集中放置便于后续调 / 阶段二开放为可配置。
- [2] 新增纯函数 `_breakout_box_on_canvas(box_px, shot_size, app_frame)`：
  输入截图框 `box_px=(x0,y0,x1,y1)`、截图尺寸 `shot_size=(aw,ah)`、画布屏区 `app_frame=(ax,ay,target_w,target_h)`；
  按 `sx=target_w/aw`、`sy=target_h/ah` 换算，返回 `(box_cx, box_bottom, box_h_canvas)`：
  `box_cx = ax + (x0+x1)/2*sx`、`box_bottom = ay + y1*sy`、`box_h_canvas = (y1-y0)*sy`。
  纯算术、无 PIL 依赖，便于单测。
- [3] 新增叠加函数 `_paste_breakout_model_im(canvas, model_path, box_px, shot_size, app_frame, overshoot=BREAKOUT_OVERSHOOT)`：
  载入并抠图/裁白半身人像（复用 `_prepare_corner_model` 的 preserve/matte 逻辑）；
  用 [2] 拿到 `(box_cx, box_bottom, box_h_canvas)`；
  人像目标高 `person_h = box_h_canvas / (1-overshoot)`，宽按人像**原始宽高比**推导（不变形）；
  落点：底边 = `box_bottom`（`paste_y = box_bottom - person_h`）、水平中心 = `box_cx`（`paste_x = box_cx - person_w/2`）；
  贴到 `canvas`（RGBA）并返回。允许 `paste_y` 为负 / `paste_x` 越界（选项 B：可越机身边框，PIL paste 自动裁掉画布外部分）。
- [4] 新增 `tests/test_breakout_geometry.py`：
  (a) 映射正确：构造 `box_px`/`shot_size`/`app_frame`，断言 `box_cx`/`box_bottom`/`box_h_canvas` 数值符合公式。
  (b) 人像高：给定框高与 `overshoot=0.30`，断言 `person_h ≈ box_h_canvas/0.7`；底边对齐（`paste_y+person_h==box_bottom`）、水平居中（`paste_x+person_w/2==box_cx`）。
  (c) 不变形：人像宽按原始宽高比推导（造一张已知宽高比的假人像，断言 `person_w/person_h` 等于原始比）。
  (d) 边界：框贴屏顶 / 极端纵横比时 `paste_y` 可为负但函数不抛、canvas 尺寸不变。
  （验收：`.venv/bin/python -m pytest tests/test_breakout_geometry.py`）

## 验收标准
- `.venv/bin/python -m pytest tests/test_breakout_geometry.py` 全绿
- `_breakout_box_on_canvas` 为纯算术、无 PIL 依赖（可脱离图像单测）
- 叠加函数在越界落点下不抛异常、画布尺寸不变（选项 B 语义）

## 执行摘要
plan 94「突破式内嵌人像 · 组件3：合成几何」已完整实现并通过全部验收。

**做了什么**：仅在 `core/image_utils.py` 追加代码（模块常量 `BREAKOUT_OVERSHOOT=0.30`、纯算术映射函数 `_breakout_box_on_canvas`、叠加函数 `_paste_breakout_model_im`）+ 新增 `tests/test_breakout_geometry.py`。核心的 app 合成、角落模特、抠图逻辑一字未改。

**验收**：`.venv/bin/python -m pytest tests/test_breakout_geometry.py` → 6 passed。映射函数无 PIL 依赖、越界落点不抛、画布尺寸不变，全部由用例坐实。
