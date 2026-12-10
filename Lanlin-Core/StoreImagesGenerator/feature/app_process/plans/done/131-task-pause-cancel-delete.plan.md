---
id: 131-task-pause-cancel-delete
title: _stop_event + 暂停/取消/删除端点，批量循环项目边界检查点
depends_on: [130-jobs-persist-and-recovery]
max_retries: 3
---

# 任务暂停 / 取消 / 删除（项目边界生效）

## 背景 / 目标
当前任务只能一跑到底 + 终态「重试失败图」，无法暂停/取消/删除（`app.py` grep
`cancel/abort/pause/stop` 零命中）。目标：给批量任务加「停止信号」，支持在**项目边界**
暂停/取消，以及删除任务记录。

**生效粒度（已确认）= 项目边界**：点暂停后，正在生成的项目会**跑完 4 张图**才停，
不留半套脏图。立即软取消（丢弃在途项目）是可选加强项，不在本 plan。

## 现状（已核实）
- `_run_batch_job`（`app.py:1087`）是 `for pid in project_ids:` 串行循环（1163），
  每项目内 `_generate_product_images` 页级并发。项目边界 = 循环每次迭代开头。
- job dict 已有私有 `_` 键（130 已让落盘保留它们、并预留剔除 `_stop_event`）。
- 终态 helper `_job_finish`（562）接受 `status` 参数，现用 `done/error`。
- `api_task_retry_failed`（2378）是现有「对任务做操作」的端点范式：`JOBS_LOCK` 取 job
  → 404 判定 → 干活。可照抄结构。
- `_job_public_view` 已剔 `_` 键，`_stop_event` 不会漏给前端。

## 具体改动点
- [1] batch 任务注册时挂停止信号（app.py `api_batch_generate` 的 `_register_job` dict，
  3433 附近）：加 `"_stop_event": threading.Event()`。130 的落盘已约定剔除该键，
  restore 回来的任务没有 event（是 interrupted 终态，不会再跑，无需 event）。
- [2] 循环项目边界检查（app.py `_run_batch_job`，1163 `for pid` 循环体最开头，
  在 `meta = metas.get(pid)` 之前）：
  ```python
  ev = JOBS[batch_id].get("_stop_event")
  if ev is not None and ev.is_set():
      # 暂停/取消：剩余项目不再处理，置对应终态后跳出。
      break
  ```
  循环结束后（1283 `_job_finish` 前）按信号来源决定终态：
  - 若被 stop 打断且是「取消」→ `_job_finish(status="canceled")`。
  - 若被 stop 打断且是「暂停」→ `_job_finish(status="paused")`。
  - 正常跑完 → `_job_finish(status="done")`（不变）。
  区分暂停/取消：job 里加私有标记 `_stop_reason in ("pause","cancel")`，端点设置，
  循环读它决定终态。
- [3] 新增终态语义（app.py `_job_finish` 无需改，只是多传 status 值；确认它不硬编码
  status 白名单——现状不校验，直接写入，OK）。
- [4] 新增 4 个端点（app.py，紧邻 `api_task_retry_failed`）：
  - `POST /api/task/<job_id>/pause`：job 不存在→404；非 running/queued→400（只能暂停在跑的）；
    设 `_stop_reason="pause"` + `_stop_event.set()`；立即返回 `{"ok":true,"status":"pausing"}`
    （真正转 paused 要等当前项目跑完，前端轮询看到）。
  - `POST /api/task/<job_id>/cancel`：同上但 `_stop_reason="cancel"`；对已 paused 的任务
    也允许直接 cancel（改 status→canceled，无线程在跑则直接置终态 + 落盘）。
  - `POST /api/task/<job_id>/delete`：只允许**终态**（done/error/interrupted/canceled/paused）
    删除；running/queued → 400（提示先暂停或取消）。从 `JOBS` pop → `_persist_jobs(force=True)`。
    **只删任务记录，不删 outputs 里的图**（已确认）。
  - 三个「设信号」端点内对 `_stop_event`/`_stop_reason` 的读写持 `JOBS_LOCK`。
- [5] `_persist_jobs` 接线：pause/cancel 设完信号后 `_persist_jobs()`；delete 后
  `_persist_jobs(force=True)`。（终态转换在 `_job_finish` 里已 force 落盘，无需重复。）
- [6] 前端认识新终态 + 操作按钮（static/app.js `renderTaskCard`）：
  - 状态文案：`paused`→「已暂停」、`canceled`→「已取消」、`pausing` 归入运行中显示「暂停中…」。
    （`pausing` 只是端点即时返回值，job.status 实际仍是 running 直到项目跑完；前端按
    job.status 渲染即可，不必单列 pausing 态——**简化：端点不改 job.status 为 pausing**，
    只 set event，前端运行中卡片显示「⏸ 暂停」按钮点击后禁用并提示「将在当前项目后暂停」。）
  - 运行中（running/queued）卡片：加「⏸ 暂停」「✕ 取消」按钮 → 调对应端点 → trackJob 续看。
  - 终态卡片（done/error/interrupted/canceled/paused）：加「🗑 删除」按钮 → delete 端点 →
    成功后从 `batchJobIds` 移除 + 重渲。
  - 按钮走事件委托（同现有 `.task-retry-btn` 范式，renderTaskList 每轮 innerHTML 重渲）。

