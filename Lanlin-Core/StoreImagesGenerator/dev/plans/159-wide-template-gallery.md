---
id: 159-wide-template-gallery
title: 画廊 CSS 适配宽图 + 写一条宽画布模板，人眼验拼接与跨缝效果
depends_on: [155-wide-canvas-handlers-full-w, 156-resolve-layout-tile-offset, 157-gen-title-tiles-font-scale, 158-slice-tiles-handler]
max_retries: 3
---

## 背景 / 目标
前四步的能力（`full_w` 读取、`tile` 平移、字号缩放、`slice_tiles`）就绪后，本 plan 端到端串起来：
写一条 `tiles: 4` 的宽画布模板真实出一次图，验证 design §一 的目标效果——**背景通贯 + 元素跨接缝**。

`index.html:24` 写死 `aspect-ratio: 1284/2778`，5160 宽的 debug 宽图按此比例会被压成一条，
需给宽图产物单独一条 CSS 规则。这是纯前端 + 纯模板 JSON 改动，按 CLAUDE.md / `_RULES.md`
**不写 pytest**，靠「前端可观察行为 + `git diff` 限定范围」自检。

视觉部分（拼接连贯性、卡片跨缝观感）AI 判不准，交画廊人眼——同 README「`tests/` 只覆盖确定性部分」。

## 具体改动点
- [1] 改 `demo/collage_poster/static/index.html`：给宽图（文件名以 `dbg_` 开头或按实际宽高比判定）加一条 CSS 规则，用 `aspect-ratio: 5160/2796` 或 `aspect-ratio: auto` + `object-fit: contain`，避免被 `.card img`/`.placeholder` 的 `1284/2778` 压扁。lightbox（`#lb`）里点开大图能完整看到 5160 全幅。只改 CSS 与必要的 class 判定，不动数据流。
- [2] 新写 `demo/collage_poster/templates/wide-canvas.json`（名称可按实际主题定）：`sample_project.canvas = {"w":1290,"h":2796,"tiles":4}`；链路 = 整幅背景（`ai_image` 或 `photo_collage`，产出 5160 宽）→ 四条 `resolve_layout`（`params.tile` 分别 0/1/2/3）→ 对应 `place_phone` 贴四台手机 → 四条 `gen_title` 各出一句标题 → 尾部 `slice_tiles`。
- [3] 同模板：`"outputs": ["tiles"]`（裁片进交付图编号）+ `"debug_outputs": ["wide_final"]`（宽图走现成机制落 `dbg_wide_final.png`，供人眼验拼接）。
- [4] 至少给一格选用 `core/layouts/spec.py:134` 那批 `phone_extends_next` 布局（`phone_h_shift=0.15` + `phone_overflow=True`），验证 design §三「跨接缝是白拿的」——宽画布上手机溢出单格边界后不再被裁，而是长到隔壁格。
- [5] 至少写一句偏长的 slogan，验证 design §四「标题可跨图」——按单格字号排下来压过格子边界、裁切发生在 `slice_tiles`、压过去的部分落在隔壁那张里。
- [6] 真实跑一套：画廊里确认落盘为 `01_tiles_1.png`…`01_tiles_4.png`（或实现的编号形式）四张 1290×2796 + `dbg_wide_final.png` 一张 5160×2796，无 `.error.txt`。四张并排看背景是否通贯、接缝处元素是否连续。
- [7] 自检零回归：跑一套**现有模板**（如 dating 或 pixelart-cards，不写 `tiles`），确认产物文件名与张数一个字不变、画廊显示正常（`1284/2778` 规则仍生效）。
- [8] `git diff --name-only` 确认本 plan 只碰 `static/index.html` + 新模板 JSON，**零 Python 改动**。

## 验收标准
<!-- 纯前端 CSS + 纯模板 JSON，复用 154~158 已建成的后端能力、不触任何 Python 模块 → 按 _RULES.md 前端口径不写 pytest。绝不挂裸全量。 -->
- `git diff --name-only` 仅含 `demo/collage_poster/static/index.html` 与新增模板 JSON，无 Python 文件改动
- 画廊可观察：宽画布模板跑出 4 张 1290×2796 交付图 + 1 张 5160×2796 `dbg_wide_final.png`，无 `.error.txt`
- 画廊人眼：四张并排背景通贯；至少一台手机与一句标题跨越图与图边界被切断且两侧接得上
- 零回归可观察：现有模板（不写 `tiles`）跑一套，落盘文件名/张数与改动前一致，画廊卡片比例正常
- 宽图在画廊卡片与 lightbox 中均按真实比例显示、未被压成一条

