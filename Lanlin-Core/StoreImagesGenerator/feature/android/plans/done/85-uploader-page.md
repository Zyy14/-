---
id: 85-uploader-page
title: 上包 Tab 页面（按日期列包 / 检索 / 批量下载）
depends_on: [82-uploader-api, 83-tab-shell]
max_retries: 3
---

## 背景 / 目标
填充 plan 83 搭好的 `#panel-uploader` 容器，给提包团队提供页面：按提审日期展示已选定的包、按 App 名/全局路径检索、勾选后批量下载。所有数据走 plan 82 的 `/api/uploader/*`。

## 具体改动点
- [1] `templates/index.html`：在 `#panel-uploader` 内搭结构——顶部检索框 `#uploader-search` + 搜索按钮；中部按日期分组的包列表容器 `#uploader-list`（每个 App 一项，含勾选框、App 名、张数）；底部"📦 批量下载选中"按钮 `#uploader-download-btn`。
- [2] `static/app.js`：实现 `loadUploader()`（覆盖 plan 83 的钩子）——请求 `GET /api/uploader/list`，按 `date` 分组渲染，每组一个日期标题、组内每个 App 一行带勾选框。切到上包 Tab 时调用。
- [3] `static/app.js`：检索——输入 `#uploader-search` 调 `GET /api/uploader/search?q=`，渲染命中的 App 及文件路径（全局搜索展示路径）；清空恢复完整列表。
- [4] `static/app.js`：批量下载——收集勾选的 `product_id`，`POST /api/uploader/download {product_ids}`，用 blob 方式触发浏览器下载 zip；未勾选时按钮禁用或提示。
- [5] `static/style.css`：上包页样式（日期分组、包列表行、勾选、下载按钮），对齐现有视觉。
- [6] 手工验收：先在生成器 Tab 选定至少一个 App，切到上包 Tab 能看到它按日期列出；检索 App 名能命中；勾选后批量下载得到 zip，解压见 `<App名>/1.*,2.*...` 且每张 <1M（验收：`.venv/bin/python -c "import app"` 无错 + 人工点检）。

## 验收标准
- `.venv/bin/python -c "import app"` 无报错
- 上包 Tab 按提审日期分组展示已选定的包，每项显示 App 名与张数
- 检索按 App 名命中；全局搜索结果展示文件路径
- 勾选批量下载得到 zip：每 App 一文件夹（名=App名），内部按序 1/2/3…，每张 <1M
- 未选定的 App 不出现在上包列表

## 执行摘要
All five change points are implemented and self-checked. Summary of what I did:

**改了哪些文件**
- `templates/index.html`：把 `#panel-uploader` 占位换成真实结构（检索框 + 搜索/下载按钮 + 日期分组列表容器）。
- `static/app.js`：`loadUploader()` 覆盖占位（按日期分组渲染已选定包），新增 `searchUploader()`（按 App 名检索、命中附路径）、`downloadUploaderSelected()`（blob 触发 zip 下载）、勾选集与按钮态管理、`initUploader()` 并接入 init 段。
- `static/style.css`：新增上包页样式（检索条、日期分组、勾选行卡片、路径列表），对齐现有视觉。

**验收**
- `.venv/bin/python -c "import app"` → 通过
- `node --check static/app.js` → 通过
- `tests/test_uploader_api.py + test_image_export.py + test_selection_api.py` → 16 passed，无回归

全部数据走 plan 82 的 `/api/uploader/{list,search,download}`，无新后端。浏览器点检属无人值守无法实跑，已逐条对照前后端契约确认覆盖。
