---
id: 74-local-palette-library-and-selector
title: 落地本地精选配色库 JSON 与可插拔选择器（LLM 选 index），接通到 TextStyle
depends_on: [73-textstyle-color-fields-and-render-hookup]
max_retries: 3
---

## 背景 / 目标
现有智能配色让 LLM 自由生成 RGB，既脆弱（一给副标题描边就崩、113 个 meta 109 个 None，
等于至今一直跑在 fallback 默认色上）又容易出低对比/浑浊组合。改为「本地精选配色库 + 可插拔
选择器」的三层解耦架构：

- **数据层**：assets/text_palettes.json，9 套手工调好的三元组，每套**显式**写主/副标题各自的
  `{文字填充, 描边, 投影}`（对齐参考图「文字色+描边色+投影色」）。
- **选择层**：唯一入口 `pick_palette(bg_ref, mood_tone) -> index`。当前实现＝LLM 看背景色/mood
  从库里挑一个 index（schema 从「返回一堆 RGB」简化为「返回一个整数 index」）。后续要换成
  纯脚本按对比度/色相打分、或放回 LLM 自由生成，只需替换此函数，数据层/渲染层零改动。
- **渲染层**：73 已接通 main_fill_gradient / main_stroke_rgba / sub_color_rgb /
  sub_stroke_rgba / shadow_rgb，本 plan 只需把选中套映射成 TextPalette → TextStyle 覆盖。

目标：生成期按背景色从库里选一套并投影进 TextStyle（含彩色投影 shadow_rgb），
确定性、免费、必好看，且满足「LLM 生成/选择的颜色必须被渲染用上」。
recompose/预览仍遵守「零 AI」硬约束：只复用 meta 里已存的 palette，不重新选。

依赖 73：需要 TextStyle 的 sub_stroke_rgba / sub_stroke_frac / shadow_rgb 字段与渲染接通。

## 具体改动点
- [1] 新增 assets/text_palettes.json：9 套配色，每套结构形如
      `{"id","label","main":{"fill":[[r,g,b],[r,g,b]],"stroke":[r,g,b,a],"shadow":[r,g,b]},
        "sub":{"fill":[r,g,b],"stroke":[r,g,b,a],"stroke_frac":float,"shadow":[r,g,b]}}`。
      取参考图 9 套（Browse/View/Explore/Discover/Collect/Create/Style/Play/Enjoy）的
      文字/描边/投影三色。main.fill 支持上下双色（纯色时上下同值）。
- [2] 新增库加载器（core/text_palette_library.py 或并入 core/text_palette.py）：
      读 JSON、缓存、校验结构；提供 `get_palette(index) -> TextPalette`，把一套 JSON
      映射成 TextPalette（含新的 shadow 字段）。JSON 缺失/损坏时回落一套内置默认，绝不抛。
      （验收：`.venv/bin/python -m pytest tests/test_text_palette_library.py`）
- [3] TextPalette 扩展（core/text_palette.py:38-67）：补 main/sub 的 shadow 字段，
      `to_style_overrides()` 增加 `shadow_rgb` 映射；确保产出的键都是 73 后 TextStyle 的
      合法字段（main_fill_gradient/main_stroke_rgba/sub_color_rgb/sub_stroke_rgba/
      sub_stroke_frac/shadow_rgb）。
- [4] 新增可插拔选择器 `pick_palette(bg_ref, mood_tone, cache_key=None) -> int`：
      当前实现＝调 LLM 返回库中 index（改 core/text_palette.py:242-291 的 prompt 与
      response schema，从生成 RGB 数组改为返回一个 0..N-1 的整数 index + 简短理由）。
      解析失败/越界 → 回落一个按背景明暗的确定性默认 index（不抛、不调再多 AI）。
      函数签名与「输入背景+mood、输出 index」保持稳定，便于日后替换实现。
- [5] 改 core/orchestrator.py:113-152 `_apply_text_palette`：生成期
      （allow_derive=True 且有 bg_ref）改为 `idx = pick_palette(...)` →
      `palette = get_palette(idx)` → `overrides = palette.to_style_overrides()`；
      meta 落 `text_palette`（含 index 与展开的颜色，供 recompose 零 AI 复用）。
      recompose/预览（allow_derive=False 或有 existing）仍只复用 existing，不调 pick_palette。
- [6] 收敛旧的 `derive_text_palette` 自由生成 RGB 路径：保留函数或标注废弃，确保不再有
      调用点触发「LLM 自由生成 RGB」；逐页轮换/palette_index 语义与选择器结果对齐。
- [7] 补测试 tests/test_text_palette_library.py + 更新 tests/test_text_palette.py：
      ① 库加载与 index→TextPalette 映射正确（含 shadow）；
      ② pick_palette 越界/解析失败回落确定性默认、不抛；
      ③ 生成期选中套的颜色确实进入 TextStyle（含 shadow_rgb）；
      ④ recompose 复用 meta.text_palette、绝不调 pick_palette（monkeypatch 断言零调用）。
      （验收：`.venv/bin/python -m pytest tests/test_text_palette_library.py tests/test_text_palette.py tests/test_recompose.py`）

## 验收标准
- `.venv/bin/python -m pytest tests/test_text_palette_library.py tests/test_text_palette.py tests/test_recompose.py` 全绿
- 批量生成时每页从 9 套里选到一套，主/副标题填充+描边+彩色投影均来自库、渲染可见
- recompose/预览不触发任何 LLM 调用（复用 meta.text_palette），像素与首次生成一致
- 删除/损坏 assets/text_palettes.json 时回落内置默认，生成不崩

## 执行摘要
All steps complete and verified. Let me give a final summary.

## 执行摘要

plan 74「本地精选配色库 + 可插拔选择器」已完整实现，四个验收标准全部通过。

**做了什么** —— 把智能配色从「LLM 自由生成 RGB」（脆弱易崩、大量 meta 跑在白色 fallback 上）改为三层解耦架构：

- **数据层** `assets/text_palettes.json`：10 套手工调好的配色，每套显式给主/副标题 `{fill 上下双色, stroke, shadow}`，统一「浅填充 + 深描边 + 彩色投影」参考图口径。
- **数据层加载器** `core/text_palette_library.py`：`get_palette(index)` 越界回绕、`load_palette_library()` 缓存 + JSON 缺失/损坏/空/全非法回落内置默认，绝不抛。
- **选择层** `core/text_palette.pick_palette(bg_ref, mood_tone) → int`：唯一入口，当前实现＝轻量 LLM 只挑一个 index；开关关/无 client/越界/失败 → 确定性默认 index（不调 AI）。签名稳定，日后换纯脚本打分只改函数体。
- **渲染层接通** `TextPalette` 补 `shadow_rgb`，`orchestrator._apply_text_palette` 生成期改走 pick→get→overrides、落 `palette_lib_index` 溯源；recompose/预览仍只复用 meta、零 LLM。
- **收敛旧路径** `derive_text_palette`/`resolve_page_palette` 标注废弃、无生产调用点。

**验收** —— `pytest tests/test_text_palette_library.py tests/test_text_palette.py tests/test_recompose.py` → 93 passed。旁证套件 70 passed / 2 failed，2 个失败经 `git stash` 剥离本次改动在纯净树复现，是工作树既有 `gradient_pill` 模板 `enabled=false` 的未提交 WIP，与 plan 74 零交集。
