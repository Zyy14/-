---
id: 126-effects-pill-quad-shape
title: 胶囊带加 quad_offsets 四角自由位移，支持锐角不规则四边形（本体+投影同形错位）
depends_on: []
max_retries: 3
---

## 背景 / 目标
样式 22（深底斜横幅）现在的「斜」靠 `block_rotate_deg` 整块刚性旋转，本体仍是规则矩形（四角 90°），做不出参考图那种「左高右低、上下边不平行」的不规则四边形——因为胶囊带最终走 `base._draw_pill` 的 `ImageDraw.rounded_rectangle`，是严格轴对齐矩形，`corner_radii` 也只切圆角、改不了边的走向。

本 plan 给胶囊带（`decor(shape=pill, mode=band)`）加一个 `quad_offsets` 参数：四个角各自加位移，用 `ImageDraw.polygon` 画出锐角直边的不规则四边形。本体和白色实心投影都是同形四边形（投影按 `shadow_offset` 整体错位复制）。`block_rotate_deg` 保留（形状 + 整块旋转叠加）。不传 `quad_offsets` 时完全走老路，逐像素零漂移。

几何约定（与用户确认）：
- `quad_offsets = [[dx,dy] x4]`，角序 **tl / tr / br / bl**（与 `corner_radii` 一致）。
- `dx/dy` 相对**行高（胶囊高）**的 frac，正 y = 向下（与 `pad_*_frac` 同口径）。
- 锐角直边，不叠圆角/羽化：有 `quad_offsets` 时忽略 `corner_radii` / `alpha_gradient` / `edge_blur`（互斥，docstring 写明）。
- 竖直 `fill_gradient` 顺带支持（polygon mask 裁竖直渐变）；纯色 `fill_rgba` 为默认。

## 具体改动点
- [1] 改 `core/text_effects/base.py` 的 `_draw_pill`：新增 polygon 分支。读 `pill.quad_offsets`（`getattr` 默认 None）；非空且为长度≥4 的序列时，走新分支：
  - 由 box 四角 `(px0,py0)/(px1,py0)/(px1,py1)/(px0,py1)` 分别加 `[dx,dy]*pill_h`（tl/tr/br/bl 对应）得四个顶点 `verts`。
  - 投影：`verts` 每个点再加 `(shadow_dx, shadow_dy)`，用 `pill_shadow_draw.polygon(shadow_verts, fill=shadow_fill)`（复用已算好的 `shadow_dx/dy` 与 `shadow_fill`）。
  - 本体：纯色 → `pd.polygon(verts, fill=fill_rgba)`；`fill_gradient` 非空 → 建 polygon 形状 mask（`ImageDraw.polygon(..., fill=255)`）+ 按顶点包围盒高生成竖直渐变贴图，`paste` 时用该 mask 裁切（参照现有 gradient 路径的 bbox 取法）。
  - `bevel_highlight_rgba` 在 polygon 分支下忽略（锐角四边形不描立体内边，docstring 注明）。
  - 该分支与现有 `use_advanced`（alpha_gradient/edge_blur/corner_radii）互斥：`quad_offsets` 存在时优先走 polygon 分支、直接 `return`，不进旧的 `rounded_rectangle` / 高级 mask 路径。
  - docstring 增补 `quad_offsets` 说明与互斥关系。
  - （验收：`.venv/bin/python -m pytest tests/test_text_effects_pill_upgrade.py`）
- [2] 改 `core/text_effects/decor.py` 的 `_pill_band_layer`：把 `quad_offsets=params.get("quad_offsets")` 加进 `SimpleNamespace(pill=...)` 的透传（挨着已有的 `shadow_offset`/`shadow_color`）；`_pill_band_layer` docstring 参数表补一行 `quad_offsets`。不传即旧行为。
- [3] 改 `templates/text_styles/22-navy_banner_white_shadow.json`：加 `quad_offsets`（左两角上抬、右两角下压，做「左高右低」梯形，如 `[[0,-0.18],[0,0.12],[0,0.12],[0,-0.18]]`，具体数值以渲染观感微调），保留现有 `block_rotate_deg`、深底 `fill`、白色实心投影（`shadow_color`/`shadow_offset`/`shadow_blur:0`）。JSON 用 `.venv/bin/python -c "import json;json.load(open('templates/text_styles/22-navy_banner_white_shadow.json'))"` 校验可解析。
- [4] 加窄冒烟测试到 `tests/test_text_effects_pill_upgrade.py`（或新建 `tests/test_text_effects_quad_pill.py`）：
  - 造一个带 `decor(shape=pill, mode=band, quad_offsets=左高右低)` 的最小 style，调 `render_text_layer` 不抛异常、产物尺寸不变。
  - 断言「零漂移」：同一 style 去掉 `quad_offsets` vs 一个已知规则矩形基线——**仅**验 `quad_offsets` 不传时与改动前行为一致（可用「不传 quad_offsets 走 rounded_rectangle 路径、产物非全透明」这类不脆弱的断言）。
  - 断言四边形生效：直接调 `_draw_pill` 或 `_pill_band_layer`，检查含 `quad_offsets` 的产物与不含时逐像素不同（`ImageChops.difference(...).getbbox() is not None`），且左侧顶部有实心像素、右侧顶部对应位置透明（体现左高右低），投影层非空。
  - （验收：`.venv/bin/python -m pytest tests/test_text_effects_quad_pill.py`，若并入既有文件则跑该文件）

## 验收标准
<!-- 只列改动模块（core/text_effects/base.py + decor.py）+ 其直接上游测试，禁止裸全量。新分支，不跑其它无关测试。 -->
- `.venv/bin/python -m pytest tests/test_text_effects_pill_upgrade.py tests/test_text_effects_handlers.py` 全绿（这两个直接覆盖 `_draw_pill` 与 decor handler）
- 新增/并入的 quad 冒烟测试全绿（`tests/test_text_effects_quad_pill.py` 或并入 pill_upgrade）
- `.venv/bin/python -c "import json;json.load(open('templates/text_styles/22-navy_banner_white_shadow.json'))"` 不抛异常
- 离线渲染样式 22 落盘一张预览图，肉眼确认横幅为「左高右低」不规则四边形 + 白色实心错位投影（验收后删临时图）
- 不挂视觉回归 `test_text_visual_regression`、不跑全量 —— 本分支为新样式能力，与既有基线口径无关

## 执行摘要
All four steps are implemented and verified.

## 完成情况

给胶囊带（`decor(shape=pill, mode=band)`）加了 `quad_offsets` 参数，用 `ImageDraw.polygon` 画锐角直边的不规则四边形，样式 22 现在能做出「左高右低」的梯形横幅。

改动文件：
- `core/text_effects/base.py` — `_draw_pill` 新增 polygon 分支（互斥优先，忽略圆角/羽化/立体高光），本体与白色实心投影同形，支持纯色与竖直渐变；不传时逐像素零漂移
- `core/text_effects/decor.py` — `_pill_band_layer` 透传 `quad_offsets` + docstring
- `templates/text_styles/22-navy_banner_white_shadow.json` — 用 `quad_offsets` 替换原全零 `corner_radii`
- `tests/test_text_effects_quad_pill.py` — 新增 5 个用例

验收：三个测试文件共 **35 passed**，JSON 可解析，离线渲染程序化确认横幅左高右低（顶边左 y≈7、右 y≈47）+ 白色实心错位投影存在，临时图已删。
