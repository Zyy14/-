# 设计：斜四边形胶囊带保留圆角（quad_offsets + corner_radii 叠加）

- 日期：2026-07-16
- 涉及模块：`core/text_effects/base.py`、`core/text_effects/decor.py`、`templates/text_styles/22-navy_banner_white_shadow.json`、`docs/text_style参数文档.md`、`tests/test_text_effects_quad_pill.py`
- 前置：plan 126（`decor(shape=pill, mode=band)` 的 `quad_offsets` 四角自由位移）

## 背景 / 问题

样式 22（深底斜横幅）用 `decor(shape=pill, mode=band, quad_offsets=...)` 把胶囊带画成「左高右低」的不规则四边形。plan 126 的实现里，`quad_offsets` 走 `_draw_pill` 的 polygon 分支（`base.py:259`），用 `ImageDraw.polygon` 画直边尖角，并被**特意设计成忽略 `corner_radii`**（当时二者互斥）。

结果：配了 `quad_offsets` 后，圆角丢失，四角变成锐角。用户希望斜四边形也能保留圆角。

**技术难点**：PIL 的 `rounded_rectangle` 只能给轴对齐矩形倒圆，无法处理斜四边形。斜四边形倒圆需要真正的「圆角多边形」几何——把每个尖角顶点换成一段与两条邻边相切的圆弧。

## 目标

- `quad_offsets` 与 `corner_radii` 从「互斥」改为「可叠加」→ 得到**圆角斜四边形**。
- 本体与白色实心错位投影**同形**（投影也跟着倒圆）。
- 每角**独立半径**（复用 `corner_radii=[tl,tr,br,bl]` 语义）。
- 不传 `corner_radii`（或全 0）时**逐像素零漂移**，等价 plan 126 现状。
- 仍与 `alpha_gradient` / `edge_blur` / `bevel` 互斥（这些是矩形/mask 通道能力，polygon 分支不叠加）。

## 方案：圆弧采样的圆角多边形（方案 A）

在 polygon 分支算出四个顶点 `verts` 后，按 `corner_radii` 把每个尖角替换成一段相切圆弧，得到加密后的点序列，再喂给同一个 `ImageDraw.polygon`。本体、投影、渐变 mask 三条路径统一改用这个圆角点序列。

选型理由（对比 QUAD 透视变形 / pieslice 拼合）：最贴合现状、复用现成分支、每角独立半径自然落地；避免透视变形把圆角拉成椭圆、避免 pieslice 拼合的边界情况。

## 具体改动

### [1] `core/text_effects/base.py`：新增 `_round_polygon` 辅助函数

放在 `_draw_pill` 上方（与 `_corner_spec` 等为邻）：

```python
def _round_polygon(verts, radii, samples=8):
    """把尖角多边形每个顶点换成与两条邻边相切的圆弧，返回加密后的点序列。

    verts:  [(x,y) x4]，角序 tl/tr/br/bl（与 corner_radii 一致）。
    radii:  [r0..r3] 每个角的切角距离（像素）；<=0 → 该角保持尖角。
    samples: 每段圆弧采样点数（内部常量，不暴露成 JSON）。
    返回可直接喂给 ImageDraw.polygon 的点列表。
    """
```

算法（对每个顶点 P，前一点 A、后一点 B）：
1. 取切角距离 `r`，clamp 到相邻两条边长（|PA|、|PB|）的一半，防止大半径 + 短边时相邻角互相穿插。
2. `r<=0` → 直接保留尖点 P。
3. 求入边单位向量 `u=(P→A)/|PA|`、出边单位向量 `v=(P→B)/|PB|`；切点 `P1=P+u*r`、`P2=P+v*r`。
4. 在 `P1→P2` 之间用**二次贝塞尔（控制点 = 原尖点 P）**采样 `samples` 个点，近似圆弧。
5. 顺序拼接所有角的点，形成闭合的圆角多边形点序列。

设计取舍：
- 用二次贝塞尔近似圆弧（而非精确圆弧）——横幅视觉足够平滑，无需算圆心/起止角度，代码短、无三角边界坑。
- `samples=8` 为内部常量，不暴露成参数（YAGNI）。
- 半径口径沿用 `corner_radii` 约定：相对胶囊高 `pill_h` 的 frac，`radii[i] = corner_radii[i] * pill_h`，与 `quad_offsets` 的 `_off` 同口径。

