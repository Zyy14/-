---
id: 01-retry-promote-to-job
title: retry 升格为正式任务，进任务中心并走统一进度 helper
depends_on: []
max_retries: 3
---

## 背景 / 目标
单页重试（`/api/retry`）当前不带 `kind`、直接手写 `JOBS[job_id][...]`，进不了任务中心，在途状态也只活在前端闭包里，刷新即丢，导致重复生成。本 plan 把 retry 升格为与 single/batch 同级的正式任务：补齐统一 schema 字段（`kind:"retry"` / `created_at` / `current` / `items` / `targets`），`_run_retry_job` 改走统一进度 helper，`/api/batch_jobs` 过滤放行 `retry`，让任务页能一致展示。

## 具体改动点
- [1] 改 `app.py` `api_retry`（约 2158 行 `_register_job` 调用）：给 job dict 补 `"kind": "retry"`、`"created_at": datetime.now().timestamp()`、`"current": None`、`"items": []`、`"finished_at": None`，并新增 `"targets": [{"product_id": product["id"], "variant": variant, "page_index": page_index, "batch_stamp": batch_stamp}]`（此时 batch_stamp 已从文件名解析或前端透传，四项齐全）。保留原有 retry/page_index/variant 等字段不动。
- [2] 改 `app.py` `_run_retry_job`（约 1152 行）：把手写的 `JOBS[job_id].update(status="running"...)` 与结尾手写终态改为经统一 helper——起始调 `_job_progress_init(job_id, total=1, items=[{"key": ..., "name": page 名, "status": "running", "total": 1, "done": 0, "ok_count": 0, "fail_count": 0}])`，可选 `_job_set_current`；产出结果后调 `_job_on_result` / `_job_set_item_status`，收尾用 `_job_finish(job_id, status="done"|"error", error=...)`。保持 `results.append(res)` 供画廊读取、`_sync_result_to_failures_store` 调用不变。item 的 `key` 用与 single 一致的规则（如 `f"p{page_index}_v{variant}"`）。
- [3] 改 `app.py` `api_batch_jobs`（约 3148 行）：过滤条件 `j.get("kind") in ("batch", "single")` 扩成 `("batch", "single", "retry")`，让 retry 任务进任务中心列表并计入 running 徽标。
- [4] 自检 targets 随公开视图透出：`_job_public_view` 只剔除 `_` 前缀键，`targets` 无前缀，确认 `/api/job/<id>` 与 `/api/batch_jobs` 返回体含 `targets`（可在验收测试里断言）。

## 验收标准
<!-- retry 端点 + 任务中心过滤，映射到 recompose/batch 相关 API 测试 + grep 反查引用 _run_retry_job / batch_jobs 的测试 -->
- `.venv/bin/python -m pytest tests/test_recompose.py tests/test_batch_generate.py` 全绿（这两个直接引用 retry/targets/batch_jobs 相关逻辑）
- 手工/新增断言验证：提交 `/api/retry` 后 `GET /api/batch_jobs` 的 jobs 列表含该任务（`kind=="retry"`），且其 `targets` 为含 `product_id/variant/page_index/batch_stamp` 四键的单元素列表
- `GET /api/job/<retry_job_id>` 返回体含 `kind`、`created_at`、`targets`、`items`，且任务终态后 `status` 为 `done`/`error`、`current` 为 `null`
- 无回归：retry 生成的图仍原位替换（同 batch_stamp），`results` 仍含该张结果供画廊渲染

## 执行摘要
全部改动点已实现并通过验收。

## 执行摘要

把单页重试 `/api/retry` 从「手写 JOBS 字典的临时小任务」升格为与 single/batch 同级的正式任务，改了 2 个文件（+1 测试）：

- **`app.py` · `api_retry`**：`_register_job` 补齐统一 schema（`kind:"retry"`、`created_at`、`current:None`、`items:[]`、`finished_at:None`）+ `targets`（单元素、`product_id/variant/page_index/batch_stamp` 四键齐全）。
- **`app.py` · `_run_retry_job`**：手写终态全改走统一 helper（`_job_progress_init`/`_job_set_current`/`_job_on_result`/`_job_set_item_status`/`_job_finish`），子项 key 用 `p{page}_v{variant}`；`results.append` 与失败库同步不变。
- **`app.py` · `api_batch_jobs`**：过滤放行 `retry`，进任务中心并计入 running 徽标。
- **`tests/test_batch_generate.py`**：新增端到端断言，验证 retry 任务进中心、`targets` 透出、终态字段齐全。

验收：`pytest tests/test_recompose.py tests/test_batch_generate.py` → **62 passed**，无回归。
