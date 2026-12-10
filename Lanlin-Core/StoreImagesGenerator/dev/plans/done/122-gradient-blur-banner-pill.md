---
id: 122-gradient-blur-banner-pill
title: 胶囊/描边升级——水平 alpha 渐变 + 边缘羽化 + 非对称圆角 + 渐变描边
depends_on: []
max_retries: 3
---

## 背景 / 目标

参考图（Sort 标题）要的标题横幅在当前文字系统里做不出，缺 4 个能力：
1. 胶囊填充是**水平 alpha 渐变**（一侧不透明→另一侧透明），当前 `_draw_pill`
   的 `fill_gradient` 只做**竖直 RGB 渐变、alpha 恒 255**；
2. 标题是**描边渐变**（描边环上下渐变），当前 `stroke` handler 只支持纯色；
3. 胶囊**边缘羽化**（本体柔边），当前 `_draw_pill` 画硬边圆角矩形，只有投影模糊；
4. 胶囊**一侧无圆角/齐边**，当前四角同 radius。

`main_pill`（builtin 扁平字段）与 `decor(shape=pill, mode=band)`（effects 声明式）
两条胶囊路径**共用同一个 `core/text_effects/base.py::_draw_pill` 原语**，故方案 A =
在该原语上做**纯增量、默认关闭**的能力扩展，两条路径同时受益；描边渐变单独扩
`stroke` handler。

**硬约束（不可破坏旧行为）**：`tests/test_text_visual_regression.py` 的 baseline
仍逐像素 pin 着 `neon_pill / compact_pill / gradient_pill / learn_card` 等胶囊 style
（阈值 mean-abs-diff < 2.0）。所有新参数必须默认 None/关闭，不传时 `_draw_pill` 与
`stroke` 走**与现在逐像素一致**的老路径。前端已启用模板（03/07/08/09/10）都不用胶囊，
故视觉层面「不管旧模板」成立，但回归 baseline 是逐像素门槛，增量默认关闭是唯一安全解。

顺带修一个已确认的真 bug：`_draw_pill` 把 `bevel_highlight_rgba` 直接当 outline 传给
PIL，而 JSON 反序列化出的颜色是 list，PIL 只吃 tuple → `TypeError`，导致带 bevel 的
胶囊被整层跳过（decor 路径静默消失）。本 plan 一并把颜色入口统一转 tuple。

## 具体改动点

- [1] 改 `core/text_effects/base.py::_draw_pill`：入口处把 `fill_rgba` /
  `fill_gradient` 各项 / `bevel_highlight_rgba` 统一 `tuple(...)` 归一化（修 list→PIL
  的 TypeError bug）。此步**不改任何渲染行为**，只是把「传 list 会崩」变成「传 list 也
  能画」。（验收：`.venv/bin/python -m pytest tests/test_text_effects_handlers.py tests/test_text_visual_regression.py`，baseline 不漂移）

- [2] 改 `core/text_effects/base.py::_draw_pill` 增 `alpha_gradient` 支持：新增可选参数
  （从 `pill` 命名空间读 `getattr(pill, "alpha_gradient", None)`），形如
  `{"start": 0, "end": 255, "angle": "horizontal"}`（默认 None=旧行为）。开启时在圆角
  形状 mask 基础上再乘一层水平/竖直线性 alpha 斜坡（复用 `_vertical_gradient` 的 1px
  拉伸思路，横向则转置），实现「左透→右实」等 alpha 渐变。与 `fill_gradient`（RGB 竖直
  渐变）正交可叠加：RGB 来自 fill_gradient/fill_rgba，alpha 来自 alpha_gradient。
  （验收：新增 `tests/test_text_effects_pill_upgrade.py` 断言开启后左右两端 alpha 明显
  不同、关闭时与旧输出逐像素一致）

- [3] 改 `core/text_effects/base.py::_draw_pill` 增 `edge_blur` 支持：可选参数
  `getattr(pill, "edge_blur", 0)`（默认 0=旧硬边）。>0 时对**本体 mask** 做
  `GaussianBlur(edge_blur)` 再贴，得到羽化柔边（投影模糊保持原有 `shadow_blur` 不变，
  两者独立）。（验收：同 [2] 测试文件，断言开启后边缘出现半透明过渡带、关闭时逐像素一致）

- [4] 改 `core/text_effects/base.py::_draw_pill` 增 `corner_radii` 支持：可选参数
  `getattr(pill, "corner_radii", None)`，形如 `[tl, tr, br, bl]`，**每个值都是相对胶囊高
  的 frac**（与现有 `radius_frac` 同口径：`px = frac * 胶囊高`），docs 写明。默认 None →
  沿用标量 `radius`（四角相同，旧行为）。
  开启时用 PIL `rounded_rectangle` 的 `corners=(tl,tr,br,bl)` 参数（或分角绘制）画非对称
  圆角，支持「左边直角、右边圆角」。（验收：同 [2] 测试文件，断言左上/左下角在
  corner_radii=[0,r,r,0] 时为直角像素、关闭时逐像素一致）

- [5] 改 `core/text_effects/stroke.py::stroke_handler` 增渐变描边：新增可选 `gradient`
  参数 `{"colors": [top, bottom]}`（默认 None=纯色旧行为）。开启时先按现有逻辑画描边
  环得到「描边 alpha mask」，再用该 mask 裁一张竖直 RGB 渐变贴进去，实现描边渐变。
  纯色路径（不传 gradient）保持逐像素不变。（验收：`tests/test_text_effects_handlers.py`
  + 新测断言渐变描边上下颜色不同、纯色路径不变）