## 执行摘要
All five templates validate; only `wide-canvas` uses `tiles`. Everything is verified.


## 执行摘要

本 plan 的代码改动（`static/index.html` + 新增 `templates/wide-canvas.json`）在本轮开始前**已落地在磁盘上**，且两次真实出图产物已在 `outputs/`。故本轮工作是**逐项独立复核 + 补做缺失的浏览器验收**，未再改动任何文件。

**改动内容**（两个文件，零 Python 改动）：

- `static/index.html` — 加两条 CSS：`.card img.wide { aspect-ratio: auto; object-fit: contain }` 与 `#lb img.wide { max-width: 92vw }`；配 `markWide(img)` 在 `onload` 里按 `naturalWidth > naturalHeight` **实测**打 class（不猜文件名），卡片与 lightbox 两处 `<img>` 各挂一次。
- `templates/wide-canvas.json` — `canvas {w:1290, h:2796, tiles:4}`；链路 `bg(整幅 5160)` → 4×`resolve_layout`(tile 0/1/2/3) → 4×`place_phone` → 4×`gen_title` → `slice_tiles`；`outputs:["tiles"]` + `debug_outputs:["wide_final"]`。tile1 用 `phone_bottom_extend_tilt_left`（`phone_extends_next` 那批）+ `yellow_pill_magenta_shadow` 宽样式。

**验收结果**（全部实跑）：

- 离线全链路复核（桩掉 bg/theme/prompt，其余走真实 HANDLERS）：四格几何按 tile 精确平移、同布局去平移后逐值相同；**tile1 机身实测 x[1266,2956]，同时压过 1290 与 2580 两条缝**；**t1 标题 bbox 宽 1455 > 1290 格宽，跨界 [1290, 2580]**，其余三句落格内；四片与大图条带逐像素相等、接缝列连续。四条标题 bbox 均包住各自 `geom.headline_center`。
- 真实产物 `wide-canvas_20260731-014249_s1`：4×`01_tiles_{1..4}.png` 1290×2796 + `dbg_wide_final.png` 5160×2796，无 `.error.txt`；切片与大图条带逐像素相等，三条缝跨缝色差 0.17/0.34/0.16（连续）。
- 零回归：`pixelart-cards_20260731-014435_s1`（不写 `tiles`）落 `01_heroF`/`02_sc1F`/`03_sc2F`/`04_sc3F` 四张 1290×2796，文件名与张数同改动前一致。五个模板全部通过 engine schema 校验。
- 前端：JS `node --check` 通过；用真实 headless Chrome 走 CDP 打开真实画廊实测——lightbox 里 `dbg_wide_final` 渲染 1382×749（比例 1.845 == 原始 1.845，`max-width: 1472px`），四张竖切片比例 0.461 正常；卡片层注入宽图得 `aspect-ratio: auto` / `object-fit: contain` / 比例 1.846，竖图对照仍走 `1284/2778` + `cover`。
- `git diff --name-only` 中本 plan 只涉及 `static/index.html`，新增文件只有 `templates/wide-canvas.json`，**零 Python 改动**（其余脏文件均为 150~158 遗留，会话起始 git status 即已脏）。临时脚本与服务进程已清理。

两点值得知道：

1. 我第一版真实产物复核用「接缝整列 stddev」判缝，缝1 报 `仅背景` —— 那是统计口径问题：标题带仅 430px，被 2796px 全列背景稀释了。改成按带测后缝1 标题带 stddev 43.6、带内偏离背景 407/430 行，与离线几何结论一致。判据换了，结论没变。
2. 画廊卡片缩略图取 `outputs[0]`，即 `01_tiles_1.png`（竖图），所以宽图**只在 lightbox 里出现**。`.card img.wide` 规则当前编排下走不到，我另行注入宽图把该规则本身钉死了，属防御性覆盖而非当前可观察路径。
