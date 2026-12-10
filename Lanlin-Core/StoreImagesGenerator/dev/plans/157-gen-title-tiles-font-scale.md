---
id: 157-gen-title-tiles-font-scale
title: gen_title 按 1/tiles 缩 style 的 4 个 frac，宽画布上字号与单格一致
depends_on: [154-canvas-tiles-full-w]
max_retries: 3
---

## 背景 / 目标
design §四：这是宽画布方案里**唯一真需要动手的地方**。`core/text_effects/base.py` 按底图宽 `W`
算字号与折行宽（`:725` `:726` `:729`），底图换成 5160 后字号变 4 倍、字被撑爆（落点是对的）。

全 `core/text_effects/` 里按画布宽算的只有 4 个量，且全是 `TextStyle` 字段：
`main_size_frac`、`sub_size_frac`、`side_margin_frac`、`sub_offset_x_frac`(`base.py:801`)。
其余全按**字号**派生（行距 = `sub_size * line_gap_frac`、描边 = `main_size * main_stroke_frac`），
字号一对它们自动跟着对。故**不改 core**，在 demo 侧 `gen_title` 出手前缩这 4 个 frac 即可。

`side_margin_frac` 是「留白占比」，需换算 `1 - (1 - frac) / tiles` 才能让可用宽对上，不能直接除。

「标题可跨图」自然成立：内核只认「中心点 + 字号」，`max_text_w` 只影响折不折行、不做裁剪，
排下来偏宽的句子自然压过格子边界，裁切发生在最后 `slice_tiles`（归 158）。

## 具体改动点
- [1] 在 `demo/collage_poster/handlers/gen_title.py` 新增 `_scale_style_for_tiles(style, tiles)`：`tiles <= 1` 原样返回（零漂移）；否则 `dataclasses.replace(style, main_size_frac=f/tiles, sub_size_frac=f/tiles, sub_offset_x_frac=f/tiles, side_margin_frac=1-(1-f)/tiles)`。复用 `_inject_palette` 已有的 `dataclasses.replace` 路子（`gen_title.py:207`），不新造机制。字段缺失时用 `getattr` 兜过、不炸 replace（同 `_inject_palette` 的按合法字段过滤口径）。
- [2] 在 `_render_pil`（`gen_title.py:325`）里，`_inject_palette` 之后、`add_headline_im` 之前调一次 `_scale_style_for_tiles(style, ctx.shared.canvas.tiles)`。放在配色注入之后，避免与配色 replace 互相覆盖。
- [3] 检查 `_render_ai_artword`（`gen_title.py:281`）路径：艺术字由 AI 出图后 `_paste_artword` 按贴图尺寸落，不吃这 4 个 frac；但它失败时**回退 `_render_pil`**（传 `overrides`），确认回退路径也经过步骤 2 的缩放（若 `_render_pil` 内统一处理则自动覆盖，无需额外改）。在注释里写明这一点。
- [4] 更新 `gen_title.py` 模块头 docstring 与 `handlers/HANDLERS.md`：说明「宽画布下字号按 `1/tiles` 缩、口径为按单格 1290 算字号」，并写明 4 个 frac 的清单与 `side_margin_frac` 的换算公式（防后人误改成直接除）。
- [5] 在 `demo/collage_poster/tests/test_handler_gen_title.py` 补**字号等价性**用例（design §四 表格）：同句 slogan，`tiles=1`@1290 底图 vs `tiles=4`@5160 底图，断言内核收到的 style 派生出的 `main_size == 148`、`sub_size == 67`、`max_text_w == 1136` **逐值相等**（拿 monkeypatch 截 `add_headline_im` 收到的 `style` 比对，或直接按 `base.py` 三条公式在测试里算，**不做像素比对**）。（验收：`.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_gen_title.py`）
- [6] 同文件补零漂移用例：`tiles` 缺省（1）时内核收到的 style 与今天**逐字段相同**（`_scale_style_for_tiles` 直接返回同一对象或等值 dataclass）。
- [7] 自检：`git diff --stat` 仅含 `handlers/gen_title.py`、`handlers/HANDLERS.md`、`tests/test_handler_gen_title.py`；**core 零改动**（`git diff --name-only core/` 为空）。

