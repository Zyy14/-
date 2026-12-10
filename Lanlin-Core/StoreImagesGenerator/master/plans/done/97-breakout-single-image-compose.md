---
id: 97-breakout-single-image-compose
title: 单图突破合成——新增 _paste_breakout_single_im（下半 cover 盖框+圆角、上半冲出框顶、随机身倾斜）+ 单测
depends_on: []
max_retries: 3
---

## 背景 / 目标

突破式内嵌人像现走**两张图**：`fill_scene_in_box`（框内无人场景）+ `generate_breakout_model`（半身透明人像冲出框顶），由 `_paste_breakout_model_im` 叠加。刚新增的半图抠图（`core/matting.py` 的 `cutout(top_frac)` + `config.MATTING_TOP_FRAC`）让**单张图**可同时干两件事：上半去背透明（人物冲出框顶）+ 下半保留原背景（贴合框内场景），省掉 `fill_scene_in_box` 那张图。

本 plan 只做**新路径的合成/叠加函数 + 单测**，不接生成、不接主流程（下一 plan 串联）。核心难点与 `_paste_breakout_model_im` 不同：

- 单图的下半是**不透明的场景背景**，必须**cover 盖住整个内嵌框**（否则框边漏出截图原图），且**套用与框一致的圆角遮罩**（下半是矩形，方角会戳出内嵌框圆角——用户明确点名要处理）。
- 切割/落点几何要让「人像里对应框顶边的那条水平线」落在画布上的 `box_top`：上半（框顶以上部分）= overshoot 冲出区，下半（框顶到框底）= 恰好铺满内嵌框。
- 倾斜跟随：与 `_paste_breakout_model_im` 一致，机身倾斜时整体绕屏区中心旋转同一 `angle`（复用 `_resolve_phone_angle` 已解析的角度；本函数只收 `angle` 参数）。

设计文档：`docs/superpowers/specs/2026-07-07-突破式内嵌人像-design.md`（组件 3 的单图变体）。

## 具体改动点

- [1] 在 `core/image_utils.py` 新增模块级常量 `BREAKOUT_SINGLE_TOP_FRAC`：单图人像里「框顶边所在的高度占整张人像的比例」。语义上等于 overshoot（上半冲出区占比），故设为 `BREAKOUT_OVERSHOOT`（0.30）派生，集中放置便于后续微调。
- [2] 在 `core/image_utils.py` 新增纯函数 `_breakout_single_geometry(box_px, shot_size, app_frame, top_frac=BREAKOUT_SINGLE_TOP_FRAC)`：
  复用 `_breakout_box_on_canvas` 拿到 `(box_cx, box_bottom, box_h_canvas)`；
  推导人像目标高 `person_h = box_h_canvas / (1 - top_frac)`（下半 = box_h_canvas 恰好盖框、上半 = 冲出）、`box_top = box_bottom - box_h_canvas`、`paste_y = box_bottom - person_h`；
  返回 `(box_cx, box_top, box_bottom, box_h_canvas, person_h)`。纯算术、无 PIL 依赖，便于单测。
- [3] 在 `core/image_utils.py` 新增叠加函数 `_paste_breakout_single_im(canvas, model_path, box_px, shot_size, app_frame, top_frac=BREAKOUT_SINGLE_TOP_FRAC, angle=0.0)`：
  - 载入人像（**已由上游做过半图抠图**：上半透明、下半不透明场景），本函数**不再抠图**——用 `Image.open` 读 RGBA，保留其 alpha（不走 `_prepare_corner_model` 的 getbbox 整裁，避免破坏「框顶线」比例基准）。
  - 用 [2] 拿几何；人像宽按**原始宽高比**推导（不变形）后 resize 到 `(person_w, person_h)`。
  - **下半盖框 + 圆角**：把人像里对应内嵌框的那一段（从人像高度 `top_frac` 处到底边）在画布上恰好铺满内嵌框区域；对这段**盖框区**套用圆角遮罩（半径 `max(8, int(min(box_w_canvas, box_h_canvas) * 0.06))`，与 `fill_scene_in_box` 一致；复用 `_rounded_rgba` 或等价 rounded_rectangle mask），使方角不戳出框圆角。上半（冲出区）保持人像自身 alpha 不额外裁切。
  - 水平中心对齐 `box_cx`（`paste_x = box_cx - person_w/2`）、底边对齐 `box_bottom`。
  - `angle≈0` 直贴；`angle≠0` 时在整幅透明层摆好后绕屏区中心（`cx=ax+target_w/2, cy=ay+target_h/2`）旋转同一角度再 `alpha_composite`（与 `_paste_breakout_model_im` 同法）。
  - 允许 `paste_y` 为负 / 越界（PIL 自动裁画布外），画布尺寸不变。
