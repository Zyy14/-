---
id: 03-cross-page-render
title: 接收页按上一页截图+参数纯算重建手机 sprite 贴左边缘，实现跨页接续
depends_on: [02-phone-sprite-extract]
max_retries: 3
---

## 背景 / 目标

方案 B 核心：当上一页布局 `phone_extends_next=True`（手机偏右溢出、右半被裁），**下一页**
在合成自己内容前，先按「上一页截图 + 上一页布局参数」用 plan 02 的 `_build_phone_sprite`
**纯算重建**出同一个手机 sprite（含辉光），贴在 `x - 画布宽` 处（左侧越界自动裁），只露
右半，与上一页接缝对齐。

关键约束（已核实）：一组图的页是**并发**生成的（`app.py` ThreadPoolExecutor），故接收页
**不能依赖上一页的产物文件**。改用「纯算重建」——同一截图 + 同一参数 → 同一 sprite，
接收页独立算得出，不破坏并发。

## 具体改动点

- [1] 改 `core/layouts/base.py` 或 `spec.py`：为「延伸对」建立配对关系的解析入口——给定
  接收页布局，能拿到「它的上一页用的延伸布局 id + 上一页截图路径」。约定：接收页布局带一个
  标志（如 `phone_extends_from_prev=True`），或由编排层传入「上一页 layout_id + 上一页 shot」。
  选实现简单、不破坏并发的方式，并在本步注释写清约定。
- [2] 改 `core/orchestrator.py::generate_single`：合成阶段新增「延伸接收」分支——若本页是接收
  页，读上一页截图 → 用上一页布局 `app_frame` 算出上一页手机几何 → 调 `_build_phone_sprite`
  重建 sprite → 贴在 `x_prev - canvas_width` 处（辉光跟随，一起贴）→ 再正常合成本页内容
  （本页手机 B、模特、贴纸、标题叠在延伸半边之上）。
- [3] 确保 `phone_extends_next=False` / 非接收页的所有页**像素零回归**（延伸逻辑只在标志
  开启时进入）。
- [4] 新增单测 `tests/test_cross_page_extend.py`：构造上一页延伸布局 + 下一页接收布局，断言
  接收页确实在左边缘贴了一块非空、且与上一页右半几何互补的手机图层（可断像素非空 / 贴附
  坐标 = x_prev - canvas_width）。

## 验收标准
- `.venv/bin/python -m pytest tests/test_cross_page_extend.py` 全绿（新增，验证跨页接续）
- 无回归：`.venv/bin/python -m pytest tests/test_generate_single_page_plan.py tests/test_orchestrator_transmit.py tests/test_batch_generate.py` 全绿
  （generate_single 主流程 + 批量调用方）
- 非延伸布局产物像素不变（现有 generate_single 相关测试仍全绿）

## 执行摘要
All changes are in place. Here's what I did.

## 执行摘要

实现了方案 B 的**跨页接续**：接收页在合成自身内容前，先按「上一页截图 + 上一页布局参数」纯算重建出上一页那部右溢手机（含辉光），贴在 `x_prev - 画布宽` 处，只露右半，与上一页被裁的右溢半边互补。全程**并发安全**——不读上一页产物文件，只用上一页截图 + 布局纯算。

**改动文件**
- `core/layouts/spec.py`：新增 `phone_extends_from_prev` 字段 + 两个接收页预设（与延伸页成对）。
- `core/layouts/base.py`：新增配对解析入口 `resolve_extend_receive_geometry`（纯算上一页手机几何 + 倾斜角）。
- `core/layouts/configurable.py` / `__init__.py`：注入实例属性 + 导出解析入口。
- `core/image_utils.py`：把「辉光 + 机身 sprite 绘制」抽成可复用块 `_draw_phone_with_glow_im`（主路径改调它，28 组像素基线零回归）；新增 `_composite_prev_extend_im`；`_finalize_composite` 加 `prev_extend` 参数。
- `core/orchestrator.py::generate_single`：新增三个 `prev_extend_*` 参数，组装 `prev_extend` dict 透传。

**与 plan 的一处偏差**：plan 说用 `_build_phone_sprite` 重建「含辉光的 sprite」，但辉光在 plan 02 已确认与画布尺寸强耦合、不在画布无关的 sprite 内。故改为把「辉光 + sprite 绘制」整块抽成 `_draw_phone_with_glow_im` 复用，接收页据自己画布重画辉光——比只复用 sprite 更完整正确，语义与 plan 一致。

**验收**
- `tests/test_cross_page_extend.py` 新增 7 例全绿。
- 无回归套件（cross_page + generate_single_page_plan + orchestrator_transmit + batch_generate + layouts）合计 **77 passed**。
- 既有合成路径 28 组像素基线 RGBA sha256 逐字节相同，非延伸布局零回归。
