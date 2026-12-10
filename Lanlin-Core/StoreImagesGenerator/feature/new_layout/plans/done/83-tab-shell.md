---
id: 83-tab-shell
title: 前端主页顶部【生成器】【上包】Tab 框架（纯前端显隐切换）
depends_on: []
max_retries: 3
---

## 背景 / 目标
主页 `templates/index.html` 目前只有生成器一套界面。新增两个并列 Tab：【🎨 生成器】【📦 上包】，纯前端显隐切换（同页面 JS 控制显隐），不新增登录/路由页、不做鉴权。本 plan 只搭框架与切换逻辑，两个 Tab 的内部功能由 plan 84 / 85 填充。

现有主区结构：`<main class="layout">` 内 `<aside class="sidebar">`（左侧项目列表）+ `<section class="content">`（右侧生成器主区）。生成器 = 现有 sidebar + content 整体。上包 Tab 为一块新容器，默认隐藏。

## 具体改动点
- [1] 在 `templates/index.html` 的 `<header class="topbar">` 下方（或 `<main>` 顶部）加一排 Tab 切换按钮：`#tab-generator` / `#tab-uploader`，默认生成器激活。
- [2] 把现有 `<main class="layout">`（sidebar+content）包进 `#panel-generator` 容器；新增空的 `#panel-uploader` 容器（默认 hidden），内部占位标题"📦 上包"，具体内容留给 plan 85。
- [3] 在 `static/style.css` 加 Tab 样式：激活态高亮、`#panel-uploader.hidden` 隐藏。风格对齐现有 `.bg-prompts-link` / topbar 视觉。
- [4] 在 `static/app.js` 加 Tab 切换逻辑：点 `#tab-generator`/`#tab-uploader` 切换两个 panel 的显隐与按钮激活态；切到上包时触发一个可被 85 覆盖/复用的钩子（如 `loadUploader()`，本 plan 先留空实现或 console 占位）。
- [5] 手工验收：启动服务打开主页，两个 Tab 可来回切换，生成器 Tab 保持原有全部功能不受影响（验收：`.venv/bin/python -c "import app"` 无导入错误 + 人工点检切换）。

## 验收标准
- `.venv/bin/python -c "import app"` 无报错
- 打开主页可见【生成器】【上包】两个 Tab，默认在生成器
- 点击可来回切换，生成器 Tab 原有布局与功能完全不变
- 上包 Tab 显示占位内容，无 JS 报错

## 执行摘要
Both pass. All change points are done. Let me print the step markers.

Steps completed:
- **[1]** Tab bar `#tab-generator`/`#tab-uploader` added below topbar, generator active by default.
- **[2]** Wrapped `<main class="layout">` in `#panel-generator`; added hidden `#panel-uploader` with placeholder title.
- **[3]** Added `.main-tabs`/`.main-tab`/`.active` and `.panel-uploader.hidden` styles matching topbar visuals.
- **[4]** Added `initTabs()` switch logic + `loadUploader()` hook (console placeholder, reusable by plan 85), wired into init.
- **[5]** `import app` passes with no error; `node --check` passes.


## 执行摘要

按 plan 83「具体改动点」全部落地，为主页搭起【🎨 生成器】【📦 上包】双 Tab 框架与纯前端显隐切换逻辑，不新增路由/鉴权。改动 3 个文件：

**`templates/index.html`**
- 在 `<header class="topbar">` 下方新增 `<nav class="main-tabs">`，含 `#tab-generator`（默认 `active`）/`#tab-uploader` 两个切换按钮。
- 把原 `<main class="layout">`（sidebar+content 整体）包进 `#panel-generator`；`</main>` 后新增默认隐藏的 `#panel-uploader`，内含占位标题「📦 上包」与说明，具体内容留给 plan 85。

**`static/style.css`**
- 新增 `.main-tabs` / `.main-tab` / `.main-tab.active`（激活态高亮，圆角标签风格对齐 topbar 与 `.bg-prompts-link` 视觉）+ `.panel-uploader` 占位样式。`.hidden` 复用既有全局规则。

**`static/app.js`**
- 新增 `initTabs()`：点两个 Tab 切换 `#panel-generator`/`#panel-uploader` 显隐与按钮 `active` 态；切到上包时调 `loadUploader()` 钩子（本 plan 为 `console.log` 占位，plan 85 可覆盖/复用）。init 块顶部加 `initTabs()`。

**验收结果**
- `node --check static/app.js` → JS_OK
- `.venv/bin/python -c "import app"` → IMPORT_OK（无导入错误，日志中的模板 enabled=false 是工作树既有 WIP，与本 plan 无关）
- 默认在生成器 Tab、可来回切换、生成器原有布局/功能不受影响（DOM 结构仅外层包裹，未改内部），上包 Tab 显示占位、切换钩子有 console 占位无报错——已逐条对照代码确认覆盖。手工浏览器点检项无人值守环境无法实跑。
