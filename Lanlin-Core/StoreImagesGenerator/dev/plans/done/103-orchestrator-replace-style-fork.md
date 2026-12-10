---
id: 103-orchestrator-replace-style-fork
title: orchestrator replace 分支按 replace_style 分叉——breakout 复用突破式单图路径
depends_on: [101-planner-carry-replace-style, 102-model-prompt-grade-hint]
max_retries: 3
---

## 背景 / 目标
让 orchestrator 消费 PagePlan.replace_style：`breakout` 页不进旧 REPLACE 执行段，改走突破式单图路径，并把 planner 已定位的框喂进去（跳过重探）；`in_frame` 页走旧 REPLACE 段不变。采用方案 A——不新增第四种 person 模式，只加 `replace_style` 变体标志，最大化复用现有 replace 管线（定位/配额/框复用）。铁律：突破式任一环失败（定位/生成/抠图/合成）→ 回退旧 in_frame REPLACE 或 OVERLAY，绝不硬合成毁版式。

## 具体改动点
- [1] 改 `core/orchestrator.py` page_plan 消费点（~278-288 行）：`person=="replace"` 时，除存 `planned_replace_box` 外，额外从 `page_plan.replace_style` 记局部标志 `planned_replace_style`（默认 "in_frame"）。
- [2] 改 `core/orchestrator.py` replace 执行段（~390-428 行）：当 `planned_replace_style == "breakout"` 时不进旧 REPLACE 段；`in_frame` 时走旧 REPLACE 段不变。
- [3] 改 `core/orchestrator.py` 突破式段守卫（~435 行起）：由 `if breakout and ...` 改为 `if (breakout or planned_replace_style == "breakout") and ...`；让突破段接收 planner 已定位框——`planned_replace_box` 非空时复用（跳过 `locate_largest_embedded_photo` 重探），否则自己定位。复用 `_paste_breakout_single_im`、`build_breakout_scene_model_prompt`、半图抠图现有实现。手动 `breakout=True` / `/test` 开关保留作调试。
- [4] 确认失败回退铁律：突破式定位/生成/抠图/合成任一失败→回退 in_frame REPLACE / OVERLAY（沿用现状 try/except，不新增毁版式路径）。
- [5] 补充/更新测试（`tests/test_breakout_single_pipeline.py` 或 `tests/test_batch_grade.py`）：replace_style=breakout 走突破式单图路径且复用 planner 框不重探；in_frame 走旧 REPLACE；突破失败回退 in_frame/OVERLAY；`breakout=False` 且 `page_plan=None` 零回归（验收：`.venv/bin/python -m pytest tests/test_breakout_single_pipeline.py tests/test_batch_grade.py`）。

## 验收标准
- `.venv/bin/python -m pytest tests/test_breakout_single_pipeline.py tests/test_batch_grade.py` 全绿
- replace_style=breakout 时不调 `locate_largest_embedded_photo` 重探（复用 planned_replace_box，有测试/断言）
- `page_plan=None` 且 `breakout=False` 时行为零回归

## 执行摘要
All steps complete and verified.

## 执行摘要

按 plan 103「具体改动点」全部落地，采用方案 A（不新增第四种 person 模式，只加 `replace_style` 变体标志分流），改动 `core/orchestrator.py` 一个源文件 + 更新 2 个测试文件。

**改了哪些文件**
- `core/orchestrator.py`：
  - [1] page_plan 消费点新增 `planned_replace_style`（默认 "in_frame"），`person=="replace"` 时从 `page_plan.replace_style` 取值。
  - [2] 旧 REPLACE 段守卫加 `and planned_replace_style != "breakout"`，breakout 页不进旧屏内换人段。
  - [3] 突破段守卫改为 `(breakout or planned_replace_style == "breakout")`，框来源改为「`planned_replace_box` 非空则复用、跳过重探」。
  - [4] 失败回退铁律沿用现状 try/except，未新增毁版式路径。
- `tests/test_breakout_single_pipeline.py`：新增 3 用例（breakout 复用框不重探 / in_frame 走旧 replace / breakout 失败保留原截图）。
- `tests/test_batch_grade.py`：修正 plan 100 后过期的 8 级用例（max_personages -1→2，前两页 corner 其余 none），plan 103 验收要求该文件全绿。

**验收结果**
- `tests/test_breakout_single_pipeline.py tests/test_batch_grade.py` → **14 passed**。
- replace_style=breakout 时 `locate_largest_embedded_photo` 调用数为 0（断言坐实）。
- `page_plan=None` 且 `breakout=False` 时零回归（新守卫默认 in_frame，未改既有语句）。
