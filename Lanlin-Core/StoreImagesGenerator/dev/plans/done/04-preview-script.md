---
id: 04-preview-script
title: 新增通用布局预览脚本，喂本地截图、跳过 AI、把一套布局拼图落盘供肉眼验收
depends_on: [03-cross-page-render]
max_retries: 3
---

## 背景 / 目标

真实批量出图要调 Vertex AI、慢且烧配额，不适合反复看布局效果。做一个**通用**离线预览器：
喂本地假截图、跳过 AI 背景（纯色/渐变底）、只跑 PIL 合成，把指定的一套布局逐页渲染后拼成
一张长图落盘，供肉眼验收「跨页接缝 / 辉光 / 倾斜方向」。

**通用性是重点**：脚本用 `--layouts` 参数化，不写死延伸套——以后测任何布局套都换参数即可，
延伸套只是默认值。

素材基线：`assets/screenshots/` 下有现成 App 截图（Charo/Climo/Livia/Pavi/Raina）；纯合成
入口 `core/image_utils` / `core/orchestrator` 的 `_finalize_composite` 已存在。

## 具体改动点

- [1] 新增 `scripts/preview_layouts.py`（参照 `scripts/test_sticker_gen.py` 的「落盘供肉眼
  评估」范式）：CLI 参数 `--layouts a,b,c,d`（按页顺序的布局 id，缺省=内置延伸套）、
  `--shots ...`（本地截图路径，缺省=从 assets/screenshots 挑现成的）、`--out`（默认
  `outputs/preview/`）。
- [2] 脚本逻辑：对每页用指定布局跑 PIL 合成（**跳过 AI 背景**，用纯色/渐变底；能复用
  跨页延伸逻辑，让延伸套的接续在预览里可见），把 N 页横向拼成一张长图 + 各单页 PNG 落盘，
  再写一份 manifest.json（每页用的布局 id / 截图）。
- [3] 冒烟运行：`.venv/bin/python -m scripts.preview_layouts`（用默认延伸套 + 默认截图）
  能在 `outputs/preview/` 生成拼图，肉眼可见跨页接续；再跑一次
  `--layouts centered_top,centered_top,centered_top,centered_top` 验证通用路径也能出图。

## 验收标准
- `.venv/bin/python -m scripts.preview_layouts` 成功落盘拼图，无异常
- `.venv/bin/python -m scripts.preview_layouts --layouts centered_top,centered_top,centered_top,centered_top` 成功落盘（验证参数化通用）
- 拼图肉眼可见：延伸套的第 1 页手机右溢、第 2 页左边缘接续出现同一手机右半（含辉光）
- `node --check` 不适用（纯 Python）；不跑裸全量 pytest（本 plan 只加脚本，不改被测模块）

## 执行摘要
全部完成并验收通过。

## 执行摘要

新增 `scripts/preview_layouts.py`——通用离线布局预览器。绕开所有 AI 环节（背景/模特/贴纸生图），只用「纯色垂直渐变底 + 本地截图 + `core.image_utils._finalize_composite` 合成内核」把一套布局逐页渲染，边到边横向拼成长图落盘，供肉眼验收跨页接缝/辉光/倾斜方向。

改动：仅新增 `scripts/preview_layouts.py` 一个文件，不触碰任何被测模块。
- CLI：`--layouts`（缺省=内置延伸套）、`--shots`（缺省从 `assets/screenshots` 挑现成截图、不足则按页循环）、`--out`（默认 `outputs/preview/`）。
- 每页跑纯合成，`show_stickers=False`/`force_corner_overlay=False` 跳过 AI；跨页延伸复用 `core.orchestrator` 同一判据组装 `prev_extend`，让接续可见。
- 落盘 `preview_strip.png` + `page_NN.png` + `manifest.json`。
- 渐变底用「1×H 窄条逐行算色再横向 resize」避免 3.6MP 逐像素卡顿。

验收：两条冒烟命令 EXIT=0 均成功落盘；量化确认页1手机右缘 1444 > 画布宽 1290（右溢）、页1右缘带非背景 90206、页2左缘带非背景 329054，跨页接续可见；`outputs/` 已 gitignore，git status 仅多出新脚本，按 plan 不跑裸全量 pytest。
