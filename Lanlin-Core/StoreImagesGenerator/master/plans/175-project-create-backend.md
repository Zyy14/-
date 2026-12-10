---
id: 175-project-create-backend
title: server.py 新增飞书导入 + 3 辅助函数 + POST /api/projects/create 端点，一步建项目 JSON
depends_on: []
max_retries: 3
---

## 背景 / 目标

collage_poster 的项目库（`projects/*.json`）目前只能手写 JSON。本 plan 为后端加一个
**同步建项目端点**：一次 `multipart/form-data` POST 收「飞书文档链接 + 项目名 + 截图」，
后端一气呵成——解析飞书文档拿 app 描述、存截图、调 `slogan.generate` 生成每张文案、
落盘 `projects/{id}.json`，任一步失败立即返回原因。只建项目，不触发生图。

复用已验证的 `core.feishu_import.{client, doc_parser, slogan}` 同步链路（参考
`scripts/feishu_import.py`）。collage_poster 单向依赖 core，只 import 不改 core。

设计文档：`docs/superpowers/specs/2026-08-10-collage-poster-upload-design.md`。

## 具体改动点

- [1] `demo/collage_poster/server.py` 顶部导入 feishu_import 模块：在现有兼容两种启动
  方式的 try/except 块内外都加 `from core.feishu_import import client as feishu_client`
  与 `from core.feishu_import import doc_parser, slogan`，与既有 core 导入风格一致；
  确认 `PIL.Image`、`json`、`request`、`jsonify`、`_HERE`、`_project_path` 已可用（缺则补）。

- [2] `server.py` 加 `_generate_project_id(project_name: str) -> str`：项目名转
  kebab-case slug + `%Y%m%d-%H%M%S` 时间戳（如 `glow-board-20260810-143052`）；
  若与现有 `projects/` 文件冲突则追加毫秒段 `...-143052-123` 重试到不撞。
  （验收：`.venv/bin/python -m pytest demo/collage_poster/tests/test_server_create_project.py -k generate_project_id`）

- [3] `server.py` 加 `_save_uploaded_screenshots(files) -> list[str]`：校验 content-type
  仅 png/jpeg、单文件 ≤ 10MB、数量 1–20 张、`PIL.Image.open` 可打开；文件名
  `<时间戳>_<uuid4前4位>_<sanitized原名>.png`，保存到 `_HERE/"screenshots"/filename`，
  返回 `["screenshots/xxx.png", ...]`；任一校验不过抛 `ValueError`。
  （验收：`.venv/bin/python -m pytest demo/collage_poster/tests/test_server_create_project.py -k save_uploaded`）

- [4] `server.py` 加 `_parse_docx_desc(docx_url: str) -> str`：用 `parse_wiki_url` 或
  `parse_docx_url` 规范化拿 token（拿不到返回 `""`）；wiki 节点走 `resolve_wiki_node`
  并校验 `obj_type == "docx"` 拿真实 docx token；`read_docx(...)` →
  `doc_parser.extract(blocks)` → 取 `info["description"]`；全流程 try/except，任何
  飞书 API/凭证异常返回 `""`。
  （验收：`.venv/bin/python -m pytest demo/collage_poster/tests/test_server_create_project.py -k parse_docx`）

- [5] `server.py` 加 `@app.post("/api/projects/create")` 端点 `create_project()`：
  按设计文档骨架编排——取 `docx_url`/`project_name`/`files`，缺必填 → 400
  `{"ok":False,"error":"缺少必填字段"}`；`_parse_docx_desc` 返空 → 400
  `"文档解析失败或为空"`；`_save_uploaded_screenshots` 抛 ValueError → 400 用其消息；
  `Image.open` 打开各截图 → `slogan.generate(app_desc, images, len(screenshots))`；
  组装 project_data（含 `id/label/project_name/app_desc/slogan/slogans/screenshots/
  canvas:{w:1290,h:2796}`）写 `_project_path(project_id)`；磁盘写失败 → 500
  `"项目保存失败"`；成功返回 `{"ok":True,"project_id":...,"message":"项目创建成功"}`。
  （验收：`.venv/bin/python -m pytest demo/collage_poster/tests/test_server_create_project.py`）

- [6] 新增 `demo/collage_poster/tests/test_server_create_project.py`：覆盖
  `_generate_project_id`（slug 规则、时间戳、冲突加毫秒段）、`_save_uploaded_screenshots`
  校验分支（类型/大小/数量越界/坏图各抛 ValueError；正常存盘返相对路径）、
  `_parse_docx_desc` 的规范化与容错（wiki/docx 两路、obj_type 非 docx、飞书异常→空串），
  以及端点四条失败路径 + 一条成功路径。飞书 `client`/`doc_parser` 与 `slogan.generate`
  全部 mock，不打真网络、不需 `.env`。用 Flask test client。
  （验收：`.venv/bin/python -m pytest demo/collage_poster/tests/test_server_create_project.py`）

