---
id: 116-scheduler-base-and-convention
title: 抽公共调度基座 core/scheduler_base，两个定时任务瘦身，出一份定时任务规范文档
depends_on: []
max_retries: 3
---

## 背景 / 目标
现有两个定时任务模块 `core/review_scheduler.py`（过审同步）与 `core/feishu_import_scheduler.py`
（飞书导入）的调度骨架几乎逐字重复：`_parse_time` / `_seconds_until_next` / `_run_loop` /
`start_scheduler` 一模一样。且两模块内各自还留着一段**有 bug 的** `WERKZEUG_RUN_MAIN` 守卫
（对 werkzeug 监督进程的 `None` 放行 —— 这正是最初「飞书播报/导入翻倍」的根源，见 commit 3437a77
已在 app.py 层用 `if WERKZEUG_RUN_MAIN=="true"` 兜住，但模块内那段死逻辑仍在，是隐患）。

每加一个定时任务就要复制 ~100 行骨架，且防重逻辑分散在 app.py + 两个模块三处，漏一处就翻倍。

目标（已与用户确认的取舍）：
- **封装方式**：抽公共基座 `core/scheduler_base.py` 消除重复；启动点集中在 app.py 一个守卫块，
  新增任务加一行。不做「注册表 + start_all 全自动」（避免 import 副作用与启动顺序隐晦）。
- **守卫位置**：reloader 双进程守卫**只留 app.py 一处**，基座不碰 WERKZEUG。理由：只有 app.py
  知道 debug 开没开；werkzeug 监督进程与「非 reloader 单进程」的 WERKZEUG_RUN_MAIN 都是 None，
  基座无法可靠区分，硬塞进基座会在未来 debug=False 时误关全部任务。
- 出一份 `docs/定时任务规范.md`，把架构、新增步骤清单、reloader 陷阱、env / 播报约定写死成规范。

## 具体改动点

- [1] 新增 `core/scheduler_base.py`，收纳全部重复骨架（纯函数 + 通用启动器，不含任何业务）：
  - `parse_daily_time(env_name: str, default: str, task_label: str) -> datetime.time | None`：
    读 env（缺省 default）解析 HH:MM；空 / "off"（大小写不敏感）/ 非法 → None，非法先 WARNING
    （日志含 env_name 与 task_label）。行为与现有两个 `_parse_time` 完全一致。
  - `seconds_until_next(target, now) -> float`：照搬现有实现，返回落在 (0, 86400]。
  - `start_daily_scheduler(*, thread_name, env_name, default_time, task_label, job, _started_flag)`：
    解析时间→None 则 INFO 记「已关闭」返回 False；否则按 **线程名去重**（遍历 threading.enumerate()
    若已有同名活线程则返回 False，替代原来分散的模块级 `_started`，从根上防同一进程重复起）；
    起 daemon 线程跑内部循环（睡到定点→job()→重算再睡），INFO 记「已启用，每天 HH:MM」返回 True。
    **不碰 WERKZEUG_RUN_MAIN**（守卫归 app.py）。
  - 说明：用「线程名去重」取代模块级 `_started`，可省掉每个模块的 global 状态、且天然幂等。
  - （验收：`.venv/bin/python -m pytest tests/test_scheduler_base.py`）

- [2] 新增 `tests/test_scheduler_base.py`：覆盖 parse（默认/自定义/off/空/非法+WARNING）、
  seconds_until_next（今日未到/已过/恰等于次日/边界 (0,86400]）、start_daily_scheduler
  （off 不起线程且返回 False / 正常起线程返回 True / 同名线程已存在则返回 False 幂等 /
  job 会被循环调用——用极短定点+stop 或直接测循环体不便，改为断言线程已起 + job 可被 _run 一次）。
  不打真实网络、不睡真实间隔（monkeypatch / 构造固定 now / 用 stop_event）。

- [3] 瘦身 `core/review_scheduler.py`：删掉 `_parse_time` / `_seconds_until_next` / `_run_loop` /
  模块级 `_started` 与那段 WERKZEUG 死逻辑；保留业务 `_safe_sync`（含飞书起止播报，逻辑不变）；
  `start_scheduler()` 改为一行委托：
  `return scheduler_base.start_daily_scheduler(thread_name="review-sync-scheduler",
   env_name="REVIEW_SYNC_TIME", default_time="23:00", task_label="过审状态定时同步", job=_safe_sync)`。
  （验收：`.venv/bin/python -m pytest tests/test_review_scheduler.py`）

- [4] 瘦身 `core/feishu_import_scheduler.py`：同样删重复骨架与 WERKZEUG 死逻辑；保留
  `_safe_run` / `_report` / `_format_report`（含播报，逻辑不变）；`start_scheduler()` 一行委托
  （thread_name="feishu-import-scheduler", env_name="FEISHU_IMPORT_TIME", default_time="23:50",
  task_label="飞书定时导入", job=_safe_run）。保留 `_DEFAULT_TIME`? 不必，缺省值下沉为调用参数。
  （验收：`.venv/bin/python -m pytest tests/test_feishu_import_scheduler.py`）

- [5] 更新 `tests/test_review_scheduler.py` 与 `tests/test_feishu_import_scheduler.py`：
  删掉已搬到基座的用例（parse_time*、seconds_until_next*、watchdog_process_skipped、
  starts_once_then_dedup 里针对模块级 _started 的部分）；保留 / 调整业务用例：
  - review：`_safe_sync` 起止播报断言（成功两条 / 失败两条）保留。
  - import：`_format_report` 三分支、`_report` 写日志+推送、`_safe_run` 开始播报保留。
  - 两边各留一个「start_scheduler off 返回 False 不起线程」「start_scheduler 正常起线程返回 True」
    的冒烟（走委托后仍应成立），用后需 join/清理线程避免污染后续用例（线程名去重下重复调用返回 False 即可验幂等）。

