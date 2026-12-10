---
id: 130-jobs-persist-and-recovery
title: JOBS 落盘 jobs.json（节流写），启动重灌、running→interrupted
depends_on: []
max_retries: 3
---

# 任务系统本地持久化 + 启动恢复

## 背景 / 目标
当前任务系统是纯内存字典 `JOBS`（`app.py:465`），进程一重启/崩溃，所有任务记录归零；
前端 `localStorage` 只存 id 数组，重启后端后这些 id 在 `JOBS` 里查不到，任务中心就空了。
目标：把 `JOBS` 落盘到单文件，启动时重灌；把加载进来仍是 `running/queued` 的任务改判为
新终态 `interrupted`（它们的线程已随进程消失，不会自己恢复），供后续 plan 132 手动续跑。

**本 plan 只做「持久化 + 恢复 + interrupted 标记」，不做暂停/续跑/删除**（那是 131/132）。

## 现状（已核实）
- `JOBS: dict[str, dict]` + `JOBS_LOCK`（`app.py:465-466`），`_MAX_JOBS=200`，
  `_register_job`（471）超限按 `finished_at` 淘汰最旧 done/error。
- 所有写入都走这几个 helper（唯一写入口，持锁）：`_job_progress_init`(500)、
  `_job_set_current`(513)、`_job_on_result`(521)、`_job_set_item_status`(547)、
  `_job_finish`(562)；另加 `_run_batch_job` 内两处直接持锁改 `total`/`targets`
  （1182-1189、1231-1234）。
- `_job_public_view`(575) 剔除 `_` 前缀私有键。私有键含续跑必需的生成参数
  `_variants/_model/_color_family/_text_style/_font_id/_model_spec/_model_backend/_frame_style/_grade`
  （见 `api_batch_generate` 的 `_register_job`，3433-3462）。
- 状态取值现有 `queued/running/done/error`（`renderTaskCard` app.js:4463-4467 据此显示）。
- `config.OUTPUT_DIR` 是已有的输出根目录（`app.py:88` 等大量引用）。
- 启动唯一守卫点 `app.py:4217` `if os.environ.get("WERKZEUG_RUN_MAIN")=="true":`
  （debug reloader 双进程，只在干活进程跑一次性启动逻辑）。

## 具体改动点
- [1] 新增落盘路径常量 + 原子写 helper（app.py，紧邻 `_MAX_JOBS` 定义后）：
  - `_JOBS_STORE = config.OUTPUT_DIR / "jobs" / "jobs.json"`（目录随写创建）。
  - `def _persist_jobs_now()`：持 `JOBS_LOCK` 快照 → 只保留可 JSON 化的键
    （**含 `_` 私有生成参数**，但剔除不可序列化的运行时对象，本 plan 暂无此类；
    统一用 `{k:v for k,v in job.items() if k != "_stop_event"}` 预留 131 的 event 键）→
    写临时文件 `jobs.json.tmp` 再 `os.replace` 原子替换。异常吞掉并 `logger.warning`
    （落盘失败绝不影响生成主流程）。
- [2] 节流写入 `_persist_jobs()`（app.py）：脏标记 + 时间窗，避免 `_job_on_result`
  每张图都写盘：
  - 模块级 `_jobs_dirty=False`、`_jobs_last_persist=0.0`、`_PERSIST_MIN_INTERVAL=2.0`（秒）。
  - `_persist_jobs(force=False)`：置脏；`force` 或距上次 ≥ 间隔则真正 `_persist_jobs_now()`
    并更新时间戳、清脏。**不新起线程**（简单、无需后台 flush 线程；进程正常退出前的
    终态写由 force 保证）。
- [3] 在所有写入口末尾接线（app.py）：
  - `_register_job` 末尾 → `_persist_jobs(force=True)`（新任务立即落盘）。
  - `_job_finish` 末尾 → `_persist_jobs(force=True)`（终态强制落盘，最关键）。
  - `_job_progress_init` / `_job_set_current` / `_job_set_item_status` 末尾 →
    `_persist_jobs()`（节流）。
  - `_job_on_result` 末尾 → `_persist_jobs()`（节流，高频靠时间窗兜住）。
  - `_run_batch_job` 内两处直接改 `total`/`targets` 后 → 各加 `_persist_jobs()`。
  - 注意：这些 helper 内部已持 `JOBS_LOCK`，而 `_persist_jobs_now` 也要拿锁 →
    **`_persist_jobs*` 必须在 `with JOBS_LOCK` 块之外调用**，或改用 `RLock`。
    选前者（改动小）：把 `_persist_jobs()` 调用放到 `with` 块结束后的函数末尾。
- [4] 启动恢复 `_restore_jobs()`（app.py，模块加载期定义，在 `if __name__` 守卫块里调用）：
  - 读 `_JOBS_STORE`（缺失/解析失败 → warning + 跳过，视作空历史）。
  - 逐条灌回 `JOBS`；`status in ("queued","running")` 的改成 `"interrupted"`、
    补 `finished_at`（无则 now）、`current=None`。
  - 灌回后按 `_MAX_JOBS` 裁剪（复用 `_register_job` 的淘汰口径，或内联同款）。
  - 恢复不写盘（避免刚读又写）；只在有任务被改判 interrupted 时 `_persist_jobs(force=True)`
    落一次，让文件与内存一致。
