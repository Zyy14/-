---
id: 156-resolve-layout-tile-offset
title: resolve_layout 加 params.tile：先按单格算几何、再平移 tile*w
depends_on: [154-canvas-tiles-full-w]
max_retries: 3
---

## 背景 / 目标
design §三：宽画布上「元素归属哪一格」用 `params.tile` 序号表达，handler 内部平移 `tile * canvas.w`，
不在模板里手写绝对像素。

**关键坑（必须焊死）**：不能把 `full_w` 丢给 `layout.app_frame`。依据 `core/layouts/base.py:483`
`x = (cw - target_w)//2 + x_shift` 与 `max_outer_w = int(cw * APP_WIDTH_FRAC)`——画布宽变 4 倍会让
手机居中到整幅正中（正压第 2/3 格接缝）且尺寸被撑大。**先按单格 1290 算完，再整体平移 x**，
手机尺寸与今天逐像素一致。

平移后下游一行不用改：`place_phone` 走 `geom_to_app_box(geom, base.size)` 折成相对底图的比例、
`gen_title` 落点走 `_center_to_text_pos` 一乘一除，宽画布自动对上（design §三「平移之后下游一行不用改」）。

## 具体改动点
- [1] 改 `demo/collage_poster/handlers/resolve_layout.py`：`canvas` 仍取 `(ctx.shared.canvas.w, ctx.shared.canvas.h)` 单格宽喂 `app_frame`/`headline_box`（**这行不许改成 full_w**）；算完后读 `tile = int((params or {}).get("tile", 0))`，把 `frame[0]` 与 `headline_center[0]` 各加 `tile * canvas.w`；产出 dict 追加 `"tile": tile` 键（产出即事实，同 `layout_id` 的口径）。
- [2] 同文件加 `tile` 校验：非整数 / 负数 / `>= canvas.tiles` 时抛 `ValueError` 点名（如 `resolve_layout 的 params.tile=4 超出 canvas.tiles=4 的范围 0..3`），不默默算歪。缺省 0 合法。
- [3] 更新 `resolve_layout.py` 模块头 docstring 与 `demo/collage_poster/handlers/HANDLERS.md` 对应条目：说明 `params.tile` 语义 + 「先按单格算再平移」的理由（防后人「优化」成先放大画布再算）。
- [4] 在 `demo/collage_poster/tests/test_handler_resolve_layout.py` 补用例：**零漂移护栏**——现有 `test_matches_core_layouts_and_is_deterministic` 里 `frame == (129,503,1032,2236)`、`headline_center == (645,234)` 的断言**不动、必须继续过**（这就是「四个现有模板不变」的护栏），只需确认新增的 `tile` 键不破坏它（若断言用 `out == {...}` 全等比对，把 `"tile": 0` 加进期望 dict）。
- [5] 同文件补**偏移等价性**用例（最重要）：同 shot 同 layout，`tiles=4` 画布下 `tile=1` 的产出 == `tile=0` 产出且 x 各加 1290，`y`/宽/高逐值不变、`headline_center[1]` 不变。即 `frame == (1419,503,1032,2236)`、`headline_center == (1935,234)`。这条把 §三 的坑焊死：若谁改成先放大画布再算，手机尺寸会变、此条立刻红。再补 `tile=3` 一例（x 加 3870）。（验收：`.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_resolve_layout.py`）
- [6] 同文件补 `tile` 越界/负数/非整数各抛 `ValueError` 的用例。
- [7] 自检：`git diff --stat` 仅含 `handlers/resolve_layout.py`、`handlers/HANDLERS.md`、`tests/test_handler_resolve_layout.py`。

## 验收标准
<!-- 范围 = resolve_layout 模块 + 直接消费 geom 的下游（place_phone / gen_title）+ engine。禁裸全量、不跑根 tests/。 -->
- `.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_resolve_layout.py` 全绿，含零漂移护栏 + 偏移等价性 + 越界报错
- 无回归（直接消费 geom 的下游）：`.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_place_phone.py demo/collage_poster/tests/test_handler_gen_title.py demo/collage_poster/tests/test_engine.py` 全绿
- 不写 `tile` 时 `frame == (129,503,1032,2236)`、`headline_center == (645,234)`（与今天逐值相同）
- `tile=1` 时 `frame == (1419,503,1032,2236)`、`headline_center == (1935,234)`（仅 x 平移，尺寸不变）

## 执行摘要
## 执行摘要

`resolve_layout` 现在认 `params.tile`：先按单格宽算完几何、再整体平移 x。不写 `tile` 的模板逐像素零漂移。

改了三个文件：

- `demo/collage_poster/handlers/resolve_layout.py:84` — 喂 `app_frame`/`headline_box` 的 `canvas` 仍是单格 `(w, h)`（这行未改，旁边加注释说明为何不许换 `full_w`）；新增 `_tile_index` 读校验 `tile`；产出 `frame[0]` 与 `headline_center[0]` 各加 `tile * canvas.w`，dict 追加 `"tile"` 键。模块头补一节讲语义与顺序理由，直接引 `core/layouts/base.py` 的 `max_outer_w = int(cw * APP_WIDTH_FRAC)` 与 `x = (cw - target_w)//2`，防后人改成先放大画布再算。
- `demo/collage_poster/handlers/HANDLERS.md` — 第 6 条补 `tile` 参数、产物加 `tile` 键、加「几何恒按单格宽算、算完再平移」的禁令说明。
- `demo/collage_poster/tests/test_handler_resolve_layout.py` — 14 例 → 33 例。

两处 plan 未指定、我按最小惊讶取的校验口径：`tile=None` 等同不写键（缺省 0、不报错）；`bool` 归入非整数（`True` 报错），与 `Canvas` 既有校验同源。

零漂移护栏 `frame == (129,503,1032,2236)` / `headline_center == (645,234)` 的断言一字未动、继续过，只按 [4] 把 `"tile": 0` 加进那条全等比对的期望 dict。偏移等价性除 plan 要求的 `tile=1`（1419/1935）与 `tile=3`（+3870）外，另加两条护栏：`tiles=4` 的第 0 格与不分格画布产出全等、三个布局各自与 core 直调单格值仅差 x 平移。

验收：`test_handler_resolve_layout.py` 33 passed；下游 `test_handler_place_phone.py` + `test_handler_gen_title.py` + `test_engine.py` 103 passed。另按 grep 反查补跑了走真实 HANDLERS 全链、模板里写了 `resolve_layout` 的 `test_template_pixelart_cards.py` 5 passed（88s）。`git diff --stat` 本 plan 只含上述三个文件。