- [6] `app.py`：守卫块保持唯一（现已是 `if os.environ.get("WERKZEUG_RUN_MAIN") == "true":`），
  确认两个 start 都在块内、注释指明「新增定时任务在此块内加一行」。无逻辑改动，必要时仅补注释。
  （验收：`.venv/bin/python -c "import app"` 无报错）

- [7] 新增 `docs/定时任务规范.md`（中文，风格对齐 docs/ 现有文档）：
  - 架构图：`scheduler_base`（骨架）→ 各 `*_scheduler.py`（业务 job + 一行委托）→ `app.py` 单一守卫块启动。
  - **新增一个定时任务的步骤清单**（照抄即可）：① 写业务函数 job()（幂等、自己吞异常、失败不外抛）；
    ② 建 `core/xxx_scheduler.py`，start_scheduler 一行委托 scheduler_base，起唯一线程名；
    ③ 在 app.py 守卫块内加一行 start；④ env 命名 `XXX_TIME`（HH:MM，缺省值写在委托参数，off 关闭）；
    ⑤ 加 `tests/test_xxx_scheduler.py` 只测业务 job，骨架已由 test_scheduler_base 覆盖。
  - **必读陷阱**：debug=True 下 werkzeug reloader 双进程会翻倍 —— 所以启动**只能**在 app.py 那个
    `WERKZEUG_RUN_MAIN=="true"` 守卫块内，别在别处调 start_scheduler。
  - 飞书播报约定：一律走 `core/feishu_notify.send`（未配 webhook 跳过 / 异常吞掉，旁路不影响主流程）。
  - env 约定表：REVIEW_SYNC_TIME(23:00)、FEISHU_IMPORT_TIME(23:50) 现状登记。

## 验收标准
<!-- 改动模块：core/scheduler_base(新)、core/review_scheduler、core/feishu_import_scheduler、app.py。直接上游/依赖：feishu_notify、review_sync、scripts/feishu_import。 -->
- `.venv/bin/python -m pytest tests/test_scheduler_base.py tests/test_review_scheduler.py tests/test_feishu_import_scheduler.py tests/test_feishu_notify.py` 全绿
- `.venv/bin/python -c "import app"` 无报错（app.py 启动块不破坏导入）
- `docs/定时任务规范.md` 存在且含「新增定时任务步骤清单」「reloader 双进程陷阱」两节
- 人工核对：`grep -rn "start_scheduler\|start_daily_scheduler" app.py` 显示两个 start 都在
  `WERKZEUG_RUN_MAIN=="true"` 守卫块内（唯一启动点）

## 执行摘要
这个 plan 的全部改动已经实现并提交（见 commit `b452b54 feat：调度`）。我逐项复核了实际代码与验收标准，而非重做——所有步骤均已落地且验收通过。

复核结果：
- **[1]** `core/scheduler_base.py` 存在，含 `parse_daily_time` / `seconds_until_next` / `_run_loop` / `start_daily_scheduler`，用线程名去重、不碰 WERKZEUG。
- **[2]** `tests/test_scheduler_base.py` 存在（覆盖 parse / seconds_until_next / start_daily_scheduler）。
- **[3]** `core/review_scheduler.py` 已瘦身：只留 `_safe_sync`（起止播报不变）+ 一行委托，骨架与 WERKZEUG 死逻辑已删。
- **[4]** `core/feishu_import_scheduler.py` 已瘦身为一行委托，`_DEFAULT_TIME` 下沉为参数，无残留骨架/WERKZEUG。
- **[5]** 两份 scheduler 测试已更新（业务用例保留，冒烟走线程名去重验幂等）。
- **[6]** `app.py:4074` 守卫块唯一，两个 start 都在 `WERKZEUG_RUN_MAIN=="true"` 块内，注释已指明「新增在此加一行」。
- **[7]** `docs/定时任务规范.md` 存在，含「新增步骤清单」（第 34 行）与「reloader 双进程陷阱」（第 64 行）。

验收命令实跑结果：
- `pytest test_scheduler_base + test_review_scheduler + test_feishu_import_scheduler + test_feishu_notify` → **40 passed**
- `python -c "import app"` → EXIT=0，无报错（仅正常启动日志）
- 文档两节均在
- grep 确认两个 start 均在守卫块内（唯一启动点）


## 执行摘要

复核发现本 plan 的全部改动已在 commit `b452b54 feat：调度` 中实现并提交，工作区无相关未提交改动（未提交的仅是另一批 layout plan 文件）。我未重做，而是逐项验证了代码现状与验收标准：

- 新增 `core/scheduler_base.py`（公共骨架，线程名去重、不碰 WERKZEUG）与 `tests/test_scheduler_base.py`。
- `core/review_scheduler.py`、`core/feishu_import_scheduler.py` 均已瘦身为「业务 job + 一行委托」，删除重复骨架与 WERKZEUG 死逻辑。
- 两份 scheduler 测试已按 plan 调整。
- `app.py` 守卫块唯一，两个 start 都在 `WERKZEUG_RUN_MAIN=="true"` 块内并补了注释。
- `docs/定时任务规范.md` 含「新增步骤清单」与「reloader 双进程陷阱」两节。

验收全部通过：目标测试 40 passed、`import app` EXIT=0 无报错、文档两节齐备、grep 确认唯一启动点。
