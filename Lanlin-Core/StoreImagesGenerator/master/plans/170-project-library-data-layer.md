---
id: 170-project-library-data-layer
title: 数据层——建项目库、模板瘦身、ProjectInput 来源分家（项目给 w/h/文案/截图池，模板给 tiles）
depends_on: []
max_retries: 3
---

## 背景 / 目标
当前 demo 的项目数据（project_name / slogan / app_desc / screenshots / canvas）全写死在每个模板 JSON 的 `sample_project` 段，由 `server.py:_project_input(tpl)` 读进 `ProjectInput`（server.py 第 67-87 行，docstring 已预告「并入主工具时改为从请求/项目库取」）。目标是把「内容」与「风格」分家：
- 新建 `projects/*.json` 项目库，每套含 `project_name / slogan / app_desc / screenshots池 / canvas{w,h}`（**不含 tiles**，w/h 是设备分辨率，跟截图走）。
- 模板 JSON 删掉整个 `sample_project` 段，把分格数提到顶层 `"tiles": N`（缺省 1，纯视觉、跟风格走）。
- `_project_input` 改成合并来源：项目给 w/h/文案/截图池，模板给 tiles，拼出 `ProjectInput`（其 `Canvas` 契约不变——所有 handler 照旧从 `ctx.shared.canvas` 读 w/h/tiles，一行不用改）。
- 本 plan 只做数据层与函数签名，保证 app 仍跑得起来（`_run_one_set`/`_run_batch` 先默认取第一套项目）；请求侧改造留给 171。

约束：真源唯一、无兜底默认。项目缺字段/模板缺 tiles 时构造即校验当场抛，由上游落 `.error.txt`。

## 具体改动点
- [1] 新增 `demo/collage_poster/projects/glow-board.json`：从现 `templates/dating.json` 的 `sample_project` 抽取——`id:"glow-board"`、`label:"Glow Board（约会正能量）"`、`project_name/slogan/app_desc` 照搬、`screenshots` 为 `dating_1~4.png` 四张池、`canvas:{ "w":1290, "h":2796 }`（不含 tiles）。
- [2] 新增 `demo/collage_poster/projects/pixel-meetup.json`：从现 `templates/pixelart-cards.json` 的 `sample_project` 抽取——`id:"pixel-meetup"`、`label` 自拟、文案照搬、`screenshots` 为 `pixelart_1.png` 单张池、`canvas:{ "w":1290, "h":2796 }`。（覆盖「4 张池」与「1 张池」两类，验证张数机制。）
- [3] 改 8 个模板 JSON（`templates/*.json`）：删除整个 `sample_project` 段；对原 `sample_project.canvas` 带 `tiles>1` 的（arched-window=5、four-panel-showcase=4、wide-canvas=4）在模板**顶层**加 `"tiles": N`，其余模板顶层加 `"tiles": 1` 或不加（缺省即 1）。steps 视觉逻辑一行不动。
- [4] 改 `demo/collage_poster/server.py`：新增 `_PROJECTS = _HERE / "projects"`、`_project_path(project_id)`、`_load_project(project_id)->dict`（读 JSON、缺文件/坏 JSON 抛）、`_list_projects()->list[dict]`（扫 `projects/*.json` 返回 `[{id,label,screenshots,canvas}]`，坏项目降级不拖垮列表，仿 `_list_templates`）。
- [5] 改 `server.py:_project_input`：签名改为 `_project_input(project: dict, tpl: dict) -> ProjectInput`——`project_name/app_desc/slogan/screenshots/canvas.w/canvas.h` 取自 `project`，`canvas.tiles` 取自 `tpl.get("tiles", 1)`。更新 docstring（去掉「随模板走 sample_project」旧描述）。
- [6] 改 `server.py:_run_one_set` / `_run_batch`：让调用链带上 `project` dict。本 plan 阶段 `generate` 尚未收 project_id，先在 `_run_batch` 入口默认 `project = _load_project(_list_projects()[0]["id"])`（取第一套），保证 app 跑得起来；真正从请求取留给 171。
- [7] 自检：`.venv/bin/python -c "from demo.collage_poster import server; p=server._load_project('glow-board'); import json; print(p['project_name'], len(p['screenshots']))"` 应打印 `Glow Board 4`；`grep -L '"tiles"' templates/four-panel-showcase.json` 应为空（即含 tiles）；`grep -c sample_project templates/*.json` 全 0。

## 验收标准
<!-- 改动触及 server._project_input（构造 ProjectInput）+ 模板 JSON 结构；下列测试手搓 ProjectInput/Canvas，验证 Canvas 契约与模板 run 未破。禁止裸全量 pytest。 -->
- `.venv/bin/python -m pytest tests/test_template_card_fan.py tests/test_template_four_panel_showcase.py tests/test_template_pixelart_cards.py` 全绿（模板 steps + Canvas 契约未破）
- 无回归：`.venv/bin/python -m pytest tests/test_engine.py tests/test_engine_reproduce.py` 全绿（引擎跑通 ProjectInput）
- 步骤 [7] 三条自检命令输出符合预期

## 执行摘要
All 7 change points implemented and self-checked.

执行摘要：把 demo 的「内容」与「风格」分家。新增项目库 `projects/glow-board.json`（4 张池）与 `pixel-meetup.json`（1 张池）；8 个模板删掉 `sample_project` 段、`tiles>1` 的在顶层加 `tiles`（arched-window/dream-vision-board=5、four-panel-showcase/wide-canvas=4）；`server.py` 新增 `_load_project`/`_list_projects`/`_project_path`，`_project_input` 改为 `(project, tpl)` 合并两源，`_run_batch` 默认取第一套项目。三条自检命令全对，`core/` 零改动。

验收测试：`test_template_four_panel_showcase.py` 10 passed、`test_template_pixelart_cards.py` 5 passed、`test_engine.py` 41 passed、`test_engine_reproduce.py` 7 passed。card-fan 有 1 个失败（`test_showcase_fg_uses_gemini_native_size`，温度 0.2 vs 0.6），我用 `git stash` 在未改的提交版 HEAD 上单跑同样失败，确认是前次提交遗留的模板/测试漂移、与本 plan 无关（本 plan 只删段、零值变动）。
