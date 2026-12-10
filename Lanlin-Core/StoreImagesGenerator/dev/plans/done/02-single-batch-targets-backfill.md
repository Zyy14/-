---
id: 02-single-batch-targets-backfill
title: single/batch 提交铺 targets，running 生成 stamp 后回填
depends_on: []
max_retries: 3
---

## 背景 / 目标
前端结果卡防重复依赖「任务携带目标图位 targets」。single/batch 提交瞬间还没有 batch_stamp（要等后台线程 running 才生成），故提交时先按 `page_indexes × variants` 铺出 targets、`batch_stamp=null`，等线程生成 stamp 后持 `JOBS_LOCK` 回填。前端靠 job_id 归组显示「整套在途」占位。本 plan 只动后端 targets 铺设与回填，不改生成路径本身。

## 具体改动点
- [1] 改 `app.py` `api_generate`（约 2008 行 `_register_job`）：在 job dict 里新增 `"targets"`，按 `page_indexes × variants` 铺出 `[{"product_id": product["id"], "variant": v, "page_index": pidx, "batch_stamp": None} for v in 1..variants for pidx in page_indexes]`（variant 用 1-based 与画廊一致）。
- [2] 改 `app.py` `_run_job`（约 873 行）：线程内生成 `batch_stamp` 后，持 `JOBS_LOCK` 把该 stamp 回填进 `job["targets"]` 里所有 `batch_stamp is None` 的项（single 任务一次提交共用同一 batch_stamp）。回填点选在 stamp 确定、生成开始前后均可，但必须在 `_job_finish` 之前。
- [3] 改 `app.py` `api_batch_generate`（约 3095 行 `_register_job`）：新增 `"targets": []`，提交时对每个 `project_ids` 里可加载的项目按 `pages × variants` 铺 targets（`batch_stamp=None`），并记录每项 target 归属哪个 pid，供线程按 pid 回填。若某 pid 的页数在提交时未知，可只铺 `{product_id, variant, page_index:None?}` —— 优先按 `_load_project` 预扫描已能拿到 pages 的项目铺全 page_index。
- [4] 改 `app.py` `_run_batch_job`（约 985 行）：每个项目在线程内生成该项目的 `batch_stamp` 后，持 `JOBS_LOCK` 把 stamp 回填进 `job["targets"]` 中属于该 pid 且 `batch_stamp is None` 的项。
- [5] 自检并发安全：targets 回填与读取都在 `JOBS_LOCK` 下进行；确认 `_job_public_view` 透出 `targets`（无 `_` 前缀）。

## 验收标准
<!-- single/batch 生成端点 + 其线程，映射到 batch_generate 测试 + generate_single_page 测试 -->
- `.venv/bin/python -m pytest tests/test_batch_generate.py tests/test_generate_single_page_plan.py` 全绿
- 新增/手工断言：`POST /api/generate` 后 `GET /api/job/<id>` 的 `targets` 长度 == `len(page_indexes) * variants`，提交瞬间各项 `batch_stamp` 为 `null`
- 任务转入 running/完成后，`targets` 各项 `batch_stamp` 被回填为真实 stamp（非 null），且与实际输出文件名里的 stamp 一致
- `POST /api/batch_generate` 后 `targets` 覆盖所选可加载项目的 `pages × variants`，各项带正确 `product_id`
- 无回归：生成的图数量、文件名编码不变

## 执行摘要
验收全绿。总结如下。

## 执行摘要

按 plan「具体改动点」全部落地，改 2 个文件（app.py + 测试）：

**`app.py` · `api_generate`（步骤1）**：single 任务 dict 新增 `"targets"`，提交瞬间按 `page_indexes × variants` 铺出 `{product_id, variant(1-based), page_index, batch_stamp:None}`，与画廊 variant 编号一致。

**`app.py` · `_run_job`（步骤2）**：线程内生成 `batch_stamp` 后，复用已有的 `JOBS_LOCK` 块，把 `targets` 里所有 `batch_stamp is None` 的项回填为真实 stamp（single 一次提交共用同一 stamp），回填点在 `_job_finish` 之前。

**`app.py` · `api_batch_generate`（步骤3）**：预扫描 `_load_project` 循环里，对每个可加载项目按 `pages × variants` 铺 targets（记 `product_id`、`batch_stamp:None`）；job dict 新增 `"targets"`。不可加载的 pid 不铺（自然跳过）。

**`app.py` · `_run_batch_job`（步骤4）**：每个项目生成 `batch_stamp` 后，持 `JOBS_LOCK` 把 `targets` 中「属于该 pid 且 `batch_stamp is None`」的项回填为该项目 stamp。

**并发安全（步骤5）**：两处回填都在 `JOBS_LOCK` 下；读取路径 `api_job` 序列化时也持锁；`targets` 无 `_` 前缀，`_job_public_view` 与 `api_batch_jobs` 均正常透出，无需额外放行。

**测试**：新增 `test_single_generate_targets_backfill`、`test_batch_generate_targets_cover_projects`，验证提交瞬间 targets 长度/stamp 为 null、终态回填为真实 stamp 且与产出文件名一致、批量 targets 覆盖各项目并带正确 product_id。

**验收结果**：`.venv/bin/python -m pytest tests/test_batch_generate.py tests/test_generate_single_page_plan.py` → **26 passed**，无回归。
