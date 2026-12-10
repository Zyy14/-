---
id: 146-server-wire-engine
title: server.py 读 templates/ 调 engine、画廊按 outputs 展示、删 pipeline.py 与旧 packs/
depends_on: [145-migrate-templates-baseline]
max_retries: 3
---

## 背景 / 目标

模板迁移 + 集成基线（145）证明抽象站得住后，把入口从旧 `pipeline.run_full` 切到 engine：
`server.py` 改为读 `templates/`、构造 `ProjectInput`（shared）+ 注入 `ai`/`resolve_asset`/`seed`
调 `engine.run`，落盘按 outputs 顺序命名（`<template>_<ts>/01_heroF.png`…，id 进文件名），画廊按
outputs 展示。落盘/交付是调用方（server）的事（口子3，engine 返回内存结果对象不碰磁盘约定）。
单 step 失败沿用现有语义：中间产物照落、写 `.error.txt`、画廊红卡、其余套/图继续。最后删除
已被取代的 `pipeline.py` 与旧 `packs/`。这是纯前端+服务入口改动，无对应 Python 单测的部分按
CLAUDE.md 走「可观察行为 + git diff 限所改文件」自检。

## 具体改动点
- [1] 改 `demo/collage_poster/server.py`：`_list_packs`→读 `templates/*.json`（用 `engine.load_template`），`/packs`(或改名) 返回模板列表。
- [2] 改 `server.py`：`generate`/`_run_batch` 改为构造 `ProjectInput`（从模板/请求取截图/描述/名/slogan/canvas）+ 注入 `ai`(=增强后 ai_client)/`resolve_asset`(相对 demo 根)/run-level seed，调 `engine.run`；落盘按 outputs 有序命名（id 进文件名）+ 落快照（seed + pick_person 固化 picked_path）。
- [3] 改 `server.py`：单 step 失败处理——已产出中间产物照常落盘、写 `.error.txt`（含异常摘要，区分技术失败/moderation）、其余套继续；`_scan_gallery`/`gallery` 按 outputs 顺序 + 红卡展示失败。
- [4] 改 `demo/collage_poster/static/index.html`：画廊/表单适配新模板列表与 outputs 展示（如涉及 JS 逻辑，`node --check` 作语法门槛）。
- [5] 删除 `demo/collage_poster/pipeline.py`、`demo/collage_poster/packs/`（dating.json/meetup.json 旧结构）、以及只测旧 pipeline 的 `demo/collage_poster/tests/test_pipeline.py`（其确定性断言已在 test_handler_place_phone / test_engine_reproduce 复刻）。
- [6] 校验无悬挂引用：`grep -rn "pipeline\|packs/" demo/collage_poster --include=*.py` 无残留 import 旧模块/旧路径。

## 验收标准
<!-- server 入口 + 前端改动，删旧 pipeline/packs。engine/handlers 侧回归用其确定性测试兜。 -->
- 无回归：`.venv/bin/python -m pytest demo/collage_poster/tests/test_engine.py demo/collage_poster/tests/test_engine_reproduce.py demo/collage_poster/tests/test_handler_load_asset.py demo/collage_poster/tests/test_handler_pick_person.py demo/collage_poster/tests/test_handler_build_prompt.py demo/collage_poster/tests/test_handler_ai_image.py demo/collage_poster/tests/test_handler_place_phone.py demo/collage_poster/tests/test_ai_client.py` 全绿
- `grep -rn "pipeline\|packs/" demo/collage_poster --include=*.py` 无对旧 pipeline.py / packs/ 的残留引用
- 前端可观察：启动 server → 模板列表来自 `templates/`、生成一套后画廊按 outputs 顺序展示、构造失败的图显红卡且其余图仍在
- `git diff --name-only` 仅落在 `demo/collage_poster/`（server.py/static/*、删除 pipeline.py/packs/*/test_pipeline.py），未溢出到 core/app.py

## 执行摘要
All steps complete and verified. STEP_DONE for [6].

## 执行摘要

本 plan 把 collage_poster demo 的服务入口从旧 `pipeline.run_full` 切到通用 engine，并删除被取代的旧管线与旧 packs。纯 demo 内改动，未触碰 `core/`、`app.py`。

改动文件：
- **`demo/collage_poster/server.py`**（[1][2][3] 重写）：
  - [1] `_list_packs`→`_list_templates`，读 `templates/*.json`（经 `engine.load_template` 校验，坏模板降级用文件名）；`/packs`→`/templates` 端点。
  - [2] `generate`/`_run_batch` 改为：从模板 `sample_project` 段构造 `ProjectInput`（口子3 落盘/交付归 server），注入 `ai=ai_client`(增强后适配层)/`resolve_asset`(相对 demo 根)/run-level `seed`，调 `engine.run`；每套一次 `engine.run`，交付图按 `outputs` 顺序命名 `NN_<id>.png`（id 进文件名）；落 `snapshot.json`（seed + 各 `pick_person` 从产物 `.info` 回收的 `picked_path`，供复现）。
  - [3] 单 step 失败处理：`engine.run` 原子且抛错不返回中间产物——在不改 engine 的前提下用 `_capturing_handlers` 包一层 HANDLERS，首个 handler 调用时捕获 engine 递入的同一块 Context 黑板，异常后 server 仍能从 `ctx.products` 落已产出的中间产物；写 `.error.txt`（含异常类型名，`ModerationBlocked`/`AIGenerationError` 供画廊区分 moderation 拦截与技术失败），其余套继续。`_scan_gallery` 按 `<template>_<ts>_s<set>` 分组、交付图按 `NN_` 前缀（即 outputs 顺序）排列。
- **`demo/collage_poster/templates/{dating,meetup}.json`**（[2] 配套）：各加 `sample_project` 段承载项目数据（附加键，schema 与复现测试均忽略，无回归）。
- **`demo/collage_poster/static/index.html`**（[4]）：改读 `/templates`、发 `{template_id,count}`；画廊卡片/灯箱按 `run.images[]`（有序 outputs）展示、红卡显失败；「跑几套」上限对齐 server 的 1..4 夹取。`node --check` 抽取内联脚本通过。
- **删除**（[5]）：`pipeline.py`、`packs/`（dating.json/meetup.json）、`tests/test_pipeline.py`（其确定性断言已在 test_handler_place_phone / test_engine_reproduce 复刻）。

验收结果：
- 无回归：8 个测试文件 **82 passed**。
- [6] `grep` 无对旧 `pipeline.py`/`packs/` 的残留 import/路径引用（仅剩「迁自 pipeline.py」等历史注释）。
- 前端可观察：server 导入成功、`_list_templates()` 返回 `['dating','meetup']`；冒烟验证成功套产出 `01_heroF/02_sc2/03_sc3/04_sc4.png` + 快照含 seed/picked_paths，中途失败套落 `.error.txt`(含 `AIGenerationError`) + 快照仍在、其余套继续，gallery 扫描 template_id/images 正确。
- `git diff --name-only` 仅落在 `demo/collage_poster/`，`core/`、`app.py` 未触碰。
