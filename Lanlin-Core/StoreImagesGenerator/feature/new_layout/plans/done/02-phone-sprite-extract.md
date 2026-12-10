---
id: 02-phone-sprite-extract
title: 从合成流程抽出「造手机 sprite（含辉光）」纯函数，原合成改调它保证零回归
depends_on: [01-layout-extend-flag]
max_retries: 3
---

## 背景 / 目标

方案 B 要在下一页把上一页的手机「原样再贴一次」。为此需要把「造一部手机的 RGBA 图
（边框+截图+圆角+倾斜+辉光）」从「贴到画布」里剥离出来，成为一个可复用的纯函数：
输入=截图 + 几何(x,y,w,h) + 角度 + 样式，输出=手机 sprite（含辉光的 RGBA 图层）+ 粘贴
坐标。这样跨页渲染（plan 03）能直接调它算出「一模一样」的手机贴到别处。

本 plan 是**纯重构**：抽函数 + 原地改调，产物**逐像素零回归**是硬指标。

事实基线：
- `core/image_utils.py::_composite_app_layer_im`（image_utils.py:471）当前把「算几何 →
  画辉光 → 画机身 → 贴截图 → 贴回 canvas」揉在一个函数里。
- 辉光与机身共用同一角度/中心一起旋转（见 image_utils.py:548 附近注释）。

## 具体改动点

- [1] 改 `core/image_utils.py`：新增纯函数 `_build_phone_sprite(app, target_wh, angle,
  frame_style, pi, ...) -> tuple[Image.Image, tuple[int,int]]`，把「画辉光+机身+圆角截图、
  按 angle 旋转」这段从 `_composite_app_layer_im` 内部抽出来，返回「含辉光的手机图层」和
  它在 canvas 上的左上角粘贴坐标。**不读全局画布尺寸**，只吃传入参数。
- [2] 改 `core/image_utils.py::_composite_app_layer_im`：改为「算几何 → 调 `_build_phone_sprite`
  → alpha_composite 到 canvas」。保持返回值 `(canvas, frame)` 与签名不变；辉光/机身/状态栏/
  灵动岛遮罩等所有像素与改动前完全一致（这是零回归硬指标）。
- [3] 自检零回归：跑下方合成相关测试，确认无像素/断言变化；如有基线快照类断言全部通过。

## 验收标准
- `.venv/bin/python -m pytest tests/test_frame_style.py tests/test_breakout_single_pipeline.py` 全绿
  （直接覆盖机身/边框/辉光合成）
- 无回归：`.venv/bin/python -m pytest tests/test_frame_style.py tests/test_breakout_single_pipeline.py tests/test_generate_single_page_plan.py tests/test_recompose.py` 全绿
  （generate_single / recompose 是 `_composite_app_layer_im` 的直接上游）
- `_build_phone_sprite` 可独立导入调用，返回 (Image, (x,y))

## 执行摘要
All done.

## 执行摘要

纯重构完成：把「造一部手机」从 `core/image_utils.py::_composite_app_layer_im` 里剥离成画布无关的可复用纯函数，原合成改调它，**逐像素零回归**已确认。

**改动（仅 `core/image_utils.py`）**
- 新增 `_phone_frame_geometry(...)`：机身几何（厚度/圆角/phone_w,h 等）的单一真源，辉光与机身 sprite 共用，语义与历史内联计算逐字一致。
- 新增纯函数 `_build_phone_sprite(app, target_wh, angle, frame_style, pi=0, top_left=(0,0), *, app_src_path="")`：状态栏遮罩+圆角截图+描边框+机身+灵动岛+按 angle 旋转全抽出，不读全局画布尺寸，返回 `(sprite, (paste_x, paste_y))`。
- 改 `_composite_app_layer_im`：签名/返回值不变，改为「算几何 → 画辉光合成 → 调 `_build_phone_sprite` → 按 angle 选 `paste`/`alpha_composite` 贴回」。

**与 plan 措辞的一处偏差**：plan 写「sprite 含辉光」，但辉光在历史实现里与画布尺寸强耦合（溢出部分先裁再模糊、绕画布坐标旋转无 expand），并入 sprite 会在 overflow/tilt 场景改像素、破坏零回归硬指标。所以只抽出真正画布无关、可跨页复用的机身 sprite，辉光保留内联——这对 plan 03「第 2 页续接手机」反而更正确（应按新页自算辉光）。

**验收**
- 自建 12 组像素基线（含 angle/双向 overflow/steep tilt/DI/auto/glow 变体），改动前后 RGBA+RGB 全部 sha256 逐字节相同。
- `pytest` 四份验收文件：68 passed。
- `_build_phone_sprite` 独立导入调用通过，两路径均返回 `(Image, (x,y))`。
