---
id: 01-app-box-geometry
title: 截图（手机层）自由定位几何 —— 给合成管线加 app_box 凌驾布局
depends_on: []
max_retries: 3
---

## 背景 / 目标
当前上架图里手机截图的位置和大小完全由 `layout.app_frame(canvas_size, app_size)` 算死（吸顶/吸底 + 等比适配），用户无法手动调整。本 plan 在合成管线里加一套「截图自由定位框」`app_box`（与模特的 `model_box` / `ModelSpec.*_frac` 完全同构），三个 `*_frac` 齐全时凌驾布局计算；缺省（None）时一字不改走原布局，保证老路径像素级零漂移。

约定（与模特一致）：
- `app_box = {x_frac, y_frac, w_frac}`，全部相对**归一化画布**（`config.CANVAS_WIDTH × CANVAS_HEIGHT`，1290×2796），与 `_normalize_canvas` 后的底图一致。
- `x_frac/y_frac` = 截图内屏区左上角占画布宽/高；`w_frac` = 内屏区宽占画布宽；高按截图原始宽高比推导（保持不变形）。
- 本 plan 只动几何，不碰 recompose 解析 / 端点 / 前端（那是 02、03）。

## 具体改动点
- 改 `core/image_utils.py`：
  - `_composite_app_layer(canvas_path, app_shot_path, pi=0, layout=None, app_box=None)` 加 `app_box` 参数。函数开头算 `x, y, target_w, target_h`：
    - `app_box` 为 dict 且 `x_frac/y_frac/w_frac` 三者齐全且可转 float、`w_frac > 0` → `target_w = int(w_frac * cw)`，`target_h = int(target_w * ah / aw)`（按截图原始宽高比推高，不变形），`x = int(x_frac * cw)`，`y = int(y_frac * ch)`。`cw, ch` 用 `canvas.size`（已归一化）。
    - 否则（None / 非法 / 越界，如 `w_frac<=0`）→ 回落现有 `_calc_app_frame(canvas.size, app.size, layout=layout)`，像素与历史一致。
    - 后续发光框/手机外框/状态栏等所有几何继续沿用算出的 `x/y/target_w/target_h`，无需改动。
  - 新增纯几何函数 `app_box_from_dims(canvas_w, canvas_h, aw, ah, layout=None) -> dict | None`：
    - 用 `_calc_app_frame((canvas_w, canvas_h), (aw, ah), layout=layout)` 拿当前布局的 `(x, y, tw, th)`。
    - 返回 `{"x_frac": x/canvas_w, "y_frac": y/canvas_h, "w_frac": tw/canvas_w, "app_ar": th/tw}`（`app_ar` = 高/宽，供前端定框高，与模特 `model_ar` 同义）。
    - 入参非法（尺寸 <=0）返回 None。
    - 仿 `model_box_from_dims` 的写法与位置（同文件、紧邻）。
- 改 `core/image_utils.py` 的 `_finalize_composite(...)`：函数签名末尾加 `app_box=None` 参数；把它透传给 `_composite_app_layer(image_path, app_layer_path, pi=pi, layout=layout, app_box=app_box)`（L1706 那处调用）。其余分支（模特/贴纸）不变。
- 改 `core/orchestrator.py`：`_finalize_composite` 的两处调用（生成主管线 L483、recompose L1019）保持兼容——本 plan 不传 `app_box`（默认 None），仅确认不报错；recompose 真正接 `app_box` 留给 02。

## 验收标准
- `app_box=None` 时合成结果与改动前像素一致：可手动构造一张 `__app.png` + 背景，分别用旧逻辑（不传 app_box）与新代码跑 `_composite_app_layer`，断言返回的 `(x,y,tw,th)` 完全相同（或目视产物无差异）。
- 传入 `app_box={x_frac:0.1, y_frac:0.2, w_frac:0.6}` 时，`_composite_app_layer` 用的 `target_w ≈ int(0.6*1290)`、`x ≈ int(0.1*1290)`、`y ≈ int(0.2*2796)`、`target_h` 按截图宽高比推（可加临时 print 或在 REPL 验证）。
- `app_box_from_dims(1290, 2796, aw, ah, layout)` 返回的 `x_frac/y_frac/w_frac` 反推回像素 ≈ `_calc_app_frame` 的输出（roundtrip 容差 int 量化级）。
- `.venv/bin/python -c "from core.image_utils import app_box_from_dims, _composite_app_layer; print('ok')"` 能 import（在仓库根、用 .venv，见 pytest-invocation 记忆）。
- 现有功能不回归：随便跑一次生成或 recompose（不带 app_box）产物正常。

## 执行摘要
## 执行摘要

按 plan 实现了「截图自由定位框」`app_box` 的几何层，**仅改动 `core/image_utils.py` 一个文件**：

1. `_composite_app_layer` 新增 `app_box=None` 参数 —— 先调新私有函数 `_app_box_to_xywh` 解析，解析失败（缺省/非法/越界）时回落原 `_calc_app_frame`，像素与历史一致；后续发光框/外框/状态栏几何沿用算出的 `x/y/target_w/target_h`，无改动。
2. 新增 `_app_box_to_xywh`：三个 `*_frac` 齐全且 `w_frac>0` 时返回像素四元组，`target_h` 按截图原始宽高比推高不变形。
3. 新增 `app_box_from_dims(...)`：仿 `model_box_from_dims`，返回 `{x_frac, y_frac, w_frac, app_ar}`。
4. `_finalize_composite` 签名末尾加 `app_box=None` 并透传。

orchestrator 两处调用（L483/L1019）未改，默认 `None` 即兼容（02 再接 recompose 的真正传参）。

**验收全过：** 像素零漂移（diff bbox=None）、显式 box 解析精确、roundtrip int 量化级一致、非法回落正确、import 成功、`pytest tests/` **362 passed** 无回归。
