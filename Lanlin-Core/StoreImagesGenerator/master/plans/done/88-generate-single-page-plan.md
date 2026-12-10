---
id: 88-generate-single-page-plan
title: generate_single 接入 page_plan 可选入参（none/replace/corner 三分支，零回归）
depends_on: [87-grade-planner]
max_retries: 3
---

## 背景 / 目标
让 `core/orchestrator.generate_single` 能按 planner 产出的 `PagePlan` 执行，而不是每次
现算 `resolve_person_mode` + 强制 corner。关键约束是**零回归**：`page_plan` 为可选参数，
非批量入口（单页重生成 / 结果页重合成）不传 → 完全走旧逻辑，像素零漂移。

本 plan 只改 `generate_single` 本体 + 单元/回归测试，不改批量编排（下一 plan 做）。

## 具体改动点
- [1] 改 `core/orchestrator.py` `generate_single` 签名：新增末位可选入参
  `page_plan: "PagePlan | None" = None`（用字符串注解或 TYPE_CHECKING import 避免运行时
  强依赖）。docstring 补一句「传入则按 plan 执行人像策略；None 则回落现有启发式（零回归）」。
- [2] 在现有「启发式判定 + apply_page_override」段（约 233-239 行）**之后**插入
  `page_plan` 消费分支。当 `page_plan is not None` 时按 `page_plan.person` 覆写：
  - `"none"`：`person_mode = PERSON_MODE_OVERLAY`、`force_corner_overlay = False`
    （跳过 corner 与 replace，不放任何人像）。
  - `"replace"`：`person_mode = PERSON_MODE_REPLACE`、`force_corner_overlay = False`；
    并把 `page_plan.replace_box` 存入局部变量（如 `planned_replace_box`）供下方 replace
    段复用（**不再调 VLM 定位**）。
  - `"corner"`：`person_mode = PERSON_MODE_OVERLAY`、`force_corner_overlay = True`；
    并对 `model_spec_obj` 应用 grade 覆盖——**注意**：grade 的 `corner_scale_mul` /
    `corner_overflow_frac` 不在 PagePlan 里，需在本步决定传递方式。**采用**：给 PagePlan
    在 87 之外不改，改由本 plan 让 `generate_single` 额外接一个可选
    `grade: "Grade | None" = None` 入参承载覆盖值；`corner` 分支里
    `model_spec_obj = dataclasses.replace(model_spec_obj, scale=model_spec_obj.scale *
    grade.corner_scale_mul, **({"overflow_frac": grade.corner_overflow_frac} if
    grade.corner_overflow_frac is not None else {}))`（复用已有 `dataclasses.replace`
    机制；`grade` 为 None 时不覆盖）。
- [3] 改 replace 预处理段（约 319-351 行）：当 `page_plan is not None and
  page_plan.person == "replace" and planned_replace_box`，跳过
  `locate_largest_embedded_photo`，直接用 `planned_replace_box` 作为 `loc["box_px"]`
  走后续 `build_replace_prompt` + `replace_photo_in_box`（label 用 `page_plan.reason`
  无关，仍走 product profile in_screen_scene 回落）。`page_plan` 为 None 时该段逻辑
  一字不动（保留现有 VLM 定位 + 阈值二次确认）。
- [4] 新增 `tests/test_generate_single_page_plan.py`（monkeypatch 掉真实生图/合成/VLM，
  只验证分支决策）：
  (a) **回归**：`page_plan=None` 时 `person_mode` / `force_corner_overlay` 与旧
      `should_force_corner_model`（恒 True）一致——即走 corner overlay，且**不因新参数改变
      任何既有调用点行为**（可断言 `should_force_corner_model` 仍被调用一次）。
  (b) `page_plan.person=="none"` → 不进 replace 段、`force_corner_overlay` 为 False
      （断言 corner 生成分支未触发）。
  (c) `page_plan.person=="replace"` 且带 box → **不调用**
      `locate_largest_embedded_photo`（用 plan 的 box），进入 replace 生成。
  (d) `page_plan.person=="corner"` 且传 6 级 grade → `model_spec_obj.scale` 被乘
      `0.85`、`overflow_frac` 被覆盖为 `0.0`（断言传入 `_finalize_composite` /
      `_paste_corner_model_im` 的 model_spec 数值）。
  （验收：`.venv/bin/python -m pytest tests/test_generate_single_page_plan.py`）
