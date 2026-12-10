---
id: 202-review-stats-tab-frontend
title: 首页新增「过审统计」Tab（时间筛选 / 维度切换 / 明细 / 同步）
depends_on: [201-review-stats-endpoint]
max_retries: 3
---

## 背景 / 目标
在首页第 5 个主 Tab 展示 `GET /api/review_stats` 的结果。设计详见
`docs/superpowers/specs/2026-10-20-模板过审率统计面板-design.md`「前端」一节。纯前端改动，复用既有端点。

## 具体改动点
- [1] 改 `templates/index.html`：`#main-tabs` 里在「📋 任务」后新增 `<button id="tab-review-stats" class="main-tab" type="button">📊 过审统计</button>`，并按其它 Tab 面板的写法新增面板容器；在 `app.js` 之后引入 `static/review_stats.js`（带与其它静态资源一致的 `?v=` 版本参数）。先读 `static/app.js` 的主 Tab 切换实现，新 Tab 必须能被既有切换逻辑正确显示 / 隐藏；若既有逻辑是硬编码列表，`app.js` 只做最小改动接入，并把该改动纳入本 plan 的 diff 白名单。
- [2] 新建 `static/review_stats.js`（IIFE，不污染全局，仅可暴露一个 `window.ReviewStats` 入口）：
  - 首次切到该 Tab 才请求 `/api/review_stats`；
  - 工具条：时间范围 全部 / 近 7 天 / 近 30 天 / 自定义起止（两个 `input[type=date]`）、「🔄 同步过审状态」按钮（`POST /api/review/sync`，期间禁用按钮，完成后提示 updated / matched 并自动刷新；失败显示错误）、数据生成时间；
  - 主表列：模板 / 方式、类型标签（collage / 设计台 / 标准 / 未知）、已出结果、过审、已结束、下架、审核中、未同步、过审率（百分比 + CSS 进度条，`rate == null` 显示「—」）；点列头切换排序；
  - 点「标准生成」行：主表下方显示 7 个维度切换按钮（文字样式 / 背景 / 边框 / 字体 / 级别 / 标题模式 / 布局），表格同结构；选「布局」时显示提示「一套含多个布局，合计大于套数」；
  - 点任意行展开 / 收起明细：App 名、包名、选套日期、状态、飞书原始状态，未知归属显示 reason；
  - 所有插入 DOM 的文本做 HTML 转义。
  （验收：`node --check static/review_stats.js`）
- [3] 改 `static/style.css`：末尾追加 `rs-` 前缀样式（工具条、表格、类型标签、进度条、明细行、维度切换按钮），复用既有 CSS 变量与上包 Tab 的视觉风格。
- [4] 自检：`git diff --stat` 仅含 `templates/index.html`、`static/review_stats.js`、`static/style.css`（以及第 [1] 步如确需的 `static/app.js` 最小改动）；然后提交 `git commit -m "feat: 过审统计 Tab"`。

## 验收标准
- `node --check static/review_stats.js` 通过
- `git diff --stat` 仅限上述前端文件
- 启动服务后首页出现「📊 过审统计」Tab，切换后能看到表格（无数据时有空态提示），时间筛选与同步按钮可用

## 执行摘要

- 首页 `#main-tabs` 新增「📊 过审统计」按钮与 `#panel-review-stats` 面板，引入 `static/review_stats.js`（`?v=` 与现有静态资源一致）。
- `static/app.js` 的 `initTabs()` 最小接入：`review-stats` 面板显隐、`ReviewStats.onShow()` 首次切 Tab 拉数。
- `review_stats.js`：时间筛选（全部 / 近 7·30 天本地日期 / 自定义）、列头排序、标准生成维度下钻与行明细、同步按钮复用 `showAlert`。
- `style.css` 末尾追加 `rs-` 样式，对齐上包 Tab 变量与表格视觉。
- 验收：`node --check static/review_stats.js`、`static/app.js` 通过；commit `feat: 过审统计 Tab`。
