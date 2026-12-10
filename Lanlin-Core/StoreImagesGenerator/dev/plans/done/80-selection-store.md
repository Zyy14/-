---
id: 80-selection-store
title: 选图状态数据层 selection.json（仿 failures.json 按 App 加锁读写）
depends_on: []
max_retries: 3
---

## 背景 / 目标
生成器/上包双 Tab 工作流的地基。UI 选定某 App 的一套五图后，需把"选中了哪套 + 提审日期 + 完成标记"持久化到磁盘，供生成器 Tab（完成态/完成标记）与上包 Tab（按日期列包/下载）共享。工具部署在共享服务器，状态必须落盘而非内存。

存储形态：每 App 一份 `outputs/<product_id>/selection.json`，仿现有 `outputs/<product_id>/failures.json` 的按 App 加锁读-改-写模式（见 `core/project_store.py` 的 `_failures_lock` / `_load_failures` / `_save_failures` / `_failures_store_path`）。一个 App 只存一条（选 1 套）。

数据结构：
```json
{
  "batch": "20260706_101530123456",
  "variant": 2,
  "submit_date": "2026-07-06",
  "confirmed_at": "2026-07-06T10:20:00",
  "done": true
}
```
- `batch` + `variant`：唯一定位选中那套五图（对应文件名 `{pid}_p{page}_v{variant}_{stamp}.png`）。
- `submit_date`：提审日期，取值 = UI 确认那天（本期确定假设）。上包 Tab 按此分组。
- `confirmed_at`：确认时间戳（ISO）。
- `done`：是否已确认选定。

## 具体改动点
- [1] 在 `core/project_store.py` 新增 `_selection_store_path(product_id) -> Path`：返回 `config.OUTPUT_DIR / product_id / "selection.json"`。
- [2] 在 `core/project_store.py` 新增 `_selection_lock(product_id)`：仿 `_failures_lock`，用一份独立的 `_SELECTION_LOCKS` dict + guard 锁，按 App 串行化 selection.json 写入。
- [3] 新增 `load_selection(product_id) -> dict | None`：读 selection.json，文件不存在或解析失败返回 None（不抛异常）。
- [4] 新增 `save_selection(product_id, batch, variant, submit_date=None) -> dict`：在锁内写入 `{batch, variant, submit_date（缺省=今天 date.isoformat()）, confirmed_at=now isoformat, done=True}`，返回写入的 dict。
- [5] 新增 `clear_selection(product_id) -> bool`：在锁内删除 selection.json（撤销选定），文件不存在也算成功返回 True。
- [6] 新增 `list_selections() -> list[dict]`：扫描 `config.OUTPUT_DIR` 下所有子目录，收集存在且 `done:true` 的 selection，每条附上 `product_id`；按 `submit_date` 倒序返回，供上包 Tab 按日期分组。
- [7] 新增 `tests/test_selection_store.py`：覆盖 save→load 往返、缺省 submit_date=今天、clear 后 load 返回 None、list_selections 只收 done 项且带 product_id（验收：`.venv/bin/python -m pytest tests/test_selection_store.py`）。

## 验收标准
- `.venv/bin/python -m pytest tests/test_selection_store.py` 全绿
- `load_selection` 对不存在/损坏文件返回 None 不抛异常
- `save_selection` 缺省 submit_date 时写入当天日期
- `list_selections` 只返回 done:true 的条目且每条含 product_id，按 submit_date 倒序

## 执行摘要
All change points implemented, verified, and the summary is written.


## 执行摘要

按 plan 80「具体改动点」全部落地，在 `core/project_store.py` 新增「选套持久化」层，作为生成器/上包双 Tab 的共享磁盘真相源。

**改了哪些文件**
- `core/project_store.py`：顶部 import 补 `threading` + `date`；新增 `_selection_store_path`（[1]）、`_selection_lock` + `_SELECTION_LOCKS`/`_SELECTION_LOCKS_GUARD`（[2]，仿 app.py 的 `_failures_lock`）、`load_selection`（[3]，缺失/损坏/非 dict → None 不抛）、`save_selection`（[4]，缺省 submit_date=今天、confirmed_at 秒级 ISO、done=True）、`clear_selection`（[5]，幂等返回 True）、`list_selections`（[6]，只收 done 项、附 product_id、按 submit_date 倒序）。
- 新增 `tests/test_selection_store.py`（[7]，6 用例）。

**验收结果**
- `tests/test_selection_store.py` → 6 passed
- `load_selection` 对不存在/损坏文件返回 None 不抛（用例覆盖）
- `save_selection` 缺省写当天日期、`list_selections` 只收 done 项含 product_id 按日期倒序（用例覆盖）
- 无回归：`tests/test_project_store.py` 5 passed，`import app` 成功
