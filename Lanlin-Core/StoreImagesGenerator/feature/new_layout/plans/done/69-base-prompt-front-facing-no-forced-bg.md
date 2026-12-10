---
id: 69-base-prompt-front-facing-no-forced-bg
title: 右下角模特 base 重构——正面微笑+身体略侧、手持主题道具、放宽腰线、去朝左、移除写死背景约束
depends_on: []
max_retries: 3
---

## 背景 / 目标

与用户确认后敲定的新 base 方向：右下角模特 = **系统基础约束（base）+ 产品描述派生的主题一句
（corner_motif）** 就够了。当前 `core/model_prompt_config.json` 的 base 有几处与该方向冲突，
且是问题 2（姿势/主题雷同）与问题 3a（手被腰线裁切）的根因：

- **朝向自相矛盾**：`shared.pose_line` 与 `product_profile.py` 派生 `corner_motif` 的 LLM 指令
  **都写死「视线/手势朝画面左侧」**（历史为把视线引入 App）。用户要改成「身体略侧、脸看镜头」，
  这两处「朝左」必须同步去掉，否则模型收到打架指令。
- **腰线裁切 vs 手（问题 3a）**：`shared.composition_line` 写死
  "strictly cropped at the waist, showing only head, shoulders, chest, and arms"，
  与「手持主题道具」矛盾——手在腰线附近做动作就被切。用户选「手持主题道具 + 放宽腰线」。
- **写死白底背景**：`background.white` 段强制「纯白底 + razor-sharp 边缘」。用户指出现在本地
  抠图（rembg）够强，**不应写死白底/绿底**——让模型自由产出自然背景，产出后交本地抠图去背景。

用户敲定的新 base 保留：真实感 + 半身 + 白底质量/负面词（负面词保留，但背景硬约束移除）+
性别 + 身材约束 + **姿势=正面视人、微笑、身体可略侧**。随 App 变的只有 `corner_motif` 一句。

本 plan 只动 prompt 文本（JSON + product_profile 的 LLM 指令），不动生成/几何/抠图链路。

## 具体改动点

- [1] 改 `core/model_prompt_config.json` `shared.pose_line`：重写为「身体略侧、脸与眼神看向
  镜头（正面视人）、自然微笑、放松自然姿态、自然手持一件主题相关道具」。**删除**原句里
  "oriented toward the LEFT side of the frame ... NOT toward the right" 的朝左约束。
- [2] 改 `core/model_prompt_config.json` `shared.composition_line`：从「strictly cropped at
  waist / only head,shoulders,chest,arms / do NOT show ...」放宽为「upper-body / half-body，
  **允许包含手部与所持道具**，手与道具完整在画面内不被裁切」；保留「不露胯/腿/脚」的收口。
- [3] 改 `core/model_prompt_config.json` `shared.position_line`：由「slightly left-of-center」
  视需要调整为居中或轻微偏移（与「身体略侧、正面视人」协调，不再强制偏左引导）。
- [4] 改 `core/model_prompt_config.json` `background` 段：**移除写死白底/razor-sharp 硬约束**。
  改为不强制背景颜色（允许模型出自然/主题背景），产出后交本地 `_matte_to_transparent`(rembg)
  抠图。保留最小的「主体清晰、便于抠图」提示即可。同步调整 `template` 里 `bg_block` /
  `output_line` 的措辞，使其不再声称纯白底。
  （注意：`build_corner_model_prompt` 默认 `background="white"`，需确认改后默认路径产出的
  prompt 不再写死白底；两个后端调用点传入的 background 值一并核对。）
- [5] 改 `core/product_profile.py` 派生 `corner_motif` 的 LLM 指令（第 234-244 行附近）：
  **删除「朝左（oriented toward the LEFT）」**约束，改为「自然手持一件主题相关小道具、
  正面呈现」；保留「不铺整场景、不含手机/屏幕、不描述身材/脸/背景/光线（这些在 base 固定）」。
- [6] 复核 `tests/test_corner_model_theme.py`：更新任何断言旧文案（"LEFT"、"cropped at the
  waist"、"pure white background" 等）的用例，改断言新文案关键片段（正面/微笑/手持道具/
  无朝左/无写死白底）。
  （验收：`.venv/bin/python -m pytest tests/test_corner_model_theme.py`）

## 验收标准

- `.venv/bin/python -m pytest`（仓库根目录）全绿；`test_corner_model_theme.py` 断言更新为新文案。
- `build_corner_model_prompt(product, page)` 拼出的 prompt：含「正面视人 + 微笑 + 手持主题道具」，
  不含「朝左 / 腰线严格裁切 / 纯白底强制」措辞（执行摘要附一份实拼 prompt 文本）。
- `derive_profile` 派生的 `corner_motif` 不再含朝左约束（执行摘要附一次实派生结果）。
- 未改动生成/几何/抠图链路（本 plan 不碰 orchestrator/image_utils/model_spec）。

## 执行摘要
All steps complete. Let me print the step markers.


## 执行摘要

按 plan 69 只动 prompt 文本层（JSON + LLM 指令），未碰生成/几何/抠图链路。

**改了哪些文件**
- `core/model_prompt_config.json`：`pose_line`（正面视人+微笑+手持道具，删朝左）、`composition_line`（放宽腰线，手/道具完整入镜）、`position_line`（居中/微偏移）、`background.white`（移除纯白底/razor-sharp 硬约束，改为自然背景+便于抠图）。负面词按 plan 要求保留。
- `core/product_profile.py`：`corner_motif` 派生指令删「oriented toward the LEFT」改「facing the viewer」；docstring 同步。
- `core/prompt_polish.py` + `core/model_prompt.py`：连带把手动主题扩写路径与注释里的「朝左」改「正面呈现」，避免与新 base 打架。
- `tests/test_corner_model_theme.py`：+3 新用例断言新文案；`tests/test_model_backend.py`：更新白底断言（步骤 [4] 改动的收口）。

**验收结果**
- `test_corner_model_theme.py` 13 passed、`test_model_backend.py` 14 passed。
- 实拼 prompt 含「facing the viewer + 微笑 + 手持道具 + 手/道具完整入镜 + 便于抠图背景」，不含「LEFT/left-of-center/strictly cropped at the waist/pure white/razor-sharp/RGB 255,255,255」。
- `corner_motif` 派生指令已无 "LEFT"（grep 核对，仅余 `front-left` 灯光与未启用 transparent 模式两处无害命中）。
- 全量 pytest：修掉白底断言回归后，剩 13 failed 全部经 `git stash` 剥离本次改动复验确认为工作树既有 WIP（文字渲染 + 模特后端默认套件，与 plan 66/67/68 同一批），与本 plan 零交集；本 plan 触碰的文件相关测试全绿。
