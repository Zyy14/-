---
id: 132-task-resume-and-skip-item
title: resume 从剩余项目续跑 + _skip_pids 跳过指定项目
depends_on: [131-task-pause-cancel-delete]
max_retries: 3
---

# 任务续跑 + 项目级跳过

## 背景 / 目标
130 让被中断任务标 `interrupted`、131 让任务可 `paused`。本 plan 补上「续跑」：
从 `paused`/`interrupted` 任务的剩余项目（items 里非 done 的 pid）重新起线程续跑；
并支持「跳过指定项目」——把某 pid 排除出后续生成。这样用户能对**以项目为单位的小任务**
做操作，而不是只能整批重来。

## 现状（已核实）
- 131 后：batch 任务 job dict 有 `items`（每项目一条，`key=pid`、`status`）、`_stop_event`、
  `_stop_reason`，以及续跑必需的 `_` 私有生成参数（130 已确保落盘/恢复保留）。
- `_run_batch_job`（`app.py:1087`）从 `job["project_ids"]` + `job["_*"]` 参数干活；
  循环开头已有项目边界 stop 检查（131 加）。
- interrupted 任务是 130 恢复来的，**没有 `_stop_event`**（进程重启后线程没了）。
- `targets` 铺的是全 pid × pages × variants 的图位占位（前端在途显示用）。

## 具体改动点
- [1] 循环支持「跳过已完成 + 显式跳过」项目（app.py `_run_batch_job` 循环体开头，
  131 的 stop 检查之后）：
  ```python
  it = _find_item(JOBS[batch_id], pid)   # items 里该 pid 的子项
  if it and it.get("status") == "done":
      continue                            # 续跑：已完成项目不重做
  skip = JOBS[batch_id].get("_skip_pids") or set()
  if pid in skip:
      _job_set_item_status(batch_id, pid, "skipped")
      # 从 total 扣该项目图数、清其 targets（同现有 _incomplete_pages 跳过分支 1182-1189）
      continue
  ```
  （复用 128 已建立的「跳过时扣 total + 清 targets」持锁模式。）
- [2] 新增 `skipped` 子项状态语义：`items[].status` 增加 `"skipped"`；前端行渲染
  （app.js `renderTaskCard` items 循环 ~4487）显示「⏭ 已跳过」灰字，不计入失败。
- [3] resume 端点 `POST /api/task/<job_id>/resume`（app.py，紧邻 131 的端点）：
  - 只允许 `paused`/`interrupted` 状态；其它 → 400。
  - 重置 job：`status="queued"`、清 `_stop_event`（新建一个 Event，未 set）、
    清 `_stop_reason`、`finished_at=None`、`current=None`。已 done 的 items 保持 done，
    其余（含 error/skipped）视需要——**默认只续跑从未完成过的项目**：done→跳过、
    其余→重跑本 pid（error 项目也会被续跑重试，符合「续跑」直觉）。
  - **interrupted 任务缺 `_` 私有参数怎么办**：130 已保证私有参数落盘/恢复，故 restore 回来
    的 interrupted 任务仍带 `_variants/_model/...`，可直接续跑。若某历史任务确实缺参数
    （老版本落盘）→ 400「任务参数缺失，无法续跑」。
  - 起新 `threading.Thread(target=_run_batch_job, args=(job_id,), daemon=True)`；
    `_run_batch_job` 靠 [1] 的 done 跳过逻辑天然只跑剩余项目，**无需改造它的入参**。
  - `_persist_jobs(force=True)` 落盘新状态。
- [4] skip_item 端点 `POST /api/task/<job_id>/skip_item`（body: `{"pid": "..."}`）：
  - 把 pid 加入 job 的 `_skip_pids`（持 `JOBS_LOCK`，无则建 set）。
  - 若该 pid 已 done → 400「已完成，无法跳过」；若正在跑（== current.id）→ 200 但提示
    「将在当前项目完成后生效」（项目边界语义，不硬杀）；未跑 → 200 立即生效（循环到它时跳）。
  - `_persist_jobs()`。`_skip_pids` 是 set，落盘需转 list（130 的 `_persist_jobs_now`
    快照里对 set 值做 `list()` 兼容；补一条：私有键里凡 set 一律转 list 落盘，restore 转回 set）。