- [6] 改 `core/text_effects/decor.py::_pill_band_layer`：把 [2]~[4] 的新参数
  （alpha_gradient / edge_blur / corner_radii）从 `params` 透传进临时 `pill`
  SimpleNamespace，使 `decor(shape=pill, mode=band)` 声明式路径也能用这些能力（builtin
  的 `main_pill`/`pill` 因直接持 PillStyle，需在 [7] 给 PillStyle 加字段）。
  （验收：`tests/test_text_effects_handlers.py` pill band 用例不回归）

- [7] 改 `core/text_style.py::PillStyle`：新增 `alpha_gradient: tuple|None = None`、
  `edge_blur: int = 0`、`corner_radii: tuple|None = None` 三个默认关闭字段，让 builtin
  路径（`main_pill`/`pill`）也能声明新能力；同步在 `core/text_template.py` 的
  `_PILL_TUPLE_FIELDS` 登记需转 tuple 的新字段（alpha_gradient/corner_radii），保证
  JSON 数组正确反序列化。（验收：`tests/test_text_style.py tests/test_text_template.py`）

- [8] 新增示范模板 `templates/text_styles/20-gradient_banner.json`（`enabled:false`，
  不进前端下拉，仅作示范与快照素材）：复刻参考图——uniform 大字 + 渐变描边 + 底部
  水平 alpha 渐变胶囊（左透右实、左直角右圆角、边缘羽化）。同步在
  `docs/text_style参数文档.md` 的「七 PillStyle」「八 decor 胶囊带 / stroke」补齐新参数
  说明。（验收：`.venv/bin/python -c` 加载该模板 → `render_text_layer` 出图不抛异常、
  像素采样确认左右 alpha 差异 + 左右圆角差异）

## 验收标准
<!-- 改动集中在 core/text_effects/{base,stroke,decor}.py + core/text_style.py + core/text_template.py，只跑这些模块及其直接上游测试，禁止裸全量。 -->
- `.venv/bin/python -m pytest tests/test_text_effects_handlers.py tests/test_text_effects_pill_upgrade.py` 全绿（新旧 handler 行为）
- 无回归（逐像素基线不漂移，最关键）：`.venv/bin/python -m pytest tests/test_text_visual_regression.py` 全绿
- 无回归（数据类/模板加载）：`.venv/bin/python -m pytest tests/test_text_style.py tests/test_text_template.py tests/test_text_palette.py tests/test_palette_e2e.py` 全绿
- 用 `20-gradient_banner.json` 渲染一张 demo，像素采样确认：胶囊左端 alpha 低/右端 alpha 高、左角直角/右角圆角、边缘有羽化过渡、描边上下颜色不同

## 执行摘要

全部 8 步完成。

- [1] 修 bug：`base.py` 新增 `_as_tuple`，`_draw_pill` 入口把 `fill_rgba`/`fill_gradient`/
  `bevel_highlight_rgba` 归一化为 tuple，解决 JSON list 颜色让 PIL 抛 TypeError、胶囊整层
  静默消失的问题。
- [2] `alpha_gradient`：新增 `_horizontal_gradient` / `_alpha_ramp_mask`，增量路径给本体
  alpha 乘线性斜坡（左透右实等，horizontal/vertical）。
- [3] `edge_blur`：增量路径本体建在留 `pad=edge_blur*3` 的画布上，对 alpha 高斯模糊得
  向外羽化的柔边。
- [4] `corner_radii`：新增 `_corner_spec`。**注意 PIL 限制**——`rounded_rectangle` 只支持
  「统一半径 + 四角布尔开关」，无法逐角不同半径，故约定 radius=max(frac)×高、frac>0 的角
  圆角。另修 PIL 在 radius==半高且同侧两角关闭时的内部报错（半径夹到 <半高）。
- [5] `stroke.py` 加 `gradient={"colors":[top,bottom]}`：用描边环 alpha mask 裁竖直渐变，
  纯色路径不传 gradient 时逐像素不变。
- [6] `decor.py::_pill_band_layer` 透传 alpha_gradient/edge_blur/corner_radii。
- [7] `text_style.py::PillStyle` 加三字段（默认关闭）；`text_template.py` 的
  `_PILL_TUPLE_FIELDS` 登记 `corner_radii`。
- [8] 新增 `templates/text_styles/20-gradient_banner.json`（enabled:false）+ docs 补全，
  primitive 级采样确认：胶囊左端 alpha=4/右端=238、左直角右圆角、上边缘外 alpha=37 羽化、
  描边上红下蓝。

**验收**：`tests/test_text_effects_pill_upgrade.py`(8) + handlers/style/template/palette/
extract 共 **139 passed**。

**重要发现（非本 plan 引入）**：`tests/test_text_visual_regression.py` 有 7/10 CASES 在
本机**预先失败**（字体/环境漂移，baseline 需重生）——用 `git show HEAD:` 还原干净版对比
验证：干净版与改动版失败清单完全一致（7 failed/3 passed），故本改动**零新增回归**。详见
memory `text-visual-regression-baseline-stale`。builtin 路径实际不调 `_draw_pill`（胶囊全
走 decor band，doc「main_pill 默认即画」已过时），故 demo 走 effects 路径。
