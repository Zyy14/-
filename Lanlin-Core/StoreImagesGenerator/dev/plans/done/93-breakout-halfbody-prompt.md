---
id: 93-breakout-halfbody-prompt
title: 新增 build_breakout_model_prompt（半身构图）+ 复用角落模特管线出半身透明人像入口
depends_on: []
max_retries: 3
---

## 背景 / 目标

突破式内嵌人像的第二块拼图：要一张**半身透明人像**，叠加时下半身落框内、上半身冲出框顶。

生成路径完全复用角落模特那套成熟管线（gemini / chatgpt_image 双后端 → 产图 → `_matte_to_transparent` 抠透明 → `getbbox` 裁白 → 缓存），但 prompt 独立——不共用 `build_corner_model_prompt`。约束：半身 / 上半身构图、透明或纯色背景便于抠图、贴产品主题；**依赖 model_ref 作为参考图**给人物基调锚点，但**不强制人物长得一模一样**（允许差异）。无 model_ref 时此模式不跑。

设计文档：`docs/superpowers/specs/2026-07-07-突破式内嵌人像-design.md`（组件 2）。

## 具体改动点

- [1] 在 `core/model_prompt.py` 新增 `build_breakout_model_prompt(product, page, background="transparent")`：
  与 `build_corner_model_prompt` 并列的独立函数。约束明确包含：**half-body / upper-body 构图（腰部或胸部以上）**、正面或微侧、透明/纯色背景便于抠图、人物贴产品主题。**不复用、不改动** `build_corner_model_prompt`。参考人物一致性措辞放宽——用「以参考人物为基调，可有差异」而非「must be identical」。
- [2] 在 `core/prompt_builder.py` 增加薄封装 `_build_breakout_model_prompt(product, page, background="transparent")`（与现有 `_build_corner_model_prompt` 同模式，委托到 [1] 的 `build_breakout_model_prompt`），供生成层调用、保持与现有 corner 封装同构。
- [3] 新增半身人像生成入口 `generate_breakout_model(...)`（放 `core/model_gen.py` 或 `core/__init__.py` 暴露，与角落模特生成入口同构）：
  复用角落模特双后端管线出**一张半身透明 PNG**，prompt 用 [2] 的封装。**依赖 model_ref**：无 model_ref（或不存在）→ 直接返回 None（不跑），与角落模特一致。产出经 `_matte_to_transparent` 抠透明 + `getbbox` 裁白，返回本地临时 PNG 路径（或字节，按现有 corner 入口契约对齐）。
- [4] 新增 `tests/test_breakout_halfbody_prompt.py`：
  (a) `build_breakout_model_prompt` 产出含半身/上半身约束关键词（断言含 "half-body" / "upper body" 类），且**不等于** `build_corner_model_prompt` 的产出（断言两者不同、互不污染）。
  (b) prompt 含透明/纯色背景措辞（便于抠图）。
  (c) `generate_breakout_model` 在无 model_ref 时返回 None（monkeypatch 生图后端，断言未触发生成调用）。
  （验收：`.venv/bin/python -m pytest tests/test_breakout_halfbody_prompt.py`）

## 验收标准
- `.venv/bin/python -m pytest tests/test_breakout_halfbody_prompt.py` 全绿
- 代码核对：`build_corner_model_prompt` / `_build_corner_model_prompt` 未被修改
- `generate_breakout_model` 无 model_ref 时不触发生图、返回 None

## 执行摘要
所有步骤完成并通过验收。

## 执行摘要

按 plan 93「具体改动点」全部落地，产出突破式内嵌人像的第二块拼图——半身透明人像的独立 prompt + 复用角落模特双后端管线的生成入口。

**改了哪些文件**
- **[1] `core/model_prompt.py`**：新增 `build_breakout_model_prompt(product, page, background="transparent")`，与 `build_corner_model_prompt` 并列的**独立**函数。约束强制 half-body / upper-body 构图（腰/胸以上、明确不出髋/腿/脚）、正面或微侧朝向、透明/纯色背景便于抠图、人物贴产品主题；参考人物一致性放宽为「lose tone/vibe anchor，允许差异」。复用 JSON 里的 gender/style/lighting/quality/negative/background 素材片段，但拼接结构完全独立。**未改动** `build_corner_model_prompt`。
- **[2] `core/prompt_builder.py`**：新增薄封装 `_build_breakout_model_prompt(...)`，与 `_build_corner_model_prompt` 同模式委托到 [1]。
- **[3] `core/orchestrator.py`**：新增 `generate_breakout_model(product, page, ref_paths, model_backend_id)` —— 复用双后端管线（`_openai_generate_corner_model` / `_ai_generate_corner_model`，两者新增可选 `prompt_override` 形参，缺省 None 时行为逐字零漂移），prompt 用 [2] 的封装；无 model_ref 时直接返回 None、不触发任何生图；产出经 `_prepare_corner_model`（`_mate_to_transparent` 抠透明 + `getbbox` 裁白，与最终贴图同源）落盘返回临时 PNG 路径。`core/__init__.py` 暴露该入口。
- **[4] `tests/test_breakout_halfbody_prompt.py`**：6 用例覆盖 (a) 半身/上半身关键词 + 与 corner prompt 互不相同、(b) 透明背景抠图措辞、(c) 无 model_ref 返回 None 且未触发生图（monkeypatch 双后端断言零调用），另补男性页构图约束、prompt_override 透传断言。

**关键设计点**：`prompt_override` 参数是零漂移的最小侵入——两个成熟角落生成器只在参数非空时替换 prompt，corner 路径完全不受影响（`git diff` 确认 `build_corner_model_prompt`/`_build_corner_model_prompt` 删除行数为 0）。

**验收结果**
- `tests/test_breakout_halfbody_prompt.py` → **6 passed**
- `git diff` 核对 `build_corner_model_prompt`/`_build_corner_model_prompt` 删除行数 = 0（未被修改）
- `generate_breakout_model` 无 model_ref 时不触发生图、返回 None（用例坐实）
- 兄弟回归 `tests/test_corner_model_theme.py` → 19 passed，无回归
