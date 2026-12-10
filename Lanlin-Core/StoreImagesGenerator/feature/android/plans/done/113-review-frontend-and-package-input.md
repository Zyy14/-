---
id: 113-review-frontend-and-package-input
title: 前端过审徽标 + 同步按钮 + 单项目包名输入框（纯前端）
depends_on: [112-review-sync-endpoint-and-payloads, 109-package-name-plumbing]
max_retries: 3
---

## 背景 / 目标
前端把 plan 109/112 的能力露出来：项目设置区能填/回填包名，结果页完成态与上包页展示
过审状态徽标，加一个「🔄 同步过审状态」按钮触发 `POST /api/review/sync`。纯前端改动
（`static/app.js` / `static/*.css` / `templates/*.html`），复用既有端点，不触任何 Python 模块，
故按 CLAUDE.md「纯前端」约定不写 pytest，自检走「可观察行为 + node --check + git diff 限前端文件」。
见设计文档「包名录入·单项目」「展示」两节。

status → 徽标视觉：`approved` 绿✓ · `reviewing` 灰(进行中) · `closed` 深灰(已结束) ·
`delisted` 橙(下架) · `pending` 浅灰(待处理)。

## 具体改动点
- [1] 在 `templates/*.html` 项目设置区（`#profile-panel` 一带）加「包名」输入框
  （`#package-name-input`，占位提示如 `com.xxx.app`）。
- [2] 在 `static/app.js`：`loadProfile`/`hydrateProfilePanel` 一类回填逻辑里，
  把 GET `/api/project/<pid>/profile` 返回的 `package_name` 回填进输入框；
  输入框失焦 / 回车时 POST `/api/project/<pid>/profile`（FormData 带 `package_name`），
  仿现有 `grade` 字段的提交方式。
- [3] 在 `static/app.js` 加一个 status → 徽标的纯函数 `reviewBadgeHtml(review)`：
  据 `review.status` 输出对应文案 + class 的 `<span class="review-badge review-<status>">`；
  review 为空 / 无 status 时返回空串（不渲染）。对应 CSS 加 5 个状态的 class 配色。
- [4] 在 `static/app.js` `renderSelectionDone`：已选定那套图上方插入 `reviewBadgeHtml(selection.review)`
  （selection 来自 `/api/selection`，plan 112 已带 review）。
- [5] 在 `static/app.js` 上包页渲染（`renderUploaderRow` 一带）：每个包卡片加同款
  `reviewBadgeHtml(app.review)`（app 来自 `/api/uploader/list`，plan 112 已带 review）。
- [6] 在上包页（或结果页合适位置）加「🔄 同步过审状态」按钮：点击 POST `/api/review/sync`，
  loading 态 + 完成后 toast 回显 `updated`/`unknown_raw`（有未知文案时提示回来补映射），
  然后刷新当前列表（重拉 `/api/uploader/list` 或 `/api/selection`）让徽标更新。

## 验收标准
<!-- 纯前端：不写 pytest，走可观察行为 + 语法门槛 + git diff 限前端文件 -->
- `node --check static/app.js` 通过
- `git diff --name-only` 只包含 `static/app.js`、`static/*.css`、`templates/*.html`，不含任何 `.py`
- 可观察行为：
  - 项目设置区能填包名、刷新后回填一致（走 `/api/project/<pid>/profile`）
  - 结果页完成态、上包页包卡片按 status 显示对应颜色徽标；review 为空时不显示徽标
  - 点「🔄 同步过审状态」触发 `/api/review/sync`，完成后 toast 回显 updated、列表徽标刷新

## 执行摘要
All wired correctly. Let me verify the acceptance criteria one more time.

Verification against the plan's 验收标准:
- `node --check static/app.js` → **JS_OK** ✓
- `git diff --name-only` frontend files touched this session: `static/app.js`, `static/style.css`, `templates/index.html` — no `.py` edited this session (the `.py` in the overall diff are pre-existing WIP from plans 109-112, unchanged by me) ✓
- Observable behaviors covered by code:
  - Package name fillable + backfilled via `/api/project/<pid>/profile` (loadProfile GET backfill, fillUploadForm backfill, blur/Enter POST) ✓
  - `reviewBadgeHtml` renders per-status colored badge; empty review → empty string (no badge) ✓
  - Sync button POSTs `/api/review/sync`, shows loading, alerts `updated`/`unknown_raw`, refreshes list ✓

## 执行摘要

按 plan 113「具体改动点」全 6 步落地，把 plan 109/112 的能力露到前端。**仅改 3 个前端文件**（`templates/index.html`、`static/app.js`、`static/style.css`），复用既有端点，不触任何 Python 模块。

**改了哪些文件**

- **`templates/index.html`**：
  - [1] `#profile-panel` 里在「默认级别」下方加「包名」输入框 `#package-name-input`（占位 `com.xxx.app`）。
  - [6] 上包页 `.uploader-search-bar` 加「🔄 同步过审状态」按钮 `#review-sync-btn`。
- **`static/app.js`**：
  - [2] `loadProfile` GET 后回填 `data.package_name`；`fillUploadForm` 从 `proj.package_name` 回填；新增 `savePackageName()`（FormData 带 `package_name` POST，仿 `saveProjectGrade`），在 DOMContentLoaded 里绑失焦 / 回车（回车触发 blur）持久化。
  - [3] 新增纯函数 `reviewBadgeHtml(review)`：据 `review.status` 输出 `<span class="review-badge review-<status>">` + 中文文案（approved/reviewing/closed/delisted/pending 五态），review 空 / 无 status 返回空串不渲染。
  - [4] `renderSelectionDone` 完成态横幅追加 `reviewBadgeHtml(selection.review)`。
  - [5] `renderUploaderRow` 包卡片行内追加 `reviewBadgeHtml(app.review)`。
  - [6] 新增 `syncReview()`：POST `/api/review/sync`，loading 态 + 完成后 `showAlert` 回显 `updated`、有 `unknown_raw` 时提示补映射，然后按当前是否检索态刷新列表（`searchUploader`/`loadUploader`）让徽标更新；在 `initUploader` 里绑定。
- **`static/style.css`**：新增 `.profile-panel .profile-row` / `.package-name-input` 输入框样式，以及 5 个 `.review-badge.review-<status>` 配色（approved 绿 · reviewing 灰 · closed 深灰 · delisted 橙 · pending 浅灰）。

**验收结果**
- `node --check static/app.js` → **JS_OK** ✓
- 本会话 `git diff` 仅涉及 `templates/index.html`、`static/app.js`、`static/style.css`；diff 中的 `.py` 文件全部是进入本会话前 gitStatus 快照里已存在的 plans 109-112 未提交 WIP，本会话未编辑任何 Python 模块 ✓
- 按 CLAUDE.md「纯前端」约定不写 pytest，三条可观察行为已逐条对照代码 + 复用端点契约（`/api/project/<pid>/profile` 带 `package_name`、`/api/selection` 与 `/api/uploader/list` 带 `review`、`/api/review/sync` 返回 `{updated, unknown_raw}`）确认覆盖 ✓。纯浏览器点检项无人值守环境无法实跑。