- [5] 接线启动调用（app.py:4217 守卫块内，`start_scheduler` 之前加一行）：
  `_restore_jobs()`。**必须在 `WERKZEUG_RUN_MAIN=="true"` 守卫内**，避免 reloader
  监督进程重复加载/覆盖（与现有调度器同款守卫，理由见该处注释）。
- [6] 前端认识 `interrupted` 终态（static/app.js `renderTaskCard` ~4463）：
  - `running` 判定不含 interrupted（它是终态）。
  - 状态文案：`interrupted` → 「已中断」；`statusCls` 用 `err`（黄/红即可，复用 err 样式）。
  - 本 plan 前端只加「显示」，续跑按钮留给 132。

## 边界与不做
- **不改 `_job_public_view`**：它仍只给前端剔 `_` 键；落盘走独立的 `_persist_jobs_now`
  快照（要留 `_` 私有参数给续跑）。两者用途不同，不复用。
- **不做后台 flush 线程**：节流用「下次写入时检查时间窗」的被动模式即可；终态 force
  写保证关键节点不丢。进程被 `kill -9` 时最后 ≤2s 的进度可能丢，可接受（届时该任务
  本就会被判 interrupted）。
- **不动 `_stop_event`**：131 才引入；本 plan 落盘时预留「剔除 `_stop_event` 键」即可。
- 不做自动续跑（用户已确认：标记 interrupted + 手动续跑，续跑逻辑在 132）。

## 验收标准
<!-- 改动集中在 app.py 的 JOBS 持久化 helper + 启动恢复；无对应旧测试，新建单元测试。 -->
- 新增 `tests/test_jobs_persist.py`（可脱离 Flask，直接测函数；用 tmp_path monkeypatch
  `app._JOBS_STORE`）：
  1. `test_persist_and_restore_roundtrip`：注册若干 done/running 任务 → `_persist_jobs_now`
     → 清空 `JOBS` → `_restore_jobs` → done 原样回来、running 变 interrupted。
  2. `test_persist_keeps_private_params`：batch 任务的 `_variants/_model` 等私有键落盘后
     能被 restore 读回（续跑要用）。
  3. `test_persist_throttle`：连续多次 `_persist_jobs()`（force=False）在时间窗内只真正
     写盘一次（monkeypatch time 或断言写次数）。
  4. `test_restore_missing_file`：文件不存在 → 不抛、`JOBS` 保持空。
  5. `test_restore_respects_max_jobs`：灌回超过 `_MAX_JOBS` 条 → 裁剪到上限。
- `.venv/bin/python -m pytest tests/test_jobs_persist.py tests/test_batch_generate.py -q`
  全绿（后者是直接调用 `_job_*`/`_run_batch_job` 的上游，验证接线未破坏批量进度）。
- `.venv/bin/python -c "import app"` 无 import error。

## 执行摘要
All 7 new persistence tests pass. Let me output the step markers and summary.


## 执行摘要

实现了 plan 130「任务系统本地持久化 + 启动恢复」的全部改动点：

**app.py**
- 新增 `import time`。
- 紧邻 `_MAX_JOBS` 后新增：`_JOBS_STORE = config.OUTPUT_DIR/"jobs"/"jobs.json"`、节流状态变量、`_persist_jobs_now()`（持锁快照→剔除 `_stop_event`→写 `.json.tmp` 再 `os.replace` 原子替换，异常吞掉 warning）、`_persist_jobs(force)`（脏标记+2s 时间窗被动节流，不起后台线程）、`_restore_jobs()`（读盘缺失/解析失败即跳过；`queued/running`→`interrupted` 并补 `finished_at`、清 `current`；按 `_MAX_JOBS` 裁剪；仅改判时 force 落盘一次）。
- 所有写入口接线（均在 `with JOBS_LOCK` 块**之外**调用）：`_register_job`/`_job_finish` 末尾 `_persist_jobs(force=True)`；`_job_progress_init`/`_job_set_current`/`_job_set_item_status`/`_job_on_result` 末尾节流 `_persist_jobs()`；`_run_batch_job` 内两处直接改 `total`/`targets` 后各加节流 `_persist_jobs()`。
- 启动守卫块（`WERKZEUG_RUN_MAIN=="true"`）内、`start_scheduler` 之前加 `_restore_jobs()`。

**static/app.js** — `renderTaskCard` 认识终态 `interrupted`：不计入 running、文案「已中断」、`statusCls` 复用 `err`。

**tests/test_jobs_persist.py**（新建）— 覆盖 roundtrip、私有参数保留、`_stop_event` 剔除、节流只写一次、缺文件、坏 JSON、`_MAX_JOBS` 裁剪。

验收结果（`.venv/bin/python` 3.13）：
- `pytest tests/test_jobs_persist.py` → **7 passed**。
- `pytest tests/test_batch_generate.py` → 44 passed，1 failed（`test_batch_generate_pairs_extend_and_receive_across_pages`）。已 `git stash` 验证该失败在**未改动的 HEAD 上同样复现**（`_pick_variant_styles` 随机布局选择的既有 flaky 问题），与本次持久化接线无关。
- `.venv/bin/python -c "import app"` → IMPORT_OK。
- `node --check static/app.js` → NODE_OK。
