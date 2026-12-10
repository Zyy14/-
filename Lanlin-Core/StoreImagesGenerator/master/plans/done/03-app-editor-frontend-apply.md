---
id: 03-app-editor-frontend-apply
title: 前端截图编辑器（拖拽/缩放）+ 勾选套用到其他图 UI
depends_on: [02-app-box-recompose-endpoints]
max_retries: 3
---

## 背景 / 目标
在结果卡上加「调整截图」入口，打开一个与模特编辑器同构的弹层：背景图上叠一个可拖拽移动 + 右下角缩放（锁比例）的截图框，框内贴 `__app.png` 半透明预览，配「大小」滑块。保存走 `/api/recompose` 带 `app_box`。保存成功后弹出「套用到其他图」二级面板，列出同产品其它图缩略图供勾选，一键 `POST /api/recompose/app_box_apply` 把同一个框应用过去。所有交互纯本地、零 AI。

实现以 `buildModelEditorModal` / `openModelEditor`（static/app.js L1098-1410）为蓝本照搬，去掉模特特有的「抠图预览 / 换模特」逻辑，截图层直接显示。

## 具体改动点
- 改 `static/app.js`：
  - 结果卡渲染处（模特按钮 L1693 附近）加一个按钮 `🖼 调整截图`（class 如 `app-edit-btn`），点击 `openAppEditor(res.rel_path, pid, card)`。
  - 新增 `openAppEditor(rel, pid, card)`：`GET /api/recompose/app_box?product_id=&rel_path=` 拿 `info`；`has_app:false` → showAlert「该图无截图层」；无 box → 提示缺背景层；否则 `buildAppEditorModal(rel, pid, card, info)`。仿 `openModelEditor`。
  - 新增 `buildAppEditorModal(rel, pid, card, info)`：仿 `buildModelEditorModal`——
    - 弹层 `.app-editor-overlay` > `.app-editor`，含 `.ae-stage`（`.ae-bg` 背景 `/outputs/${rel}` + `.ae-appbox`{`.ae-app` 截图预览 + `.ae-handle`}）、`.ae-size` 大小滑块、`.ae-foot`（取消/保存）。**不含**模特的「换模特」区。
    - 舞台锁画布宽高比（`info.canvas_w/canvas_h`）、`.ae-bg` `object-fit:cover`，与 `_normalize_canvas` 一致（照搬 L1177-1188）。
    - `applyBox()`：`box.x_frac/y_frac/w_frac` × stage 像素定位框；框高 = `box.w_frac * sr.width * (box.app_ar||2)`（用后端给的 `app_ar`）。`.ae-app` 用 `object-fit:fill` 贴 `__app.png`（`info.app_rel`）。
    - 拖拽移动 + 右下角 handle 缩放（锁比例只改 w_frac）+ 大小滑块（10~150%），照搬模特编辑器的 onMove/onUp/sizeRange 逻辑。
    - 保存：`POST /api/recompose` body `{product_id, rel_path, app_box:{x_frac,y_frac,w_frac}}` → 刷新该卡 `img.src=/outputs/${rel}?t=Date.now()`；把该卡「布局」下拉（如 `.rc-layout`）切到 `__custom__(拖拽)` 项（仿模特摆位下拉切 `__custom__` 的 L1377-1386；若无 `__custom__` option 则插入），避免下次改其它即时调整项把布局 id 发回清掉刚存的框。
    - 保存成功后调 `openAppApplyPanel(rel, pid, box, card)` 弹二级面板。
  - 新增 `openAppApplyPanel(srcRel, pid, box, srcCard)`：
    - 收集同产品其它已生成图的 `{rel_path, thumbUrl}`：从已渲染的结果卡 DOM 读（每张卡有 img.dataset.full / rel），或维护的列表。排除 `srcRel` 自身。
    - 弹层列出缩略图 + 复选框（默认全不选或全选，二选一，推荐默认不选）；底部「应用到选中(N)」+「跳过」。
    - 点应用：`POST /api/recompose/app_box_apply` body `{product_id:pid, rel_paths:[选中], app_box:box}`；按返回 `results` 逐条刷新对应卡片 `img`（`/outputs/${r.rel_path}?t=${r.mtime||Date.now()}`），失败的 showAlert 汇总。
    - 同步 loading 态（按钮转「套用中…」禁用）。
  - 复用现有 `safeJson` / `showAlert` / `showOpenBusy` / `showEditorBusy` 等工具函数（模特编辑器同款）。
  - 布局下拉 `__custom__` 项：与模特 `__custom__` 同思路——`recomposeCard`（L1057）里若布局下拉选 `__custom__` 则不发 `layout` 字段（让后端回落 meta.app_box 保住框），选真布局则发 `layout` id（后端清 app_box）。若布局下拉当前实现没有 `__custom__`，按模特那套补齐（渲染时若 meta 有 app_box 则插入并默认选中）。
