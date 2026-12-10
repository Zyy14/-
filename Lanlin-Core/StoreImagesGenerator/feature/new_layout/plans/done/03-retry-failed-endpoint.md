---
id: 03-retry-failed-endpoint
title: 新增 /api/task/<job_id>/retry_failed 一键重试失败图
depends_on: [01-retry-promote-to-job, 02-single-batch-targets-backfill]
max_retries: 3
---

## 背景 / 目标
任务卡需支持「一键重试失败图」：读某 job 记录里失败的图位，复用已有单张重试逻辑批量重跑，不新写生成路径。依赖 01（retry 已升格、走统一 helper）与 02（targets 已铺设、batch_stamp 已回填），才能从 `items`/`targets`/`results` 精确定位失败的 `(pid, variant, page_index, batch_stamp)`。

## 具体改动点
- [1] 改 `app.py`：新增路由 `@app.route("/api/task/<job_id>/retry_failed", methods=["POST"])`，函数 `api_task_retry_failed(job_id)`。持 `JOBS_LOCK` 读 `JOBS.get(job_id)`；job 不存在 → `raise APIError(..., 404)`。
- [2] 在该端点内定位失败图位：结合 job 的 `items`（`fail_count`）、`results`（`ok=False` 的结果）与 `targets`，解析出失败的 `(product_id, variant, page_index, batch_stamp)` 列表。优先用 `results` 里 `ok=False` 项携带的坐标；缺坐标时回落 targets。无失败图位 → `raise APIError("无失败图位可重试", 400)`，不建空任务（对齐设计「错误处理」）。
- [3] 起一个新的 `kind:"retry"` 任务批量重跑这些失败图位：复用 01 已改造的 `_run_retry_job` 单张逻辑与 job schema（含 targets/created_at/统一 helper）。可为每个失败图位起独立 retry 任务并返回其中一个/一组 job_id，或起一个聚合 retry 任务遍历失败图位——按「复用已有单张重试、不新写生成路径」实现，多张时在 `_run_retry_job` 外层循环调度即可。resolve product 用 `_resolve_product(product_id)`。
- [4] 返回 `jsonify({"job_id": ...})`（多任务时返回列表 `{"job_ids": [...]}`，前端 `trackJob` 逐个跟踪）。确保返回结构与前端 plan 06 约定一致（在本 plan 注释里写明选定的返回形状）。
- [5] 自检越权/边界：job 存在但非失败任务（全 ok）→ 400；product 已删除 → 跳过该图位或整体 404，不崩线程。

## 验收标准
<!-- 新端点复用 retry 路径，映射到 recompose(retry) + batch_generate 测试 -->
- `.venv/bin/python -m pytest tests/test_recompose.py tests/test_batch_generate.py` 全绿
- 新增断言：对一个含失败图位的 job POST `/api/task/<job_id>/retry_failed` → 返回 200 且含新任务 `job_id`(s)，新任务 `kind=="retry"`，其 targets 精确对应原失败图位的 `(pid, variant, page_index, batch_stamp)`
- 目标 job 不存在 → 404；job 存在但无失败图位 → 400，且不新建任务（`/api/batch_jobs` 任务数不增）
- 无回归：新起的 retry 任务复用 `_run_retry_job`，生成图原位替换（同 batch_stamp）

## 执行摘要
Plan 03 完整实现并验收通过。

## 执行摘要

新增端点 `POST /api/task/<job_id>/retry_failed`，一键重试某任务里的所有失败图位，复用已有单张重试路径，改动 2 个文件：

**`app.py` · `api_task_retry_failed(job_id)`**
- 持 `JOBS_LOCK` 读 job，不存在 → 404；锁内快照 `results`/`targets`/生成参数（`_pget` 兼容 single/retry 明文键与 batch 的 `_` 私有键），不长期持锁。
- 从 `results` 的 `ok=False` 项定位失败图位（`page_index`/`variant`/`batch_stamp`），缺 `batch_stamp` 回落 `targets`（plan 02 已回填真实 stamp），`product_id` 缺回落 job 级，`seen` 去重。无失败图位 → 400 不建任务。
- 每个失败图位 `_resolve_product` 后起独立 `kind:"retry"` 任务，schema 与 `/api/retry` 同构，线程复用 `_run_retry_job`（同 stamp 原位替换）。产品已删除的图位跳过、不崩线程；全被跳过 → 400。
- 返回 `{"job_ids": [...], "job_id": job_ids[0]}`（满足前端 plan 06 两种消费）。

**`tests/test_batch_generate.py`**：`_stub_fail_pages` 工厂 + 3 用例，覆盖失败图位精确重试、404、全 ok 时 400 且任务数不增。

**验收**：`tests/test_recompose.py tests/test_batch_generate.py` → **67 passed**，无回归。
