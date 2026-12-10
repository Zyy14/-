---
id: 171-projects-api-endpoints
title: 后端端点——项目列表 + 截图静态服务 + generate 收 project_id/有序 screenshots 并校验
depends_on: [170-project-library-data-layer]
max_retries: 3
---

## 背景 / 目标
170 已把项目数据落到 `projects/*.json` 并让 `_project_input(project, tpl)` 合并来源，但 `generate` 还在默认取第一套项目。本 plan 打通请求侧：前端要能列项目、看截图缩略图，并把「选定的项目 + 按序选好的截图」提交给后端。

关键约束（截图张数陷阱）：模板 steps 里按固定下标 `load_asset{from:"screenshots",index:N}` 硬取，不同模板需要的张数不同（= steps 里最大 screenshot index + 1，记为 `need`；dating/arched-window/card-fan/dream-vision-board/four-panel-showcase/wide-canvas=4，meetup/pixelart-cards=1）。因此 `/generate` 必须校验：提交的 screenshots 张数**恰等于** need、且每张都属于该项目的截图池，否则 400，不能放行到 IndexError。

## 具体改动点
- [1] 改 `server.py`：新增纯函数 `_template_need(tpl)->int`——扫 `tpl["steps"]` 里所有 `type=="load_asset" 且 params.from=="screenshots"` 的 `params.index`，返回 `max(index)+1`；无此类 step 时返回 0。
- [2] 改 `server.py:_list_templates`：每条附带 `need`（调 `_template_need`）与 `tiles`（`tpl.get("tiles",1)`），即返回 `[{id,label,need,tiles}]`。坏模板降级项 need 缺省 0。
- [3] 新增 `GET /projects` 端点：返回 `{"projects": _list_projects()}`，每条含 `{id,label,screenshots,canvas}`（screenshots 为相对路径池，供前端出缩略图）。
- [4] 新增 `GET /assets/<path:relpath>` 端点：仿现有 `/outputs/<path>`（server.py 第 354 行），把相对路径经 `_resolve_asset` 解析后 `send_file`；**必须校验解析后路径在 `_HERE` 之内**（防目录穿越），越界返回 403/404。仅用于前端预览 `screenshots/*` 缩略图。
- [5] 改 `server.py:generate`（第 274-305 行）：从 body 读 `project_id`（必填）与 `screenshots`（list[str]，按序）。校验链：project_id 存在（否则 400）→ 加载 project → `need=_template_need(tpl)` → 若 `len(screenshots)!=need` 返回 400（附提示「本模板需 N 张，收到 M 张」）→ 每张须在 `project["screenshots"]` 池内（否则 400「非该项目截图」）。
- [6] 改 `server.py`：把校验后的「有序 screenshots」注入——构造一个 `project_effective = {**project, "screenshots": 选定的有序列表}`，透传给 `_run_batch → _run_one_set → _project_input(project_effective, tpl)`。移除 170 里「默认取第一套」的临时兜底。
- [7] 自检：`grep -n '"/projects"\|"/assets/\|_template_need' server.py` 应命中新端点/函数；起服务后 `curl -s localhost:PORT/templates` 每条含 `need`。

## 验收标准
<!-- 改动集中在 server.py 端点层；新增专项测试 + 带上既有 server 测试防回归。禁止裸全量 pytest。 -->
- 新增 `tests/test_server_projects_api.py`，用 Flask test client 覆盖：`GET /projects` 返回含 id/label/screenshots；`/templates` 每条含 `need`；`_template_need` 对 dating（4）与 pixelart（1）返回正确值；`/generate` 张数不符返回 400；`/generate` 提交池外截图返回 400；`/assets` 目录穿越（如 `../../etc/passwd`）不返回文件。命令：`.venv/bin/python -m pytest tests/test_server_projects_api.py`
- 无回归：`.venv/bin/python -m pytest tests/test_server_debug_layers.py` 全绿
- 步骤 [7] 自检输出符合预期

## 执行摘要
plan 171 已完整实现并通过全部验收。

改动集中在请求侧：`server.py` 新增 `_template_need`（按 `load_asset(screenshots)` 最大下标 +1 算需图张数）、`/projects`、`/assets`（含目录穿越防护）三处端点/函数，`_list_templates` 每条附 `need`/`tiles`，`generate` 收 `project_id`+有序 `screenshots` 并做「张数恰等于 need + 每张属项目池」校验挡 IndexError，`_run_batch` 改由请求侧传入项目、移除 170 的默认兜底。

验收：新增 `test_server_projects_api.py` 11 passed、`test_server_debug_layers.py` 7 passed 无回归、步骤 [7] grep/端点自检全对，`core/` 零改动。
