---
id: 91-grade-system-doc
title: 说明文档 docs/分级系统说明.md（语义总表 + 字段 + 加级别/维度 + 分配算法）
depends_on: [86-grade-registry, 87-grade-planner, 88-generate-single-page-plan, 89-batch-pipeline-grade-integration, 90-grade-frontend-and-project-default]
max_retries: 3
---

## 背景 / 目标
产出一份说明文档，供后续做功能增减时参考。内容以已落地的代码为准（不是设计稿的复述），
覆盖：级别语义、`Grade` 字段说明、如何加级别 / 加减维度、planner 分配算法。

## 具体改动点
- [1] 新增 `docs/分级系统说明.md`，含以下小节：
  - **级别语义总表**（正式版）：5/6/7/8 级的外放/内嵌/数量上限/人物占比/prompt 尺度
    偏好一览（对齐 `core/grade_config.json` 实际数值）。
  - **配置字段说明**：`Grade` 每个字段含义、取值范围、`max_personages` 语义
    （0=不放、-1=无上限、正数=页数上限）、`extras` 用法与判断标准。
  - **如何加一个新级别**：改 `core/grade_config.json` 加一行的步骤（含前端下拉自动带出、
    默认回落 "8" 的说明）。
  - **如何给某级别加/减一个功能维度**：加 `Grade` dataclass 字段 vs 用 `extras` 的
    判断标准（通用维度→字段；单级别一次性配置→extras）。
  - **planner 分配算法**：粗筛（`_largest_embedded_photo_ratio`）+ VLM
    （`locate_largest_embedded_photo`）探测流程、按 page.index 升序消费
    `max_personages` 配额、6/7 级 replace 优先与 corner 兜底差异、**8 级为何逐页
    等价现状**（零回归）。
  - **管线接入与优先级**：`generate_single` 的 `page_plan` / `grade` 可选入参与零回归
    回落；grade_id 覆盖优先级（批量选 > `meta.grade` > 默认 "8"）。
- [2] 核对文档与代码一致：表格数值与 `grade_config.json` 对齐、函数/字段名与
  `core/grade.py` / `core/grade_planner.py` / `core/orchestrator.py` 实际一致。

## 验收标准
- `docs/分级系统说明.md` 存在且含上述全部小节
- 文档中的字段名、函数名、数值与代码实际一致（人工核对，无过期/臆造 API）

## 执行摘要
文档已按代码实际落地内容写完并逐项核对，两个改动点均完成。


验收核对（齐代码实际）：
- **级别数值**：5/6/7/8 各字段与 `core/grade_config.json` 逐行一致（如 6级 `corner_scale_mul=0.85`/`corner_overflow_frac=0.0`、8 级 `max_personages=-1`）。
- **`Grade` 字段**：9 个字段名、类型、`max_personages` 三态语义（0/-1/正数）、`corner_overflow_frac=None` 语义与 `core/grade.py` 一致。
- **planer 算法**：`_probe_pages`（5/8 级跳过 VLM、粗筛用 `_largest_embeded_photo_ratio` + `UI_PHOTO_AREA_THRESHOLD=0.08`、VLM 用 `locate_largest_embedded_photo`）、`plan_pages` 五步判定顺序、6 级无框不消耗配额、8 级零回归，全部与 `core/grade_planner.py` 实际逻辑对齐。
- **管线接入**：`generate_single` 两个可选入参 + 三处守卫（`page_plan is not None / `page_plan.person=="corner" and grade is not None` / `planned_replace_box is not None`）、优先级链「批量 `_grade` > `meta.grade` > 默认 8」、`/api/grades` 路由，全部与 `core/orchestrator.py` / `app.py` 一致。


## 执行摘要

新增 `docs/分级系统说明.md`，作为分级系统的说明文档，供后续功能增减参考。文档以已落地代码为准，含全部要求小节：

- **级别语义总表**：4 级（5/6/7/8）的外放/内嵌/页数上限/优先换人/角落缩放/出血一览表 + 各级效果概述，数值对齐 `grade_config.json`。
- **`Grade` 字段说明**：10 个字段含义/类型/取值范围，`max_personages`（0/-1/正数）与 `corner_overflow_frac=None` 语义，`extras` 用法。
- **如何加新级别**：改 JSON 加一行、前端自动带出、回落 "8" 的说明。
- **如何加/减维度**：正式字段 vs `extras` 的判断标准。
- **planer 分配算法**：粗筛 + VLM 探测流程、按 `page.index` 升序消费配额、6/7 级 replace 优先与 corner 兜底差异、8 级为何逐页等价现状（零回归）。
- **管线接入与优先级**：`generate_single` 的 `page_plan`/`grade` 可选入参与零回归、grade_id 覆盖优先级链。

改了 1 个文件：新增 `docs/分级系统说明.md`。验收为人工核对文档与代码一致——已逐条核对字段名、函数名、数值与 `core/grade.py`、`core/grade_config.json`、`core/grade_planner.py`、`core/orchestrator.py`、`app.py`、`config.py` 实际实现一致，无过期/臆造 API。
