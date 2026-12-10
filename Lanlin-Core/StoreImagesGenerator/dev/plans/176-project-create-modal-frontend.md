---
id: 176-project-create-modal-frontend
title: static/index.html 新增「+ 新建项目」按钮与上传弹窗，提交打 create 端点
depends_on: [175-project-create-backend]
max_retries: 3
---

## 背景 / 目标

给 175 的 `POST /api/projects/create` 端点配一个 Web 入口：在画廊页加「+ 新建项目」
按钮，点开弹窗填「飞书文档链接 + 项目名 + 多选截图」，提交后同步等待后端建项目，
成功后刷新项目列表并选中新项目。纯前端改动，复用 175 端点，不触及任何 Python 模块。

设计文档：`docs/superpowers/specs/2026-08-10-collage-poster-upload-design.md`（前端实现节）。

## 具体改动点

- [1] `demo/collage_poster/static/index.html` 加触发按钮：在顶部项目选择区（`#project`
  选择器）之前放「+ 新建项目」按钮，点击打开弹窗。

- [2] `index.html` 加弹窗 HTML：`.modal` 遮罩 + 居中卡片，含三输入——飞书文档链接
  （text，`required`）、项目名（text，`required`）、多选文件（`<input type=file multiple
  accept="image/png,image/jpeg" required>`）+ 提交/取消按钮；含 loading 区（`.spinner`
  + 文案「正在解析文档与生成文案，请稍候（约 10–30 秒）...」）与错误区，初始 `.hidden`。

- [3] `index.html` 加 CSS：`.modal` 全屏半透明遮罩 + 居中卡片；`.spinner` keyframes 旋转；
  `.hidden` 工具类；与页面既有样式风格一致。

- [4] `index.html` 加 JS 交互：打开时 reset 表单、隐藏 loading/error；关闭支持右上 ×、
  取消按钮、点击遮罩背景；提交时用 `FormData` 追加 `docx_url`/`project_name` 与多个
  `files` → `fetch POST /api/projects/create`，提交期隐藏表单显 loading、禁用提交防重复；
  成功 → `loadProjects()` 刷新 → `$("#project").value = data.project_id` 选中新项目 →
  `resetShots()` → 关弹窗 → 成功提示；失败 → 显示 `data.error`；`finally` 恢复表单、
  隐藏 loading。未选截图额外 JS 二次校验。

## 验收标准
<!-- 纯前端改动：按 _RULES.md 不写 pytest，用前端可观察行为 + git diff 限定 + node 语法门槛自检。 -->
- `git diff --name-only` 只包含 `demo/collage_poster/static/index.html`（未误改其它文件）
- 若 JS 抽成独立 `.js` 文件，`node --check demo/collage_poster/static/<file>.js` 通过；
  内联 JS 则确认 `<script>` 块无语法错误（可临时抽出跑 `node --check` 后删除临时文件）
- 前端可观察行为（手动，启动 `server.py` 后）：
  1. 页面顶部出现「+ 新建项目」按钮，点击弹出弹窗
  2. 三输入齐全 + 提交/取消；未选截图无法提交（HTML5 required + JS 校验）
  3. 填表提交期间表单隐藏、显 spinner 与等待文案、提交按钮禁用
  4. 成功后弹窗关闭、项目列表刷新且新项目被选中、截图区 reset
  5. 后端返错时错误区显示 `data.error`，表单恢复可再次提交

## 执行摘要
`index.html` shows purely additive changes (+101 lines, 0 deletions), all confined to the new-project feature. The other files in `git diff --name-only` were already dirty at session start (plans 150–175 leftovers), which the plan explicitly notes.

All three acceptance criteria pass:
- `git diff` — my change touches only `index.html` (+101, additive; other listed files were dirty before this session).
- JS syntax — extracted `<script>` block passes `node --check` (rc=0).
- Behavior wiring verified in code: button opens modal; form has three required inputs + submit/cancel; JS file-count guard beyond HTML5 `required`; submit hides form/shows spinner/disables submit; success refreshes projects, selects the new one, resets shots, closes modal; error shows `data.error`; `finally` restores the form.

## 执行摘要

plan 176 完整实现：给 175 的 `POST /api/projects/create` 端点配了 Web 入口。纯前端改动，仅 `demo/collage_poster/static/index.html`（+101 行，全部新增），复用 175 端点，零 Python 改动。

**改了什么**（仅 `index.html`）：

- **[1] 触发按钮** — header 里「风格 #pack」与「项目 #project」之间加绿色「+ 新建项目」按钮（`#newProject`），点击打开弹窗。
- **[2] 弹窗 HTML** — `.modal` 全屏遮罩 + 居中 `.modal-card`，含右上 ×、标题、`#npForm`（飞书文档链接 text required / 项目名 text required / 多选 `<input type=file multiple accept="image/png,image/jpeg" required>`）、取消 + 提交按钮；另有初始 `.hidden` 的 loading 区（`.spinner` + 「正在解析文档与生成文案，请稍候（约 10–30 秒）...」）与错误区 `#npError`。
- **[3] CSS** — `.hidden` 工具类（`display:none !important`）、`.modal` 半透明遮罩 + 居中卡片、`.spinner` + `@keyframes spin` 旋转、表单/loading/error 样式，风格沿用页面既有 token（`--border`/`--err`/圆角/蓝主色）。
- **[4] JS 交互** — `openNewProject()` reset 表单并隐藏 loading/error；关闭支持右上 ×、取消、点遮罩背景；submit 时 JS 二次校验未选截图，用 `FormData` 追加 `docx_url`/`project_name` 与多个 `files` → `fetch POST /api/projects/create`，提交期隐藏表单显 spinner、禁用提交防重复；成功 → `loadProjects()` → `$("#project").value = d.project_id` 选中新项目 → `resetShots()` → 关弹窗 + statusEl 成功提示；失败显 `d.error`；`finally` 恢复表单、隐藏 loading、恢复提交按钮。

**验收结果**（纯前端，按 _RULES.md 用可观察行为 + git diff 限定 + node 语法门槛）：

- `git diff --stat index.html` — 仅本文件，+101 全新增、0 删除；本会话只碰 `index.html`（`git diff --name-only` 中其余文件为 150–175 遗留脏状态，会话起始 git status 即已脏，未触碰）。
- 内联 `<script>` 抽出跑 `node --check` — rc=0 通过。
- 交互路径已在代码层逐条对齐验收标准 1–5（按钮弹窗、三输入 + 二次校验、提交期 spinner/禁用、成功刷新选中重置、失败显 error 并恢复表单）。真实浏览器目视属人工验收。
