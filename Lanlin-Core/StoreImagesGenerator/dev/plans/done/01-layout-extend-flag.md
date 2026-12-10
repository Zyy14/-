---
id: 01-layout-extend-flag
title: LayoutSpec 加跨页延伸声明与水平偏移，内置一组延伸布局预设
depends_on: []
max_retries: 3
---

## 背景 / 目标

方案 B（跨页截图延伸）：某布局声明「我的手机向右溢出、延伸到下一页」，下一页把被裁掉
的右半接续贴出来，形成造型连续。本 plan 只做**布局层**的基础：让 `LayoutSpec` 能表达
「延伸」和「水平偏移」，并让 `app_frame` 支持手机偏离居中 + 向右溢出被裁。合成/跨页渲染
在后续 plan。

设计文档：`docs/superpowers/specs/2026-07-15-跨页连续构图-design.md`。

事实基线：
- `core/layouts/base.py::ConfigurableLayout.app_frame` 里手机水平**恒居中**
  （`x = (cw - target_w) // 2`，见 base.py:446/453）。
- `phone_overflow` 已存在（越界即被 PIL paste 裁掉），但只作用于自己这张画布。
- 布局预设在 `core/layouts/spec.py::_LAYOUT_PRESETS`。

## 具体改动点

- [1] 改 `core/layouts/base.py`：给 `LayoutSpec` 新增两个字段（都带默认值，保证现有布局
  像素零变化）：`phone_extends_next: bool = False`（本布局手机是否向右溢出、延伸到下一页）、
  `phone_h_shift: float = 0.0`（手机水平偏移，归一化，正=右移；默认 0=居中不变）。
- [2] 改 `core/layouts/base.py::app_frame`：把两处 `x = (cw - target_w) // 2` 改为
  `x = (cw - target_w) // 2 + int(round(cw * self.phone_h_shift))`。`phone_h_shift=0` 时
  结果与历史逐像素一致（int(round(0))=0）。吸顶/吸底两分支都改。
- [3] 改 `core/layouts/base.py`：确认 `phone_overflow` 与新偏移叠加时，`_fit_phone_height`
  取屏高逻辑不变（偏移只动 x，不动尺寸/y）；补一两行注释说明「偏移+溢出=手机偏右、右侧
  出画布被裁」的语义。
- [4] 改 `core/layouts/spec.py`：内置一组「截图右溢延伸」布局预设（≥2 个方向，如
  `phone_extend_right_tilt_left` / `phone_extend_right_flat`），设 `phone_extends_next=True`
  + 正的 `phone_h_shift` + `phone_overflow=True`。命名与现有预设风格一致，带中文 label。
- [5] 运行验证：`.venv/bin/python -c "from core.layouts import list_layouts, get_layout;
  print([l['id'] for l in list_layouts()]); lay=get_layout('phone_extend_right_tilt_left');
  print(lay.spec.phone_extends_next, lay.spec.phone_h_shift)"` 能看到新布局且字段正确。

## 验收标准
- `.venv/bin/python -m pytest tests/test_layouts.py` 全绿（现有布局注册/几何不回归 + 新布局可加载）
- 无回归：`.venv/bin/python -m pytest tests/test_layouts.py tests/test_sticker_geometry.py tests/test_text_position_override.py` 全绿
  （`app_frame` 是贴纸槽位/文字定位的上游，`phone_h_shift=0` 时它们像素不变）
- 运行 [5] 的命令能看到新增延伸布局，且 `phone_extends_next=True`、`phone_h_shift>0`

## 执行摘要
All acceptance tests pass (72 passed). All steps complete and verified.


## 执行摘要

实现了方案 B 的布局层基础：让布局能表达「手机向右溢出、延伸到下一页」及「水平偏移」。

改动文件：
- `core/layouts/spec.py`：给 `LayoutSpec` 新增两个带默认值字段——`phone_extends_next: bool = False`（跨页延伸声明标记，本 plan 不消费，供后续渲染阶段识别）、`phone_h_shift: float = 0.0`（水平偏移，归一化，正=右移）。并新增两个「截图右溢延伸」预设 `phone_extend_right_tilt_left`（左倾 6°）与 `phone_extend_right_flat`（正放），均设 `phone_extends_next=True` + `phone_h_shift=0.22` + `phone_overflow=True`，文案 title_center 偏左让位。
- `core/layouts/base.py`：`BaseSingleColumn` 加类默认属性 `phone_h_shift`，并在 `app_frame` 吸顶/吸底两分支把 `x = (cw - target_w) // 2` 改为 `+ int(round(cw * self.phone_h_shift))`。`phone_h_shift=0` 时 `int(round(0))==0`，逐像素等价历史。补注释说明「偏移只动 x，不动尺寸/y；与溢出叠加=手机偏右、右侧出画布被裁」，`_fit_phone_height` 未改动。
- `core/layouts/configurable.py`：把 `spec.phone_h_shift` 注入实例属性，供继承的 `app_frame` 读取。

说明：plan 描述里把 `LayoutSpec` / `app_frame` 都定位到 `base.py`，实际 `LayoutSpec` 在 `spec.py`、`app_frame` 定义在 `base.py::BaseSingleColumn`（`ConfigurableLayout` 继承之），改动已按真实结构落到对应位置，语义与 plan 一致。

验收结果：
- Step 5 命令输出确认两个新布局已注册，`phone_extends_next=True`、`phone_h_shift=0.22`。
- `tests/test_layouts.py tests/test_sticker_geometry.py tests/test_text_position_override.py` 全绿（72 passed），`phone_h_shift=0` 时贴纸槽位/文字定位像素不回归。
