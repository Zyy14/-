---
id: 05-result-slot-busy-guard
title: 结果卡占用集防重复——在途图位显 loading、禁用重试、刷新恢复
depends_on: [04-tasks-tab-migration]
max_retries: 3
---

## 背景 / 目标
核心痛点收口：结果卡持久感知「这张图正被某任务生成中」，在途显 loading 占位 + 禁用重试/换人按钮，刷新后从后端 `/api/batch_jobs` 的 targets 自动恢复占用集，彻底消除「刷新后没 loading → 重复点重试」。依赖 04（轮询已始终计算占用集的基建）。纯前端改动。

## 具体改动点
- [1] 改 `static/app.js`：新增 `computeBusySlots(jobs)`——把所有 `status ∈ {running, queued}` 任务的 `targets` 拍平成一个 `Set`，key = `pid-batch-variant-page`（对齐结果卡 `batch-variant-page` key 规则，见 failureKey 约 1082 行）。`batch_stamp==null` 的 target 归到「该套整体在途」：另建一个按 job_id 归组的结构，记录该 job 的 `(pid, variant, page)` 集合，供整套占位预铺。返回 `{slotSet, jobGroups}`。
- [2] 改 `static/app.js` `refreshTasks`：每轮用 `computeBusySlots(jobs)` 算出占用集存到模块级变量（如 `busySlots`），并在占用集变化时触发结果区重渲/局部更新。
- [3] 改 `static/app.js` `renderResults`（约 3141 行）及其行/卡渲染：渲染每格时计算该格 key，命中 `busySlots.slotSet` → 渲染 loading 占位格、把重试/换人按钮置灰禁用（加 disabled/loading 类）。复用现有卡片结构，最小侵入。
- [4] 预铺整套占位：对 `jobGroups` 里 `batch_stamp==null` 的在途套（图还没落盘），按该 job 的 targets 把这一套的全部图位铺成 loading 空格，视觉表达「这套正在生成」。仅当该 job 仍 running/queued 时生效；任务终态立即释放（防幽灵 loading）。
- [5] 完成即换真图：`refreshTasks` 比对上一轮与本轮占用集，某图位从占用集消失（任务完成）→ 触发一次结果刷新（复用现有 loadProjects/结果拉取路径），把 loading 换成真图。注意与 04 已有的 `_tasksPrevRunning>0 && running===0 → loadProjects()` 协调，避免重复刷新。
- [6] 自检刷新恢复：占用集来自 `/api/batch_jobs`，页面刷新后首轮轮询即重建，无需本地持久化在途态。

## 验收标准
<!-- 纯前端：只改 static/app.js（必要时 style.css），复用 /api/batch_jobs，不触及 Python 模块 -->
- `node --check static/app.js` 通过
- 前端可观察行为：某图位正被 retry/generate 覆盖时，该格显示 loading 占位、重试/换人按钮置灰不可点（防重复点）
- 刷新页面后，在途图位的 loading 与禁用态自动恢复（不再出现「刷新后无 loading → 重复点重试」）
- 一整套 `batch_stamp=null` 在途时，该套全部图位预铺 loading 空格；任务完成后 loading 自动换成真图
- 任务进入终态（done/error）后对应图位立即离开占用集、按钮恢复可用（无幽灵 loading）
- `git diff --stat` 仅涉及 `static/app.js`（及必要的 `static/style.css`）

## 执行摘要
Plan 05 已完整实现并通过自检。

我做了什么（纯前端，仅改 `static/app.js` + `static/style.css`，复用 04 的轮询基建，未触任何 Python 模块）：

- **占用集升级**：把 04 留的 `busySlots`（`Set`）改为 `{slotSet, jobGroups}`；`slotKey`→`busyKey`（key 规则对齐结果卡 `failureKey`，仅前置 pid）。`computeBusySlots` 重写——`batch_stamp` 已回填的图位进 `slotSet`，`null` 的按 `(pid,variant)` 归到 `jobGroups`（整套在途）。
- **变化触发重渲**：`refreshTasks` 每轮用 `busySlotsSig()` 比对占用集签名，变化即 `loadGallery()`，与 04 的「running 归零→loadProjects」协调不重复。
- **结果卡消费**：`renderResults` 单元格命中占用集时，有真图→盖 loading 遮罩 + 禁用重试/换人/换图/贴纸；空格→铺 `createLoadingSlot` 无按钮占位。整套 `batch_stamp==null` 在途由 `prependPendingSetRows` 预铺一整行 loading。
- **刷新恢复 / 终态释放**：占用集全来自 `/api/batch_jobs`，刷新首轮即重建；`computeBusySlots` 只收 running/queued，任务终态立即离开占用集、loading 与禁用态释放。

验收：`node --check static/app.js` 通过；`git diff --stat` 改动仅 `static/app.js` + `static/style.css`（app.py/templates/tests 的改动是本会话早先 plan 的既有 WIP，本次未碰）。
