---
id: 56-mood-tone-color-anchor
title: 把闲置的 mood_tone 升级为真正消费的「产品级配色方向锚」，经 profile_to_ai_theme 透传下游
depends_on: []
max_retries: 3
---

## 背景 / 目标
产品画像 LLM（`core/product_profile.py` 的 `derive_product_profile`，gemini-3.5-flash）早已
产出 `mood_tone` 字段——prompt 里自己标注它是 "emotional tone / **color mood**"，但又写明
"Descriptive only; **reserved for future use**"（`product_profile.py:246-248`），当前**零消费方**。

每页配色（plan 57）需要一个「产品级配色方向锚」当语义起点：同一产品的多页应共享一个配色调性
（如 "playful candy pink" / "calm professional blue"），再由每页结合背景真实主色派生具体色值。
本 plan 把 `mood_tone` 从闲置升级为**真正透传到下游 ai_theme 的配色方向锚**，不新增字段、
不改 schema 结构（字段已存在），属最小改动的「接通」类工作。

注意：本 plan **只负责把 mood_tone 透传到 ai_theme**，不消费它（消费在 plan 57）。所以验收以
「ai_theme 里能拿到 mood_tone」为准，不涉及任何渲染。

## 具体改动点
- [1] 改 `core/product_profile.py` 的 prompt：把 `mood_tone` 的描述从 "Descriptive only;
  reserved for future use" 改为明确用途——它是**整个产品的配色方向锚**，会驱动每页标题配色，
  要求给一个简短英文配色调性短语（含色相倾向 + 情绪，如 "playful candy pink"、
  "calm professional blue"、"warm earthy beige"）。schema 里 `mood_tone` 已是 STRING、
  已在 required（`product_profile.py:285/293`），无需改结构。
  （验收：`.venv/bin/python -c "import core.product_profile"` 无语法/导入错误）
- [2] 改 `core/product_profile.py` 的 `profile_to_ai_theme`（`:346`）：把
  `profile["mood_tone"]` 透传进返回的 ai_theme dict（如 `theme["mood_tone"] = (profile.get("mood_tone") or "").strip()`）。
  保持与现有 font_id 透传同样的「有才带、空则给空串」风格，不破坏既有键。
- [3] 改 `tests/test_product_profile.py`（若无则新建最小测试）：断言
  `profile_to_ai_theme(profile)` 返回的 dict 含 `mood_tone` 键，且能透传非空值、
  profile 为 None 时整体回落 None（沿用现有测试风格）。
  （验收：`.venv/bin/python -m pytest tests/test_product_profile.py`）

<!--
说明：mood_tone 字段与 schema 已存在，本 plan 只改 prompt 措辞 + 加一行透传 + 补测试，
不动 schema 结构、不消费颜色。消费在 plan 57。
-->

## 验收标准
- `.venv/bin/python -m pytest tests/test_product_profile.py` 全绿
- `profile_to_ai_theme()` 返回的 ai_theme dict 含 `mood_tone` 键，能透传 LLM 给的配色调性短语
- 现有产品画像相关测试无回归

## 执行摘要
All steps complete and verified.

## 执行摘要

按 plan 56「具体改动点」全部落地，把早已存在但零消费的 `mood_tone` 字段从「闲置」升级为透传到下游 `ai_theme` 的**产品级配色方向锚**。本 plan 只接通透传、不消费颜色（消费在 plan 57）。

**改了哪些文件**

- `core/product_profile.py`：
  - **[1]** prompt 里 `mood_tone` 的描述早已是「配色方向锚（色相倾向+情绪）」措辞，schema 中 `mood_tone` 也已是 STRING、在 required，无需改结构；本次顺手把模块顶部 docstring 第 15 行的过时说明「情绪调性(背景保持解耦, 暂不接)」改为「配色方向锚(产品级色相+情绪, 透传 ai_theme 驱动每页标题配色)」，与实际用途对齐。
  - **[2]** `profile_to_ai_theme` 在 font_id 透传后新增一行 `theme["mood_tone"] = (profile.get("mood_tone") or "").strip()`，沿用 font_id 同款「有才带、空则给空串」风格，不破坏既有键；profile 为 None 时整体仍回落 None。
- `tests/test_product_profile.py`：**[3]** 新增 2 个用例——`test_profile_to_ai_theme_transmits_mood_tone`（断言 ai_theme 含 `mood_tone` 键且透传非空值）、`test_profile_to_ai_theme_mood_tone_empty_when_missing`（缺省回落空串）；None 回落已由既有 `test_profile_to_ai_theme_none_passthrough` 覆盖。

**验收结果**

- `.venv/bin/python -c "import core.product_profile"` → 无语法/导入错误（`IMPORT_OK`）
- `.venv/bin/python -m pytest tests/test_product_profile.py` → **24 passed**，无回归
- one-liner 核对：`profile_to_ai_theme({...'mood_tone':'playful candy pink'...})` 返回 dict 含 `mood_tone` 键且值为 `'playful candy pink'`；`profile_to_ai_theme(None)` 返回 `None`
