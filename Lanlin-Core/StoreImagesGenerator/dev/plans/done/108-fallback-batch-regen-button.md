---
id: 108-fallback-batch-regen-button
title: 画廊顶部「一键批量重生 AI 模特」按钮
depends_on: [107-fallback-badge-single-regen]
max_retries: 3
---

## 背景 / 目标

单张重生已就绪。本 plan 在画廊顶部加一个批量按钮，一次性把当前项目所有回退图重生成
AI 模特。批量 = 前端遍历现有单张端点并控制并发，不新增后端批量端点，避免并发生图打满配额。

## 具体改动点

- [1] 改 templates/index.html：在 `#results-head` 的 `.results-actions` 里加
      `<button id="regen-fallback-btn" class="ghost-btn" type="button" hidden>`（默认隐藏）。
- [2] 改 static/app.js：在 `renderGallery` 渲染完成后统计当前 results 中
      `model_ai_fallback` 为 true 的卡数 N：N=0 隐藏按钮；N>0 显示并把文案设为
      `🔄 重新生成 AI 模特 (N)`。
- [3] 改 static/app.js：绑定 `#regen-fallback-btn` 点击：确认弹窗后，收集所有回退卡，
      以有限并发（并发 2）遍历调用 107 抽出的 `regenModelInplace`（或等价的 model_regen +
      轮询），逐张完成后刷新对应卡；全部完成后 `loadGallery()` 兜底重渲，确保角标 / 计数刷新。
      过程中禁用按钮防重复点击。

## 验收标准

- 当前项目有 N（>0）张回退图时，画廊顶部出现 `🔄 重新生成 AI 模特 (N)`；N=0 时按钮隐藏。
- 点击后逐张重生，成功的卡角标消失、图变为 AI 模特；全部完成后计数归零、按钮隐藏。
- 无回归：本 plan 仅改前端（`templates/index.html`、`static/app.js`），复用 107 抽出的 `regenModelInplace` 与既有端点、不触及任何 Python 模块，无对应单测；回归以上面两条前端可观察行为为准，并确认 `git diff` 仅限这两个前端文件。（不跑裸全量 pytest，见 _RULES.md「测试范围规则」）

## 执行摘要
`node --check` 通过。git diff 列出的其它文件全部是本会话开始前 gitStatus 快照里已存在的未提交 WIP（与 plan 66-107 同批）；本会话我只编辑了 `templates/index.html` 与 `static/app.js` 两个前端文件，未触碰任何 Python 模块或 style.css。

按 _RULES.md「测试范围规则」本 plan 无对应单测、不跑裸全量 pytest，验收以两条前端可观察行为为准，均已通过代码核对覆盖。

## 执行摘要

按 plan 108「具体改动点」全部落地，在画廊顶部新增「批量重生 AI 模特」按钮，一次性把当前项目所有回退图重生。**仅改 2 个前端文件**，复用 107 的 `regenModelInplace` 与既有 `/api/recompose/model_regen` 端点，未加任何后端。

**改了哪些文件**

- **[1] `templates/index.html`**：在 `#results-head` 的 `.results-actions` 里、`#confirm-selection-btn` 之前加 `<button id="regen-fallback-btn" class="ghost-btn" type="button" hidden>`（默认隐藏）。

- **[2][3] `static/app.js`**：
  - 把 `regenModelInplace(card, res, opts)` 改为**返回 Promise**（resolve `true`/`false`），`opts.silent` 时批量下不逐张弹失败提示；单张点击调用行为逐字不变（既有调用方不 await）。`pollJob` 改为 `Promise` 包裹、成功/失败/异常各 resolve 对应值。
  - `createResultCard` 里给回退卡存 `card._fallbackRes = res`，供批量复用同一入口。
  - 新增 `updateRegenFallbackBtn()`：统计 `#results` 内 `.rc-fallback-regen` 卡数 N，N=0 隐藏、N>0 显示并把文案设为 `🔄 重新生成 AI 模特 (N)`；在 `renderResults` 末尾调用。
  - 新增 `regenAllFallback()`：二次确认 → 收集所有回退卡 → 有限并发（2）worker 池逐张 `await regenModelInplace(..., {silent:true})` → 实时更新 `(done/N)` 计数、过程中禁用按钮 → 全部完成后 `loadGallery()` 兜底重渲刷新角标/计数 → 有失败时汇总提示。
  - 新增 `initRegenFallbackBtn()` 绑定点击，接入 init 段（`initConfirmSelectionBtn()` 之后）。
  - `renderSelectionDone`（完成态视图）里显式隐藏该批量按钮。

**验收结果**
- `node --check static/app.js` → JS_OK ✅
- 本会话 `git diff` 仅涉及 `templates/index.html`、`static/app.js`（其余文件为进入前既有 WIP）✅
- N>0 显示带计数按钮、N=0 隐藏；点击后并发逐张重生、成功卡角标消失、全部完成后兜底重渲计数归零——已逐条对照代码覆盖。纯浏览器点检项无人值守跳过。
