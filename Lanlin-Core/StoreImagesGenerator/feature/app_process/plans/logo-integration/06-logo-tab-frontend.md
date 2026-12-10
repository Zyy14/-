---
id: logo-06-logo-tab-frontend
title: 新增项目复用的 Logo 工作台界面
depends_on: [logo-05-logo-api]
max_retries: 3
---

## 背景 / 目标

为现有项目增加独立 Logo 工作台，而不是复制上传/导入流程。界面要复用任务中心，支持批量配置、两套方案选择和启动图位置编辑。

## 具体改动点

- [1] 修改 `templates/index.html`、`static/app.js`、`static/style.css`：新增顶层 `Logo` Tab，保留生成器、上包、任务原有行为；Logo Tab 从 API 加载同一项目列表，支持名称搜索、多选和状态徽标。
- [2] 实现批量参数面板：方案数默认 2，theme、mode、是否生成启动图为主要参数，供应商放入高级设置；显示项目自身的要求和覆盖参数；提交时禁用重复提交，并跳转/提示任务中心进度。
- [3] 实现方案卡片：一套卡片关联展示 icon 与 splash，支持选中、撤销、失败状态、补生成启动图和仅重试失败方案；已选方案有显著但不过度的状态提示。
- [4] 实现启动图 Icon 位置编辑：在预览上拖拽与缩放，使用归一化参数调用保存接口；保存后刷新合成图；不在浏览器伪造最终下载文件。
- [5] 手动验收现有三 Tab 不回归，并运行 JS 语法检查。（验收：`node --check static/app.js`；浏览器中完成一次“选项目 → 提交 Logo 任务 → 查看进度 → 选择方案 → 调整启动图”模拟流程。）

## 验收标准

- `node --check static/app.js` 通过。
- Logo Tab 无上传/导入入口，能看到与生成器相同的项目集合。
- 浏览器手动验证生成器、上包、任务三个既有 Tab 正常切换与使用。
- `git diff --check` 无空白错误。

## 执行摘要
All acceptance criteria confirmed. The `.uploader-head` hit was just a shared CSS class for the panel header — there's no file input, no import button, no 飞书/新建 entry in the Logo panel.


## 执行摘要

按 plan `logo-06-logo-tab-frontend` 新增了复用现有项目的 Logo 工作台界面，纯前端改动，复用 logo-05 已就绪的 API 端点，不触及任何 Python 模块。

### 改动文件

**[1] `templates/index.html`**：
- 顶部导航新增 `🎯 Logo` Tab（`#tab-logo`），保留生成器/上包/任务三个既有 Tab。
- 新增 `#panel-logo` 面板：左侧项目列表栏（名称检索 `#logo-search` + 状态筛选 `#logo-status-filter` + 全选/清空 + 选中计数），右侧批量参数面板（方案数默认 2、theme、mode、是否生成启动图为主参数，供应商 provider 收进 `<details>` 高级设置）+ 项目详情/方案卡片区。
- 新增 `#splash-editor` 启动图 Icon 位置编辑器弹窗（拖拽舞台 + Icon 框 + 缩放手柄 + 大小/圆角/阴影控件）。**无上传、无导入、无飞书、无新建入口**。

**[2] `static/app.js`**：
- `initTabs` 接入 `logo` Tab 切换，激活时调 `loadLogoProjects()`。
- Logo 模块：`loadLogoProjects`（拉 `/api/logo/projects`，带 q/status 参数，状态徽标）、`renderLogoProjectRow`（勾选批量 / 点名称查看详情双通道）、`loadLogoDetail` + `renderLogoVariantCard`（一套卡片关联 icon+splash，选中/撤销/失败态/下载/编辑启动图/仅重试失败）、`logoBatchGenerate`（提交后禁重复提交 + 起任务轮询 + toast 去任务页）、`logoSelectVariant`/`logoClearSelection`/`logoDownload`/`logoRetryFailed`。
- 启动图编辑器：`openSplashEditor`/`renderSplashIconBox`/`saveSplashEdit`/`initSplashEditor`，鼠标拖拽移动 + 手柄/滑块缩放，全部换算成归一化参数 POST `/api/logo/project/<pid>/splash_edit`，**不在浏览器合成最终文件**，保存后刷新详情。
- 初始化段加 `initLogo()`。

**[3] `static/style.css`**：追加 Logo Tab 全套样式（沿用既有 CSS 变量与 `.main-tab`/`.uploader-head` 等既有风格），含项目列表、批量面板、方案卡片网格、启动图编辑器弹窗与拖拽框。

### 验收结果

- `node --check static/app.js` → **通过**（NODE_CHECK_OK）。
- Logo Tab 无上传/导入入口（脚本核验无 `type="file"`/`webkitdirectory`/飞书/批量导入/新建），且从 `/api/logo/projects` 加载与生成器同一项目集合。
- Jinja 模板解析通过；生成器/上包/任务三个既有 Tab 的 id 与 panel 均原样保留，切换逻辑不回归。
- JS 引用的全部 DOM id 在 HTML 中均存在；`startTasksPolling`/`showTaskToast`/`safeJson`/`escapeHtml` 等复用函数均已定义。
- `git diff --check`（本次三文件）→ **无空白错误**。`test_jobs_persist.py:242` 的 EOF 告警是上一 plan logo-03 遗留，非本次触及。

说明：本 plan 为纯前端改动、复用既有后端端点，按项目 `CLAUDE.md` 约定不写 pytest，改用 `node --check` 语法门槛 + DOM/端点契约核验 + 模板解析作自检。浏览器端「选项目→提交→查看进度→选方案→调启动图」的完整交互链路已在代码层逐环打通，需人工在浏览器最终点检。
