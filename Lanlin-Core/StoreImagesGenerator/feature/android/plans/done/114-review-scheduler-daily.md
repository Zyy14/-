---
id: 114-review-scheduler-daily
title: 新模块 core/review_scheduler.py：每天定点自动同步过审状态（内嵌 Flask）
depends_on: [112-review-sync-endpoint-and-payloads]
max_retries: 3
---

## 背景 / 目标
`core/review_sync.py` 的 `sync_all()`（拉飞书上包任务表 → 按包名写回本地 `selection.review`）
已经落地，且有手动端点 `POST /api/review/sync` 与前端「🔄 同步过审状态」按钮。本 plan 只加
一层「按时自动触发」的外壳：新增与 `review_sync` 平级的 `core/review_scheduler.py`，起一个
守护线程，每天定点（缺省 `23:00`）调用 `review_sync.sync_all()`。默认开启、本地随 Flask 服务
一起跑，不引第三方调度依赖（纯 `threading`）。

放独立模块而非塞进 `review_sync.py`，是为了保住后者「纯逻辑 + 薄 IO」的定位，不被后台线程与
计时逻辑污染。见设计文档「触发」节。

## 具体改动点
- [1] 新增 `core/review_scheduler.py`，用标准库 `threading` / `datetime` / `os` / `logging` 实现：
  - `_parse_time() -> datetime.time | None`：读 env `REVIEW_SYNC_TIME`，缺省 `"23:00"`；
    格式 `HH:MM`（24 小时制）解析成 `datetime.time`；值为空 / `"off"`（大小写不敏感）/ 非法格式
    → 返回 `None`（表示关闭定时同步）。非法格式打 WARNING 再返回 `None`。
  - `_seconds_until_next(target: datetime.time, now: datetime.datetime) -> float`：纯函数，
    算 `now` 到下一个 `target` 时刻的秒数。若今日的 `target` 仍在 `now` 之后 → 今天那一刻；
    否则 → 明天那一刻。返回值落在 `(0, 86400]`（`now` 恰好等于 target 视为下一天，避免 0 秒空转）。
  - `_safe_sync() -> None`：调 `review_sync.sync_all()`，把返回的
    `{updated, matched, skipped, unknown_raw}` 打 INFO 日志；**捕获所有异常**打 ERROR
    （含 `exc_info`），绝不外抛——单次失败（飞书网络抖动 / 凭证过期）不能杀掉循环。
  - `_run_loop(target, stop_event)`：`while True` 里先 `_seconds_until_next(target, now())` 算
    到下一个定点的秒数，`if stop_event.wait(sleep_sec): break`（被要求停则退出），否则
    醒来 `_safe_sync()`，再进下一轮重算。每轮重算而非固定睡 24h，以扛住休眠 / 时钟漂移。
  - `start_scheduler() -> bool`：入口。`_parse_time()` 为 `None` → 记 INFO「已关闭」并返回 `False`
    不起线程；热重载防重：仅当 `os.environ.get("WERKZEUG_RUN_MAIN") == "true"` **或**
    非 debug 场景（`WERKZEUG_RUN_MAIN` 未设时也放行，见下）才起线程——用模块级
    `_started` 标志防同一进程内重复起线程（重复调用直接返回 `False`）。起线程时
    `daemon=True`，记 INFO「已启用，每天 HH:MM」，返回 `True`。
    - 热重载守卫具体口径：`app.run(debug=True)` 会 fork 出看门狗 + 干活两个进程，只有干活
      进程带 `WERKZEUG_RUN_MAIN=="true"`。故规则为：若环境里存在 `WERKZEUG_RUN_MAIN` 且其值
      != `"true"` → 跳过（看门狗进程）；其余情况放行。这样 debug 下只起一次，非 debug
      / 直接 import 场景也能起。
- [2] 新增 `tests/test_review_scheduler.py`（**不睡真实间隔、不打真实飞书**，monkeypatch
  `review_sync.sync_all`）：
  - `_parse_time`：缺省 `23:00`（清掉 env）；设 `"22:30"` 生效；`""` / `"off"` / `"OFF"` /
    非法 `"25:70"` / `"abc"` → `None`。
  - `_seconds_until_next`：构造固定 `now`——now 早于今日 target → 秒数指向今天该刻；
    now 晚于今日 target → 指向明天该刻；now 恰等于 target → 指向明天（≈86400，不为 0）；
    断言返回值恒在 `(0, 86400]`。
  - `_safe_sync`：monkeypatch `sync_all` 返回假统计 → 不抛；monkeypatch 使其抛异常 →
    `_safe_sync()` 不向外传播（异常被吞、可继续）。
  - `start_scheduler`：`REVIEW_SYNC_TIME="off"` → 返回 `False` 且不起线程（可断言无新线程 /
    `_started` 仍 False）；重复调用不重复起线程（第二次返回 `False`）。测试需在用例间重置
    模块级 `_started` 标志与相关 env，避免相互污染。
  （验收：`.venv/bin/python -m pytest tests/test_review_scheduler.py`）