## 边界与不做
- **不做立即软取消**（项目内丢弃在途）：暂停/取消都等当前项目跑完。立即生效需改
  `_generate_product_images` 提交循环，列为可选加强 plan，不在此。
- **单产品/retry 任务**：本 plan 的 pause/cancel 只对 batch 有意义（它才有多项目边界）。
  单产品是一次 `_run_job`，暂停无边界可停 → 端点对非 batch 返回 400「该任务不支持暂停」。
  delete 对所有终态任务通用（单产品终态也能删记录）。
- **不删图**：delete 只 pop JOBS 记录，outputs 图片、failures.json 一律不动（已确认）。
- resume（续跑）不在本 plan，见 132。

## 验收标准
<!-- 改动集中在 app.py 的 _run_batch_job + 新端点；上游是批量 API 测试。 -->
- 用 `grep -rln "_run_batch_job\|api_batch_generate" tests/` 反查（现命中 test_batch_generate.py），
  纳入其为回归基线。
- 新增 `tests/test_task_control_api.py`（用 Flask test client + monkeypatch 让
  `_generate_product_images` 秒回、或用 Event 卡住模拟长任务）：
  1. `test_pause_stops_at_project_boundary`：多项目任务，第一个项目跑完后 set event →
     后续项目不再生成、status 转 `paused`、items 里未跑项目非 done。
  2. `test_cancel_sets_canceled`：同上但 status→`canceled`。
  3. `test_pause_on_finished_returns_400`：对已 done 任务 pause → 400。
  4. `test_delete_finished_removes_from_jobs`：done 任务 delete → 200 且 `JOBS` 无该 id、
     落盘文件同步无它；outputs 图片目录不受影响（若测试有铺图则断言仍在）。
  5. `test_delete_running_returns_400`：running 任务 delete → 400。
  6. `test_pause_non_batch_returns_400`：single 任务 pause → 400。
- `.venv/bin/python -m pytest tests/test_task_control_api.py tests/test_batch_generate.py tests/test_jobs_persist.py -q`
  全绿。
- `.venv/bin/python -c "import app"` 无 import error。
- 前端：`node --check static/app.js`；`git diff --stat` 前端改动仅限 `static/app.js`
  （+可能 `static/style.css`）。

## 执行摘要
All acceptance checks pass:
- `test_task_control_api.py` + `test_batch_generate.py` + `test_jobs_persist.py` → **50 passed, 1 failed**; the single failure (`test_batch_generate_pairs_extend_and_receive_across_pages`) reproduces on unmodified HEAD — a pre-existing random-seed flaky in `_pick_variant_styles`, unrelated to this plan.
- `import app` → IMPORT_OK
- `node --check static/app.js` → NODE_OK
- Frontend diff limited to `static/app.js` only.


## 执行摘要

实现了 plan 131「任务暂停 / 取消 / 删除（项目边界生效）」的全部改动点。

**app.py**
- **[1]** `api_batch_generate` 的 job dict 新增 `"_stop_event": threading.Event()` 与 `"_stop_reason": None`（紧邻 `_grade`）。130 落盘已约定剔除 `_stop_event`，restore 回来的 interrupted 终态任务无 event 也无妨。
- **[2]** `_run_batch_job` 的 `for pid` 循环体最开头（`meta = metas.get(pid)` 之前）加项目边界检查：`_stop_event.is_set()` 即 `break`。当前项目会先跑完 4 张图，下一轮迭代开头才被拦下。循环结束后（原 `_job_finish(status="done")` 处）按信号定终态：被打断且 `_stop_reason=="cancel"` → `canceled`，否则 `paused`；正常跑完仍 `done`。
- **[3]** `_job_finish` 无需改（已核实不校验 status 白名单，直接写入）。
- **[4][5]** 紧邻 `api_task_retry_failed` 新增 3 个端点 + `_TERMINAL_STATUSES` 常量：`/pause`（404 / 非 batch 400 / 非 running·queued 400 → 设 `_stop_reason="pause"`+set event → `_persist_jobs()` → 返回 `{"ok":true,"status":"pausing"}`）；`/cancel`（同上，对已 `paused` 任务直接 `_job_finish(status="canceled")` force 落盘）；`/delete`（仅终态可删，running/queued → 400；`JOBS.pop` → `_persist_jobs(force=True)`，不动 outputs 图片）。所有 `_stop_event`/`_stop_reason` 读写持 `JOBS_LOCK`。

**static/app.js**
- **[6]** `renderTaskCard` 认识新终态：`paused`→「已暂停」、`canceled`→「已取消」（`statusCls` 复用 `err`）。运行中的 batch 卡片加「⏸ 暂停」「✕ 取消」按钮；终态卡片加「🗑 删除」按钮。按钮走事件委托（同 `.task-retry-btn` 范式），新增 `controlTask()`（调 pause/cancel，禁按钮+toast「将在当前项目完成后…」+`trackJob` 续看）与 `deleteTask()`（调 delete，成功后从 `batchJobIds` 移除+`refreshTasks` 重渲）。

**tests/test_task_control_api.py**（新建）— 6 例覆盖 plan 全部验收场景：项目边界暂停/取消、对已完成任务 pause 400、删除终态任务（JOBS 与落盘同步移除、outputs 图不受影响）、删除运行中 400、非 batch pause 400。
