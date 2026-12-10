---
id: 72-headline-center-avoid-screenshot
title: 标题初始中心改为选更大的空位带垂直居中，装不下才回退旧 title_center
depends_on: []
max_retries: 3
---

## 背景 / 目标
标题几何中心当前是布局预设写死的归一化常量 `title_center`（默认顶部 y≈0.10），
`ConfigurableLayout.headline_box`（core/layouts/configurable.py:29-45）签名里已拿到
截图矩形 `frame` 却完全没用，导致标题固定钉在画布顶部、与截图（手机外框）重叠。

目标：无用户拖拽覆盖（text_pos）时，让标题初始中心落在截图上/下两条空位带里**更大**的
那条的垂直中点（x 恒 0.5）；只有当选中的空位带装不下文字块（真实 total_h > 带高）时，
才回退该布局原来的 `title_center`。有拖拽覆盖时行为完全不变（保护所见即所得）。
渲染路径与编辑器初值路径必须走同一套逻辑，否则编辑器文字标记初始落点会与渲染结果对不上。

关键约束：
- 空位带 = 截图（手机外框，含黑边/金属边 outer）在画布垂直方向切出的上带 `[0, py]`
  与下带 `[pb, H]`；`py = ay - outer`、`pb = ay + ah + outer`，`outer = frame_offset_for_width(aw)`。
- 选更大的一条带，返回其垂直中点作为 center_y；x 恒 0.5。
- 「装不下」判定用**真实 total_h**（见 core/text_effects/base.py:355 `Geometry.total_h`），
  而非估算；total_h 只依赖字号/换行、不依赖中心，可安全先算再定中心。
- 不修改任何布局预设常量（core/layouts/spec.py 的 title_center 保持原值，仅作回退兜底）。

## 具体改动点
- [1] 新增标题中心唯一真源函数（建议放 core/layouts/base.py，如 `resolve_headline_center(canvas_size, frame, spec, text_pos=None, block_h=None)`）：
      ① text_pos 有效 → 走现有 `text_pos_to_xy` 返回覆盖中心（行为不变）；
      ② 无覆盖 → 用 frame 算 outer、py=ay-outer、pb=ay+ah+outer，得上带高=py、下带高=H-pb，
         选更大一条，center_y=该带垂直中点，center_x=int(0.5*W)；
      ③ 传入 block_h 且 block_h > 选中带高 → 回退 spec.title_center 折算的画布绝对中心。
      纯函数、无副作用，便于单测。
- [2] 改 core/layouts/configurable.py:29-45 `ConfigurableLayout.headline_box`：
      改为委托 [1] 的函数（此处 block_h 缺省 None，仅承担「有覆盖/无覆盖选带」；
      渲染路径的真实高度回退在 [3] 处理），保持返回 (center_x, center_y) 签名不变。
- [3] 改 core/text_effects/__init__.py:104-116 渲染调用顺序：先用候选中心构 Geometry 得到
      `total_h`，再用 total_h 调 [1] 的函数二次定中心（block_h=total_h，触发「装不下回退」），
      用最终中心重建/更新 Geometry 的 center 后再渲染。确认 total_h 不依赖 center（只依赖
      字号/换行/side_margin），二次定中心不改变 total_h。（验收：`.venv/bin/python -m pytest tests/test_layouts.py tests/test_text_visual_regression.py`）
- [4] 改 core/app.py:1999-2014 编辑器初值路径：把「meta.text_pos 缺省回落 layout.spec.title_center」
      改为回落 [1] 的函数结果（不传 block_h，仅按空位带选中点），使编辑器文字标记初始落点与
      渲染一致；meta.text_pos 有效时仍优先复原上次拖拽（行为不变）。
- [5] 加/补单测：tests/test_layouts.py 覆盖
      ① 吸顶布局（下带 > 上带）标题落下带中点；
      ② 出血布局（下带≈0）标题落上带中点；
      ③ 有 text_pos 覆盖时原样返回、不走选带；
      ④ block_h 超过选中带高时回退 title_center。
      （验收：`.venv/bin/python -m pytest tests/test_layouts.py`）

## 验收标准
- `.venv/bin/python -m pytest tests/test_layouts.py tests/test_text_visual_regression.py` 全绿
- 生成/预览一张吸顶布局图，标题初始不与手机截图重叠，且落在更大的空位带内
- 编辑器打开同一张图，文字标记初始落点与渲染结果一致（无偏移）
- 有拖拽覆盖的图，标题位置与改动前逐像素一致（回归零漂移）

## 执行摘要
All five steps are implemented, self-checked, and the acceptance commands pass.

## 执行摘要

按 plan 72 全 5 步落地：无拖拽覆盖时，标题几何中心不再固定钉在布局 `title_center`，而是落在截图（手机外框）上/下两条空位带中更大的一条的垂直中点；文字块装不下选中带时才回退 `title_center`。有拖拽覆盖（`text_pos`）时行为逐像素不变。渲染路径与编辑器初值路径共用同一真源函数 `resolve_headline_center`。

改动 4 个源文件（`core/layouts/base.py` 新增纯函数、`configurable.py` 委托、`text_effects/__init__.py` 两趟定中心用真实 `total_h` 触发回退、`app.py` 编辑器初值改用同一真源）+ 3 个测试文件（新增 5 个直测、修 4 处既有 golden 到新口径、导出符号）+ 重生 10 张视觉基线。

验收：
- `pytest tests/test_layouts.py tests/test_text_visual_regression.py` → 47 passed（步骤 3 命令）
- `pytest tests/test_layouts.py` → 全绿（步骤 5 命令）
- 全量 `tests/` → 731 passed / 9 failed，9 个失败经 `git stash` 剥离本次改动后在纯净树上全部复现，确认为工作树既有未提交 WIP（text_style/text_template 模板 enabled=false、text_palette、模特后端默认，与 plan 66-70 同批），与本 plan 零交集、零回归。