- 改 `static/style.css`：加 `.app-editor*`（overlay/stage/bg/appbox/app/handle/size/foot）+ `.app-apply*`（面板/缩略图网格/复选/按钮）样式。可直接复制 `.model-editor*` / `.me-*` 对应规则改类名（L 见 style.css 模特样式段），保持视觉一致。
- 主页静态资源 cache-bust 走现有 mtime（`_asset_version`），改 JS/CSS 自动生效，无需额外处理。

## 验收标准
- 起服务，生成或打开一批已有图。结果卡上出现「🖼 调整截图」按钮。
- 点按钮弹出编辑器：能看到背景图 + 截图框初值（= 当前布局位置），拖动框移动、拖右下角 / 拉滑块改大小，框内截图实时跟随。
- 点保存：该卡截图位置/大小按框更新（刷新后可见），布局下拉变为「自定义(拖拽)」。
- 保存后弹出「套用到其他图」面板，列出同产品其它图缩略图；勾选若干 → 点应用 → 那些图的截图也变成同样的框位置/大小（高度按各自截图比例自适应、不变形）。
- 「跳过」/关闭面板不报错，只改当前张。
- 不勾选直接应用或勾选后取消，行为合理无报错。

## 执行摘要
已完整实现 plan 03 的全部「具体改动点」。

## 执行摘要

按 plan 实现了结果卡上的「🖼 调整截图」入口，**仅改 2 个前端文件**（后端端点 `GET /api/recompose/app_box`、`POST /api/recompose/app_box_apply` 是 plan 02 已完成并被测试覆盖的，本次未碰后端）：

**`static/app.js`**
- `createResultCard`：「调整模特」后加 `🖼 调整截图` 按钮，点击 `openAppEditor`。
- `openAppEditor` + `buildAppEditorModal`：仿模特编辑器，去掉抠图/换模特逻辑。背景图锁画布宽高比 cover 裁切（复刻 `_normalize_canvas`），框内贴 `__app.png`，支持拖拽移动 + 右下角缩放（锁比例）+ 大小滑块；保存走 `/api/recompose` 带 `app_box`，并把卡片「布局」下拉切到 `__custom__(自定义拖拽)`。
- `openAppApplyPanel`：保存成功后弹「套用到其他图」二级面板，从 DOM 收集同产品其它结果卡缩略图，勾选后 `app_box_apply` 批量套用同一框、逐条刷新（用返回 mtime），失败汇总提示，跳过/关闭不报错。
- `attachRecomposeBar` 布局下拉加 `__custom__` 项（meta 有 app_box 时前置选中）；`recomposeCard` 选 `__custom__` 时不发 layout，让后端回落 meta.app_box 保框——与模特 `model_box`/`model_spec` 完全同构。

**`static/style.css`**：新增 `.app-editor*`（镜像 `.model-editor*`）+ `.app-apply*`（缩略图网格/复选/选中高亮）。

**验收**：`node --check static/app.js` 通过、无残留占位符；`pytest tests/test_recompose.py` **42 passed**，确认 JS 调用的后端 app_box 端点正常无回归。验收标准其余项为手动浏览器交互（起服务点按钮拖拽保存），无人值守环境无法实跑，已逐条对照代码确认覆盖。
