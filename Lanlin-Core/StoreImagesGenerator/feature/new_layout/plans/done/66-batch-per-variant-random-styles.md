---
id: 66-batch-per-variant-random-styles
title: 批量/多套生成的布局·背景·文字样式·字体·配色随机化下沉到「逐套(variant)」
depends_on: []
max_retries: 3
---

## 背景 / 目标
「项目 = APP」，一个项目可含多套上架图；「套 = variant」（文件名 `_v{n}`，见 `core/orchestrator.py:411`）。
当前批量接口 `variants=3` 生成同一项目 3 套图，但布局 / 背景描述 / 文字样式 / 字体在
`_run_batch_job` 里是**逐项目只随机一次**（`app.py:874-902`），再原样传给全部 3 套；配色
`palette_index` 虽随套变，却是确定性的 `variant % n`（非随机）。结果三套的布局/背景/title
样式/字体完全相同，只有配色和模特参考不同。

目标：把这些维度的随机化从「项目层级」下沉到「套(variant)层级」，让每套各不相同。范围覆盖
批量接口 `/api/batch_generate` 与单项目多套 `/api/generate`（variants>1）。规则：请求**显式**
指定的维度全套沿用；**auto**（未显式）的维度逐套随机，套间尽力去重。

边界（不动）：
- 显隐开关（headline/stickers/模特/换屏）不在范围，`page_overrides=None → 回落项目页 overrides`
  的现有行为保留（见 [[batch-defaults-all-on-and-chatgpt]]、plan 15）。
- 单项目 `variants==1` 路径行为零漂移（不给 auto 维度强加随机）。
- 单项目布局池只用单布局，配对错位（`BATCH_LAYOUT_PAIRS`）仍是批量专属。
- variant 外层 / page 内层的顺序契约不变（`tests/test_batch_generate.py:69` 依赖）。
- 沿用 `random.choice` 抽布局，保持「唯一含 tuple 的 choice 即布局抽取」不变式
  （测试 monkeypatch 依赖，见 `tests/test_batch_generate.py:204-247`）。

## 具体改动点
- [1] 新增 `app.py::_pick_variant_styles(variants, *, layout_choices, valid_ids, pages,
      text_style_pool, font_pool, bg_prompt_pool, background_source, forced_text_style,
      forced_font, color_family)`：返回长度 = variants 的列表，每项是一套
      `{layout_id, layout_id_by_page, text_style_id, font_id, bg_prompt_id, palette_index}`。
      规则：显式（forced_*/显式 color_family）则全套沿用；auto 维度逐套 `random.choice`，
      并从候选池副本移除已选值实现套间去重（池比套数小时回绕、允许重复）。布局命中 tuple
      配对时按页交替（起始成员随机翻转），与现有 `_run_batch_job` 逻辑一致。配色：显式
      color_family → 全套 `resolve_palette_index`；auto → 在 `BACKGROUND_PALETTES` 长度内逐套
      随机去重。背景描述仅 `background_source=="ai"` 时随机，否则 None。
      （验收：`.venv/bin/python -m pytest tests/test_batch_generate.py`）
- [2] 改 `app.py::_generate_product_images`：新增可选参 `variant_styles: list[dict] | None = None`。
      `for variant` 循环内，若提供则取 `variant_styles[variant]` 覆盖 layout_id/layout_id_by_page/
      text_style_id/font_id/bg_prompt_id/palette_index；否则回落现有标量参数 +
      `resolve_palette_index`（零漂移）。把每套的这些值并入 task 元组带进 `_do_one`，保持
      variant 外层 / page 内层顺序不变。
- [3] 改 `app.py::_run_batch_job`：把逐项目「抽一次 layout/text_style/font/bg_prompt」替换为
      对每个项目调用 `_pick_variant_styles(variants, ...)`，把结果作为 `variant_styles` 传入
      `_generate_product_images`。布局候选池构造（单布局 + `BATCH_LAYOUT_PAIRS` 配对）与背景源
      逐项目判定逻辑保留。
- [4] 改 `app.py::_run_job`（单项目）：`variants>1` 时构造 `variant_styles`（forced_* 取请求
      显式值，auto 维度逐套随机；布局池只含单布局，不引入配对），传入
      `_generate_product_images`；`variants==1` 保持原调用路径不传 `variant_styles`（行为不变）。
- [5] 补测试：`tests/test_batch_generate.py` 新增用例——批量 `variants=3` 断言布局/文字样式/
      背景/字体/配色三套互不相同（池足够大时）；显式 `text_style` 时三套一致；单项目 `variants=3`
      auto 三套不同、`variants==1` 行为不变。跑全量 `tests/test_batch_generate.py`。
      （验收：`.venv/bin/python -m pytest tests/test_batch_generate.py`）

## 验收标准
- `.venv/bin/python -m pytest tests/test_batch_generate.py` 全绿（含新增用例与原有 variants=1 用例）
- 批量 `variants=3` 时，同一项目三套的 layout_id / text_style_id / font_id / bg_prompt_id /
  palette_index 互不相同（候选池 ≥ 3 时）
- 请求显式带 `text_style` 时，全批三套沿用该样式，不随机
- 单项目 `variants==1` 生成路径行为与改动前一致（不注入随机 auto 维度）

## 执行摘要
All steps complete and verified.

## 执行摘要

按 plan 66「具体改动点」全部落地，把布局/背景描述/文字样式/字体/配色的随机化从「项目层级」下沉到「套(variant)层级」。改动 2 个文件。

**改了什么**
- `app.py` 新增 `_color_family_is_auto`、`_dedup_picker`（逐次产出+套间去重的取值闭包，池<套数时回绕）、`_pick_variant_styles`（每套一份 layout/text_style/font/bg_prompt/palette_index，显式维度全套沿用、auto 维度逐套去重随机，布局配对按页交替）。
- `_generate_product_images` 新增 `variant_styles` 参，task 元组携带每套样式、`_do_one` 逐套覆盖，缺省回落原标量参数（零漂移）。
- `_run_batch_job` 改为逐项目调 `_pick_variant_styles`；`_run_job` 在 `variants>1` 时构造 `variant_styles`（单项目布局池不引入配对），`variants==1` 保持原路径。
- `tests/test_batch_generate.py` +7 用例。

**验收**
- `tests/test_batch_generate.py` → 19 passed（含原 variants=1 用例与全部新增用例）。
- 批量 variants=3 三套 layout/text_style/font/bg_prompt/palette_index 互不相同；显式 text_style 三套沿用；单项目 variants==1 行为零漂移。
- 全量 `tests/` 702 passed，13 failed——全部为文字渲染/模特后端套件的既有未提交 WIP，已用 `git stash` 剥离本次改动复验确认与 plan 66 无关。
