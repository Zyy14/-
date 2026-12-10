---
id: 23-cleanup-merge-editor
title: 全链路删 subtitle/show_subtitle + 文字位置编辑并入截图编辑器
depends_on: [22-layout-center-position]
max_retries: 3
---

## 背景 / 目标
副标题概念已被砍掉（文字结构归样式内部、定位归布局中心点），但 `subtitle` / `show_subtitle` 这条开关仍贯穿前端两处下拉、`app.py` 透传、`core/overrides.py`、`core/orchestrator.py` 两条路径与 `meta` 快照。本 plan 把这条链路全链路彻底删除；同时把独立的「文字位置编辑器」并入「调整截图」编辑器——一次保存同时带 `app_box` + `text_pos`，消除「拖文字后选布局/调截图把 text_pos 清掉」的覆盖窗口。`text_pos` 与 `title_center` 已在 plan 22 统一为中心点语义，本 plan 只接线、不再改坐标语义。

## 具体改动点
- [1] 改 `core/overrides.py`：`apply_page_override` 返回值去掉 `show_subtitle`（从 6 元组降为 5 元组），删除 `resolve_toggle(ov.get("subtitle"), True)` 那一项；更新 docstring。（验收：`.venv/bin/python -m pytest tests/test_overrides.py`）
- [2] 改 `core/orchestrator.py` 生成路径：`apply_page_override` 解包去掉 `show_subtitle`；`add_headline(...)` 调用删 `show_subtitle=` 入参（base.py 在 plan 19 已删该形参）；`save_meta` 的快照 dict 删 `"show_subtitle"` 字段。
- [3] 改 `core/orchestrator.py` recompose 路径（`recompose_single`）：删 `show_subtitle = resolve_toggle(params.get("subtitle"), ...)` 行、删 `add_headline(...)` 的 `show_subtitle=` 入参、删 `meta.update({...})` 里的 `"show_subtitle"`；docstring 的 params 说明去掉 `subtitle`。
- [4] 改 `app.py`：删 recompose 端点入参里的 `"subtitle": data.get("subtitle")` 透传（约 app.py:1753）与批量 override 里的 `"subtitle": "off"`（约 app.py:419）；注释中「副标题」措辞按需调整。
- [5] 改 `static/app.js` slot 配置区：删「副标题」下拉（约 app.js:408-409 的 `<label>副标题`/`.slot-subtitle`）、`setSel('slot-subtitle', ...)`（约 564）、`get('slot-subtitle')` 与 `if (subtitle === 'off') ov.subtitle = 'off'`（约 596-603）。
- [6] 改 `static/app.js` recompose 结果卡：删 `.rc-subtitle` 下拉（约 app.js:1187-1190）与 payload 里的 `subtitle: get('.rc-subtitle')`（约 1228）。
- [7] 改 `app.py` 的 `/api/recompose/app_box` GET 端点：响应补返回 `text_pos`（取 `meta.text_pos`，缺省回落该图 `layout` 的 `title_center`，即 plan 22 的布局默认中心点），供前端编辑器初值。
- [8] 改 `static/app.js` 截图编辑器（`buildAppEditorModal`）：在 `.ae-stage` 内加一个文字中心标记 `.ae-text-marker`（CSS `translate(-50%,-50%)`，中心锚点），初值取 info.text_pos，支持拖拽（复用 stageRect 比例换算与水平居中吸附辅助线）；`box` 之外维护一个 `textPos = {x_frac, y_frac}`。
- [9] 改 `static/app.js` 截图编辑器保存（约 app.js:1771-1782）：`POST /api/recompose` 的 body 同时带 `app_box: savedBox` 与 `text_pos: textPos`，一次保存两者。
- [10] 删 `static/app.js` 独立文字位置编辑器：`openTextEditor` / `buildTextEditorModal`（约 app.js:1935-2068）、卡片上的 `✍ 文字位置` 按钮（约 2435）及其事件绑定（约 2474 的 `.text-edit-btn`）。`.text-editor*` 相关 CSS 若仅此处用可一并清理（`static/style.css`）。
- [11] 自检全链路无 `show_subtitle` / `subtitle` 残留：`grep -rn "show_subtitle\|slot-subtitle\|rc-subtitle\|openTextEditor\|buildTextEditorModal" core/ app.py static/` 仅余无关命中或为空。

## 验收标准
- `.venv/bin/python -m pytest tests/test_overrides.py tests/test_recompose.py tests/test_orchestrator_transmit.py` 全绿（test_recompose 中若仍断言 subtitle 需在 plan 24 一并改；本 plan 至少 import / 解包不报错）
- `.venv/bin/python -c "import app"` 与 `.venv/bin/python -c "import core.orchestrator, core.overrides"` 不抛异常
- `grep -rn "show_subtitle" core/ app.py` 无业务残留（仅注释/历史 meta 兼容读取除外）
- `node --check static/app.js`（或浏览器加载无语法错误）：截图编辑器能打开、文字标记可拖拽、保存一次带回 app_box+text_pos；卡片上不再有独立「文字位置」按钮

## 执行摘要
全部步骤完成并通过验收。

## 执行摘要

按 plan 23「具体改动点」全 11 步落地,全链路删除 `subtitle`/`show_subtitle` 并把独立文字编辑器并入截图编辑器。

**后端**
- `core/overrides.py`:`apply_page_override` 返回 6→5 元组,删 `resolve_toggle(ov.get("subtitle"))` 与 docstring 对应说明。
- `core/orchestrator.py`:生成路径解包去 `show_subtitle`、save_meta 快照删字段;recompose 路径删 `resolve_toggle(params.get("subtitle"))`、`add_headline` 入参、meta.update 字段、docstring 的 `subtitle` 说明。
- `app.py`:删批量 override 的 `subtitle:"off"` 与 recompose 端点的 `subtitle` 透传;GET `/api/recompose/app_box` 响应新增 `text_pos`(优先 `meta.text_pos`,缺省回落 `layout.spec.title_center`)。

**前端 `static/app.js`**
- 删逐页面板「副标题」下拉 + `setSel`/`collectPageOveride` 分支;删结果卡 `.rc-subtitle` 下拉与 payload;删独立 `openTextEditor`/`buildTextEditorModal`(约 150 行)与「✍ 文字位置」按钮及绑定。
- 截图编辑器加 `.ae-text-marker` 文字标记:独立拖拽(中心锚点 + 水平居中吸附),`textPos` 初值取 `info.text_pos`,`applyAll` 统一定位,保存一次下发 `app_box + text_pos`。

**测试**:`test_orchestrator_transmit.py` / `test_recompose.py` 移除残留 subtitle 断言。

**验收结果**
- `pytest tests/test_overrides.py tests/test_recompose.py tests/test_orchestrator_transmit.py` → **65 passed**
- `import app` / `core.orchestrator, core.overrides` / `core.image_utils` 均不抛异常
- `node --check static/app.js` 通过
- `grep show_subtitle` 仅余 `core/text_effects/base.py:219` 一条历史说明注释(无业务逻辑),符合豁免
