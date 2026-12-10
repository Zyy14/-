---
id: 200-review-stats-module
title: 新增 core/review_stats.py：选套归因 + 过审率聚合
depends_on: []
max_retries: 3
---

## 背景 / 目标
过审状态已同步进 `outputs/<pid>/selection.json` 的 `review`，但无法按模板 / 生成方式看过审率。
本 plan 新建纯本地 IO 的统计模块，供 plan 201 的端点调用。设计详见
`docs/superpowers/specs/2026-10-20-模板过审率统计面板-design.md`（「数据来源与归因规则」「后端」两节为准）。

## 具体改动点
- [1] 新建 `tests/test_review_stats.py`（先写测试，确认失败）。用 `tmp_path` + `monkeypatch.setattr(config, "OUTPUT_DIR", ...)` / `monkeypatch.setattr(config, "UPLOADS_DIR", ...)` 造 fixture（`selection.json`、`uploads/<pid>/meta.json`、collage manifest + `template.json`、标准套 `_layers/*.meta.json`），覆盖：
  - collage 归因（`template_id` / label，label 缺失回落 id）、`template.json.engine == "designer_ai"` → `kind == "designer"`；
  - 标准套 6 个众数维度（text_style / bg_prompt / frame_style / font / grade / headline_mode）、平票取字典序最小、全缺 → `"(未记录)"`、layout 多值各计一次；
  - 老 selection 缺 engine 按 standard；
  - manifest 缺失 → `kind == "unknown"`, `reason == "manifest_missing"`；标准套找不到任何 layer meta → `reason == "layers_missing"`；
  - 过审率：`decided = approved + delisted + closed`，`rate = (approved + delisted) / decided`，`decided == 0` → `rate is None`；未知状态值与缺 review 均按 `pending`；
  - `date_from` / `date_to` 闭区间筛选；撤销后只剩 `{"review": ...}` 的 selection 不计入；单个项目解析抛异常 → 跳过并计入 skipped；
  - `groups` 排序：`rate` 降序、`None` 最后、同率按 `decided` 降序。
- [2] 新建 `core/review_stats.py`，实现：
  - `resolve_attribution(product_id: str, selection: dict) -> dict`：collage → `{"kind": "collage"|"designer", "template_id", "label"}`；standard → `{"kind": "standard", "dims": {dim_key: [values]}}`；失败 → `{"kind": "unknown", "reason": str}`。路径一律经 `config.OUTPUT_DIR`；collage manifest 在 `collage_result_store` 的既有路径函数上取（读该模块确认），标准套 layer meta glob `<pid>_p*_v{variant}_{batch}.meta.json`（与 `app.py` 的 `_FNAME_RE` 同构，读代码确认）。
  - `collect_samples(date_from: str | None = None, date_to: str | None = None) -> tuple[list[dict], int]`：基于 `project_store.list_selections()`；样本字段 `product_id, name, package_name, submit_date, status, raw, attribution`；name / package_name 取项目 meta（读 `project_store` 既有加载函数）。
  - `aggregate(samples: list[dict]) -> dict`：返回 `{"groups": [...], "standard_dims": {7 个 dim_key: [...]}}`，行结构 `key, label, kind, counts{approved,delisted,closed,reviewing,pending}, decided, rate, apps[{product_id,name,package_name,submit_date,status,raw,reason}]`。一级行：每个模板一行、`key="standard"` 标准生成一行、`key="unknown"` 未知归属一行（无样本的行不输出）。`rate` 保留 3 位小数。
  - 状态集合以 `core/review_sync.py` 的归一值为准（读代码确认 delisted / closed 等字面量）。
  （验收：`.venv/bin/python -m pytest tests/test_review_stats.py -q`）
- [3] 提交：`git add core/review_stats.py tests/test_review_stats.py && git commit -m "feat: 过审率统计模块"`。

## 验收标准
- `.venv/bin/python -m pytest tests/test_review_stats.py -q` 全绿
- 未修改 `core/project_store.py`、`core/review_sync.py`、`core/collage_result_store.py`（`git diff --stat` 仅含本 plan 两个新文件）

## 执行摘要

- 新增 `core/review_stats.py`：`resolve_attribution` / `collect_samples` / `aggregate` 三入口，路径经 `config.OUTPUT_DIR`，collage 走 `collage_result_store.read_manifest` 与同目录 `template.json`。
- `tests/test_review_stats.py` 共 17 条用例，覆盖 collage/designer 归因、标准套 7 维众数与 layout 多值、未知归属、过审率与排序、日期筛选与 skipped。
- 过审率 `(approved+delisted)/decided`，`decided=0` 时 `rate=null`；`standard_dims` 固定 7 个 key。
- 验收：`.venv/bin/python -m pytest tests/test_review_stats.py -q` 全绿；未改动 `project_store` / `review_sync` / `collage_result_store`。
