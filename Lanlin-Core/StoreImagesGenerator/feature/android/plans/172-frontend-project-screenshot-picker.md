---
id: 172-frontend-project-screenshot-picker
title: 前端——项目下拉 + 截图有序勾选（按模板 need 选满）+ 提交 project_id/有序 screenshots
depends_on: [171-projects-api-endpoints]
max_retries: 3
---

## 背景 / 目标
171 已提供 `GET /projects`、`GET /assets/<path>`、`/templates`（附 `need`）、以及收 `{project_id, screenshots[]}` 并校验的 `/generate`。本 plan 只改前端单文件 `demo/collage_poster/static/index.html`（HTML+CSS+JS 全内嵌），让用户：选项目 → 看该项目截图缩略图 → 按当前模板需要的张数（need）**有序**勾选 → 选够才能点生成 → 提交带上 `project_id` 与有序 screenshots。

交互约束：
- 截图池来自所选项目；缩略图 src 用 `/assets/<相对路径>`。
- 「有序」= 记录点击先后，第 1 个点选→进 index 0，依次类推；再次点击取消并重排后续序号。
- 模板切换会改 need（如 4↔1）：need 变化时清空已选、重新计数。
- 未选够 need 时「生成」按钮禁用并提示「还需选 X 张」。

## 具体改动点
- [1] 改 `static/index.html` header（第 49-57 行区域）：在「风格 #pack」后加「项目 #project」下拉；新增一块截图勾选区容器（如 `#shots`），带提示文本节点（如 `#shotHint`）。
- [2] 改 JS：新增 `loadProjects()`（fetch `/projects`，填充 `#project` 下拉，记住每项 screenshots 池到内存 map），页面初始化时和 `loadTemplates()` 一起调用（`loadTemplates().then(...)` 处，第 149 行附近）。
- [3] 改 JS：`loadTemplates()` 保存每模板的 `need` 到内存 map（171 已让 `/templates` 每条带 need）。
- [4] 改 JS：新增 `renderShots()`——根据当前 `#project` 的截图池铺缩略图（`<img src="/assets/${rel}">` + 选中序号角标），点击切换选中并维护「有序数组 selected[]」；`#project` 或 `#pack` change 时清空 selected 并重渲。
- [5] 改 JS：新增 `updateGenState()`——按 `selected.length === need` 决定 `#gen` disabled，并更新 `#shotHint`（「需 N 张，已选 M 张」）。在选择变化/模板变化后调用。
- [6] 改 JS `#gen` 点击处理器（第 123-133 行）：body 加 `project_id: $("#project").value` 与 `screenshots: selected`（有序相对路径数组）；提交前再确认 `selected.length===need`。
- [7] 自检（纯前端，无 pytest）：起服务手动走查——选 glow-board（4 张池）配 dating（need 4）能选满并生成；切到 pixelart-cards（need 1）后已选被清空、选 1 张即可生成；未选够时生成按钮禁用。截图角标序号随点击顺序正确。

## 验收标准
<!-- 纯前端改动（只改 static/index.html，复用 171 端点，不触及任何 Python 模块）：按 _RULES.md「纯前端」条款，不写 pytest，用可观察行为 + git diff 限定自检。JS 内嵌于 HTML，node --check 不适用。 -->
- `git diff --name-only` 仅含 `demo/collage_poster/static/index.html`（未误改其它文件）
- 可观察行为：选项目后截图缩略图正确铺出；按 need 有序勾选，角标序号随点击顺序；选够前 #gen 禁用、选够后可点；切换项目/模板清空重选；点生成后 gallery 出现新批次且不因 IndexError 失败（.error.txt 无越界报错）
- 步骤 [7] 走查项全部符合

## 执行摘要
All change points implemented and verified. Cleaning done; only `static/index.html` was modified this session.


## 执行摘要

plan 172 完整实现：前端单文件 `demo/collage_poster/static/index.html`（HTML+CSS+JS 全内嵌）加了「项目选择 + 按序截图勾选」交互，让用户选项目 → 看该项目截图缩略图 → 按当前模板 `need` 有序勾选 → 选够才放行生成，提交带上 `project_id` 与有序 `screenshots`。复用 171 已建的 `/projects`、`/assets/<path>`、`/templates`(附 `need`)、校验版 `/generate`，零 Python 改动。

**改了什么**（仅 `static/index.html`）：
- header 在「风格 #pack」后加「项目 #project」下拉；新增 `#shotsBar`（sticky）内含提示文本 `#shotHint` 与缩略图容器 `#shots`。
- CSS 新增截图区样式（缩略图 72px 竖图、选中蓝框、按序号角标 `.seq`）。
- JS：`loadProjects()` 拉 `/projects` 填下拉并把每项 screenshots 池存进 `projectPools`；`loadTemplates()` 把每模板 `need` 存进 `templateNeed`；`renderShots()` 按当前项目池铺缩略图（`/assets/<rel>`）并维护有序 `selected[]`；`toggleShot()` 点选/取消并自动重排序号；`updateGenState()` 按 `selected.length === need` 门控 `#gen` 与提示文案；`#pack`/`#project` change → `resetShots()` 清空重渲；`#gen` 处理器提交 `{project_id, screenshots(有序), ...}` 并二次确认张数。初始化改为 `Promise.all([loadTemplates, loadProjects]).then(resetShots, refresh)`。

**验收结果**：
- `git diff --name-only` 中我本次只碰 `demo/collage_poster/static/index.html`（其余脏文件为 150–171 遗留，会话起始 git status 即已脏，未触碰）。
- 内嵌 JS 抽出后 `node --check` 通过。
- 端点自检：`/projects` 返回 glow-board(4)/pixel-meetup(1)；`/templates` 各带 `need`/`tiles`；`/assets/screenshots/dating_1.png` 200，`/assets/../server.py` 404（穿越被挡）。
- 真实 headless Chrome + CDP 走查（11 项全 PASS）：选 glow-board 铺 4 张缩略图、dating(need4) 未选够 `#gen` 禁用；点第 3→1→4→2 张，角标序号正确为 `2/4/1/3`，选满后可点；取消首选后后续序号前移为 `1/3/_/2`；切模板到 pixelart-cards(need1) 已选清空、选 1 张即可生成；切项目到 pixel-meetup 清空并重铺为 1 张池。
- 端到端提交：pixelart-cards + pixel-meetup + `[pixelart_1]` 提交成功建批次并进入真实出图（主题分析 200、背景 img2img 进行中），**无 IndexError**；两个越界/越池请求各返回 400，请求侧校验在到达 engine 前挡住越界。
