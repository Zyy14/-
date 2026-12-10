---
id: 124-effects-italic-shear
title: effects 合成路径补 italic_shear 伪斜体
depends_on: []
max_retries: 3
---

## 背景 / 目标
builtin 路径（`_render_builtin_default`）在合成后对文字层/阴影层/发光层做了伪斜体错切（`if style.italic_shear: _shear_layer(...)`，pivot 取 `card_y + total_h/2`），随后才整块旋转。而 effects 路径（`core/text_effects/__init__.py` 里合成 `text_img` 后）**只做了 `block_rotate_deg` 整块旋转，漏了 italic_shear**。结果带 `effects` 的模板即便设了 `italic_shear` 也不生效，与 builtin 能力不对齐。

目标：在 effects 合成路径给整张 `text_img` 补上 italic_shear 错切，与 builtin 同口径（错切在旋转之前），且默认无 shear 时逐像素零漂移。

## 具体改动点
- [1] 改 `core/text_effects/__init__.py`：在 effects 分支合成完 `text_img`（`sorted(layers...)` 之后）、执行 `block_rotate_deg` 旋转**之前**，插入 `shear = getattr(style, "italic_shear", 0.0); if shear: text_img = _shear_layer(text_img, shear, geometry.card_y + geometry.total_h / 2)`，pivot_y 口径与 builtin 的 `pivot_y = geometry.card_y + geometry.total_h / 2` 完全一致。确认 `_shear_layer` 已在本模块可用（builtin 分支已在用，同文件 import）。
- [2] 补测试 `tests/test_text_effects_handlers.py`（或就近的 effects 管线测试文件）：新增 effects italic_shear 冒烟——同一带 effects 的样式，`italic_shear=0` 与 `italic_shear!=0` 渲染产物不同（错切确实生效，如包围盒或某行像素水平位移）；`italic_shear=0` 时与不设该字段逐像素一致（守零漂移）。（验收：`.venv/bin/python -m pytest tests/test_text_effects_handlers.py`）
- [3] 更新文档 `docs/text_style参数文档.md`：在描述 effects 路径「整块旋转 `block_rotate_deg`」的位置补一句「`italic_shear` 伪斜体在 effects 路径同样生效（错切在旋转前，与 builtin 同口径）」。

## 验收标准
<!-- 改动仅在 core/text_effects/__init__.py 的 effects 合成分支，直接上游是 render_text_layer。 -->
- `.venv/bin/python -m pytest tests/test_text_effects_handlers.py` 全绿（含新增 italic 用例）
- 无回归：`.venv/bin/python -m pytest tests/test_text_effects_handlers.py tests/test_text_effects_pill_upgrade.py` 全绿
- 一个带 effects + `italic_shear` 的样式渲染出的文字明显倾斜（与 shear=0 产物不同）

## 执行摘要
All steps done and verified.

## 执行摘要

给 effects 合成路径补上了 `italic_shear` 伪斜体错切，与 builtin 路径对齐——此前带 `effects` 的模板即便设了 `italic_shear` 也完全不生效。

改动文件：
- `core/text_effects/__init__.py`：在 effects 分支合成完整张 `text_img`（`sorted(layers)` 之后）、执行 `block_rotate_deg` 旋转之前，插入 `shear = getattr(style, "italic_shear", 0.0); if shear: text_img = _shear_layer(text_img, shear, geometry.card_y + geometry.total_h / 2)`。pivot_y 口径与 builtin 的 `geometry.card_y + geometry.total_h / 2` 完全一致；`_shear_layer` 早已在本模块 import。
- `tests/test_text_effects_handlers.py`：新增两个 effects italic_shear 冒烟用例——`test_effects_italic_shear_tilts_layer`（`italic_shear=0.25` 与 `0.0` 产物不同，确认错切生效）与 `test_effects_italic_shear_zero_no_drift`（`italic_shear=0.0` 与不设该字段逐像素一致，守零漂移）。因产物贴回不透明底后 alpha 恒为 255，倾斜差异仅体现在 RGB，故第一个用例按 RGB 比较。
- `docs/text_style参数文档.md`：在 `italic_shear` 行补「effects 路径同样生效（错切在整块旋转之前，pivot 口径与 builtin 一致）」，`block_rotate_deg` 行补 effects 路径顺序说明「合成 → 错切 → 旋转」。

验收结果：
- `tests/test_text_effects_handlers.py`：22 passed（含 2 个新 italic 用例）。
- 无回归：`tests/test_text_effects_handlers.py tests/test_text_effects_pill_upgrade.py`：30 passed。
- 带 effects + `italic_shear=0.28` 的样式渲染出的文字明显倾斜（与 shear=0 产物 RGB 差异 bbox 命中、L 最大差 235）。
