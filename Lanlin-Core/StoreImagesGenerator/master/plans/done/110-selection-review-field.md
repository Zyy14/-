---
id: 110-selection-review-field
title: selection.json 新增 review 字段（读写贯通，clear 保留 review）
depends_on: []
max_retries: 3
---

## 背景 / 目标
过审同步要把「过审状态」挂到每个包的选定记录上，落点是 `outputs/<pid>/selection.json`
的新字段 `review`（`{status, raw, synced_at, source}`）。本 plan 只做 `project_store`
里 selection 读写对 `review` 的贯通，不接飞书、不做端点——纯存储层，供 plan 111 写入、
plan 112 回显。

关键取舍（见设计文档「数据结构 b」）：
- `save_selection`（重新确认选定）要**保留**已存在的 `review`，不因换 batch/variant 丢过审记录。
- `clear_selection`（撤销选定）**保留 `review`**：撤销只清 batch/variant 层，不删过审历史。
  因此 clear 语义从「删文件」改为「标记未选定但留 review」——无 review 时仍可整份删。
- `load_selection` 原样带出 `review`（本就整份读，天然带出，加测试固化）。

现状：`clear_selection` 直接 `path.unlink()` 删整份文件；`save_selection` 每次全量重写
record。改动都要在既有 `_selection_lock(product_id)` 锁内完成，避免并发损坏。

## 具体改动点
- [1] 改 `core/project_store.py` `save_selection`：写入前在锁内先 `load_selection` 读旧记录，
  若旧记录含 `review` 则并入新 record（`record["review"] = old["review"]`）。新 record 其余
  字段（batch/variant/submit_date/confirmed_at/done）行为不变。无旧 review 时不写 `review` 键。
- [2] 新增 `core/project_store.py` `set_review(product_id, review: dict) -> dict | None`：
  在锁内读现有 selection，**无 selection.json 时返回 None**（没选定就没结果可挂，不建空壳）；
  有则把 `review` 并入并回写，返回更新后的完整 record。供 plan 111 的 `sync_all` 调用。
- [3] 改 `core/project_store.py` `clear_selection`：在锁内读现有记录，若含 `review`，则**只清
  batch/variant/submit_date/confirmed_at/done 等选定字段、保留 `review` 回写**（record 变为
  `{"review": {...}}` 或按需保留 product 层字段），文件继续存在；无 `review` 时维持原「unlink
  整份删除」行为。返回值仍为 bool（成功 True）。
- [4] 扩充 `tests/test_selection_store.py`：新增用例覆盖——(a) `save_selection` 重选后 review 保留；
  (b) `set_review` 无 selection 返回 None、有 selection 写入并回读到；(c) `clear_selection` 有
  review 时保留 review 且文件仍在、无 review 时删除文件；(d) `load_selection` 原样带出 review。
  （验收：`.venv/bin/python -m pytest tests/test_selection_store.py`）

## 验收标准
- `.venv/bin/python -m pytest tests/test_selection_store.py` 全绿
- 无回归（selection 读写的直接上游端点）：
  `.venv/bin/python -m pytest tests/test_selection_store.py tests/test_selection_api.py tests/test_uploader_api.py` 全绿
- `set_review` 对无 selection.json 的项目返回 None、不建空文件
- `clear_selection` 后若原有 review，`selection.json` 仍在且 review 保留；原无 review 则文件被删

## 执行摘要
All acceptance criteria pass.


## 执行摘要

按 plan 110「具体改动点」全部落地，在 `core/project_store.py` 的 selection 读写层贯通 `review` 字段（过审状态），为 plan 111 写入 / plan 112 回显做纯存储层准备。不接飞书、不加端点。

**改了哪些文件**
- **`core/project_store.py`**：
  - **[1] `save_selection`**：写入前在锁内先 `load_selection` 读旧记录，旧记录含 `review`（dict）则并入新 record（`record["review"] = old["review"]`）；无旧 review 不写该键。其余字段行为不变。
  - **[2] 新增 `set_review(product_id, review) -> dict | None`**：锁内读现有 selection，无 selection.json 返回 None（不建空壳），有则并入 `review` 回写并返回完整 record。
  - **[3] `clear_selection`**：锁内读记录，含 `review` 时只保留 `{"review": {...}}` 回写、文件继续存在（撤销只清选定层）；无 review 维持原 `unlink` 整份删除行为；返回值仍为 bool。
- **`tests/test_selection_store.py`**：import 补 `set_review`，新增 7 个用例覆盖 (a) 重选保留 review + 无旧 review 不写键、(b) `set_review` 无 selection 返回 None 不建文件 + 有 selection 写入回读、(c) clear 有/无 review 的两种语义、(d) `load_selection` 原样带出 review。

**验收结果**
- `.venv/bin/python -m pytest tests/test_selection_store.py` → **13 passed**
- 无回归：`tests/test_selection_store.py tests/test_selection_api.py tests/test_uploader_api.py` → **25 passed**
- `set_review` 对无 selection.json 项目返回 None、不建空文件（用例坐实）
- `clear_selection` 有 review 时文件仍在且 review 保留、无 review 时文件被删（用例坐实）
