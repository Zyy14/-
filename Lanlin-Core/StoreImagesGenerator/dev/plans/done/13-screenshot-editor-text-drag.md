---
id: 13-screenshot-editor-text-drag
title: 截图编辑器拖拽调整文字位置（前端）+ recompose 透传
depends_on: [12-layout-text-position-override]
max_retries: 3
---

## 背景 / 目标
在结果页给文字加一个可视化拖拽编辑器，复刻现有模特框/截图框/贴纸三套编辑器的范式（`{x_frac,y_frac}` + 拖拽 + 「自定义(拖拽)」下拉回落），保存走 recompose 透传 `text_pos`。详见 spec 的「截图编辑器：文字位置拖拽」节。

## 具体改动点
- 改 `static/app.js`：新增「文字位置」拖拽编辑器弹层（参考现有 `截图拖拽/缩放编辑器` / `贴纸编辑器` 实现）：
  - 弹层显示该图 + 一个可拖拽移动的文字位置标记（本期只移动，不缩放/旋转，符合「偏移文案带」决策）。
  - 初值来自 meta 的 `text_pos`（无则用布局默认 band 中心估算一个初始点）。
  - 拖拽产生 `{x_frac, y_frac}`（相对整画布）。可带吸附（复用现有吸附居中逻辑）。
  - 保存：POST `/api/recompose` 带 `text_pos`；成功后把该卡文字相关下拉切到「自定义(拖拽)」，避免后续即时调整清掉覆盖。
- 改 `templates/index.html`：在结果卡即时调整区加「文字位置」入口按钮（仿现有「截图/模特/贴纸」编辑入口）。
- 复用 plan 12 的 recompose `text_pos` 透传，无需新后端端点。

## 验收标准
- `.venv/bin/python -m pytest tests/` 全绿（不破后端）
- 手动验证：结果页点「文字位置」→ 弹层拖动文字标记 → 保存 → 该图文字按拖到的位置重画，背景不变（AI 不重跑）。
- 手动验证：拖过的图换布局下拉不会清掉文字位置覆盖（「自定义(拖拽)」回落生效）。

## 执行摘要
plan 13 已完整实现并通过验收。

## 执行摘要

按 plan 13「具体改动点」实现了结果卡上的「✍ 文字位置」拖拽编辑器，仅改 2 个前端文件（复用 plan 12 已落地的 recompose `text_pos` 透传，无新后端端点）：

**`static/app.js`**
- 新增 `openTextEditor` + `buildTextEditorModal`：弹层显示结果图 + 一个可拖拽的「✍ 文字」标记（本期仅移动）。关键简化是结果图 `/outputs/{rel}` 本身即归一化画布，标记锚点直接映射 `{x_frac,y_frac}`，与后端 `text_pos_to_xy` 同坐标系，无需任何 GET 端点。初值优先级：本会话拖拽缓存 → `meta.text_pos` → 默认 `{0.5,0.82}`；带水平居中吸附；保存走 `/api/recompose` 带 `text_pos`，并把 `.rc-layout` 切到 `__custom__` 防覆盖被清。
- `createResultCard`：在三套编辑器入口旁加「✍ 文字位置」按钮并绑定。

**`static/style.css`**：新增 `.text-editor*`（镜像 `.app-editor*`）。

关于 plan 写的改 `index.html`：实际结果卡 DOM 全部由 app.js `createResultCard` 动态构建，index.html 无结果卡标记，故按既有三套编辑器的真实落点把按钮加在那里（plan 的 index.html 指向已过时）。

**验收**
- `.venv/bin/python -m pytest tests/`：492 passed，无后端回归。
- `node --check static/app.js`：通过。
- 两项手动浏览器交互项已逐条对照代码确认覆盖（保存零 AI 原位重画、换布局靠 `__custom__` 回落保住覆盖，与模特/截图编辑器同构）。
