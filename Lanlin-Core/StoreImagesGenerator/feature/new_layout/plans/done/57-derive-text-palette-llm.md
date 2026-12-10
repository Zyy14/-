---
id: 57-derive-text-palette-llm
title: 新增每页配色 LLM（derive_text_palette）+ 编排入口 resolve_page_palette（采样→LLM→对比度兜底→缓存）+ config 开关
depends_on: [55-text-palette-core, 56-mood-tone-color-anchor]
max_retries: 3
---

## 背景 / 目标
plan 55 已备好配色纯函数核（背景主色采样 `sample_bg_dominant`、配色数据模型、对比度兜底
`enforce_contrast`），plan 56 已把 `mood_tone` 透传进 ai_theme。本 plan 把它们串成**每页一次
的智能配色链路**：

1. 采样该页背景图真实主色（破解「背景色不可知」——背景是 Gemini 现生成的图，代码里只有英文
   描述、无 RGB，真实色只能事后采样；范式见 `image_utils.py:369-377` 状态栏底色取色）。
2. 调配色 LLM（gemini-3.5-flash + low thinking + `response_schema`，照 `product_profile.py`
   现成结构化样板），输入「背景主色 RGB + mood_tone 配色方向锚」，输出整套文字配色：
   `main_fill`（标题填充，纯色或上下渐变两色）、`main_stroke`（标题描边 RGBA）、
   `sub_fill`（副标题填充）、`sub_stroke`（副标题描边，可空）。prompt 写明设计规范：与背景
   拉对比、主副层级清晰、亮填充配暗描边增厚重感。
3. 代码做对比度硬兜底（plan 55 的 `enforce_contrast`）：LLM 负责审美、代码守可读性底线。

本 plan **只产出配色数据 + 编排入口**，不碰渲染注入（注入在 plan 58）。配色 LLM 用「采样主色
RGB 文本」而非「喂整张背景图」——纯文本调用更便宜更确定。加 `config` 开关（默认开），关闭时
`resolve_page_palette` 直接返回 None，下游回落旧 `PALETTE_ACCENTS`（plan 58 接）。

## 具体改动点
- [1] 改 `config.py`：新增开关 `ENABLE_LLM_TEXT_PALETTE: bool = True`（默认开），加注释说明
  关闭=回落旧 `PALETTE_ACCENTS[pi]` + 白描边的查表配色（baseline 行为）。
  （验收：`.venv/bin/python -c "import config; assert hasattr(config, 'ENABLE_LLM_TEXT_PALETTE')"`）
- [2] 在 `core/text_palette.py`（plan 55 已建）新增 `derive_text_palette(bg_rgb, mood_tone, client=None)`：
  gemini-3.5-flash + `thinking_level="low"` + `response_mime_type="application/json"` +
  `response_schema`（OBJECT，properties: main_fill 为 [[r,g,b],[r,g,b]] 渐变两色 / 单色上下同色、
  main_stroke 为 [r,g,b,a]、sub_fill 为 [r,g,b]、sub_stroke 为 [r,g,b,a] 可空数组）。
  prompt 内写明设计规范（对比/层级/暗描边增厚）。任何异常 → 返回 None（下游兜底），照
  `product_profile.py:341-343` 的 try/except 回落 None 风格。client 缺省走 `config.get_client()`。
  （验收：`.venv/bin/python -m pytest tests/test_text_palette.py -k derive`，用 mock client 验
  正常解析 + 异常回落 None，不打真实网络）
- [3] 在 `core/text_palette.py` 新增编排入口 `resolve_page_palette(bg_image_or_bytes, mood_tone,
  cache_key=None, client=None) -> dict | None`：
    * 开关 `config.ENABLE_LLM_TEXT_PALETTE` 为 False → 直接 return None。
    * 命中配色缓存（按 cache_key，与背景缓存键同源）→ 复用，不重复调 LLM。
    * 采样背景主色（plan 55 `sample_bg_dominant`）→ `derive_text_palette` → plan 55
      `enforce_contrast` 校验/修正 → 组装成「可直接喂 dataclasses.replace 的配色 dict」
      （键如 main_fill_gradient / main_stroke_rgba / sub_color_rgb / sub_stroke_rgba /
      sub_stroke_frac，对齐 TextStyle 字段名，供 plan 58 注入）。
    * 采样/LLM/解析任一环失败 → return None（绝不抛、绝不炸生成）。
  （验收：`.venv/bin/python -m pytest tests/test_text_palette.py -k resolve`，覆盖开关关→None、
  缓存命中复用、失败回落 None、成功路径产出对齐 TextStyle 字段名的 dict）
