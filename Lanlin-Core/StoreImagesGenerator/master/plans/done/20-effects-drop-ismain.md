---
id: 20-effects-drop-ismain
title: effect handler + 内置默认渲染去 is_main，胶囊纯走 decor 不再内置
depends_on: [19-geometry-segment-rewrite]
max_retries: 3
---

## 背景 / 目标
plan 19 让 `Geometry` 改用「强调段 / 普通段」分段语义（`emphasis_mask` / `normal_mask`，`word_draws[*]["emphasis"]`）替代旧的 `main_mask/sub_mask` 与 `is_main`。本 plan 把消费这些字段的 5 个 effect handler 与 `_render_builtin_default` 全部切到新分段语义，并彻底移除「副标题必带白胶囊」这种内核硬逻辑——胶囊从此只是文字样式通过 `decor(shape=pill, mode=band)` 或 effect 自声明的能力，内置默认渲染不再画任何胶囊/副标题派生色。

## 具体改动点
- [1] 改 `core/text_effects/fill.py`：`fill_handler` 把 `geometry.main_mask` 换成强调段 mask（plan 19 命名，如 `geometry.emphasis_mask`）。填充仍只作用于强调段字形主体。（验收：`.venv/bin/python -c "from core.text_effects import fill"` 不抛异常）
- [2] 改 `core/text_effects/stroke.py`：`stroke_handler` 遍历 `word_draws` 的过滤条件 `if not wd["is_main"]: continue` 改为按新分段字段（`if not wd["emphasis"]: continue`），只描强调段。
- [3] 改 `core/text_effects/glow.py`：`glow_handler` 同步把 `wd["is_main"]` 过滤改为 `wd["emphasis"]`，只对强调段构 mask。
- [4] 改 `core/text_effects/long_shadow.py`：`_glyph_mask` 的 `wd["is_main"]` 过滤改为 `wd["emphasis"]`，长投影只跟强调段。
- [5] 改 `core/text_effects/decor.py`：`_pill_band_layer` 的 `which` 语义从 `sub/main/all`（基于 `line["is_main"]`）改为基于新分段（如 `emphasis/normal/all`），保留「把指定段的文字行裹圆角胶囊带」能力；`decor_handler` 其余锚点逻辑不依赖 is_main，不动。
- [6] 改 `core/text_effects/__init__.py` 的 `_render_builtin_default`：移除「副标题白胶囊 + readable_on_white 派生色 + main_pill」这套硬逻辑。无 effects 的样式只画：分段字形（强调段按 accent/渐变/发光/描边，普通段按白字/纯色），不再自动画胶囊。胶囊改由模板显式 effects 表达（plan 21 适配）。保留 `italic_shear` / 阴影 / 渐变填充 / 外发光等非「主副二分」能力。
- [7] 删除/改写 `tests/test_text_effects_handlers.py` 中依赖 `which=sub` 与 `main_mask` 命名的断言（L87/L102/L139-140），改用新分段语义重写等价断言。（验收：`.venv/bin/python -m pytest tests/test_text_effects_handlers.py`）

## 验收标准
- `.venv/bin/python -m pytest tests/test_text_effects_handlers.py tests/test_text_effects_core.py` 全绿
- `.venv/bin/python -c "import text_overlay; from PIL import Image; im=Image.new('RGBA',(1080,1920),(30,30,40,255)); text_overlay.add_headline_im(im,'Capture Color Anchors')"` 不抛异常（内置默认渲染走通、无胶囊硬逻辑）
- `grep -rn "is_main" core/text_effects/` 仅余 plan 19 几何层为兼容保留的字段定义（若有），handler 层不再读 `is_main`

## 执行摘要
plan 20 已完整实现并通过自身全部验收标准。

**做了什么**：把 5 个 effect handler 与 `_render_builtin_default` 从旧的「主副二分」(`is_main`/`main_mask`/`sub_mask`) 全部切到 plan 19 的分段语义。由于 plan 19 当时把改名推迟给了 plan 20，base.py 进入时只有旧名，所以我在几何层引入了新名 `emphasis_mask`/`normal 与 `["emphasis"]` 键，旧名留作指向同对象的兼容别名（只服务仍读旧名的内核测试），handler 层一律读新名。

**关键改动**：
- `_render_builtin_default` 彻底移除「副标题白胶囊 + 主标题胶囊 + readable_on_white 派生色」硬逻辑——无 effects 的样式只画分段字形，胶囊改由 `decor(shape=pill, mode=band)` 显式表达。
- `decor._pill_band_layer` 的 `which` 语义 `sub/main/all` → `normal/emphasis/all`（保留旧值兼容映射）。
- 清掉随之失用的 `_draw_pill`/`readable_on_white` import。

**验收**：
- `tests/test_text_effects_handlers.py tests/test_text_effects_core.py`：30 passed ✅
- `add_headline_im` 内置渲染不抛异常 ✅
- `grep is_main core/text_effects/`：仅余 base.py 几何层兼容字段，handler 层零读取 ✅
- 旁证 132 passed，无回归。

`test_text_visual_regression.py` 的 9 例失败是 plan 19 遗留的 `show_subtitle` TypeError（属 plan 24 范畴），非本 plan 引入。
