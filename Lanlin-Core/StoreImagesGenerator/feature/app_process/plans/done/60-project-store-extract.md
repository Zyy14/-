---
id: 60-project-store-extract
title: 把落盘逻辑从 app.py 抽到 core/project_store.py，新增对外 create_project
depends_on: []
max_retries: 3
---

## 背景 / 目标

当前建项目的落盘逻辑（建 pid、写 `meta.json`、写 `pages[]`、`BATCH_DEFAULT_PAGE_OVERRIDE`）散在 `app.py` 内，只有 Web 端能用。飞书导入脚本要在本地建出与 Web 端结构完全一致的项目，必须有一个共用的落盘真相源。

本 plan 把落盘逻辑抽到 `core/project_store.py`，`app.py` 改为 import 复用（保留原函数名或薄封装，确保现有调用不变、测试不回归），并新增脚本可直接调用的 `create_project(name, screenshots, titles, *, background=None)`。这是纯重构，与「飞书」无关，故留在 `core` 根。

## 具体改动点

- [1] 新建 `core/project_store.py`：把 `app.py` 中以下逻辑搬入——`_project_dir(pid)`、`_load_project(pid)`、`_save_project(proj)`、`_list_projects()`，以及常量 `BATCH_DEFAULT_PAGE_OVERRIDE`。注意 `_project_dir` 依赖的上传根目录（`app.py` 里 `uploads/` 的定位常量）一并迁入或在模块内重新解析，保证脚本不依赖 Flask app 上下文。
- [2] 在 `core/project_store.py` 新增对外函数 `create_project(name, screenshots, titles, *, background=None) -> dict`：pid = `uuid.uuid4().hex[:10]`；截图按顺序存为 `src_1..src_N`（扩展名按 `Path` 后缀或内容推断，缺则 `.png`）；每页 overrides 用 `dict(BATCH_DEFAULT_PAGE_OVERRIDE)`；`titles[i]` 写入 `pages[i].title`（缺位留空串）；meta 含 `id/name/type="App"/created/updated/pages`；`background` 给定时存为 `bg_global<ext>` 并写 `background_global`/`background_source`。`screenshots` 元素支持 `bytes`（直接写盘）或 `Path`（读后写）。写完调 `_save_project` 并返回 meta。
- [3] 改 `app.py`：删除已迁出的函数与常量定义，改为 `from core.project_store import _project_dir, _load_project, _save_project, _list_projects, BATCH_DEFAULT_PAGE_OVERRIDE`（或同名薄封装）。`_create_project_from_plan` 内的落盘细节尽量改为复用 `project_store` 的能力，但保持其对外签名与行为不变（仍接收 `FileStorage` 映射）。逐处确认引用这些符号的调用点（见 `app.py` 多处 `_project_dir`/`_save_project`/`_load_project`/`_list_projects`）均正常。
- [4] 新增 `tests/test_project_store.py`：对 `create_project` 做落盘单测——建到临时目录（monkeypatch 上传根），传入 2~3 段 `bytes` 截图 + titles，断言 `meta.json` 存在、`pages` 数量/`index`/`file`(`src_1..`)/`title` 正确、`overrides` 等于 `BATCH_DEFAULT_PAGE_OVERRIDE` 五项全关；再测 titles 缺位回落空串、`background` 落盘字段。（验收：`.venv/bin/python -m pytest tests/test_project_store.py`）

<!--
- create_project 必须不依赖 Flask 请求上下文，脚本将在无 app 环境直接调用。
- 上传根目录定位若原本用相对路径，迁移后确认 cwd 无关（用模块文件定位或配置常量）。
-->

## 验收标准

- `.venv/bin/python -m pytest tests/test_project_store.py` 全绿
- `.venv/bin/python -m pytest`（现有套件，尤其涉及 `_create_project_from_plan` / `/api/upload` / 项目列表的用例）无回归
- `.venv/bin/python -c "import app"` 无导入错误

## 执行摘要
已完成 plan 60 的全部「具体改动点」并通过验收。

## 执行摘要

把上传项目的落盘真相源从 `app.py` 抽到 `core/project_store.py`，Web 端 import 复用、并提供脚本可直接调用的 `create_project`，纯重构、行为不变。

**改了哪些文件**

- **新增 `core/project_store.py`**：搬入 `_project_dir` / `_load_project` / `_save_project` / `_list_projects`与常量 `BATCH_DEFAULT_PAGE_OVERRIDE`，只依赖 `config` + stdlib，与 Flask 上下文及 cwd 解耦。新增 `create_project(name, screenshots, titles, *, background=None)`：pid 短 hex、截图写 `src_1..N`（bytes 直写 / Path 读后写、后缀推断）、每页默认 overides、meta 字段与 `_create_project_from_plan` 一致，background 给定时落盘 `bg_global<ext>` 并写 `background_global`/`background_source`。
- **改 `app.py`**：删四个函数与常量本地定义，改 `from core.project_store import ...`。`_create_project_from_plan`（收 `FileStorage`）逻辑与签名不变，仅复用同名符号，落盘一致。
- **新增 `tests/test_project_store.py`**（5 用例）。

**验收结果**

- `pytest tests/test_project_store.py` → 5 passed
- `python -c "import app"` →无导入错误
- 相关针对性套件（plan/upload/项目列表/批量）→ 79 passed，无回归
- 全量 → 631 passed, 8 failed；8 个失败全在文字渲染系统，与本 plan 零交集（grep 确认不 import `app`/`project_store`，是工作树早于本次的模板/基线未提交 WIP，与会话起始 gitStatus 快照一致）
