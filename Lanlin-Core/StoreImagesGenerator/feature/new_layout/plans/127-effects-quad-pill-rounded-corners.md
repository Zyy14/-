---
id: 127-effects-quad-pill-rounded-corners
title: 斜四边形胶囊带保留圆角（quad_offsets + corner_radii 可叠加 → 圆角斜四边形）
depends_on: [126-effects-pill-quad-shape]
max_retries: 3
---

## 背景 / 目标
样式 22（深底斜横幅）用 `decor(shape=pill, mode=band, quad_offsets=...)` 把胶囊带画成「左高右低」的不规则四边形。plan 126 的实现里，`quad_offsets` 走 `_draw_pill` 的 polygon 分支（`base.py:259`），用 `ImageDraw.polygon` 画直边尖角，并被**特意设计成忽略 `corner_radii`**（当时二者互斥），配了 `quad_offsets` 后圆角丢失、四角变锐角。

本 plan 把 `quad_offsets` 与 `corner_radii` 从「互斥」改为「可叠加」→ 得到**圆角斜四边形**。技术难点：PIL 的 `rounded_rectangle` 只能给轴对齐矩形倒圆，斜四边形倒圆需真正的「圆角多边形」几何——把每个尖角顶点换成一段与两条邻边相切的圆弧。

方案（方案 A，圆弧采样的圆角多边形）：在 polygon 分支算出四顶点 `verts` 后，按 `corner_radii` 把每个尖角替换成一段相切圆弧（二次贝塞尔近似），得到加密点序列 `poly`，本体/投影/渐变 mask 三条路径统一改用 `poly`。目标约束：
- 本体与白色实心错位投影**同形**（投影跟着倒圆）。
- 每角**独立半径**（复用 `corner_radii=[tl,tr,br,bl]` 语义，相对 `pill_h` 的 frac）。
- 不传 `corner_radii`（或全 0）时**逐像素零漂移**，等价 plan 126 现状。
- 仍与 `alpha_gradient` / `edge_blur` / `bevel` 互斥（这些是矩形/mask 通道能力，polygon 分支不叠加）。

## 具体改动点
- [1] 改 `core/text_effects/base.py`：新增 `_round_polygon(verts, radii, samples=8)` 辅助函数，放在 `_draw_pill` 上方（与 `_corner_spec` 等为邻）。把尖角多边形每个顶点换成与两条邻边相切的圆弧，返回可直接喂给 `ImageDraw.polygon` 的加密点序列。算法（对每顶点 P、前一点 A、后一点 B）：
  - 取切角距离 `r`，clamp 到相邻两条边长（|PA|、|PB|）的一半，防大半径+短边时相邻角互相穿插；
  - `r<=0` → 直接保留尖点 P；
  - 求入边单位向量 `u=(P→A)/|PA|`、出边单位向量 `v=(P→B)/|PB|`，切点 `P1=P+u*r`、`P2=P+v*r`；
  - 在 `P1→P2` 之间用二次贝塞尔（控制点=原尖点 P）采样 `samples` 个点近似圆弧；
  - 顺序拼接所有角的点，形成闭合圆角多边形点序列。
  设计取舍：二次贝塞尔近似圆弧（非精确圆弧，横幅视觉足够平滑，无三角边界坑）；`samples=8` 为内部常量不暴露成 JSON；半径口径沿用 `corner_radii` 约定，`radii[i] = corner_radii[i] * pill_h`，与 `quad_offsets` 的 `_off` 同口径。（验收：新增 `_round_polygon` 单测，半径 0 → 返回坐标等于原 `verts`。）
