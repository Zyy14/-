---
id: 08-text-effects-core
title: text_effects 内核地基 —— Geometry + Effect 协议/注册表 + pipeline 骨架
depends_on: [07-font-registry]
max_retries: 3
---

## 背景 / 目标
把文字渲染重构成自洽内核的第一步：建好「Geometry → Effects → Pipeline → 合成一张透明文字图」的骨架，但先不含具体效果。先跑通「空管线产出透明层并贴回」，验证三层边界正确。详见 spec 的「core/text_effects 内核」节。

## 具体改动点
- 新增 `core/text_effects/base.py`：
  - `Geometry`：吃 base 尺寸 + title + style + layout band（layout 给的 `(band_top, band_bottom, center_x)`）+ app_size，算出排版（分行/字号/居中/底对齐，沿用 text_overlay 现有逻辑）、每个字形的 mask、以及锚点字典（`block.{top_left,top,top_right,left,center,right,bottom_left,bottom,bottom_right}` / `main.*` / `sub.*` / `glyph.first` / `glyph.last`）。锚点为文字块局部坐标，再由 band 平移到画布绝对坐标。
  - `Palette`/调色板解析：`resolve_color(value, accent_rgb)` 把 `[r,g,b]` / `"accent"` / `"readable_on_white"` 解析为 RGB（复用 `core.text_style.readable_on_white`）。
  - `Effect` 协议：`handler(geometry, palette, params) -> list[tuple[int, Image]]`（z, RGBA 层）。
  - 语义化默认 z 段常量（背景装饰 -30 / 外发光 -10 / 文字阴影 -5 / 描边 +10 / 填充 +20 / 前景装饰 +30）。
- 新增 `core/text_effects/__init__.py`：
  - `@register("type")` 装饰器 + handler 注册表 `_HANDLERS`。
  - `render_text_layer(base, title, accent_rgb, layout_obj, app_size, style, show_subtitle) -> Image`：建 Geometry → 遍历 `style.effects`（本 plan 中可为空）→ 调 handler 收集层 → 按 z 排序 → alpha_composite 成透明文字图 → 贴回 base。未知 type 跳过 + warning。
  - 只依赖 PIL + 标准库 + core.fonts / core.text_style，不 import image_utils（零外部硬依赖）。
- 改 `core/text_style.py`：`TextStyle` 增加可选字段 `effects: tuple = ()`（声明式效果列表；本 plan 仅占位，旧字段保持）。
- 新增 `tests/test_text_effects_core.py`：Geometry 锚点几何（块局部 + band 平移正确）、调色板解析三种取值、空 effects 的 `render_text_layer` 产出尺寸不变的图、未知 type 不抛异常。

## 验收标准
- `.venv/bin/python -m pytest tests/test_text_effects_core.py` 全绿
- `.venv/bin/python -m pytest tests/test_layouts.py tests/test_text_style.py tests/test_fonts.py` 全绿（旧路径不受影响）
- `.venv/bin/python -c "from core.text_effects import render_text_layer, register; print('ok')"` 不抛异常

## 执行摘要
Everything is in place. All plan 08 contracts are present and all acceptance checks pass.

## 执行摘要

本次为无人值守核验。Plan 08（text_effects 内核地基）在当前仓库中**已全部落地**——`core/text_effects/` 模块存在，且后续 plan（09/10 等）已在其上扩展出 `stroke.py`/`fill.py`/`glow.py`/`long_shadow.py`/`decor.py` 等具体 handler，但 plan 08 的三层骨架契约原样保留。逐项核对：

- **`core/text_effects/base.py`**：`Geometry`（沿用 text_overlay 排版算法，产出行 bbox、逐字形 mask、block/main/sub 九宫格 + `glyph.first`/`glyph.last` 画布绝对锚点）、`Palette` + `resolve_color`（`[r,g,b]`/`"accent"`/`"readable_on_white"` 三种取值，复用 `core.text_style.readable_on_white`）、`Effect` 协议、6 个语义化 z 段常量（`Z_BG_DECOR=-30`/`Z_GLOW=-10`/`Z_SHADOW=-5`/`Z_STROKE=10`/`Z_FILL=20`/`Z_FG_DECOR=30`）。仅依赖 PIL + stdlib + `core.fonts`/`core.text_style`，两处 `image_utils` 均为注释、无实际 import。
- **`core/text_effects/__init__.py`**：`@register` 装饰器 + `_HANDLERS` 注册表 + `render_text_layer`，未知 type 跳过 + warning。
- **`core/text_style.py`**：`TextStyle.effects: tuple = ()` 占位字段已就位（第 128 行）。
- **`tests/test_text_effects_core.py`**：已存在。

**验收结果（当前树实跑）**

- `tests/test_text_effects_core.py` → **22 passed**（本 plan 12 用例 + 后续 plan 追加，全绿）
- `tests/test_layouts.py tests/test_text_style.py tests/test_fonts.py` → **76 passed**（旧路径零漂移）
- `from core.text_effects import render_text_layer, register` → 正常打印 `ok`，不抛异常

所有验收标准通过，无需新的代码改动（工作树中 `app.py`/`static/*`/`templates/*`/`tests/test_batch_generate.py` 等改动是本会话早先其他 plan 的 WIP，与 plan 08 无关，本次未触碰）。
