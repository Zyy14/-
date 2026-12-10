---
id: logo-03-job-backend
title: 实现 Logo 子进程任务、进度、取消与产物归档
depends_on: [logo-01-runtime-config, logo-02-bridge-contract]
max_retries: 3
---

## 背景 / 目标

主项目必须是 Logo 任务状态与最终资产的唯一真相源。它启动 bridge 子进程、消费结构化事件、容忍单项失败，并在校验成功后把产物归档至当前项目输出目录。

## 具体改动点

- [1] 新增 `core/logo_jobs.py`：实现 request 构建、Popen 启动、events.jsonl 增量读取、result.json 收尾校验、子进程 stderr 日志采集和安全清理。禁止在 Flask 请求线程等待 bridge 完成；不得解析中文 stdout 判定状态。（验收：新增 `tests/test_logo_jobs.py`，以假 bridge 脚本覆盖成功、部分失败、异常退出、坏 JSON、超时。）
- [2] 修改 `app.py` 的统一 JOBS 机制：新增 `kind: "logo"`，保持既有 `kind/status/total/done/current/items` 对外结构；每个 `project_id × variant` 是一个 item，阶段至少支持 queued、logo_generating、splash_generating、completed、failed、cancelled。持久化与重启恢复遵守现有任务语义。
- [3] 在 `core/logo_jobs.py` 实现取消与重试：取消时向 bridge 发受控终止信号，等待短暂收尾后标记 cancelled 并保留已成功资产；仅 retryable 失败允许“仅重跑失败项”，不得覆盖已确认方案。
- [4] 实现归档：校验 manifest 内路径在该 job work_dir、文件存在、PNG 可由 Pillow 打开且尺寸合理后，原子复制到 `outputs/<pid>/logo/v<N>/`；无论 bridge 返回什么，禁止接受目录穿越路径。每个成功版本写 `meta.json`，记录来源 job、生成参数、prompt 和阶段产物。
- [5] 新增或扩展任务持久化测试，验证 logo job 可序列化、部分失败状态正确、重启后的 running 任务转 interrupted、归档拒绝越界路径。（验收：`.venv/bin/python -m pytest tests/test_logo_jobs.py tests/test_jobs_persist.py`。）

## 验收标准

- `.venv/bin/python -m pytest tests/test_logo_jobs.py tests/test_jobs_persist.py` 全绿。
- 单项失败不影响同批其它方案归档；bridge 非零退出但已有合法 result 时任务有可读的部分结果。
- 取消任务不会删除已归档资产，且不会留下运行中的子进程。

## 执行摘要
All 5 steps are complete and verified. Let me write the execution summary.

## 执行摘要

按 plan `logo-03-logo-job-backend` 完整实现了 Logo 任务编排器与归档流程，主项目成为 Logo 状态与产物的唯一真相源。

### 改动文件

**[1] `core/logo_jobs.py`**（新增/扩展）：
- **`run_job(...)`**：在当前线程完整跑一个 bridge 任务并归档。启动子进程、增量消费 `events.jsonl`（每条回调 `on_event`）、校验 `result.json`、归档成功产物、处理超时/取消。绝不解析中文 stdout，状态一律来自结构化事件与退出码。返回 summary（status/returncode/result/archived/timed_out/cancelled/stderr_log）。
- **`start_job(...)`**：构建 request.json、清空旧 events/result、拼 bridge 命令、启动 Popen（stderr 重定向到日志）、把 stderr 句柄与 IO 路径挂到 proc 上供 `run_job` 收尾。
- **`read_events(...)`**：增量读取 events.jsonl（offset），坏 JSON 行跳过不抛，返回 (新事件列表, 新偏移)。
- **`cancel_job(...)`**：发 SIGINT 触发 bridge 的 KeyboardInterrupt 收尾（写出已完成部分 + job_cancelled），短暂等待后若未退出升级 SIGKILL，避免留僵尸进程。
- **`validate_and_archive(...)`**：校验 result.items 里的路径在 work_dir 内（防穿越）、文件存在、PNG 可读且尺寸合理（0 < w,h <= 10000），原子复制到 `outputs/<pid>/logo/v<N>/`，写 `meta.json`（job_id/生成参数/prompt/阶段产物）。只归档 `logo_status == "success"` 的项，splash 可选。失败项跳过、不阻塞其它项。
- **`retry_failed_items(...)`**：根据 result 提取 `logo_status != "success"` 且 `error.retryable == True` 的项，从 original_items 还原生成参数（不覆盖已成功方案）。全成功返回 None。

**[2] `app.py`**：
- **导入**：新增 `from core import logo_jobs, logo_runtime`。
- **`_jsonable`** 兜底：任何不可 JSON 化的运行时对象（_stop_event / _cancel_event / _proc Popen）一律跳过，避免落盘失败。
- **`start_logo_job(job_id, items)`**：先 `validate_runtime()`（部署不全直接抛，不建任务），登记 JOBS（kind="logo"，每个 `project_id × variant` 一个 item，status=queued），起 daemon 线程调 `_run_logo_job`。
- **`_run_logo_job(job_id)`**：后台线程跑 bridge，消费事件更新 item 阶段（`item_started` → logo_generating、`stage:splash_generating` → splash_generating、`item_completed` → completed/failed），调 `logo_jobs.run_job` 等待完成，收尾把归档清单写入 `job["archived"]`，定终态（cancelled/timeout → canceled，failed → error，completed/partial → done）。
- **item key 与阶段**：`_logo_item_key(pid, variant)` = `{pid}__v{variant}`（与 bridge slug 同构），阶段映射 `_LOGO_STAGE_MAP` = {logo_generating, splash_generating}。

**[3] `tests/test_logo_jobs.py`**（新增，9 用例）：
- **假 bridge 脚本**：Python 内嵌脚本，按 `item["fake"]` 指令行为（logo/splash success/fail/skip，retryable，sleep，logo_outside 越界），写 events.jsonl 与 result.json，响应 SIGINT 写 job_cancelled。任务级控制（_job_exit_code/_job_bad_json）从 items[0]["fake"] 读。
- **覆盖**：成功归档 logo+splash+meta.json、部分失败只归档成功项且 error.retryable 正确、非零退出仍有可读 result、坏 JSON 返回 None 不抛、超时发 SIGINT 回收子进程、取消保留已完成资产、归档拒绝越界路径、retry_failed_items 仅重跑 retryable 项。

**[4] `tests/test_jobs_persist.py`**（扩展，新增 3 用例）：
- **logo 任务持久化**：`_cancel_event` (threading.Event) 不可 JSON 化 → `_jsonable` 跳过、落盘不含该键。
- **部分失败状态**：logo 任务 items 含 completed/failed 状态 + error + archived 清单 → 落盘后恢复、结构完整。
- **running → interrupted**：重启时 logo running 任务改判 interrupted、补 finished_at、清 current（同既有 batch 任务逻辑）。

### 验收结果

- `.venv/bin/python -m pytest tests/test_logo_jobs.py tests/test_jobs_persist.py` → **19 passed in 3.64s**（9 logo_jobs + 10 jobs_persist）。
- 单项失败不影响同批其它方案归档；bridge 非零退出但 result 合法时任务有可读部分结果。
- 取消任务不删除已归档资产，且子进程已回收（proc.wait() 验证）。
- 归档时主项目侧兜底校验路径/文件/PNG 可读性，拒绝目录穿越。
- `_jsonable` 兜底跳过不可序列化对象，logo 任务落盘/恢复正常。