## 验收标准
<!-- 只列本 plan「改动模块 + 其直接上游」对应的测试文件，禁止裸 pytest 全量。 -->
- `.venv/bin/python -m pytest demo/collage_poster/tests/test_server_create_project.py` 全绿
- 无回归（server.py 现有端点相关测试）：
  `.venv/bin/python -m pytest demo/collage_poster/tests/test_server_debug_layers.py demo/collage_poster/tests/test_server_create_project.py` 全绿
  （若 `grep -rln "server" demo/collage_poster/tests/` 命中其它 test_server*.py，一并纳入）
- `.venv/bin/python -c "import ast; ast.parse(open('demo/collage_poster/server.py').read())"` 无语法错误
- 手动可选：`.env` 配好飞书凭证后启动 `server.py`，`curl -F docx_url=... -F project_name=... -F files=@a.png POST /api/projects/create` 能在 `projects/` 落盘新 JSON

## 执行摘要
All steps complete and verified. Let me print step markers and the completion summary.


## 执行摘要

plan 175 完整实现：为 collage_poster 后端加了同步建项目端点 `POST /api/projects/create`，一次 `multipart/form-data` 收「飞书文档链接 + 项目名 + 截图」，后端一气呵成——解析飞书文档拿描述、存截图、调 `slogan.generate` 生成每张文案、落盘 `projects/{id}.json`，任一步失败立即返回原因。只建项目，不触发生图。`core/` 零改动，只 import 不改。

**改了 2 个文件：**

- `demo/collage_poster/server.py`：
  - **[1]** 顶部在 try/except 两分支内都加 `from core.feishu_import import client as feishu_client` 与 `from core.feishu_import import doc_parser, slogan`；补 `import io/re/uuid` 与 `from PIL import Image`（`json`/`request`/`jsonify`/`_HERE`/`_project_path` 均已在）。
  - **[2]** `_generate_project_id`：项目名转 kebab-case slug（`[^a-z0-9]+→-`、空名回落 `project`）+ `%Y%m%d-%H%M%S` 时间戳；撞名追加毫秒段 `...-143052-123` 重试到不撞。
  - **[3]** `_save_uploaded_screenshots`：校验数量 1–20、content-type 仅 png/jpeg、单文件 ≤10MB、`Image.open(...).verify()` 可打开；文件名 `<时间戳>_<uuid4前4位>_<sanitized原名>.png` 存到 `screenshots/`，返回相对路径池；任一不过抛 `ValueError`。
  - **[4]** `_parse_docx_desc`：`parse_wiki_url` 命中 → `resolve_wiki_node` + 校验 `obj_type=="docx"`，否则 `parse_docx_url` 走直链；`read_docx`→`doc_parser.extract`→`info["description"]`；全流程 try/except 任何异常回落 `""`。
  - **[5]** `@app.post("/api/projects/create")`：四条失败路径（缺必填→400「缺少必填字段」、文档空→400「文档解析失败或为空」、截图 ValueError→400 用其消息、磁盘 OSError→500「项目保存失败」）+ 成功组装 project_data（`id/label/project_name/app_desc/slogan/slogans/screenshots/canvas`）落盘返 `{ok,project_id,message}`。
- **[6]** 新增 `demo/collage_poster/tests/test_server_create_project.py`（19 例）：`_generate_project_id`（格式/空名回落/特殊字符/撞名加毫秒段）、`_save_uploaded_screenshots`（正常存盘 + 无文件/超量/坏类型/超大/坏图五条 ValueError 分支）、`_parse_docx_desc`（wiki/docx 两路 + obj_type 非 docx + 飞书异常回落）、端点四条失败路径 + 一条成功路径。飞书 `client`/`doc_parser` 与 `slogan.generate` 全 mock，不打网络、不需 `.env`，用 Flask test client。

**验收结果**（全部实跑通过）：

- `pytest test_server_create_project.py` — **19 passed**。
- 步骤级验收 `-k generate_project_id`(4) / `-k save_uploaded`(6) / `-k parse_docx`(4) 各绿。
- 无回归 `test_server_debug_layers.py + test_server_create_project.py + test_server_projects_api.py`（grep `"server"` 命中的 test_server*.py 全纳入）— **39 passed**。
- `ast.parse(server.py)` — 无语法错误。
- `git status` 确认本 plan 只碰上述 2 个文件。

一处实现细节：端点在 slogan 生成前 `Image.open(_HERE/s)` 打开截图，故「磁盘写失败」测试须先在 tmp 下放好截图文件、再 mock `Path.open` 抛 OSError，才精确命中落盘分支而非提前 FileNotFound。飞书凭证在 `.env`，真实文档解析属手动可选验收。