- [3] 改 `app.py`：在 `if __name__ == "__main__":` 块内、`app.run(...)` **之前**加一行
  `from core.review_scheduler import start_scheduler; start_scheduler()`（顶部 import 区已有大量
  import，就近在 `__main__` 内局部 import 亦可，避免模块级 import 时就起线程的副作用）。不改任何
  HTTP 端点。
- [4] 更新 `docs/superpowers/specs/2026-07-13-过审状态飞书同步-design.md`「触发」节：把
  「定时任务留 hook，不在本次实现」那句改为定点调度的实际描述（新增 `core/review_scheduler.py`、
  env `REVIEW_SYNC_TIME` 缺省 `23:00`、纯 `threading` 守护线程、默认开启、随 Flask 本地起、
  热重载防重、单次失败不杀循环）。

## 验收标准
<!-- 新增模块为主；app.py 只在 __main__ 加一行、不动端点，__main__ 分支 pytest 不执行，故不挂 API 测试。 -->
- `.venv/bin/python -m pytest tests/test_review_scheduler.py` 全绿
- 无回归（scheduler 直接依赖 `review_sync.sync_all`）：
  `.venv/bin/python -m pytest tests/test_review_scheduler.py tests/test_review_sync.py` 全绿
- `_seconds_until_next` 的「今天 / 明天 / 恰等于」三分支与 `(0, 86400]` 边界可由测试断言
- `_safe_sync` 吞异常不外抛、`start_scheduler` 关闭配置不起线程 / 不重复起线程可由测试断言
- 测试不发起真实飞书网络请求、不睡真实定时（monkeypatch `sync_all`）

## 执行摘要
All change points are complete and verified.

## 执行摘要

按 plan 114「具体改动点」全部落地，新增与 `core/review_sync` 平级的 `core/review_scheduler.py`，用纯标准库 `threading` 起一个守护线程，每天定点调用 `review_sync.sync_all()`。默认开启、随 Flask 本地服务一起跑，不引第三方调度依赖。

**改了哪些文件**

- **新增 `core/review_scheduler.py`**：
  - `_parse_time()`：读 env `REVIEW_SYNC_TIME`（缺省 `"23:00"`），`HH:MM` 24 小时制解析成 `datetime.time`；空 / `"off"`（大小写不敏感）/ 非法格式 → `None`（关闭），非法格式先打 WARNING。
  - `_seconds_until_next(target, now)`：纯函数，算到下一个定点的秒数。今日 target 仍在 now 之后 → 今天；否则（含恰等于）→ 明天，返回值落在 `(0, 86400]`。
  - `_safe_sync()`：调 `sync_all()` 打 INFO 统计；捕获所有异常打 ERROR（含 `exc_info`），绝不外抛，单次失败不杀循环。
  - `_run_loop(target, stop_event)`：每轮重算秒数 → `stop_event.wait(sleep)` 到点醒来 `_safe_sync()`（重算而非固定睡 24h，扛休眠 / 时钟漂移）。
  - `start_scheduler()`：`_parse_time()` 为 `None` → INFO「已关闭」返回 `False`；热重载守卫（`WERKZEUG_RUN_MAIN` 存在且 != `"true"` → 跳过看门狗进程）；模块级 `_started` 防重复起线程；`daemon=True` 起线程返回 `True`。
- **新增 `tests/test_review_scheduler.py`**（23 用例）：`_parse_time` 缺省 / 自定义 / 空·off·OFF·非法；`_seconds_until_next` 今天 / 明天 / 恰等于三分支 + `(0, 86400]` 边界参数化；`_safe_sync` 正常不抛 + 吞异常；`start_scheduler` off 不起线程 / 看门狗进程跳过 / 起一次后去重。全程 monkeypatch `sync_all`、不睡真实间隔、不打真实飞书，autouse fixture 重置 `_started` 与 env 防污染。
- **改 `app.py`**：`__main__` 块内、`app.run(...)` 之前局部 import 并调 `start_scheduler()`，不动任何端点。
- **改 `docs/superpowers/specs/2026-07-13-过审状态飞书同步-design.md`**：「触发」节把「定时任务留 hook，不在本次实现」改为定点调度实际描述；「非目标」节里原「定时自动同步」条改为「分布式 / 多实例调度不做」，与新实现一致。

**验收结果**
- `.venv/bin/python -m pytest tests/test_review_scheduler.py` → **23 passed**
- 无回归 `tests/test_review_scheduler.py tests/test_review_sync.py` → **39 passed**
- `_seconds_until_next` 三分支与 `(0, 86400]` 边界、`_safe_sync` 吞异常、`start_scheduler` 关闭 / 去重均由用例坐实
- 测试不发起真实飞书网络、不睡真实定时
