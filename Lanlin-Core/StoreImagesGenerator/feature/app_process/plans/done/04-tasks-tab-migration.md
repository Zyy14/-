---
id: 04-tasks-tab-migration
title: 新增「📋 任务」主 Tab，弹窗式任务中心搬成常驻页
depends_on: [01-retry-promote-to-job]
max_retries: 3
---

## 背景 / 目标
把右上角弹窗式任务中心搬成第三个常驻主 Tab「📋 任务」，运行中徽标移到 Tab 标题上，轮询逻辑改为「始终刷徽标 + 占用集，任务 Tab 激活时才刷列表 DOM」——占用集必须始终计算（结果卡防重复依赖它，与 Tab 是否打开无关）。本 plan 只做搬家与轮询基建，占用集的消费（结果卡占位）留给 plan 05。依赖 01（retry 已进 `/api/batch_jobs`）。纯前端改动。

## 具体改动点
- [1] 改 `templates/index.html`：顶部 tab 栏（约 40 行）在 `tab-uploader` 后加 `<button id="tab-tasks" class="main-tab">📋 任务<span id="tab-tasks-badge" class="task-center-badge hidden">0</span></button>`；新增面板 `<div id="panel-tasks" class="hidden">`，内含常驻容器 `<div id="task-center-list" class="task-center-list"></div>` 与原提示文案。
- [2] 改 `templates/index.html`：删除右上角 `task-center-open` 按钮（约 24 行）与弹窗 `task-center-modal`（约 311 行整块），及其内部 close 按钮/hint（这些迁进 panel-tasks）。
- [3] 改 `static/app.js` `initTabs`（约 4371 行）：把两 Tab 的 `activate` 扩成三态——`which ∈ {generator, uploader, tasks}`，切换三个 panel 的 hidden 与三个 tab 的 active；`tab-tasks` 点击时 `activate('tasks')` 并立即 `refreshTasks()` 刷一次列表。
- [4] 改 `static/app.js`：删 `openTaskCenter`/`closeTaskCenter`（约 4036-4045）及 `task-center-open`/`task-center-close`/`task-center-modal` 的事件绑定（约 3786-3789）。`renderTaskList` 渲染目标 `#task-center-list` 保留（现在在 panel-tasks 内）。
- [5] 改 `static/app.js` `refreshTasks`（约 4059 行）：`updateTaskBadge(running)` 始终调用；列表渲染条件从「弹窗未隐藏」改为「`#panel-tasks` 未隐藏（任务 Tab 激活）」。为 plan 05 预留：在 refreshTasks 里始终基于 jobs 计算占用集（本 plan 可先算并存到模块级变量 `window`/闭包变量，plan 05 消费），不因 Tab 隐藏而跳过。
- [6] 改 `static/app.js` `updateTaskBadge`（约 4089 行）：徽标目标从 `#task-center-badge` 改为 `#tab-tasks-badge`（Tab 标题上的徽标）。
- [7] 改 `static/style.css`：给 `#panel-tasks`、`tab-tasks-badge`（Tab 内徽标定位）补必要样式，复用现有 `.task-center-list`/`.task-center-badge`/`.main-tab` 规则，避免新造重复样式。

## 验收标准
<!-- 纯前端：只改 index.html / app.js / style.css，复用既有 /api/batch_jobs，不触及 Python 模块 -->
- `node --check static/app.js` 通过（语法门槛）
- 前端可观察行为：出现第三个主 Tab「📋 任务」，点击切到 panel-tasks，原弹窗式入口/弹窗已消失
- 有运行中任务时「📋 任务」标题上显示数字徽标；轮询期间徽标始终随 running 数刷新（即便当前在生成器 Tab）
- 任务列表仅在任务 Tab 激活时渲染 DOM，切走后不重复渲染但徽标仍更新
- `git diff --stat` 仅涉及 `templates/index.html`、`static/app.js`、`static/style.css`

## 执行摘要
已完整实现 plan 04 的全部改动点并通过验收。

把弹窗式任务中心搬成了第三个常驻主 Tab「📋 任务」：徽标移到 Tab 标题上、每轮轮询始终刷新（不因当前在哪个 Tab 而停），列表 DOM 仅在任务 Tab 激活时渲染。同时为 plan 05 预留了 `busySlots` 占用集，每轮基于运行中任务的 targets 始终计算。仅改了 `templates/index.html`、`static/app.js`、`static/style.css` 三个前端文件，`node --check` 通过。
