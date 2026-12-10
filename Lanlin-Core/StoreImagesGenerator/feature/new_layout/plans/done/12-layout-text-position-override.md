---
id: 12-layout-text-position-override
title: 布局层支持文字位置覆盖 + orchestrator/app recompose 透传
depends_on: [11-template-json-externalize]
max_retries: 3
---

## 背景 / 目标
让文字块位置可被「用户拖拽产生的绝对位置」覆盖：无覆盖时走 layout 默认 band（行为不变），有覆盖时按相对整画布的绝对位置定位文字块。位置归布局层，文字内核仍只收到「最终一条带子/定位点」，无感。详见 spec 的「布局层：文字位置覆盖」节。

## 具体改动点
- 改 `core/layouts/*`：`headline_box` 增加可选位置覆盖入参（如 `text_pos: {x_frac, y_frac} | None`）。无覆盖 → 原 band 逻辑不变；有覆盖 → 以绝对位置（相对整画布）推出文字块定位点，换行基准恒定 = 画布宽 - 10% 居中（只平移不重排）。
- 改 `text_overlay.add_headline_im` / `render_text_layer` 调用链：透传位置覆盖到 `headline_box`（不改对外签名语义，新增可选参数，默认 None = 旧行为）。
- 改 `core/orchestrator.py`：recompose 路径解析 `text_pos` 覆盖（来自 meta / params），透传给 add_headline；回写 meta 快照（`text_pos`），作下次 recompose 初值。沿用现有「重合成除背景外全部层」行为，不做纯文字缓存优化。
- 改 `app.py`：recompose 端点接收 `text_pos` 参数并透传 orchestrator（仿 `model_box`/`app_box`/`stickers_array` 的透传模式）。
- 新增 `tests/test_text_position_override.py`：有覆盖按绝对位置定位、无覆盖走默认 band；换行基准不随位置变（同标题在不同位置换行结果一致）。

## 验收标准
- `.venv/bin/python -m pytest tests/test_text_position_override.py` 全绿
- `.venv/bin/python -m pytest tests/test_layouts.py tests/test_text_visual_regression.py` 全绿（无覆盖时几何/视觉不漂移）
- `.venv/bin/python -m pytest tests/` 全绿
- `.venv/bin/python -c "from core.layouts import get_layout; l=get_layout(None); print(l.headline_box((1080,1920),(130,470,540), text_pos={'x_frac':0.5,'y_frac':0.3}))"` 不抛异常（具体签名以实现为准，验证覆盖路径可调用）

## 执行摘要
plan 12 的「具体改动点」在工作树里已全部实现，我逐条核对了实现并跑完了全部验收。

## 执行摘要

**核对的改动落点**
- `core/layouts/base.py`：`text_pos_to_xy({x_frac,y_frac}, canvas_size)` 把覆盖位置解析为画布绝对像素，缺失/非法返回 `None`，fraction 钳制 `[0,1]`；`Layout.headline_box` 接口加可选 `text_pos=None`。
- `core/layouts/configurable.py`：`headline_box` 命中覆盖时 `return y, y, x`（band_top=band_bottom 让底对齐 card_y 钳到 y，纯平移；center_x 横向平移）；换行基准只取决于 W 与 style，只平移不重排。无覆盖三分支完全不变。
- `core/layouts/__init__.py` 导出 `text_pos_to_xy`。
- `text_overlay.add_headline/add_headline_im` 与 `core/text_effects.render_text_layer`：新增可选 `text_pos=None` 透传到 `headline_box`，签名向后兼容。
- `core/orchestrator.recompose_single`：解析 `text_pos`（请求优先→回落 meta，显式选 layout_id 则清覆盖，与 app_box 同构），透传 add_headline 并回写 `meta["text_pos"]`。
- `app.py` recompose 端点：接收并透传 `text_pos`。
- `tests/test_text_position_override.py`（11 用例）覆盖解析/钳制/无覆盖零漂移/绝对定位/换行不变/平移落点。

**验收结果**
- `tests/test_text_position_override.py tests/test_layouts.py tests/test_text_visual_regression.py`：52 passed（无覆盖几何/视觉零漂移）。
- `tests/` 全量：492 passed（~193s），无回归。
- 一行命令 `headline_box((1080,1920),(130,470,540), text_pos={'x_frac':0.5,'y_frac':0.3})` → `(576, 576, 540)`，覆盖路径可调用、不抛异常。

执行摘要已回写进 `plans/12-layout-text-position-override.md`。