- [4] 新增 `tests/test_breakout_single_compose.py`（用合成假图，不碰 rembg）：
  (a) 几何：`_breakout_single_geometry` 数值符合公式（`person_h == box_h_canvas/(1-top_frac)`、`box_top == box_bottom - box_h_canvas`、`paste_y == box_bottom - person_h`）。
  (b) 盖框：造一张下半不透明（alpha=255）、上半透明的假人像，叠加后断言**内嵌框四角区域被人像下半覆盖**（框内像素来自人像、非画布底色），且**框圆角外的角点仍是画布底色**（证明圆角遮罩生效、方角未戳出）。
  (c) 不变形：人像宽按原始宽高比推导（断言 `person_w/person_h ≈ 原始比`）。
  (d) 倾斜：`angle=0` 与不传等价（逐像素）；`angle≠0` 改变像素、画布尺寸不变、不抛。
  (e) 边界：极端纵横比 / 框贴屏顶时 `paste_y` 可为负但不抛、画布尺寸不变。
  （验收：`.venv/bin/python -m pytest tests/test_breakout_single_compose.py`）

## 验收标准
- `.venv/bin/python -m pytest tests/test_breakout_single_compose.py` 全绿
- `_breakout_single_geometry` 为纯算术、无 PIL 依赖（可脱离图像单测）
- 盖框区套圆角遮罩：框圆角外的角点不被人像下半的方角覆盖（用例 (b) 坐实）
- 叠加函数在越界落点 / 倾斜下不抛、画布尺寸不变；`angle=0` 与历史直贴逐像素一致
- 不改动 `_paste_breakout_model_im` / `_breakout_box_on_canvas`（diff 仅为新增常量 + 两个新函数 + 新测试文件）

## 执行摘要
All change points implemented and verified.

## 执行摘要

按 plan 97「具体改动点」全部落地，为**单图**突破式内嵌人像（一张图同时承担「上半去背透明冲出框顶 + 下半保留场景铺满框内」）新增合成/叠加几何。仅在 `core/image_utils.py` 追加代码 + 新增 1 个测试文件，成熟的 `_paste_breakout_model_im` / `_breakout_box_on_canvas` / `_prepare_corner_model` 一字未改。

**改了哪些文件**
- `core/image_utils.py`（纯新增）：常量 `BREAKOUT_SINGLE_TOP_FRAC`（由 `BREAKOUT_OVERSHOOT` 派生）、纯算术几何函数 `_breakout_single_geometry`、叠加函数 `_paste_breakout_single_im`（不再抠图、下半盖框区套圆角遮罩防方角戳出内嵌框、倾斜绕屏区中心旋转）。
- 新增 `tests/test_breakout_single_compose.py`（7 用例）。

**验收结果**
- `.venv/bin/python -m pytest tests/test_breakout_single_compose.py` → 7 passed
- 几何纯算术无 PIL 依赖、盖框圆角外角点保画布底色、越界/倾斜不抛且画布尺寸不变、`angle=0` 逐像素等价直贴——全部由用例坐实
- `git diff` 核对两个目标函数未被修改（image_utils.py 里的其余删除行属会话前既有的 `_resolve_phone_angle` 未提交 WIP，与本 plan 无关）
