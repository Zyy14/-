---
id: 81-selection-api
title: 后端选图 API（确认选定 / 撤销 / 查询当前选定）
depends_on: [80-selection-store]
max_retries: 3
---

## 背景 / 目标
在数据层（plan 80）之上，给生成器 Tab 提供 HTTP 接口：UI 二次确认后写入选定、撤销选定、以及打开某 App 时查询它当前是否已选定（用于画廊直接进"完成态"）。所有接口走 `app.py`，复用 80 的 `load_selection / save_selection / clear_selection`。

沿用 `app.py` 现有约定：`APIError` 抛错、`_safe_output_path` 做路径校验、product_id 从请求取。

## 具体改动点
- [1] 在 `app.py` 新增 `POST /api/selection/confirm`：接收 `{product_id, batch, variant}`，校验参数非空、校验该 batch+variant 的图确实存在于 `outputs/<product_id>/`（用 `_list_outputs` 过滤），调用 `save_selection` 写入（submit_date 缺省=今天），返回 `{ok:true, selection:{...}}`。
- [2] 在 `app.py` 新增 `POST /api/selection/clear`：接收 `{product_id}`，调用 `clear_selection`，返回 `{ok:true}`。用于"重新选择"撤销。
- [3] 在 `app.py` 新增 `GET /api/selection?product_id=`：调用 `load_selection`，返回 `{ok:true, selection:{...}|null}`。供前端打开 App 时判定是否进完成态。
- [4] 在 `tests/test_selection_api.py` 新增接口测试：用 Flask test client 覆盖 confirm→get 往返、clear 后 get 返回 null、confirm 传不存在的 batch/variant 报 4xx（验收：`.venv/bin/python -m pytest tests/test_selection_api.py`）。测试可参考现有 `tests/test_batch_generate.py` 的 client fixture 写法。

## 验收标准
- `.venv/bin/python -m pytest tests/test_selection_api.py` 全绿
- confirm 对不存在的 batch/variant 返回错误状态码，不写入 selection.json
- get 在未选定时返回 selection=null，选定后返回完整对象
- clear 后 get 返回 null

## 执行摘要
All green. All four change points ([1] confirm, [2] clear, [3] get, [4] tests) are implemented and verified.


## 执行摘要

按 plan 81「具体改动点」全部落地，在 `app.py` 为生成器 Tab 新增三个选套 HTTP 接口，复用 plan 80 的数据层 `load_selection / save_selection / clear_selection`。

**改了哪些文件**
- `app.py`：
  - import 块补入 `load_selection, save_selection, clear_selection`。
  - **[1] `POST /api/selection/confirm`**：接收 `{product_id, batch, variant}`，校验非空 + variant 可转 int，用 `_list_outputs(product_id)` 过滤确认该 batch+variant 的图确实存在（不存在返回 404），再调 `save_selection`（submit_date 缺省=今天），返回 `{ok:true, selection:{...}}`。
  - **[2] `POST /api/selection/clear`**：接收 `{product_id}`，调 `clear_selection`，返回 `{ok:true}`。
  - **[3] `GET /api/selection?product_id=`**：调 `load_selection`，返回 `{ok:true, selection:{...}|null}`。
  - 沿用既有约定：`APIError` 抛错、参数校验、product_id 从请求取。
- 新增 **`tests/test_selection_api.py`**（5 用例，Flask test client）：confirm→get 往返、未选定 get 返回 null、clear 后 get 返回 null、confirm 不存在的 batch/variant 报 4xx 且不写 selection.json、缺参数报 4xx。

**验收结果**
- `.venv/bin/python -m pytest tests/test_selection_api.py` → **5 passed** ✅
- confirm 对不存在的 batch/variant 返回 404、不写入 selection.json（用例覆盖）✅
- get 未选定返回 selection=null、选定后返回完整对象（用例覆盖）✅
- clear 后 get 返回 null（用例覆盖）✅
- 无回归：`import app` 成功；`tests/test_selection_store.py` + `tests/test_project_store.py` → 11 passed ✅
