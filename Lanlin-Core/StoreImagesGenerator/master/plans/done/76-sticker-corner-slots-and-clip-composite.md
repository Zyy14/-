---
id: 76-sticker-corner-slots-and-clip-composite
title: 贴纸落点改为空白边侧截图四角（距角1/3截图高、跟随倒斜），出界改裁剪不丢弃
depends_on: []
max_retries: 3
---

## 背景 / 目标
当前贴纸初始落点有两类问题：
1. **跑到画布外**：落点公式（core/layouts/base.py:259-270）用 `px - 0.5~0.78*sz` 负偏移把
   贴纸左上角推到手机框外，且无任何画布边界约束，常产生负坐标。
2. **部分出界即整张消失**：合成守卫（core/image_utils.py:1761）`if 0 <= px < base.width and
   0 <= py < base.height` 对负坐标整张跳过；而 PIL `alpha_composite` 原生支持负 dest（自动
   裁掉画布外部分），这个守卫把「本该被裁一部分」错误升级成「整张丢弃」。

用户期望的落点模型（本 plan 目标）：
- **空白边方向**：截图（手机外框）在画布切出上/下/左/右四条空白带，取余量最大者、**上下优先**，
  记为「空白边」。仅决定优先用哪一侧两角。
- **四角候选落点**（贴纸**中心**，在未旋转正矩形上，距角 1/3 沿**垂直边**量、量的是截图**画布内**高 h）：
  左上=(px, py+h/3)、右上=(pr, py+h/3)、左下=(px, pb−h/3)、右下=(pr, pb−h/3)。
  中心落在左/右竖边上，贴纸一半探进左/右空白、一半压手机（允许覆盖截图）。
- **选角**：空白边=上→优先左上/右上；=下→左下/右下；=左→左上/左下；=右→右上/右下。
  贴纸数 ≤2 用这两角，超过再用另两角。
- **倒斜跟随**：`phone_rotation(page_index)≠0` 时，落点（及贴纸 angle）绕手机中心 (cx,cy) 旋转
  同角度，与机身（core/image_utils.py:549）对齐。
- **出界**：落点（中心）在画布外→弃用换下一候选；仅部分出界→保留并裁剪。

## 具体改动点
- [1] 改 core/layouts/base.py:218-272 `ordered_sticker_slots`（或新增专用方法）：
      按新模型返回四角候选落点（贴纸**中心**坐标），并标注每角归属方向，供上层按「空白边侧
      优先」排序。h 取截图画布内可见高（出血裁到画布外的部分不计入）。
      移除旧的 `px - 0.5~0.78*sz` 负偏移逻辑。
      （验收：`.venv/bin/python -m pytest tests/test_sticker_geometry.py -k slots`）
- [2] 空白边方向判定：在 [1] 或 compute_initial_sticker_specs 里算上/下/左/右四带余量
      （上=py、下=H-pb、左=px、右=W-pr），取最大且上下优先，据此对候选落点排序
      （空白边侧两角在前）。
- [3] 改 core/image_utils.py:1622-1675 `compute_initial_sticker_specs`：
      取「中心落点」后换算为左上角存 x_frac/y_frac（中心 - target 半宽高）；w_frac 不变。
      中心在画布外的候选跳过、取下一个；第 k 张按排序后的候选取位（空白边侧优先，超出环绕）。
      注意 target_h 用贴纸真实宽高比（sh/sw）而非 sz，避免细长贴纸 y 跑偏。
- [4] 倒斜跟随：当布局 phone_rotation(page_idx)≠0，把每个中心落点绕 (cx,cy) 旋转该角度，
      并把该角度写入该贴纸 spec 的 `angle`（与机身、编辑器 CSS 约定取负对齐，参照
      image_utils.py:1756 注释）。出界判定用旋转后的位置。
- [5] 改 core/image_utils.py:1761 合成守卫：去掉 `0 <= px < width` 的整张丢弃，改为
      「贴纸旋转/缩放后与画布有交集就 alpha_composite（负 dest 自动裁剪），完全无交集才跳过」。
      交集判断用 target 尺寸（旋转后用 rotated 尺寸）。
      （验收：`.venv/bin/python -m pytest tests/test_sticker_geometry.py -k composite`）
- [6] 编辑器几何一致性：核对 core/image_utils.py:1678-1697 `sticker_box_from_dims` 与
      app.py:2095-2147 的 /api/recompose/stickers，确保「中心落点→左上角」换算、angle、
      裁剪语义前后端一致（编辑器所见＝合成结果）。
- [7] 补/改测试 tests/test_sticker_geometry.py：
      ① 各空白边方向下四角落点坐标正确、优先顺序正确；
      ② 距角 1/3 截图高的换算正确；
      ③ 部分出界的贴纸被保留并裁剪（合成后画布边缘有该贴纸像素），完全出界才跳过；
      ④ 倒斜布局下落点绕中心旋转、angle 写入正确；
      ⑤ 细长贴纸（极端宽高比）y 不跑偏。
      （验收：`.venv/bin/python -m pytest tests/test_sticker_geometry.py tests/test_sticker_gen.py`）

## 验收标准
- `.venv/bin/python -m pytest tests/test_sticker_geometry.py tests/test_sticker_gen.py tests/test_sticker_api.py` 全绿
- 生成一张吸顶布局多贴纸图：贴纸落在截图四角、主体探进最大空白边，无一张跑到画布全外
- 部分探出画布的贴纸被裁剪显示（而非整张消失）
- 倒斜布局（centered_top_tilt_left 等）贴纸落点跟随机身角度、贴合斜边

## 执行摘要
All plan change points [1]-[7] are implemented and verified. Let me print the step markers and final status.

已完整实现 plan 76 并通过全部验收标准。

## 执行摘要

进入时核对工作树，发现步骤 [1]-[7] 的代码改动已在工作树 WIP 中落地，我逐条核对了实现与 plan「具体改动点」完全一致，补跑了全部验收命令确认无误。

**改了哪些文件**
- `core/layouts/base.py`：新增纯函数 `sticker_corner_centers`（四角候选中心、可见高裁血、空白边上下优先排序、有模特安全侧先）+ `rotate_point_around`（倒斜跟随），`Layout.sticker_center_slots` 委托它，移除旧负偏移逻辑。
- `core/image_utils.py`：`compute_initial_sticker_specs` 改走四角中心取位（越界跳过/环绕、真实宽高比防细长跑偏、中心→左上角、倒斜绕手机中心旋转 + angle 写入）；`_composite_sticker_layers_im` 合成守卫改为「有交集即 alpha_composite 负 dest 自动裁剪，仅完全无交集才跳过」，根治部分出界整张消失。
- `app.py`：核对 recompose/stickers 三端点的「中心→左上角」换算 / angle / 裁剪语义前后端一致，无需改。
- `tests/test_sticker_geometry.py`：21 个用例覆盖四角落点、1/3 可见高、裁血、旋转一致、倒斜、细长贴纸、部分/完全出界。

**验收结果**
- `pytest tests/test_sticker_geometry.py -k slots` → 1 passed；`-k composite` → 5 passed
- `pytest tests/test_sticker_geometry.py tests/test_sticker_gen.py tests/test_sticker_api.py` → 43 passed
- 全量 `pytest tests/` → 782 passed / 5 failed；5 个失败经 `git stash` 剥离本次改动在纯净树复现，确认为工作树既有 WIP（模特后端默认 + 文字样式/模板注册，与 plan 66-75 同批），与本 plan 零交集、零回归。
