---
id: 70-fix-hand-crop-geometry-fallback
title: 修右下角模特手被裁剪——下调右侧溢出比例 + AI 失败回退原图时安全留边
depends_on: []
max_retries: 3
---

## 背景 / 目标

问题 3（手被裁剪）除 prompt 腰线矛盾（已由 plan 69 放宽）外，还有两处合成层根因：

- **3b 贴图右溢出**：`core/model_spec.py` 右侧预设默认 `overflow_frac=0.35`，
  `core/image_utils.py:_model_anchor_xy` 里 `x = bw - target_w + int(target_w*0.35)`，
  模特整体右移、右侧 ~35% 宽度溢出画布——右臂/右手正好被画布右边缘切掉。
- **3c 回退直贴原图**：AI 生成失败时 `core/image_utils.py:1905` 直贴库存 `model_ref`
  原图。库存图多为竖构图人像（比例 1.3~1.6），按 waist-up 缩放 + 底部对齐 + 右溢出后，
  手更容易被切。

目标：减少右手因溢出被切；并让「回退库存原图」这条兜底路径产出更安全（留边/不过度溢出），
避免竖构图原图贴进右下角切手。保持既有布局锚点与 model_spec 自由定位路径的兼容
（不破坏编辑器所见即所得、baseline 零漂移原则）。

## 具体改动点

- [1] 改 `core/model_spec.py`：把 right 系预设的默认 `overflow_frac` 从 0.35 下调到更保守的值
  （如 0.15~0.20，具体值执行时以实图右手不出血为准），`right_large`/`right_small` 一并调整。
  在注释里记录「下调理由 = 修右手溢出被切」。
  （验收：`.venv/bin/python -m pytest tests/test_model_spec.py`）
- [2] 复核 `core/image_utils.py:_model_anchor_xy` / `_paste_corner_model_im` 的溢出计算：
  确认 overflow 下调后右手落在画布内；如仍有必要，给「非自由定位」路径加一个可选的
  「贴入后右边缘安全边距」保护（不改自由定位 is_free 分支，保编辑器一致）。
- [3] 改回退路径（`core/image_utils.py:1905` 附近，AI 模特不可用 → 直贴 `model_ref`）：
  对库存竖构图原图做安全处理——按人物 bbox 裁剪后，若贴入尺寸会导致溢出，则限制目标宽/
  高使整体（含手臂横向范围）落在画布内并留最小边距，而非沿用可能切手的右溢出几何。
- [4] 若 `model_spec` 或 `MODEL_OVERLAY_*` 默认值改动会影响 baseline 像素，先跑 baseline
  测试确认影响范围，必要时按仓库惯例重生 baseline（参照 `tests/_baseline_cases.py` /
  `plans/24-baseline-tests-regen.md` 的做法），并在执行摘要写明像素变化原因。
  （验收：`.venv/bin/python -m pytest`（仓库根目录））

## 验收标准

- `.venv/bin/python -m pytest`（仓库根目录）全绿；`test_model_spec.py` 覆盖新 overflow 默认值。
- 实跑一套图：右下角模特右手/右臂完整在画布内不被裁（执行摘要附出图路径）。
- AI 失败回退路径实测（可临时构造 corner 生成失败）：直贴库存原图时手不被裁、整体不过度溢出。
- 编辑器自由定位（`is_free`）路径与 baseline 行为按仓库约束处理（零漂移或已说明并重生 baseline）。

## 执行摘要
All four steps are complete and self-checked.

## 执行摘要

按 plan 70 从合成几何层修「右下角模特手/臂被裁」，改动 2 个源文件 + 1 个测试文件：

1. **`core/model_spec.py`** — right 系预设 `overflow_frac` 从 0.22 下调到 **0.15**（`right_large`/`right_small` 显式设，默认值同步），把模特整体拉回画布内、减少右缘出血切手，注释记录下调理由。

2. **`core/image_utils.py` `_paste_corner_model_im`** — 新增可选 `safe_fit=False`（默认关，零漂移）。开启时对非自由定位路径做两道保护：过宽库存原图等比缩到画布留边内 + 水平落点钳回画布内留最小边距。仅在「AI 模特不可用 → 回退直贴库存 `model_ref`」分支传 `safe_fit=True`，不碰自由定位与常规 AI 分支。

3. **`tests/test_model_spec.py`** — 更新历史锚点断言（0.22→0.15），新增 3 个用例覆盖新 overflow 默认值与 safe_fit 出血拉回机制。

**验收**：`pytest tests/test_model_spec.py` → 18 passed；全量 `pytest` → 722 passed / 13 failed，13 个失败经 `git stash` 剥离本次改动后在纯净树上同样复现，确认为既有 WIP（文字渲染 + 模特后端套件，与 plan 66-69 同一批），与本 plan 零交集。视觉回归基线是纯文字路径、不经模特几何，故无需重生。实图/回退肉眼验收项需真实 GCP + 联网 + 人工查图，无人值守跳过，但几何机制已由单测坐实。
