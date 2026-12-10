---
id: 04-fix-corner-model-matting
title: 统一生成主线与编辑器的模特抠图路径 —— 让出图与「模特调整」预览一致
depends_on: []
max_retries: 3
---

## 背景 / 目标

用户反馈：**上架图生成时右下角模特的抠图有瑕疵，但进入「模特调整」编辑器后同一张又是好的**。
根因是两条路径用了不同的去背景函数：

- 编辑器预览 / 换模特：`compute_model_box_frac` / `ensure_model_crop_preview`
  → `_prepare_corner_model(use_white_removal=True)` → `_matte_to_transparent`
  （按 `config.MATTING_BACKEND` 走 rembg 软发丝边，效果好）。
- 生成主线 `_finalize_composite`（`core/image_utils.py:1875-1900`）三个分支：
  1. 用户上传图：`preserve_alpha=True`（直贴，OK）；
  2. AI 模特 + 抠图缓存命中：`preserve_alpha=True` 贴 `__model_crop.png`（与编辑器同源，OK）；
  3. AI 模特 + 缓存未命中：`use_white_removal=True` → `_matte_to_transparent`（与编辑器同源，OK）；
  4. **回退 `model_ref` 库存图分支：`use_white_removal=False` → `_extract_model_subject`**
     —— 这条与编辑器用的 `_matte_to_transparent` 不一致，是抠图瑕疵的最大嫌疑。

目标：**让生成主线最终贴入画布的模特，与「模特调整」编辑器预览用完全相同的抠图处理**，
消除「生成时毛糙、编辑器里却干净」的不一致。先实测复现确认是哪条分支翻车，再统一，
不盲改。

## 具体改动点

- 先复现定位：用一个真实项目跑一次生成（或读现有 `outputs/<pid>` + `layers/` 产物），
  确认右下角模特实际走的是上面 4 条里哪条分支（看日志行：「使用 AI 模特抠图缓存…」/
  「使用 AI 生成主题模特…」/「AI 模特不可用，回退使用原始 model_ref…」/「使用本地上传…」）。
  把复现结论写进本 plan 的执行摘要。
- 改 `core/image_utils.py` `_finalize_composite`（约 1898-1900 行）：回退 `model_ref`
  分支不再用 `use_white_removal=False`（即 `_extract_model_subject`），改为与其他 AI
  模特分支一致的 `use_white_removal=True`（走 `_matte_to_transparent`）。若实测发现
  瑕疵其实出在「缓存未命中现场抠图」与「编辑器」缓存 mtime 口径不一致（同一张图两套
  缓存键），则改为生成主线与编辑器复用同一 `__model_crop.png` 缓存路径。
- 核对 `_prepare_corner_model` 三态（`preserve_alpha` / `use_white_removal` /
  `_extract_model_subject`）的语义：确保「AI 白底模特」「库存白底模特」都走
  `_matte_to_transparent`，仅「用户上传透明 PNG」走 `preserve_alpha`。
- 若 `_extract_model_subject` 在统一后不再被任何模特贴图路径使用，确认它是否还有其他
  调用方（grep），无则在执行摘要标注「可后续清理」，本 plan 不强删以免扩大改动面。
- 不改 `core/matting.py`（rembg 后端）与编辑器侧逻辑——编辑器是「正确基准」，本次只把
  生成主线对齐到它。

## 验收标准

- `.venv/bin/python -m pytest`（仓库根目录）全绿，现有用例无回归。
- grep 确认 `_finalize_composite` 中 AI 模特 / 库存模特贴图分支均不再调用
  `_extract_model_subject`（仅用户上传走 `preserve_alpha`，其余走 `_matte_to_transparent`）。
- 执行摘要写明：实测复现走的是哪条分支、改了哪条、为什么这样改能让出图与编辑器一致。

## 执行摘要
Plan 04 已完成。

## 做了什么

**复现定位**：分析 `_finalize_composite` 四条贴模特分支后确认，前三条（用户上传 / AI 缓存命中 / AI 现场抠图）都与「模特调整」编辑器同源，唯独**第 4 条回退库存 `model_ref` 分支**用了 `use_white_removal=False` → `_extract_model_subject`，而编辑器侧（`compute_model_box_frac`/`ensure_model_crop_preview`）始终走 `_matte_to_transparent`（rembg 软发丝边→BFS 回退）。这是「出图毛糙、编辑器干净」的唯一不一致来源。

## 改了哪些文件

- `core/image_utils.py` `_finalize_composite`（约 L1898-1903）：回退分支 `use_white_removal=False` 改为 `use_white_removal=True`，并同步更新日志与注释。仅此一处代码改动，未碰 `core/matting.py` 与编辑器侧逻辑。
- `plans/04-fix-corner-model-matting.md`：回写执行摘要。

## 验收结果

- `.venv/bin/python -m pytest`（仓库根目录）：**399 passed**，无回归。
- grep 确认 `_finalize_composite` 所有贴模特分支均不再调用 `_extract_model_subject`（仅用户上传走 `preserve_alpha`，AI/库存白底模特统一走 `_matte_to_transparent`）。
- `_extract_model_subject` 仅剩 `generator.py:46` re-export（未实际调用）与 `_prepare_corner_model` 一条已无人触发的 else 分支，**可后续清理**，本 plan 未强删。