- [2] 改 `core/text_effects/base.py` 的 `_draw_pill` polygon 分支：在现有 `verts` 计算之后、画之前插入圆角化步骤，本体/投影/渐变 mask 全部改用 `poly`：
  - `corner_radii` 非空 → `radii_px = [float(corner_radii[i]) * pill_h if i < len(corner_radii) else 0.0 for i in range(4)]`；`poly = _round_polygon(verts, radii_px)`；否则 `poly = verts`。
  - 投影：`shadow_poly = [(vx+shadow_dx, vy+shadow_dy) for (vx,vy) in poly]`，`pill_shadow_draw.polygon(shadow_poly, fill=shadow_fill)`（本体与投影天然同形）。
  - 纯色 → `pd.polygon(poly, fill=fill_rgba)`；`fill_gradient` 非空 → 竖直渐变 mask 的包围盒与 `polygon(...)` 从 `verts` 换成 `poly`（`base.py:281-293`，圆角后包围盒略小，无副作用）。
  - **零漂移**：`corner_radii` 空/未传 → `poly = verts`，与 plan 126 逐像素一致。
  - 更新 `_draw_pill` docstring 中 `quad_offsets` 段（`base.py:215-219`）：从「互斥忽略 corner_radii」改为「quad_offsets + corner_radii 可叠加 → 圆角斜四边形；仍互斥 alpha_gradient/edge_blur/bevel」。
  （验收：`.venv/bin/python -m pytest tests/test_text_effects_quad_pill.py tests/test_text_effects_pill_upgrade.py`）
- [3] 改 `core/text_effects/decor.py`：`_pill_band_layer` 已透传 `corner_radii`（`decor.py:265`）与 `quad_offsets`（`decor.py:270`），**无需加新字段**。仅改 docstring（`decor.py:228-230`）：把「传了 quad_offsets 即忽略 corner_radii（互斥）」改为「quad_offsets + corner_radii 可叠加 → 圆角斜四边形；仍互斥 alpha_gradient/edge_blur/bevel」。
- [4] 改 `templates/text_styles/22-navy_banner_white_shadow.json`：给 decor effect 加一行 `corner_radii`（四角一致柔化，如 `"corner_radii": [0.35, 0.35, 0.35, 0.35]`，具体数值以渲染观感微调），保留现有 `quad_offsets` / 深底 `fill` / 白色实心投影。（JSON 可解析：`.venv/bin/python -c "import json;json.load(open('templates/text_styles/22-navy_banner_white_shadow.json'))"`）
- [5] 改 `docs/text_style参数文档.md`：decor/pill 段补一句「`quad_offsets` + `corner_radii` 可叠加，做圆角斜四边形」。
- [6] 扩充 `tests/test_text_effects_quad_pill.py`，新增用例：
  - **圆角生效**：同一 `quad_offsets` style，带 `corner_radii` vs 不带，产物逐像素不同（`ImageChops.difference(...).getbbox() is not None`），且四角处从「有实心像素」变为「透明」。
  - **投影同形倒圆**：投影层在角落处也被切圆（对应尖角位置由实心变透明）。
  - **零漂移**：`quad_offsets` 存在但 `corner_radii` 空/全 0 时，产物与尖角 polygon 逐像素一致。
  - **`_round_polygon` 单测**：半径 0 → 返回坐标等于原 `verts`（守住退化路径）。

## 验收标准
<!-- 只列改动模块（core/text_effects/base.py + decor.py）+ 其直接上游测试，禁止裸全量。新样式能力，与既有基线口径无关。 -->
- `.venv/bin/python -m pytest tests/test_text_effects_quad_pill.py tests/test_text_effects_pill_upgrade.py tests/test_text_effects_handlers.py` 全绿（这三个直接覆盖 `_draw_pill` 与 decor handler）
- `.venv/bin/python -c "import json;json.load(open('templates/text_styles/22-navy_banner_white_shadow.json'))"` 不抛异常
- 离线渲染样式 22 落盘一张预览图，肉眼确认「左高右低斜四边形 + 四角柔化圆角 + 白色实心错位投影同形倒圆」（验收后删临时图）
- 不挂视觉回归 `test_text_visual_regression`、不跑全量 —— 本分支为新样式能力，与既有基线口径无关

## 执行摘要
All steps complete and verified.


执行摘要：把胶囊带的 `quad_offsets`（斜四边形）与 `corner_radii`（圆角）从互斥改为可叠加，做出「圆角斜四边形」。核心是新增 `_round_polygon` 把每个尖角替换成与两条邻边相切的二次贝塞尔弧，本体/白色实心投影/竖直渐变三条路径统一用倒圆后的点序列，投影天然同形倒圆；不传或全 0 时逐像素零漂移。改了 `base.py`（新函数+polygon 分支+docstring）、`decor.py`（docstring/注释）、样式 22 JSON（加 `corner_radii`）、参数文档、测试文件（+5 用例）。验收：三件套 40 passed，JSON 可解析，离线渲染确认圆角在样式 22 管线里切掉 4466 个角落像素、投影同形，临时图已删。
