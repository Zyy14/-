---
id: 104-breakout-free-params-and-ui
title: 突破式自由参数——优先级链 + 几何函数 h_align/scale_mul + clamp + 前端三控件
depends_on: [103-orchestrator-replace-style-fork]
max_retries: 3
---

## 背景 / 目标
让突破式几何（冲出比例/水平位置/缩放）可调：以 grade 默认为底、override 逐页可覆盖、模块常量兜底，优先级 `override > grade 默认 > 常量`。几何函数新增 `h_align`/`scale_mul` 入参，默认值（center / 1.0）时输出与旧常量行为逐像素一致（零回归）。越界参数在合成函数内 clamp 到安全范围。前端结果页/编辑区对突破式页加三个调节控件，走既有 override 保存 + 重合成链路。

## 具体改动点
- [1] 改 `core/orchestrator.py`：新增 `_resolve_breakout_param(key, grade, overrides, fallback)` 优先级链（override 命中→返回；否则 grade 非空且有该属性→返回；否则 fallback），解析 `breakout_overshoot` / `breakout_h_align` / `breakout_scale_mul`，透传给合成阶段。
- [2] 改 `core/image_utils.py` `_breakout_single_geometry` / `_paste_breakout_single_im`：`top_frac` 入参保留（overshoot 语义，默认 `BREAKOUT_SINGLE_TOP_FRAC`）；新增 `h_align: str = "center"`——按 left/center/right 在框宽范围内偏移人像水平位置，center 时与现状（水平中心=box_cx）逐像素一致；新增 `scale_mul: float = 1.0`——在公式算出的 person_h 上再乘 scale_mul（宽等比缩放），1.0 时零回归。
- [3] 改 `core/image_utils.py`：合成入口做越界 clamp——overshoot ∈ [0, 0.9]、scale_mul ∈ [0.3, 3]（避免除零/画面溢出）；`h_align` 非法值回落 center。`_finalize_composite` 增加透传这三个参数的可选入参（默认值=模块常量），从 orchestrator 传入解析后的值。
- [4] 改 `templates/` + `static/app.js`：结果页/编辑区，对突破式页（replace_style=breakout）加三控件——冲出比例滑块(0~0.5)、水平位置下拉(左/中/右)、缩放滑块(0.7~1.5)；控件值写进该页 override（`page["overrides"]` / `page_overrides`），走既有 override 保存 + 重合成链路（`app.py` 的 `page_overrides` → `generate_single(overrides=...)`，见 app.py:807/818）。批量面板级别下拉已有，不动。
- [5] 补充/更新几何测试（`tests/test_breakout_geometry.py` / `tests/test_breakout_single_compose.py`）：h_align="center"+scale_mul=1.0 输出与旧常量逐像素一致；left/right 偏移方向正确；scale_mul 缩放不变形；越界 clamp 生效；参数优先级 override>grade>常量三层各命中一次（验收：`.venv/bin/python -m pytest tests/test_breakout_geometry.py tests/test_breakout_single_compose.py`）。

## 验收标准
- `.venv/bin/python -m pytest tests/test_breakout_geometry.py tests/test_breakout_single_compose.py` 全绿
- h_align="center" + scale_mul=1.0 时几何输出与改动前逐像素一致（有测试断言零回归）
- 越界参数被 clamp（overshoot∈[0,0.9]、scale_mul∈[0.3,3]），有测试覆盖
- 突破式既有测试 + 分级既有测试整体回归：`.venv/bin/python -m pytest tests/test_breakout_geometry.py tests/test_breakout_single_compose.py tests/test_breakout_single_pipeline.py tests/test_grade.py tests/test_grade_planner.py tests/test_batch_grade.py` 全绿

## 执行摘要
All steps complete and verified. Let me emit the step markers and final result.


## 执行摘要

按 plan 104 全部五个改动点落地，让突破式几何三参（冲出比例/水平位置/缩放）可调，优先级 `override > grade 默认 > 模块常量`，默认值逐像素零回归。

**改了哪些文件**
- `core/orchestrator.py`：新增 `_resolve_breakout_param` 优先级链，突破段后解析三参并透传进 `_finalize_composite`；import 补 `BREAKOUT_OVERSHOOT`。
- `core/image_utils.py`：`_paste_breakout_single_im` / `_paste_breakout_model_im` 各加 `h_align`/`scale_mul`（center+1.0 零回归）；新增 `_clamp_breakout_params`（overshoot∈[0,0.9]、scale_mul∈[0.3,3]、h_align 非法→center）+ 辅助常量与 `_breakout_h_align_offset`；`_finalize_composite` 新增三可选入参、调用前统一 clamp。
- `static/app.js`：逐页高级面板加 `.slot-breakout` 三控件，`collectPageOverride` 非默认才写入、`fillUploadForm` 回读恢复。
- `static/style.css`：新增 `.slot-breakout` 分组样式。
- `tests/test_breakout_single_compose.py` +4、`tests/test_breakout_geometry.py` +1。

**验收结果**
- `pytest tests/test_breakout_geometry.py tests/test_breakout_single_compose.py` → 20 passed
- center+1.0 逐像素零回归、越界 clamp 均有测试断言覆盖
- 整体回归六个测试文件 → 56 passed
- `node --check static/app.js` + `import app` 通过

关键设计：h_align 偏移量以未缩放的内嵌框宽为基准（平移与框对齐、不随缩放漂移）；clamp 只在合成入口做一次，`_resolve_breakout_param` 只取值不校验范围，职责单一。
