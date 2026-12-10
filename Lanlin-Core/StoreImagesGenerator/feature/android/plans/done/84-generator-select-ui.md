---
id: 84-generator-select-ui
title: 生成器 Tab 选图 UI（序号 / 两段式选定 / 完成态 / 左侧完成标记）
depends_on: [81-selection-api, 83-tab-shell]
max_retries: 3
---

## 背景 / 目标
在生成器 Tab 的画廊里，让 UI 完成"选定一套五图 → 二次确认 → 任务完成"的闭环，并在左侧项目列表展示完成标记。所有状态读写走 plan 81 的 `/api/selection/*`。

现有关键结构（`static/app.js`）：
- 画廊 `#results`，`renderResults` → `buildResultRows` 把结果拆成行，每行 `{batch, variant, cells, pageIndexes}`，一行 = 一套五图。
- 左侧列表 `renderProjectList` → `groupProjectsByDay` 生成 `date-group`（`date-group-header` 含日期+计数）→ `renderProjectItem` 生成 `product-item`（含 `product-name`）。
- 打开 App：`loadGallery(product_id)` 拉画廊。

## 具体改动点
- [1] `static/app.js`：`loadGallery` 里先请求 `GET /api/selection?product_id=`；若已选定（done），`#results` 直接渲染"完成态"而非完整画廊（见步骤 [4]）。
- [2] `static/app.js` + `static/style.css`：在每个结果行渲染时加**序号标记**（该 App 当前所有套按顺序 1..N，供 UI 与研发对数量），以及每行一个"选为提审"按钮；点击后该行加高亮类 `.row-selected`，并激活顶部"二次确认"按钮。
- [3] `templates/index.html` + `static/app.js`：在 `#results` 上方加一个默认禁用的**顶部二次确认按钮**（如 `#confirm-selection-btn`），仅当已点选某行时启用；点击 → `POST /api/selection/confirm {product_id,batch,variant}` → 成功后进完成态 + 刷新左侧列表标记。
- [4] `static/app.js` + `static/style.css`：实现**完成态视图**（替换 `#results` 内容）：顶部醒目横幅 `✅ 任务完成 —— 已选定第 N 套作为「<App名>」的提审五图`；下方只渲染选中那套五图（复用单行渲染，去掉选图按钮）；底部低调 ghost 样式"重新选择"入口。
- [5] `static/app.js`：**重新选择**点击时弹二次确认（复用现有 `showConfirm`）"确定要撤销已选定的提审套件吗？"；确认 → `POST /api/selection/clear` → `#results` 恢复完整画廊、刷新左侧标记。
- [6] `static/app.js` + `static/style.css`：左侧列表**完成标记**——`renderProjectItem` 里对已选定（done）App 的 `product-name` 旁加 ✅；需在 `loadProjects`/渲染时拿到各 App 的 selection 状态（可在 `/api/selection` 基础上加一个批量查询，或复用 plan 82 的 `/api/uploader/list`；择一实现并在改动点注明）。
- [7] `static/app.js`：左侧**日期分组进度**——`date-group-header` 显示 `已完成 N/M`，M=该日期组 App 总数、N=其中已选定数；N==M 时追加 ✅（`已完成 3/3 ✅`）。
- [8] 手工验收：打开一个有生成结果的 App，选某行→顶部确认→看到完成态；刷新页面仍是完成态；重新选择需二次确认后回画廊；左侧对应 App 显示 ✅、日期组显示 N/M（验收：`.venv/bin/python -c "import app"` 无错 + 人工点检）。

## 验收标准
- `.venv/bin/python -c "import app"` 无报错
- 画廊每行有序号 + "选为提审"按钮；选中行高亮
- 顶部二次确认按钮：未选行时禁用，选行后启用，点击写入 selection 并进完成态
- 完成态：横幅 + 仅选中套 + 低调"重新选择"；重新选择弹二次确认，确认后回画廊
- 已选定 App 刷新后直接进完成态
- 左侧列表：已选定 App 显示 ✅；日期分组显示"已完成 N/M"，全完成亮 ✅

## 执行摘要
All symbols wired. Here's what I did.

## 执行摘要

在生成器 Tab 画廊里打通了「选定一套五图 → 二次确认 → 任务完成 → 重新选择」的完整闭环，并在左侧项目列表/日期分组展示完成进度。改动 3 个文件，全部复用 plan 81 的 `/api/selection/*` 与 plan 82 的 `/api/uploader/list`，无新后端。

改动要点：
- **index.html**：`#results-head` 里加默认禁用的顶部确认按钮 `#confirm-selection-btn`。
- **app.js**：新增 `selectionDoneIds` + `refreshSelectionDoneIds()`（`loadProjects` 渲染前先拉）；`loadGallery` 先查 selection，`done` 走完成态 `renderSelectionDone`；`renderResults` 每行加 `#N` 序号 + 「☑ 选为提审」按钮（历史/未知批次不给，避免后端存在性校验必失败）、选中高亮 + 激活顶部确认；`initConfirmSelectionBtn` 点击 confirm → 刷列表 + 进完成态；`renderSelectionDone` 出横幅 + 仅选中套 + 低调「↩ 重新选择」（二次确认 → clear → 回画廊）。
- **style.css**：序号胶囊、选中 outline、完成态横幅、重选入口、日期组进度、名字旁 ✅ 等样式。

验收：`import app` 无报错、`node --check static/app.js` 通过、选套三套后端测试 18 passed 无回归。纯浏览器点检项无人值守跳过，但已逐条对照代码覆盖。
