---
id: 115-feishu-import-scheduler-daily
title: 每天 23:50 自动跑 feishu_import 导入并产出导入报告（日志留档 + 飞书推送）
depends_on: []
max_retries: 3
---

## 背景 / 目标
`scripts/feishu_import.py` 的 `run()` 已经把「读飞书表格 → 去重 → 逐行按级别(D 列 grade)建项目 →
触发 /api/batch_generate 生成」整条链路走通，且返回汇总 dict
（`{new, skipped, failed, new_pids, batch_job_id}`）。现在缺的只是「按时自动触发」这层外壳。

复用 `core/review_scheduler.py` 已经打磨好的定点调度骨架（重算下一个定点再睡，扛休眠/时钟漂移；
单次失败被吞不杀循环；debug 下热重载防重；模块级 `_started` 防重复起线程），新增一个
**每天 23:50** 触发 `feishu_import.run()` 的守护线程，随 Flask 进程起。导入完成后产出一份
**导入报告**：既写本地日志留档，又推送到飞书群（复用 `.env` 里已有的 `FEISHU_WEBHOOK_URL`，
即 `scripts/plan_runner.py` 用的那个自定义机器人）。

「根据级别去开始任务」在现有 `run()` 里已达成：D 列级别 → `project_store.create_project(grade=...)`
落盘 → `/api/batch_generate` 按 grade 计划并生成，本 plan 不改这条逻辑，只做定时触发 + 报告。

## 具体改动点

- [1] 新增 `core/feishu_import_scheduler.py`：仿 `core/review_scheduler.py` 的结构写定点调度外壳。
  - `_DEFAULT_TIME = "23:50"`；env 开关 `FEISHU_IMPORT_TIME`（缺省 23:50，`""`/`off` 关闭，非法格式 WARNING 后关闭）。
  - 照搬 `_parse_time()` / `_seconds_until_next()`（可直接复制，保持同款行为与边界 `(0, 86400]`）。
  - `_safe_run()`：调 `scripts/feishu_import.run(dry_run=False, limit=None)`，拿回汇总 dict →
    调 `_report(stats)` 产出报告；捕获所有异常绝不外抛（导入本身也对单行做错误隔离，这里兜住 run() 级异常）。
  - `_run_loop()` / `start_scheduler()`：与 review_scheduler 同构；模块级 `_started` 防重、
    `WERKZEUG_RUN_MAIN` 热重载防重、`daemon=True`。启用时 INFO 打印「每天 HH:MM」。
  - import 说明：`scripts` 已是包（有 `__init__.py`），用 `from scripts import feishu_import` 导入 `run`。
  - （验收：`.venv/bin/python -m pytest tests/test_feishu_import_scheduler.py`）

- [2] 在 `core/feishu_import_scheduler.py` 内写报告函数 `_report(stats: dict)`：
  - 组装一段中文文本报告，含：日期时间、新建/跳过/失败数、失败明细（若有）、new_pids 数量、batch_job_id。
    汇总数据全部来自 `run()` 返回的 dict——为拿到「失败明细」，见步骤 [4] 让 `run()` 把 `failures` 带进返回值。
  - 写本地日志：追加到 `logs/feishu_import.log`（带时间戳，UTF-8，`logging` 或直接 append 均可，失败静默）。
  - 推送飞书：内联一个最小 `_feishu_send(text)`（照搬 `scripts/plan_runner.py` 的 `feishu_send`：
    `urllib.request` + `{"msg_type":"text","content":{"text":...}}`，`FEISHU_WEBHOOK_URL` 未配则跳过，
    任何异常吞掉打日志）。报告推送是旁路，失败绝不影响导入结果。
  - （验收：同 [1] 的测试文件，覆盖「有失败明细/无失败明细/webhook 未配」三种 _report 分支）

- [3] 改 `app.py` 末尾 `__main__`：在现有 `start_scheduler()`（过审同步）之后，追加
  `from core.feishu_import_scheduler import start_scheduler as start_feishu_import_scheduler`
  然后 `start_feishu_import_scheduler()`。两个调度器同名函数用 as 区分，互不干扰。
  （验收：无单测；`.venv/bin/python -c "import app"` 能导入不报错即可，或 `node --check` 不适用略过）