- [5] 前端接线（static/app.js）：
  - 终态任务卡（paused/interrupted，且有未完成项目）：加「▶ 续跑」按钮 → resume 端点 →
    trackJob 续看。
  - 运行中/暂停任务的 items 行：每个非 done 项目行加「⏭ 跳过」小按钮 → skip_item 端点。
  - 事件委托同 131 范式。

## 边界与不做
- **续跑不精确到图**：以「项目」为最小续跑单元（done 项目整个跳过，未 done 项目整个重跑
  其 4 张图）。因 `generate_single` 无中间态，做不到「从被杀那张图接着跑」（已在方案阶段说明）。
- **skip 生效点 = 项目边界**：正在跑的项目不硬停（同 131 暂停语义）。
- interrupted 任务的 targets：130 恢复时保留原 targets；续跑时 [1] 对 done 项目 continue
  不会重铺，前端在途占位靠 computeBusySlots 依 running 过滤，自然收敛。
- 不做「续跑时改参数」（换模型/换级别）：续跑严格复用原任务私有参数。要改参数请另发新任务。

## 验收标准
<!-- 改动集中在 app.py _run_batch_job + resume/skip_item 端点；上游为批量 API 测试。 -->
- 复用并扩展 `tests/test_task_control_api.py`（131 建）：
  1. `test_resume_skips_done_projects`：3 项目任务，item1 已 done → resume 后只对 item2/3
     调用 `_generate_product_images`，item1 不重生成，最终 status→done。
  2. `test_resume_interrupted`：130 恢复出的 interrupted 任务（带私有参数）→ resume 成功续跑。
  3. `test_resume_wrong_status_400`：running 任务 resume → 400。
  4. `test_skip_item_before_run`：未跑项目 skip_item → 循环到它时 status→skipped、
     `generate_single` 未对它调用、job.total 扣减到进度可满。
  5. `test_skip_done_item_400`：已 done 项目 skip_item → 400。
  6. `test_skip_pids_persist_roundtrip`：`_skip_pids`(set) 落盘为 list、restore 回 set。
- `.venv/bin/python -m pytest tests/test_task_control_api.py tests/test_jobs_persist.py tests/test_batch_generate.py -q`
  全绿。
- `.venv/bin/python -c "import app"` 无 import error。
- 前端：`node --check static/app.js`；`git diff --stat` 前端仅限 `static/app.js`(+`style.css`)。

## 执行摘要
All steps implemented and verified.


执行摘要：实现了 plan 132「任务续跑 + 项目级跳过」的全部改动点。

- **app.py**:新增 `_find_item` helper;`_run_batch_job` 循环加「已 done 项目跳过 + `_skip_pids` 显式跳过(扣 total/清 targets)」;item 预构建保留已完成子项并把 `done` 补回避免进度倒退;新增 `resume`(paused/interrupted→重起线程只跑剩余项目)与 `skip_item`(项目边界跳过)两个端点;`_persist_jobs_now`/`_restore_jobs` 支持私有 set 键(`_skip_pids`) 的 list↔set 往返。
- **static/app.js**:item 行支持 `skipped` 态、非终态项目行加「⏭ 跳过」按钮、终态卡加「▶ 续跑」按钮,新增 `resumeTask`/`skipItem`,走事件委托。
- **static/style.css**:补 `.batch-proj.skip`/`.task-skip-btn`/`.task-resume-btn` 样式。
- **tests**:`test_task_control_api.py` 扩展 6 例。

验收:`test_task_control_api.py` 12 passed;三文件合跑 56 passed / 1 failed(唯一失败为 `_pick_variant_styles` 随机种子既有 flaky,已 `git stash` 证实在未改动 HEAD 上同样复现,与本 plan 无关);`import app` OK;`node --check static/app.js` OK;前端 diff 仅限 `static/app.js` + `static/style.css`。
