---
id: 123-effects-subtitle-which-param
title: effects 副标题渲染——handler 加 which 参数
depends_on: []
max_retries: 3
---

## 背景 / 目标
effects 渲染路径的四个 handler（`fill` / `stroke` / `glow` / `shadow`）目前都写死只画强调段（主标题）：`fill` 用 `geometry.emphasis_mask`、其余用 `if not wd["emphasis"]: continue`。结果是带 `effects` 的模板里**副标题（普通段）完全没人渲染、直接消失**。builtin 路径（`_render_builtin_default`）里副标题有独立填充/描边/阴影，geometry 也已备好 `normal_mask`（普通段字形并集）与 `text_mask`（全部）+ `word_draws` 的 `emphasis` 标记，只是 effects 侧没消费。

目标：给四个 handler 加 `which: "main" | "sub" | "all"` 参数，**默认 `"main"`**（现有全部模板逐像素零漂移），让一个模板能分别给主/副标题声明效果，副标题不再丢失。

## 具体改动点
- [1] 改 `core/text_effects/base.py`：新增两个纯函数 helper——`select_mask(geometry, which)` 返回 `emphasis_mask`（main）/ `normal_mask`（sub）/ `text_mask`（all），未知值回落 `emphasis_mask`；`select_words(geometry, which)` 返回按 `which` 过滤后的 `word_draws` 子集（main=emphasis 为真、sub=emphasis 为假、all=全部），未知值回落 main。两函数不改任何状态、只读 geometry。
- [2] 改 `core/text_effects/fill.py`：`fill_handler` 读 `which = (params.get("which") or "main").lower()`，把写死的 `mask = geometry.emphasis_mask` 换成 `mask = select_mask(geometry, which)`，其余逻辑不变。
- [3] 改 `core/text_effects/stroke.py`：`stroke_handler` 读 `which`，把 `for wd in geometry.word_draws: if not wd["emphasis"]: continue` 换成 `for wd in select_words(geometry, which):`（删掉 emphasis 过滤那行），其余不变。
- [4] 改 `core/text_effects/glow.py`：同 stroke，`glow_handler` 读 `which` 并用 `select_words(geometry, which)` 遍历。
- [5] 改 `core/text_effects/shadow.py`：同 stroke，`shadow_handler` 读 `which` 并用 `select_words(geometry, which)` 遍历（保留「无目标词返回空层」的行为）。
- [6] 补测试 `tests/test_text_effects_handlers.py`：新增 which 冒烟——`fill(which="sub")` 只在 `normal_mask` 命中区产像素、`emphasis_mask` 区不产；`stroke/glow/shadow(which="sub")` 对只有副标题的 mask 产层且非空；`which="all"` 覆盖主+副；不传 which 时与显式 `which="main"` 逐像素一致（守零漂移）。（验收：`.venv/bin/python -m pytest tests/test_text_effects_handlers.py`）
- [7] 更新文档 `docs/text_style参数文档.md` 第八节：每个 handler（fill/stroke/glow/shadow）参数表加一行 `which`（默认 `main`，可选 `sub`/`all`）；并在第一节「阴影有三处」说明后补一句「effects 路径现可用 `which:"sub"` 渲染副标题」。

## 验收标准
<!-- 改动集中在 core/text_effects/* 的四个 handler + base helper，直接上游是 render_text_layer 管线。 -->
- `.venv/bin/python -m pytest tests/test_text_effects_handlers.py` 全绿（含新增 which 用例）
- 无回归：`.venv/bin/python -m pytest tests/test_text_effects_handlers.py tests/test_text_effects_pill_upgrade.py` 全绿
- 用一个带 `{type:"fill", which:"sub"}` 的样式渲染多词标题，副标题字形出现在产物里（getbbox 命中副标题区）

## 执行摘要
Confirmed: `which="sub"` paints subtitle glyphs (below main region), `which="main"` paints only the emphasis region, and `which="all"` spans both. All three acceptance criteria pass.

## 执行摘要

给 effects 路径的四个 handler（`fill`/`stroke`/`glow`/`shadow`）加了 `which: "main"|"sub"|"all"` 参数，默认 `"main"`，让 effects 模板能分别给主/副标题声明效果，修掉「带 effects 的模板里副标题完全不渲染、直接消失」的问题。

改动文件：
- `core/text_effects/base.py`：新增两个只读纯函数 `select_mask(geometry, which)`（返回 emphasis/normal/text mask，未知值回落 emphasis）与 `select_words(geometry, which)`（按 emphasis 标记过滤 word_draws 子集，未知值回落 main）。
- `core/text_effects/fill.py`：`fill_handler` 读 `which`，把写死的 `geometry.emphasis_mask` 换成 `select_mask(geometry, which)`。
- `core/text_effects/stroke.py` / `glow.py` / `shadow.py`：各 handler 读 `which`，把 `for wd in geometry.word_draws: if not wd["emphasis"]: continue` 换成 `for wd in select_words(geometry, which):`；shadow 保留「无目标词返回空层」的行为。
- `tests/test_text_effects_handlers.py`：新增 4 个 which 冒烟用例——sub 只落副标题区/不落主标题区、stroke+glow+shadow 的 sub 产非空层、all 覆盖主+副、不传 which 与显式 main 逐像素一致（守零漂移）。
- `docs/text_style参数文档.md`：四个 handler 参数表各加一行 `which`；第一节阴影说明后补了 effects 路径可用 `which:"sub"` 渲染副标题的一句。

验收结果：
- `tests/test_text_effects_handlers.py`：20 passed（含 4 个新 which 用例）。
- 无回归：`tests/test_text_effects_handlers.py tests/test_text_effects_pill_upgrade.py`：28 passed。
- 用 `{type:"fill", which:"sub"}` 走完整 `render_text_layer` 管线渲染多词标题，副标题字形出现在产物里（getbbox 命中副标题区，位于主标题下方；which=all 同时覆盖主+副）。
