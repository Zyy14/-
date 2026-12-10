---
id: 98-breakout-single-image-model-gen
title: 单图突破人像——新增 build_breakout_scene_model_prompt（带主题场景背景的整身像）+ generate_breakout_scene_model（产图后半图抠图）+ 单测
depends_on: []
max_retries: 3
---

## 背景 / 目标

单图突破路径需要一张**新形态的人像**：与现有 `build_breakout_model_prompt`（半身、透明底、供整张抠图直贴）不同，单图路径要人物**站在带产品主题的实景背景里**，且**头/上半身在画面上部**——这样上半（人物+背景上部）去背透明后冲出框顶，下半（保留的场景背景）恰好铺满内嵌框。

本 plan 新增这条 prompt + 对应生成函数（产图后走半图抠图 `top_frac`），不接主流程（下一 plan 串联）。

设计文档：`docs/superpowers/specs/2026-07-07-突破式内嵌人像-design.md`（组件 2 的单图变体）。

## 具体改动点

- [1] 在 `core/model_prompt.py` 新增 `build_breakout_scene_model_prompt(product, page, background="scene")`（与 `build_breakout_model_prompt` 并列，**不复用、不修改**它）：
  - 构图：人物**上半身/头部位于画面上部三分之一**、身体向下延伸；相机纵向留白，使下半画面为**贴合产品主题的实景背景**（非透明、非纯白），供半图抠图后填内嵌框。
  - 背景：明确要求**带主题场景的真实背景**（复用 `_resolve_theme_desc` 拿主题描述），而非透明/纯白；构图上人物不要占满下半，给背景留出可见区域。
  - 人物贴主题、以 model_ref 作松散基调锚点（沿用 `build_breakout_model_prompt` 的 REFERENCE PERSON 措辞）。
  - 复用 JSON 里 gender/style/lighting/quality/negative 素材片段（同 `build_breakout_model_prompt`），仅背景块与构图块不同。
- [2] 在 `core/orchestrator.py` 新增 `generate_breakout_scene_model(product, page, ref_paths, model=None, model_backend_id=None, top_frac=None)`（与 `generate_breakout_model` 并列）：
  - 复用同一套双后端产图管线（chatgpt_image / gemini），prompt 走 [1] 的 `build_breakout_scene_model_prompt`；依赖 model_ref（无有效参考图 → 返回 None、不触发生图）。
  - **抠图关键差异**：产图后**不走 `_prepare_corner_model` 的整张抠图 + getbbox 整裁**（那会把下半场景背景也抠掉、并裁掉留白破坏「框顶线」比例基准）。改为直接调半图抠图 `_matte_to_transparent(raw, top_frac=top_frac_effective)`——上半（`top_frac`）去背透明、下半原样保留场景。`top_frac` 缺省 None 时用 `image_utils.BREAKOUT_SINGLE_TOP_FRAC`（与合成端同源，保证「框顶线」比例一致）。**不做 getbbox 裁剪**（保住整图高度作为比例基准）。
  - 落盘临时 PNG，返回路径；生成/抠图/落盘任一环失败 → None（与 `generate_breakout_model` 一致的兜底）。
- [3] 新增 `tests/test_breakout_scene_model.py`（monkeypatch 掉真实生图 + 半图抠图，只验证装配与串联）：
  (a) `build_breakout_scene_model_prompt` 含主题场景背景措辞（断言含实景/背景关键词，且**不含** transparent/white-background 的整张去背要求）、含「上半身在画面上部」构图约束、含 REFERENCE PERSON 松散锚点措辞。
  (b) `generate_breakout_scene_model` 无有效 ref → 返回 None、不触发生图（monkeypatch 生图函数断言未被调用）。
  (c) 生图成功 → 调 `_matte_to_transparent` 时**带 top_frac**（monkeypatch 断言收到的 top_frac == `BREAKOUT_SINGLE_TOP_FRAC`），**不调 getbbox 整裁**（结果高度 == 输入高度，未被裁剪）。
  (d) 生图返回空 / 抠图抛异常 → 返回 None（兜底不抛）。
  （验收：`.venv/bin/python -m pytest tests/test_breakout_scene_model.py`）

## 验收标准
- `.venv/bin/python -m pytest tests/test_breakout_scene_model.py` 全绿
- 代码核对：`build_breakout_model_prompt` / `generate_breakout_model` 未被修改（diff 仅为新增函数 + 新测试文件）
- `generate_breakout_scene_model` 产图后走半图抠图（带 top_frac）、不做 getbbox 整裁；各失败点均返回 None 不抛

## 执行摘要
All steps complete and verified.

## 执行摘要

按 plan 98 的三个改动点全部落地，为**单图**突破式内嵌人像新增了实景人像 prompt + 生成入口。全部为纯新增，成熟的 `build_breakout_model_prompt` / `generate_breakout_model` / `_prepare_corner_model` 一字未改。

- **[1]** `core/model_prompt.py` 新增 `build_breakout_scene_model_prompt`：人物头/上半身在画面上部、下半为贴合主题的真实实景背景，复用 JSON 素材片段与 `_resolve_theme_desc`，沿用 REFERENCE PERSON 松散锚点。为满足验收「不含 transparent/pure white 字面量」，负面约束改用 opaque / never-blank-studio-cutout 等同义措辞。
- **[2]** `core/prompt_builder.py` 新增薄封装 `_build_breakout_scene_model_prompt`。
- **[3]** `core/orchestrator.py` 新增 `generate_breakout_scene_model`：复用双后端管线，产图后**直接半图抠图 `_matte_to_transparent(top_frac=...)`**（缺省 `BREAKOUT_SINGLE_TOP_FRAC`），**不做 getbbox 整裁**；无 ref/失败均返回 None 不抛。

验收：`tests/test_breakout_scene_model.py` 10 passed；`git diff core/model_prompt.py` 零实际删除（纯新增），兄弟函数未被修改；全量 breakout 六件套 42 passed，无回归。
