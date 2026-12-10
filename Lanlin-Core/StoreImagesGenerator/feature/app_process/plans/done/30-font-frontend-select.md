---
id: 30-font-frontend-select
title: 前端字体选择入口：/api/fonts + 样式区字体下拉（随机/AI/具体字体）
depends_on: ["28-random-font-baseline"]
max_retries: 3
---

## 背景 / 目标
plan 28 让 `font_id` 成为和 layout / text_style 平级的可选维度并打通注入，但目前只能「随机」或（plan 29）「AI 抉择」，用户无法手动指定字体。本 plan 补齐前端入口：后端暴露 `/api/fonts`（薄封装 `core.fonts.list_fonts()`），前端在文字样式选择处加一个字体下拉，选项含「随机」（默认，对应不传 / None → 走 plan 28 的随机逻辑）、「AI 抉择」（对应交给 plan 29 的 ai_theme 链路）以及字体库里每个具体 `font_id`。用户显式选具体字体时，作为最高优先级 override 下传（对应 `resolve_font` 的 override 参数）。本 plan 不改渲染与选择内核，仅接通「UI 选值 → 既有 font_id override 入参」。

## 具体改动点
- [1] 改 `app.py`：新增路由 `/api/fonts`，返回 `{"fonts": list_fonts()}`（仿 `/api/text_styles` 的 `api_text_styles`，第 1337 行附近）。
- [2] 改 `app.py` 接收 font override 的入口（单项目生成 / 批量生成 / recompose 的请求解析处，仿 `text_style_id = (data.get("text_style") or "").strip() or None`）：解析 `data.get("font")`，归一为「非空 id 或 None」，作为 `font_id` override 透传进 plan 28 已建好的 `font_id` 入参链路与持久化字段（`meta` / job `_font`）。「随机」「AI」选项对应前端传空 / 特定哨兵值，归一为 None（交回随机 / AI 回落）。
- [3] 改前端（`static/app.js` + 必要的 `static/style.css` / 模板 HTML）：在文字样式下拉旁加「字体」下拉，启动时拉 `/api/fonts` 填充，默认选「随机」。选中值随生成请求体的 `font` 字段提交。字体库为空时下拉只有「随机 / AI」两项，不报错。
- [4] 新增 / 扩充测试 `tests/test_api_fonts.py`：请求 `/api/fonts` 返回结构正确（`fonts` 为 list，元素含 id/label）；生成入口传 `font=<id>` 时该 override 进入下传参数（可 mock 生成函数断言收到的 `font_id`），传空 / 哨兵时为 None。

## 验收标准
- `.venv/bin/python -m pytest tests/test_api_fonts.py` 全绿
- `.venv/bin/python -m pytest tests/test_font_styles.py tests/test_font_inject.py tests/test_fonts.py` 全绿
- 手动：启动服务，文字样式区出现「字体」下拉，默认「随机」；放入字体后下拉可见对应项，选中并生成后该图使用所选字体（输出可见字体变化）
- 字体库为空时前端只展示「随机 / AI」且生成不报错（零漂移回落 None）

## 执行摘要
plan 30 已完整实现并通过全部可自动化验收。

## 执行摘要

接通「UI 字体选值 → 既有 font_id override 入参」，改动 3 个文件 + 新增 1 个测试，不碰渲染 / 选择内核。

**关键核对**：plan 文本把请求字段写作 `font`、把后端解析当作待做项，但 plan 28 已把字段名定为 `font_id` 并贯通了单图 / 重试 / 批量 / recompose 四个入口的解析、job 字段与 meta 持久化。为与既有先例一致、避免分叉字段，前端统一发 `font_id`，后端解析（步骤 [2]）实际已由 plan 28 完成，本 plan 仅补齐 UI 入口与 `/api/fonts` 路由。

- **[1] `app.py`**：新增 `GET /api/fonts`（仿 `api_text_styles`，call-time import），返回 `{"fonts": list_fonts()}`，空库返回 `[]`。
- **[2] 后端解析**：核对三处生成入口已解析 `font_id` 并写进 job 与下传链路（plan 28 完成），无需改。「随机 / AI」发空串 → 归一 None → 回落随机 / AI 链路。
- **[3] 前端**：`templates/index.html` 两面板各加「字体」下拉；`static/app.js` 新增 `selectedFont()`（`__ai__` 哨兵与空串均归一为「不指定」）、`loadFonts()`（首两项「随机（默认）」「AI 抉择」value 空串，其余库内 font_id，空库只剩这两项），init 调用，`/api/generate` 与重试请求体加 `font_id: selectedFont()`。
- **[4] `tests/test_api_fonts.py`**（5 用例）：端点结构 / 空库 + 生成入口 override 透传 / 空串 / 缺省 → None。

**验收**：`test_api_fonts.py` 5 passed；`test_font_styles + test_font_inject + test_fonts` 33 passed；`node --check static/app.js` 通过。手动浏览器项无人值守跳过，空库回落逻辑已被 `loadFonts()` + `test_api_fonts_empty` 覆盖。
