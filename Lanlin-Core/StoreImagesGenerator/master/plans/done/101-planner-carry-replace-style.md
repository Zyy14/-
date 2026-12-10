---
id: 101-planner-carry-replace-style
title: planner 带出 replace_style——PagePlan 加字段，构造 replace 时携带 grade.replace_style
depends_on: [100-grade-redefine-config]
max_retries: 3
---

## 背景 / 目标
让 planner 在为「内嵌换人」页构造 PagePlan 时，把该级的呈现方式（`in_frame` / `breakout`）带出来，供 orchestrator 分叉。改动最小化：探测阶段完全不动（两种呈现都要先定位内嵌框），只在分配主循环构造 `person="replace"` 的 PagePlan 时多带 `replace_style=grade.replace_style`。`corner`/`none` 页的 replace_style 取默认，不消费该字段。

## 具体改动点
- [1] 改 `core/grade_planner.py`：`PagePlan`（frozen dataclass）尾部新增带默认值字段 `replace_style: str = "in_frame"`。
- [2] 改 `core/grade_planner.py` 的 `plan_pages` 分配主循环：仅在 `grade.allow_replace and box is not None` 构造 `person="replace"` 的 PagePlan 时，携带 `replace_style=grade.replace_style`，并把 replace_style 写进 reason（如 `f"{grade.id}级:内嵌换人(有框,{grade.replace_style})"`）。`_probe_pages` 探测阶段完全不动。
- [3] 改 `core/grade_planner.py`：`corner`/`none` 的 PagePlan 保持默认 replace_style（不显式传），概览日志追加 replace_style 便于排查。
- [4] 更新/补充 `tests/test_grade_planner.py`：6级有框页→replace/in_frame；7级有框页→replace/breakout；7级无框但有配额→corner；8级前两页→corner、第三页起→none（8级不产生 replace，不涉及 replace_style）（验收：`.venv/bin/python -m pytest tests/test_grade_planner.py`）。

## 验收标准
- `.venv/bin/python -m pytest tests/test_grade_planner.py` 全绿
- 6 级有框页 PagePlan.replace_style == "in_frame"，7 级有框页 == "breakout"（有测试断言）
- 探测逻辑 `_probe_pages` 无 diff（仅分配循环改动）

## 执行摘要
The only mention of `_probe_pages` in the diff is a hunk header context line, not a change — confirming `_probe_pages` itself is untouched.


## 执行摘要

按 plan 101「planner 携带 replace_style」全部落地，仅改 `core/grade_planner.py` 一个源文件 + 更新 `tests/test_grade_planner.py`。

**改了哪些文件**

- **`core/grade_planner.py`**（步骤 [1][2][3]）：
  - `PagePlan`（frozen dataclass）尾部新增带默认值字段 `replace_style: str = "in_frame"`，docstring 说明其仅对 `person=="replace"` 有意义、corner/none 页取默认下游不消费。
  - `plan_pages` 分配主循环：仅在 `grade.allow_replace and box is not None` 构造 `person="replace"` 的 PagePlan 时携带 `replace_style=grade.replace_style`，并把它写进 reason（`f"{grade.id}级:内嵌换人(有框,{grade.replace_style})"`）。`corner`/`none` 的 PagePlan 保持默认 replace_style（不显式传）。
  - 概览日志对 replace 页追加 `(replace_style)` 便于排查。
  - **`_probe_pages` 探测阶段完全未动**（diff 中仅作为 hunk header 上下文出现）。

- **`tests/test_grade_planner.py`**（步骤 [4]）：6 级有框页断言 `replace_style=="in_frame"`；7 级有框页断言 `replace_style=="breakout"`；把 plan 100 后已过期的 `test_grade_8_all_corner_no_vlm` 更新为 `test_grade_8_corner_quota_no_vlm`（8 级 `max_personages=2`：前两页 corner、第三页起 none、replace_box 恒 None、全默认 in_frame、不调 VLM）。

**验收结果**
- `.venv/bin/python -m pytest tests/test_grade_planner.py` → **8 passed** ✅
- 6 级有框页 `replace_style == "in_frame"`、7 级有框页 `== "breakout"`（有断言）✅
- `_probe_pages` 无 diff，仅分配循环改动 ✅