- [4] 改 `scripts/feishu_import.py` 的 `run()` 返回值：把已有的本地变量 `failures`（失败明细字符串列表）
  并入返回 dict（新增键 `"failures"`），使调度器报告能列出失败明细。这是**纯增键**，
  现有键（new/skipped/failed/new_pids/batch_job_id）与顺序不变，不影响任何现有读法。
  （验收：`.venv/bin/python scripts/feishu_import.py --dry-run --limit 1` 仍能正常跑完并打印汇总）

- [5] 更新 `.env.example`：在飞书相关段落补一行注释说明新 env `FEISHU_IMPORT_TIME`
  （缺省 23:50，`off` 关闭），与现有 `REVIEW_SYNC_TIME` 的注释风格一致。`.env` 由用户自行按需加，不改。

## 验收标准
<!-- 改动模块：core/feishu_import_scheduler.py（新）、scripts/feishu_import.py 的 run()。直接上游：app.py __main__。 -->
- `.venv/bin/python -m pytest tests/test_feishu_import_scheduler.py` 全绿
  （覆盖 `_parse_time` 默认 23:50 / 自定义 / off / 非法；`_seconds_until_next` 边界；
  `_safe_run` 吞异常；`_report` 三分支；`start_scheduler` off 不起线程 / 正常起线程 / 热重载防重 / `_started` 防重）
- 无回归：`.venv/bin/python -m pytest tests/test_feishu_import_scheduler.py tests/test_review_scheduler.py` 全绿
  （证明未污染同款既有调度器）
- `.venv/bin/python scripts/feishu_import.py --dry-run --limit 1` 能正常跑完并打印汇总（run() 增键不破坏 CLI）
- `.venv/bin/python -c "import app"` 无报错（app.py 追加调度器起动不破坏导入）
- 手动验证：设 `FEISHU_IMPORT_TIME` 为「当前时间 +1 分钟」起 Flask，到点后 `logs/feishu_import.log`
  出现一条导入报告、飞书群收到一条推送（此步为人工冒烟，不进 pytest）

## 执行摘要
全部完成。
- [1][2] 新增 `core/feishu_import_scheduler.py`：仿 review_scheduler 的定点调度骨架
  （`_parse_time` env `FEISHU_IMPORT_TIME` 缺省 23:50 / `_seconds_until_next` / `_run_loop` /
  `start_scheduler` 热重载防重 + `_started` 防重）；`_safe_run` 调 `feishu_import.run()` 后
  `_report`；`_report` 写 `logs/feishu_import.log` + 内联 `_feishu_send`（照搬 plan_runner，
  复用 `FEISHU_WEBHOOK_URL`）；`_format_report` 组装中文报告（新建/跳过/失败/batch_job_id/失败明细）。
- [3] `app.py __main__`：过审调度器之后追加 `start_feishu_import_scheduler()`（as 别名区分）。
- [4] `scripts/feishu_import.py run()` 返回值纯增键 `failures`（两个 return 都补），现有键不变。
- [5] `.env.example` 飞书导入段补 `FEISHU_IMPORT_TIME` 注释。
- 验收：`tests/test_feishu_import_scheduler.py` + `tests/test_review_scheduler.py` 共 52 passed；
  `import app` OK；`scripts/feishu_import.py --help` OK。手动冒烟（设 +1 分钟起 Flask 看日志/推送）留人工。

### 追加：飞书播报补齐
- 抽公共 `core/feishu_notify.py`（send：env FEISHU_WEBHOOK_URL + text 消息体，未配跳过、异常吞掉），
  两个调度器共用，删掉导入调度器里内联的 `_feishu_send`。
- 导入调度器 `_safe_run`：开头加「🚀 开始导入」播报（完成报告播报原已有）。
- 过审同步调度器 `_safe_sync`：加「🔄 开始」+「✅ 完成（含 updated/matched/skipped/unknown）」/「❌ 失败」播报。
- 新增 `tests/test_feishu_notify.py`；三套测试 55 passed。
