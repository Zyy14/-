---
id: 112-review-sync-endpoint-and-payloads
title: POST /api/review/sync 端点 + selection/uploader 返回体带 review
depends_on: [111-review-sync-module]
max_retries: 3
---

## 背景 / 目标
把 plan 111 的 `review_sync` 能力接到 HTTP 层：一个手动触发的同步端点，加上
`/api/selection`、`/api/uploader/list` 两个已有返回体带上 `review`，供前端（plan 113）
读取展示徽标。见设计文档「触发」「展示」「错误处理」三节。

## 具体改动点
- [1] 在 `app.py` 新增 `POST /api/review/sync`：调 `core.review_sync.sync_all()`，
  成功返回 `{"ok": true, "updated", "matched", "skipped", "unknown_raw":[...]}`。
  飞书凭证 / 网络异常时用现有 `APIError`（或既有错误处理约定）捕获，返回明确错误信息、
  HTTP 502，**不清空已有 review**（sync_all 本就只在命中时写、异常在拉表阶段抛出，天然不动旧数据）。
- [2] 改 `app.py` `api_selection_get`（`GET /api/selection`）：返回体不变结构，
  `load_selection` 结果本就整份带出 `review`（plan 110 已贯通），无需额外改代码——
  **但要加断言性验证**：确认 selection 里的 `review` 原样出现在响应 JSON 里；若序列化路径有裁剪则补上。
- [3] 改 `app.py` `api_uploader_list`（`GET /api/uploader/list`）：给每个 app entry 补
  `"review": sel.get("review")`（sel 来自 `list_selections()`，已含 review 字段；
  `list_selections` 若做过字段裁剪需一并放行 review）。
- [4] 新增 `tests/test_review_api.py`（flask test client，仿 `tests/test_selection_api.py`）：
  monkeypatch `review_sync.sync_all` 返回假统计，断言 `POST /api/review/sync` 回显 updated/
  unknown_raw；monkeypatch 使其抛异常，断言返回 502 + 错误信息且不 500。
  （验收：`.venv/bin/python -m pytest tests/test_review_api.py`）
- [5] 扩充 `tests/test_selection_api.py` 与 `tests/test_uploader_api.py`：造带 `review` 的
  selection，断言 `/api/selection` 与 `/api/uploader/list` 响应体带出 `review`。
  （验收：`.venv/bin/python -m pytest tests/test_selection_api.py tests/test_uploader_api.py`）

## 验收标准
- `.venv/bin/python -m pytest tests/test_review_api.py tests/test_selection_api.py tests/test_uploader_api.py` 全绿
- `POST /api/review/sync` 正常回显统计；飞书异常时 502 + 明确错误、不 500、不清 review
- `/api/selection`、`/api/uploader/list` 响应体带 `review`
- 无回归：`.venv/bin/python -m pytest tests/test_selection_store.py tests/test_review_sync.py` 全绿

## 执行摘要
全部改动点已落地并通过验收。

按 plan 112 把 `review_sync.sync_all()` 接到 HTTP 层，并让 `/api/selection`、`/api/uploader/list` 带出 `review`：

- **[1]** `app.py` 新增 `POST /api/review/sync`：`try/except` 包 `sync_all()`，异常经日志记录后 `raise APIError(.., 502)`，不 500、不清 review。
- **[2]** `api_selection_get`：`load_selection` 整份带出 `review`（无需改序列化），补 docstring + 测试坐实。
- **[3]** `api_uploader_list`：每个 app entry 补 `"review": sel.get("review")`。
- **[4]** 新增 `tests/test_review_api.py`（2 用例）：回显统计 / 异常 502 不 500。
- **[5]** 扩充 `test_selection_api.py` + `test_uploader_api.py`：断言两端点带出 `review`。

验收：
- `pytest tests/test_review_api.py tests/test_selection_api.py tests/test_uploader_api.py` → 44 passed
- 无回归 `pytest tests/test_selection_store.py tests/test_review_sync.py` → 27 passed