### [2] `core/text_effects/base.py`：接入 `_draw_pill` polygon 分支

在现有 `verts` 计算之后、画之前插入圆角化步骤，本体/投影/渐变 mask 全部改用 `poly`：

```python
if corner_radii:
    radii_px = [float(corner_radii[i]) * pill_h if i < len(corner_radii) else 0.0
                for i in range(4)]
    poly = _round_polygon(verts, radii_px)
else:
    poly = verts

# 投影：整体错位复制（改用 poly）
shadow_poly = [(vx + shadow_dx, vy + shadow_dy) for (vx, vy) in poly]
pill_shadow_draw.polygon(shadow_poly, fill=shadow_fill)

pd = ImageDraw.Draw(pill_layer)
if fill_gradient is None:
    pd.polygon(poly, fill=fill_rgba)
else:
    # 竖直渐变 mask：包围盒 + polygon(poly) 裁切（原逻辑 verts→poly）
    ...
return
```

要点：
- 投影跟着倒圆：`poly` 整体加 `(shadow_dx, shadow_dy)`，本体与投影天然同形。
- 渐变 mask（`base.py:281-293`）包围盒与 `polygon(...)` 从 `verts` 换成 `poly`（圆角后包围盒略小，无副作用）。
- **零漂移**：`corner_radii` 空/未传 → `poly = verts`，与 plan 126 现状逐像素一致。
- 更新 `_draw_pill` docstring 中 `quad_offsets` 段（`base.py:215-219`）：从「互斥忽略 corner_radii」改为「quad_offsets + corner_radii 可叠加 → 圆角斜四边形；仍互斥 alpha_gradient/edge_blur/bevel」。

### [3] `core/text_effects/decor.py`：docstring

`_pill_band_layer` 已透传 `corner_radii`（`decor.py:265`）与 `quad_offsets`（`decor.py:270`），**无需加新字段**。仅改 docstring（`decor.py:228-230`）：把「传了 quad_offsets 即忽略 corner_radii（互斥）」改为「quad_offsets + corner_radii 可叠加 → 圆角斜四边形；仍互斥 alpha_gradient/edge_blur/bevel」。

### [4] `templates/text_styles/22-navy_banner_white_shadow.json`

给 decor effect 加一行 `corner_radii`，四角一致柔化，如 `"corner_radii": [0.35, 0.35, 0.35, 0.35]`，具体数值以渲染观感微调。保留现有 `quad_offsets` / 深底 `fill` / 白色实心投影。

### [5] `docs/text_style参数文档.md`

decor/pill 段补一句：`quad_offsets` + `corner_radii` 可叠加，做圆角斜四边形。

## 测试与验收

遵循项目测试范围约定：只跑改动模块 + 直接上游测试，禁止裸全量。

扩充 `tests/test_text_effects_quad_pill.py`，新增用例：
1. **圆角生效**：同一 `quad_offsets` style，带 `corner_radii` vs 不带，产物逐像素不同（`ImageChops.difference(...).getbbox() is not None`），且四角处从「有实心像素」变为「透明」。
2. **投影同形倒圆**：投影层在角落处也被切圆（对应尖角位置由实心变透明）。
3. **零漂移**：`quad_offsets` 存在但 `corner_radii` 空/全 0 时，产物与尖角 polygon 逐像素一致。
4. **`_round_polygon` 单测**：半径 0 → 返回坐标等于原 `verts`（守住退化路径）。

验收命令：
```
.venv/bin/python -m pytest tests/test_text_effects_quad_pill.py \
  tests/test_text_effects_pill_upgrade.py tests/test_text_effects_handlers.py
```
JSON 可解析：
```
.venv/bin/python -c "import json;json.load(open('templates/text_styles/22-navy_banner_white_shadow.json'))"
```
肉眼验收：离线渲染样式 22 落盘预览图，确认「左高右低斜四边形 + 四角柔化圆角 + 白色实心错位投影同形倒圆」，验收后删临时图。

不挂视觉回归、不跑全量（新样式能力，与既有基线口径无关）。
