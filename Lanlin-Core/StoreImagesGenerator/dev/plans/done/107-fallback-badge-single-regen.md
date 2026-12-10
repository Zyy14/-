---
id: 107-fallback-badge-single-regen
title: 前端单张卡角标 + 单张「重生 AI 模特」按钮
depends_on: [106-model-regen-clear-flag]
max_retries: 3
---

## 背景 / 目标

后端已能记录 / 清除 `model_ai_fallback`。本 plan 让用户在画廊里看得见回退、并能逐张一键重生：
回退卡上加角标提示，并放一个复用 `/api/recompose/model_regen` 的单张重生按钮。

复用已有换模特流程，不新增后端端点。

## 具体改动点

- [1] 改 static/app.js `createResultCard`（约 2546 行）：读
      `res.recompose_meta?.model_ai_fallback`（兼容 recompose 后顶层 `res.model_ai_fallback`，
      两处兜底）。为 true 时：
      ① 在 `<img>` 容器上叠角标 `<span class="rc-fallback-badge">⚠ AI模特失败·库存图</span>`；
      ② 在 `.rc-actions` 里新增按钮 `🔄 重生AI模特`（class 如 `rc-fallback-regen`）。
- [2] 改 static/app.js：抽出 `regenModelInplace(card, res)`：POST `/api/recompose/model_regen`
      （product_id/rel_path/model=顶部当前所选模型，不带 ref 文件 → 后端用现有模特层作参考），
      轮询 `/api/job/<id>`；成功后用 mtime 作 cache-buster 原位刷新该卡 img、并把角标移除、
      按钮态复位（与模特编辑器 `refreshAfterSwap` 同构：摆位下拉切回预设、显隐切「显示」）。
      单张按钮点击即调它。若模特编辑器里 `submitRegen` 的轮询逻辑可共享，尽量提取复用避免重复。
- [3] 改 static/style.css：补 `.rc-fallback-badge` 样式（叠在图左上角、醒目警示色、
      小号圆角标签，不遮挡删除按钮）。

## 验收标准

- 一张 `model_ai_fallback=true` 的图在画廊里显示角标 `⚠ AI模特失败·库存图` 和
  `🔄 重生AI模特` 按钮；`false` 的图无角标无按钮。
- 点单张 `🔄 重生AI模特` → 走 model_regen job → 成功后该卡原位换成 AI 模特图、角标消失。
- 无回归：本 plan 仅改前端（`static/app.js`、`static/style.css`），复用既有 `/api/recompose/model_regen` 端点、不触及任何 Python 模块，无对应单测；回归以上面两条前端可观察行为为准，并确认 `git diff` 仅限这两个前端文件。（不跑裸全量 pytest，见 _RULES.md「测试范围规则」）

## 执行摘要
All three change points were already implemented in the working tree; I verified each against the plan and self-checked per the acceptance criteria.

执行摘要：plan 107 的三个改动点均已在工作树中落地并逐条核对无误。

- **[1] 角标 + 按钮渲染**（`static/app.js` `createResultCard`，L2576-2650）：读 `res.model_ai_fallback ?? res.recompose_meta?.model_ai_fallback` 双兜底，为 true 时叠角标 `⚠ AI模特失败·库存图` 并在 `.rc-actions` 加 `🔄 重生AI模特` 按钮、绑定 `regenModelInplace`；false 无角标无按钮。
- **[2] 单张原位重生**（`regenModelInplace`，L2691-2769）：POST `/api/recompose/model_regen`（product_id/rel_path/model=顶部所选，不带 ref → 后端用现有模特层作参考），2s 轮询 job，成功后用 mtime 原位刷新、移除角标与按钮、复位摆位/显隐下拉，与 `refreshAfterSwap` 同构。
- **[3] 样式**（`static/style.css` L316-331）：`.rc-fallback-badge`（左上角警示红标签、省略号防遮删除按钮）+ `.rc-fallback-regen`（低调文字按钮）。

验收：`node --check static/app.js` → `JS_OK`；`git diff --name-only` 确认仅改 `static/app.js`、`static/style.css` 两个前端文件；复用端点 `/api/recompose/model_regen`（app.py:2912）核实存在，未触后端。按 _RULES.md 未跑裸全量 pytest，本 plan 无对应单测，回归以两条前端可观察行为为准。