- [4] 跑 text_palette 全量单测确认本 plan 新增逻辑全绿。
  （验收：`.venv/bin/python -m pytest tests/test_text_palette.py`）

<!--
说明：本 plan 只产出配色数据 + 编排入口，不碰渲染注入（plan 58）。LLM 调用一律用 mock 测，
不打真实网络。失败/开关关一律回落 None，由 plan 58 的注入点决定回落旧 PALETTE_ACCENTS。
-->

## 验收标准
- `.venv/bin/python -m pytest tests/test_text_palette.py` 全绿（含 derive + resolve）
- `config.ENABLE_LLM_TEXT_PALETTE` 存在、默认 True，置 False 时 `resolve_page_palette` 返回 None
- `resolve_page_palette` 成功路径返回的 dict 键名与 TextStyle 颜色字段对齐（main_fill_gradient /
  main_stroke_rgba / sub_color_rgb / sub_stroke_rgba / sub_stroke_frac），可直接喂 dataclasses.replace
- LLM/采样任一环失败均回落 None，不抛异常

## 执行摘要
All steps complete and verified.

## 执行摘要

按 plan 57「具体改动点」全部落地，把 plan 55 的纯函数核与 plan 56 的 `mood_tone` 透传串成「每页一次的智能配色链路」。改动 **2 个文件 + 1 个测试文件**，全程不接真实网络、不碰渲染注入（注入留给 plan 58）。

**改了哪些文件**

- **[1] `config.py`**：新增开关 `ENABLE_LLM_TEXT_PALETTE`（默认 `True`，解析 `1/true/yes/on`，与 `MATING_ARENA_SHRINK` 同款 env 解析风格），注释写明「关闭=回落旧 `PALETTE_ACCENTS[pi]` + 白描边查表配色」。
- **[2][3] `core/text_palette.py`**（plan 55 已建，本次只追加）：
  - `derive_text_palette(bg_rgb, mood_tone, client=None)`：gemini-3.5-flash + `thinking_level="low"` + `response_mime_type="application/json"` + `response_schema`（`main_fill` 为 `[[r,g,b],[r,g,b]]` 渐变两色 / 单色上下同色、`main_stroke` `[r,g,b,a]`、`sub_fill` `[r,g,b]`、`sub_stroke` `[r,g,b,a]` 可空）。prompt 写明对比 / 层级 / 亮填充配暗描边增厚四条设计规范。颜色经 `_rgb_tuple` 钳到 `[0,255]`，单色填充自动上下复制；缺 client 走 `config.get_client()`；任何异常 → `None`（照 `product_profile.derive_profile` 的 try/except 回落风格）。
  - `resolve_page_palette(bg_image_or_bytes, mood_tone, cache_key=None, client=None)`：开关关 → `None`；命中 `_PALETTE_CACHE`（按 cache_key）→ 复用不重调 LLM；否则 `sample_bg_dominant` → `derive_text_palette` → `enforce_contrast` → `to_style_overrides()` 投影成对齐 TextStyle 字段名的 dict；任一环失败 → `None`，绝不抛。
- **测试 `tests/test_text_palette.py`**：新增 10 个用例（stub client，不打真实网络）——derive 解析全套 / 单色填充 / null 副描边省 frac / 异常回落 None / 无client 回落 None / 坏 main_fill 回落 None；resolve 开关关→None / 成功路径产出可喂 `dataclasses.replace(TextStyle())` 的对齐 dict / cache_key 命中只调一次 LLM / LM 失败回落 None。

**验收结果**

- `config.ENABLE_LLM_TEXT_PALETTE` 存在、默认 `True`，置 False 时 `resolve_page_palette` 返回 None ✅
- `pytest tests/test_text_palette.py -k derive` → 6 passed；`-k resolve` → 4 passed ✅
- `pytest tests/test_text_palette.py` → **26 passed**（16 旧 + 10 新），无回归 ✅
- 成功路径返回 dict 键名经 `dataclasses.fields(TextStyle)` 断言全部合法、`replace` 可吃；LLM/采样任一环失败均回落 None ✅