## 验收标准
<!-- 范围 = gen_title 模块 + 直接上游（geom 提供方 resolve_layout、engine）。core 未改故不跑根 tests/。 -->
- `.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_gen_title.py` 全绿，含字号等价性（148/67/1136）与零漂移
- 无回归：`.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_resolve_layout.py demo/collage_poster/tests/test_engine.py` 全绿
- `git diff --name-only` 不含任何 `core/` 下文件（design §九：不改 core）

## 执行摘要
## 执行摘要

宽画布字号已收敛到「按单格 1290 算」，`core/` 零改动。

**改了三个文件：**

- `demo/collage_poster/handlers/gen_title.py` — 新增 `_scale_style_for_tiles(style, tiles)`：`main_size_frac`/`sub_size_frac`/`sub_offset_x_frac` 直接 `/tiles`，`side_margin_frac` 走 `1-(1-f)/tiles`（留白占比，直接除会把可用宽放成整幅近全宽）；字段按 `dataclasses.fields` 过滤后 replace，缺字段不炸。在 `_render_pil` 里 `_inject_palette` **之后**调一次（两处都用 replace，颠倒会让配色那次拿旧 style 作基底、把缩好的 frac 覆盖回去）。`_render_ai_artword` 一行未改，只在 docstring 写明它不吃这 4 个 frac、失败回退 `_render_pil` 时经同一处缩放。模块头补一节讲 4 个 frac 清单与换算公式。
- `demo/collage_poster/handlers/HANDLERS.md` — 第 8 条补一节：换算表、「`side_margin_frac` 别改成直接除」的禁令、`min_main/min_sub` 不缩、标题可跨接缝。
- `demo/collage_poster/tests/test_handler_gen_title.py` — 49 例 → 72 例。

**验收：**

- `test_handler_gen_title.py` **72 passed**，含字号等价性（148/67/1136 逐值相等）与零漂移。
- 无回归：`test_handler_resolve_layout.py` + `test_engine.py` **74 passed**。
- `git diff --name-only core/` 为空；`git diff --stat` 只含上述三个文件；临时探针脚本已删。
- 另做一次真实 PIL 内核像素复核（临时脚本，桩掉配色派生故零网络）：标题块在 1290 与 5160 上都是 **972×351 px**，`tiles=4` 的 tile=0 bbox 与不分格逐值相同 `(160,91,1132,442)`，tile=1/2/3 各精确右移 1290。

**两处与 plan 字面的差异：**

1. `tiles` **不做 `int()` 强转**。我最初按 plan 的「兜过」思路写了 `int(tiles)`，测试当场抓出 `"4"` 会被悄悄当 4 格用。`Canvas` 构造期已拒非正整数 tiles，故改成只认真整数（bool 除外，与 `Canvas` 校验同源），非整数视作不分格原样返回 —— 不重复报错，标题渲染不该因画布字段脏而丢标题。
2. 「零漂移」断言的期望值取 `_inject_palette` 的产物而非裸预设 —— 默认 fixture 下配色注入本就会 replace 一次（handler 早有的行为、与本 plan 无关）。另补一条用例：配色也不介入时内核收到的就是预设**同一对象**，把「tiles=1 时零新造 dataclass」钉死。

一个值得知道的数字来源：design §四 表格的 148/67/1136 出自 `TextStyle` 的**字段缺省**，而注册表里的默认预设 `big_first` 被外置 JSON 覆盖成 `0.16/0.1` → 206/129（`max_text_w` 同为 1136）。钉死 148/67/1136 那条用例因此显式喂原始 `TextStyle()`，真实注册预设的等价性另用参数化用例（tiles=2/3/4/8）守护 —— 预设 frac 归模板所有，不该在 demo 测试里钉死。
