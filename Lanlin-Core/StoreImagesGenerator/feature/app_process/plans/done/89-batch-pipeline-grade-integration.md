---
id: 89-batch-pipeline-grade-integration
title: 批量管线接入 planner + grade_id 优先级解析 + /api/grades 端点
depends_on: [86-grade-registry, 87-grade-planner, 88-generate-single-page-plan]
max_retries: 3
---

## 背景 / 目标
把级别真正接入批量生成链路：`_run_batch_job` 在并发循环**之前**对每个项目调一次
`plan_pages`，产出 `{page_index: PagePlan}`，经 `_generate_product_images` 按 page_index
分发给各页任务，透传给 `generate_single` 的 `page_plan` / `grade`。同时落地 grade_id 的
存储读取与覆盖优先级，以及给前端用的 `list_grades` API。

**覆盖优先级**：批量任务显式 `grade_id` > 项目存的 `meta["grade"]` > 默认 `"8"`。
**零回归**：8 级 planner 每页 corner，逐页等价现状；老项目无 `grade` 字段 → 回落 "8"。

## 具体改动点
- [1] 改 `app.py` `/api/batch_generate`（约 2994 行）：从 payload 解析
  `grade_id = (data.get("grade") or "").strip() or None`，存入 job 内部字段
  `"_grade": grade_id`（与 `_model_spec` / `_model_backend` 并列）。
- [2] 改 `app.py` `_run_batch_job`（约 975 行）：
  - 读 `job_grade_id = job.get("_grade")`。
  - 每个项目 for 循环内，`_project_to_product` 之后、`_generate_product_images` 之前，
    解析生效级别：`from core.grade import get_grade`；
    `eff_grade = get_grade(job_grade_id if job_grade_id else meta.get("grade"))`
    （体现「批量选 > 项目存 > 默认8」优先级）。
  - 调 planner：`from core.grade_planner import plan_pages`；
    `page_plans = plan_pages(eff_grade, product["pages"], config.get_client())`
    （product["pages"] 已含绝对 `screenshot`；client 复用现有 config.get_client）。
    包 try/except：planner 异常时 `page_plans=None`、`eff_grade=None` 并打 warning，
    使本项目回落旧逻辑（不中断整批）。
  - 把 `eff_grade` 与 `page_plans` 传给 `_generate_product_images`（新增参数，见 [3]）。
- [3] 改 `app.py` `_generate_product_images`（约 725 行）：新增可选参数
  `grade=None`（Grade | None）与 `page_plans: dict[int, "PagePlan"] | None = None`。
  在 `_do_one` 里，`res = generator.generate_single(...)` 调用新增：
  `page_plan=(page_plans or {}).get(page["index"])` 与 `grade=grade`。
  这两个参数缺省 None → `generate_single` 走旧逻辑（单项目/重试路径零漂移）。
- [4] 新增 `app.py` 路由 `/api/grades`（仿 `/api/model_backends`，约 1692 行附近）：
  `from core.grade import list_grades; return jsonify({"grades": list_grades()})`。
- [5] 更新/新增 `tests/test_batch_generate.py`（或新建 `tests/test_batch_grade.py`）：
  (a) 批量对「8 级项目」跑 → 断言各页 `generate_single` 收到的 `page_plan.person`
      恒 `"corner"`（等价现状，零回归）。
  (b) grade_id 优先级：job `_grade="6"` 覆盖项目 `meta["grade"]="8"` → planner 用 6 级
      （断言无 corner）；job `_grade` 为 None、`meta["grade"]="7"` → 用 7 级；两者皆无 →
      用 8 级。可 monkeypatch `plan_pages` 捕获传入的 grade.id 断言。
  (c) `/api/grades` 端点返回 `{"grades": [...]}` 且顺序 `["5","6","7","8"]`（用 Flask
      test client）。
  （验收：`.venv/bin/python -m pytest tests/test_batch_generate.py tests/test_batch_grade.py`）

## 验收标准
- `.venv/bin/python -m pytest tests/test_batch_generate.py tests/test_batch_grade.py` 全绿
- `curl -s localhost:PORT/api/grades`（或 test client）返回四级、顺序 5/6/7/8
- 代码核对：优先级链为 `job._grade` → `meta["grade"]` → `get_grade` 回落 "8"；
  planner 异常被 try/except 兜底为回落旧逻辑（不抛出中断整批）

## 执行摘要
## 执行摘要

按 plan 89「具体改动点」全部落地，把人像策略级别接入批量生成链路。

**进入时核对**：产品侧改动点 [1]-[4] 已在工作树 WIP 中落地，我逐条核对与 plan 描述完全一致：
- **[1]** `api_batch_generate`：解析 `grade_id`，存入 job 内部字段 `"_grade"`（与 `_model_spec`/`_model_backend` 并列）。
- **[2]** `_run_batch_job`：读 `job_grade_id`；每项目循环内 `_project_to_product` 之后、`_generate_product_images` 之前，`get_grade(job_grade_id if job_grade_id else meta.get("grade"))` 体现「批量选 > 项目存 > 默认8」优先级，`plan_pages(...)` 产出页计划，整段 try/except——planner 异常时回落旧逻辑（`page_plans=None`/`eff_grade=None + warning），仅本项目降级不中断整批。
- **[3]** `_generate_product_images`：新增可选参 `grade=None`/`page_plans=None`；`_do_one` 里 `generate_single(...)` 新增 `page_plan=(page_plans or {}).get(page["index"])` 与 `grade=grade`，缺省 None → 旧逻辑零漂移。
- **[4]** 新增 `/api/grades` 路由，返回 `{"grades": list_grades()}`。

**本次补齐**：步骤 [5] 缺失的测试——新建 `tests/test_batch_grade.py`（6 用例），复用 `test_batch_generate` 打桩/轮询范式，不真调 VLM/Vertex：
- (a) 8 级项目各页 `page_plan.person == "corner"`（零回归）。
- (b) 优先级链四例：job `_grade` 覆盖 meta、job 空回落 meta、两者皆空回落 8、库外值回落 8（monkeypatch `core.grade_planner.plan_pages` 捕获 `grade.id`）。
- (c) `/api/grades` 返回四级、顺序 5/6/7/8。

**验收结果**
- `.venv/bin/python -m pytest tests/test_batch_generate.py tests/test_batch_grade.py` → **25 passed**（19 旧 + 6 新），无回归。
- `/api/grades` test client 实跑返回 `["5","6","7","8"]`。
- 优先级链与 planner 异常兜底已逐段核对确认。