- [5] 跑既有编排相关回归确认零漂移：
  （验收：`.venv/bin/python -m pytest tests/test_batch_generate.py tests/test_generate_single_page_plan.py`）

## 验收标准
- `.venv/bin/python -m pytest tests/test_generate_single_page_plan.py tests/test_batch_generate.py` 全绿
- 代码核对：`generate_single` 中 `page_plan is None` 分支不触碰任何新逻辑（旧路径 diff
  仅为新增可选参数与新分支的守卫条件，未改动既有语句）
- replace 分支在有 `planned_replace_box` 时不调用 `locate_largest_embedded_photo`

## 执行摘要
All change points are implemented and verified. All new logic is gated behind `page_plan is not None` (lines 261, 307) and `planned_replace_box is not None` (line 377), so the `page_plan=None` path is a pure passthrough — zero regression.


## 执行摘要

按 plan 88「具体改动点」全部落地，让 `generate_single` 能按 planner 产出的 `PagePlan` 执行人像策略，`page_plan=None` 时完全回落旧启发式（零回归）。

**改了哪些文件**

- **`core/orchestrator.py`**：
  - **[1]** `generate_single` 签名末位新增两个可选入参 `page_plan: "PagePlan | None" = None`、`grade: "Grade | None" = None`（用字符串注解 + `TYPE_CHECKING` 块 import `Grade`/`PagePlan`，避免运行时强依赖 planer→orchestrator 循环）；docstring 补说明。
  - **[2]** 在 `apply_page_override` 之后插入 `page_plan` 消费分支：`"none"`→OVERLAY + 不外放；`"replace"`→REPLACE + 不外放 + 存 `planned_replace_box`；`"corner"`→OVERLAY + `force_corner_overlay=True`。grade 覆盖放在 `model_spec_obj` 构建处（`model_override` 之后），仅在 `page_plan.person=="corner"` 且传入 grade 时 `dataclasses.replace` 覆盖 `scale`（乘 `corner_scale_mul`）与 `overflow_frac`（`corner_overflow_frac` 非 None 才覆盖）。
  - **[3]** replace 预处理段：`planned_replace_box is not None` 时直接用它构造 `loc`（`area_frac=1.0`），跳过 `locate_largest_embedded_photo` 与阈值二次确认；`page_plan=None` 时逻辑一字不动。
- **新增 `tests/test_generate_single_page_plan.py`**（4 用例）：monkeypatch 掉生图/合成/VLM，验证 (a) `page_plan=None` 走 corner overlay 且 `should_force_corner_model` 仍被调一次；(b) `"none"` 不进 replace 段、`force_corner_overlay=False`；(c) `"replace"` 带框不调 `locate_largest_embedded_photo`；(d) `"corner"` + 6 级 grade 使 model_spec `scale` 乘 0.85、`overflow_frac` 覆盖为 0.0。

**验收结果**

- `pytest tests/test_generate_single_page_plan.py` → **4 passed**
- `pytest tests/test_generate_single_page_plan.py tests/test_batch_generate.py` → **23 passed**，无回归
- 代码核对：三处新分支均由 `page_plan is not None`（L261/L307）与 `planned_replace_box is not None`（L377）守卫，`page_plan=None` 时旧路径 diff 仅为新增可选参数与守卫条件，未改既有语句；replace 分支有 `planned_replace_box` 时不调 `locate_largest_embedded_photo`。
