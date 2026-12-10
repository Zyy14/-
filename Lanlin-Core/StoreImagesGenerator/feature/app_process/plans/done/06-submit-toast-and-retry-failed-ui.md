---
id: 06-submit-toast-and-retry-failed-ui
title: 提交后可跳转 toast + 任务卡「一键重试失败图」按钮
depends_on: [03-retry-failed-endpoint, 05-result-slot-busy-guard]
max_retries: 3
---

## 背景 / 目标
收尾前端交互两件事：① 提交生成/批量生成后不自动切 Tab，弹一个轻量非阻塞 toast（带「去任务页」按钮）替代批量现在的阻塞式 `showAlert`；② 任务卡加「一键重试失败图」按钮，接 plan 03 的 `/api/task/<job_id>/retry_failed` 端点。依赖 03（端点已就绪）与 05（占用集/结果卡已改造，新 retry 任务能被感知）。纯前端改动。

## 具体改动点
- [1] 改 `static/app.js`：新增轻量非阻塞 toast 组件 `showTaskToast(message, {jobId?})`——底部/角落浮层，带「去任务页」按钮，点击 → 切到任务 Tab（复用 04 的 `activate('tasks')`，需把它暴露成可调用）。自动消失（如 6s）+ 手动关闭。不阻塞、不复用 `showAlert` 的 modal。
- [2] 改 `static/app.js` `batchGenerate`（约 3967 行）：把提交成功后的 `showAlert('已提交批量生成任务…')` 换成 `showTaskToast('已提交批量生成任务', {jobId: data.batch_job_id})`。保留 trackJob/关多选/冷却逻辑不变。
- [3] 改 `static/app.js` 单产品生成提交路径（`gen-btn` 约 2868 行 / 关联的 job 提交函数）：保留页面内即时进度条为主，额外弹 `showTaskToast('已提交生成任务', {jobId})`。不自动切 Tab。
- [4] 改 `static/app.js` `renderTaskCard`（约 4116 行）：对含失败图位（`items` 有 `fail_count>0` 或 job `status==="error"` 且有失败结果）的任务卡，加「🔁 重试失败图」按钮。
- [5] 改 `static/app.js`：新增按钮处理函数——`POST /api/task/<job_id>/retry_failed`，成功后按 03 返回结构（`job_id` 或 `job_ids`）逐个 `trackJob` 并弹 `showTaskToast`；失败（4xx，如无失败图位/job 不存在）→ toast 提示错误，不建空任务。绑定用事件委托或渲染后绑定，兼容 renderTaskList 重渲。
- [6] 改 `static/style.css`：加 toast 组件样式与「重试失败图」按钮样式，复用现有按钮/浮层配色。

## 验收标准
<!-- 纯前端：只改 static/app.js / static/style.css / (templates 若需) ，复用 03 端点，不触及 Python 模块 -->
- `node --check static/app.js` 通过
- 前端可观察行为：提交批量/单产品生成后弹出非阻塞 toast，含「去任务页」按钮，点击切到任务 Tab；提交不自动切 Tab
- 含失败图位的任务卡显示「🔁 重试失败图」按钮，点击起新 retry 任务并被 trackJob 跟踪（徽标+1、占用集接管对应图位）
- job 无失败图位/不存在时点击 → toast 报错，不新建任务
- `git diff --stat` 仅涉及 `static/app.js`、`static/style.css`（及必要的 `templates/index.html`）

## 执行摘要
plan 06 全部落地并自检通过。

我做了什么（纯前端，仅改 `static/app.js` + `static/style.css`，复用 plan 03 端点，未触任何 Python 模块）：

1. 新增非阻塞 toast 组件 `showTaskToast`（右下角浮层 + 「去任务页」按钮 + 手动关闭 + 6s 自动消失），并把 `initTabs` 的 `activate` 暴露为模块级 `activateTab` 供跳转复用。
2. `batchGenerate` 提交成功后用 toast 替代旧的阻塞式 `showAlert`。
3. `startGenerate` 在 `trackJob` 后额外弹 toast，页面内进度条仍为主视图、不自动切 Tab。
4. `renderTaskCard` 对终态含失败图位的任务卡加「🔁 重试失败图」按钮。
5. 新增 `retryFailedSlots`：POST `/api/task/<id>/retry_failed`，成功按返回结构逐个 `trackJob` 并弹 toast，4xx 报错不建空任务；用容器上一次性事件委托兼容每轮重渲。
6. CSS 加 toast 与重试按钮样式，复用现有配色变量。

验收：`node --check static/app.js` 通过；`git diff --stat` 本次改动仅落在 `static/app.js`、`static/style.css`（app.py/templates/tests 是会话早先 plan 的既有 WIP，本次未碰）。交互类验收为浏览器手动项，已逐条对照代码确认覆盖。
