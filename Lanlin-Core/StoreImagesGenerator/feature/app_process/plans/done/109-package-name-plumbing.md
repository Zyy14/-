---
id: 109-package-name-plumbing
title: package_name 匹配键全链路（建项目落 meta + 批量导入解析 + 项目设置区端点）
depends_on: []
max_retries: 3
---

## 背景 / 目标
「过审状态飞书同步」的匹配键是**包名**（本地项目 `package_name` ⇄ 飞书表「包名」列）。
本 plan 只打通「包名怎么进本地项目 meta」这条链路，不碰飞书、不碰 selection：
建项目时能写、批量导入文案能带、项目设置区端点能存。存量项目无此字段读时回落
空串、行为不变。见 `docs/superpowers/specs/2026-07-13-过审状态飞书同步-design.md`
的「数据结构 a」「包名录入」两节。

## 具体改动点
- [1] 改 `core/project_store.py` 的 `create_project`：新增关键字入参 `package_name=None`，
  非空（strip 后）时写 `meta["package_name"]`，空 / None 时不写该键（存量兼容，读方自行回落空串）。
  签名变为 `create_project(name, screenshots, titles, *, background=None, description=None, package_name=None)`。
- [2] 改 `core/batch_import.py`：
  - 新增识别「包名：」行的正则（中英文冒号兼容，形如 `包名：com.xxx` / `包名:com.xxx`），
    与现有 `_PAGE_RE` 平级。
  - `parse_titles_text` 的返回结构保持 `{norm_app: [t1..t4]}` 不破坏现有调用方，
    另起一个并行出口：改签名为返回 `(titles_map, package_map)`，其中
    `package_map: dict[归一化App名, str]`（只收有包名行的块）。**注意**：现有两处调用
    `app.py:3014`、`app.py:3051` 都要同步改成解包二元组（本步一并改，避免破调用方）。
  - `group_files_by_project` 新增可选入参 `package_map=None`，把命中包名并入每个 project：
    `project["package_name"] = package_map.get(norm, "")`。无包名则空串。
- [3] 改 `app.py` 的 `_create_project_from_plan`：从 `plan.get("package_name")` 读，
  非空时写 `meta["package_name"]`（与 create_project 同口径）。
- [4] 改 `app.py` 的 `api_project_profile`（POST 分支）：仿现有 `grade` 顶层字段写法，
  新增 `if "package_name" in request.form: proj["package_name"] = (request.form.get("package_name") or "").strip()`
  （空串也写，允许清空）；GET 分支返回体补 `"package_name": proj.get("package_name", "")` 供前端回填。
- [5] 扩充 `tests/test_project_store.py`：断言 `create_project(..., package_name="com.x")`
  落 `meta["package_name"]`；不传 / 传空时 meta 无该键或为空。
  （验收：`.venv/bin/python -m pytest tests/test_project_store.py`）
- [6] 扩充 `tests/test_batch_import.py`：`包名：` 行被解析进 package_map（中英文冒号各一例）、
  无包名块 package_map 无该键、`group_files_by_project` 带 package_map 时 project 有 package_name。
  （验收：`.venv/bin/python -m pytest tests/test_batch_import.py`）
- [7] 新增 `tests/test_package_name_api.py`：用 flask test client（仿 `tests/test_selection_api.py`）
  POST `/api/project/<pid>/profile` 带 `package_name=com.x` 后，GET 同端点返回体 `package_name==com.x`；
  空串可清空。（验收：`.venv/bin/python -m pytest tests/test_package_name_api.py`）

## 验收标准
- `.venv/bin/python -m pytest tests/test_project_store.py tests/test_batch_import.py tests/test_package_name_api.py` 全绿
- 无回归（`parse_titles_text` 改了返回签名，带上直接调用它的批量导入 api 测）：
  `.venv/bin/python -m pytest tests/test_batch_import.py tests/test_selection_api.py` 全绿
- 存量项目（meta 无 package_name）读 profile 端点不报错、回落空串

## 执行摘要
All steps complete and verified. Let me emit the step markers and final result.


## 执行摘要

按 plan 109「具体改动点」全部落地，打通「包名进本地项目 meta」这条链路，不碰飞书/selection。

**改了哪些文件**
- **`core/project_store.py`**：`create_project` 新增关键字入参 `package_name=None`，非空（strip 后）写 `meta["package_name"]`，空/None 不写（存量兼容）。
- **`core/batch_import.py`**：新增 `_PACKAGE_RE`（中英文冒号）；`parse_titles_text` 改返回 `(titles_map, package_map)`；`group_files_by_project` 新增 `package_map=None` 入参，命中包名并入 project。
- **`app.py`**：两处调用方（`api_batch_preview`/`api_batch_import`）同步解包二元组透传；`_create_project_from_plan` 从 `plan.get("package_name")` 写 meta；`api_project_profile` POST 写 `package_name`（空串也写，允许清空）、GET 返回体补该字段。
- **测试**：`test_project_store.py` +4、`test_batch_import.py`（现有 6 处调用同步解包 + 包名/package_map 共 5 用例）、新增 `test_package_name_api.py`（4 用例）。

**验收结果**
- `pytest tests/test_project_store.py tests/test_batch_import.py tests/test_package_name_api.py tests/test_selection_api.py` → **43 passed**（含无回归项）。
- 存量项目（meta 无 package_name）读 profile 端点回落空串，已由用例坐实。
