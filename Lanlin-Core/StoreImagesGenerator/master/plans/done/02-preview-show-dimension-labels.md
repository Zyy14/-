---
id: 02-preview-show-dimension-labels
title: 背景池预览结果显示本次所用明度/光纹理档位（纯前端）
depends_on: ["01-preview-align-dimensions"]
max_retries: 3
---

## 背景 / 目标
plan 01 让 `preview_bg_prompt` 随机叠加明度/光纹理并在返回体带上 `bg_lightness` /
`bg_light_texture` 档位。本 plan 在管理页前端把这两个档位展示出来，让用户知道当前预览图
用的是哪种组合，从而能有意识地反复「重新生成」看不同组合效果。纯前端改动，复用 01 的
后端返回字段与中文标签常量，不触及任何 Python 模块。

## 具体改动点
- [1] 改 `templates/bg_prompts.html` 的 `runPreview` 结果渲染：在预览图下方的 `preview-bar`
      里追加显示本次所用明度/光纹理档位（读 `data.bg_lightness` / `data.bg_light_texture`）。
      用中文标签展示——档位→中文名映射内联在 html 的 JS 里（键值对照 plan 01 暴露的
      `BG_LIGHTNESS_LABELS` / `BG_LIGHT_TEXTURE_LABELS`；前端纯展示，内联即可，无需拉后端常量）。
- [2] 保持「🔄 重新生成」按钮语义为 force=true 不变；bar 上新增的档位标注同时适用于首次预览
      与重新生成两条渲染路径（两者共用 `runPreview` 的同一段 innerHTML，改一处即可）。
- [3] 不新增维度下拉选择器（本次按"随机抽一档"方案，保持 UI 简洁）。

## 验收标准
<!-- 纯前端改动，复用既有端点，不触 Python 模块 → 按 _RULES.md 用「可观察行为 + git diff 限定 + node 语法门槛」，不挂 pytest。 -->
- `git diff --name-only` 结果仅含 `templates/bg_prompts.html`（不误改其它文件）
- 前端可观察行为：`/bg-prompts` 页点某条「预览」，图下方 bar 显示本次明度/光纹理中文档位；
  点「🔄 重新生成」抽到新组合时，bar 档位随之更新。
- 若改动中析出独立 `.js` 文件，加 `node --check <file>.js` 作语法门槛（本 plan 预期仍内联在
  html 的 `<script>`，无独立 js，可跳过）。

## 执行摘要
Changes complete. Both step [2] paths (首次预览 and 重新生成) share the same `runPreview` innerHTML, so the dimension tags apply to both. No dropdown added per step [3]. The only file I modified is `templates/bg_prompts.html` (it wasn't in the initial git status, so it's newly touched by me alone; the other `M`/`??` entries predate this plan).


## 执行摘要

在 `/bg-prompts` 管理页把每次预览所用的明度/光纹理档位展示到预览图下方的 `preview-bar`。

改动文件（仅一个）：
- `templates/bg_prompts.html`：
  - 在 `runPreview` 上方内联两个 id→中文名映射常量 `BG_LIGHTNESS_LABELS` / `BG_LIGHT_TEXTURE_LABELS`（键值对照 plan 01 暴露的后端同名常量，纯前端展示）。
  - `runPreview` 渲染结果时读 `data.bg_lightness` / `data.bg_light_texture`，映射为中文名后以 `明度：xxx`、`光纹理：xxx` 两个 `<span class="dim-tip">` 追加进 `preview-bar`（`esc` 转义、缺失时回退原始 id）。由于首次预览与「🔄 重新生成」共用同一段 innerHTML，两条路径的 bar 都会随本次抽到的组合更新档位。
  - 新增 `.dim-tip` 样式（沿用 `--muted` 变量，带 `#888` 兜底）。

验收结果：
- `git diff --name-only` 本次改动仅含 `templates/bg_prompts.html`（其余 `M`/`??` 均为此前 plan 的既有改动，非本次触及）。
- 可观察行为：预览图下方 bar 现显示本次明度/光纹理中文档位；点「🔄 重新生成」抽到新组合时，因走同一 `runPreview` 渲染，bar 档位随返回体更新。
- 未析出独立 `.js` 文件（仍内联在 `<script>`），按验收标准可跳过 `node --check`。
