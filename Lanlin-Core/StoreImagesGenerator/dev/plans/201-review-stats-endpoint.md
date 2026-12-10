---
id: 201-review-stats-endpoint
title: 新增 GET /api/review_stats 只读统计端点
depends_on: [200-review-stats-module]
max_retries: 3
---

## 背景 / 目标
把 plan 200 的 `core/review_stats.py` 暴露给前端。设计详见
`docs/superpowers/specs/2026-10-20-模板过审率统计面板-design.md`「端点 `GET /api/review_stats`」。

## 具体改动点
- [1] 新建 `tests/test_review_stats_api.py`（先写测试，确认失败）。Flask test client 的构造方式参照 `tests/test_review_api.py`。覆盖：
  - 空数据 → 200，`ok: true`，`groups == []`，`total == 0`，`standard_dims` 含 7 个 key；
  - `from` / `to` 非 `YYYY-MM-DD` → 400；`from > to` → 400；
  - 有 fixture 数据时返回 `groups` / `standard_dims` / `total` / `skipped` / `generated_at`，并能按日期筛选（可 monkeypatch `review_stats.collect_samples` 或真造文件）。
- [2] 在 `app.py` 紧邻 `/api/review/sync` 路由处新增 `GET /api/review_stats`：解析校验参数 → `review_stats.collect_samples(from, to)` → `review_stats.aggregate(samples)` → 返回 `{"ok": true, **agg, "total": len(samples), "skipped": skipped, "generated_at": datetime.now().isoformat(timespec="seconds")}`。错误响应格式沿用同文件既有 API 风格。只读，不触发飞书同步。
  （验收：`.venv/bin/python -m pytest tests/test_review_stats_api.py tests/test_review_stats.py -q`）
- [3] 提交：`git add app.py tests/test_review_stats_api.py && git commit -m "feat: 过审统计端点"`。

## 验收标准
- `.venv/bin/python -m pytest tests/test_review_stats_api.py tests/test_review_stats.py -q` 全绿
- 无回归：`.venv/bin/python -m pytest tests/test_review_api.py -q` 全绿

## 执行摘要

- 新增 `GET /api/review_stats`（`app.py`）：校验可选 `from`/`to`（严格 `YYYY-MM-DD`，`from > to` 或非法 → 400），调用 `review_stats.collect_samples` + `aggregate`，返回 `groups`、`standard_dims`、`total`、`skipped`、`generated_at`；只读，不触发飞书同步。
- 新增 `tests/test_review_stats_api.py` 共 9 条用例：空数据结构、5 种非法日期、`from > to`、真造选套日期筛选、monkeypatch 验证参数传递与 `skipped`。
- 验收：`.venv/bin/python -m pytest tests/test_review_stats_api.py tests/test_review_stats.py tests/test_review_api.py -q` → 28 passed。
