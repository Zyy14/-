# TextStyle 文字样式参数文档

`TextStyle`（`core/text_style.py`）描述「文字长什么样」：字号、描边、阴影、渐变、胶囊、强调分段、声明式效果等。外置 JSON 模板（`templates/text_styles/*.json`）只需写偏离默认的字段，其余由默认值兜底。

所有尺寸都是**相对系数**（`*_frac`），由渲染层按画布宽 `W` 或字号换算成像素，保证同一套样式在不同画布尺寸上视觉一致。

## 一、渲染路径的关键分叉

`TextStyle` 有两条渲染路径，由 `effects` 字段是否为空决定（见 `core/text_effects/__init__.py`）：

- **`effects` 为空（默认）→ builtin 路径**：用下面「二～六」的扁平字段（`main_*` / `sub_*` / `pill` / `main_pill` 等）逐像素复刻旧渲染。**现有全部 JSON 模板都走这条路。**
- **`effects` 非空 → handler 管线**：忽略大部分扁平填充字段，改由「八」的声明式效果列表逐个 handler 渲染。

> 注意：写了 `effects` 就会切换路径，builtin 的扁平填充/描边字段不再生效（但排版相关的 `*_size_frac` / `emphasis_*` / `side_margin_frac` 等几何字段仍由 `Geometry` 消费）。要么全用扁平字段，要么全用 `effects`。

### 路径 vs 胶囊：别混成三条线

两条路径是**互斥二选一**；胶囊（pill）**不是第三条路径**，它是一个「画圆角矩形底块」的绘制原语（`base._draw_pill`），被两条路径**分别调用**：

```
render_text_layer(style, ...)
        │  按 style.effects 是否为空分叉（互斥，只走一条）
        ├─ effects 为空 ──→ 【builtin 路径】_render_builtin_default()
        │                     固定套路：强调段字形 + 普通段白字+阴影
        │                     （重构后 builtin 自身已不画胶囊，见 __init__.py 注释）
        │
        └─ effects 非空 ─→ 【effects 路径】遍历 handler → 按 z 合成
                              handler：fill / stroke / glow / decor / long_shadow / shadow
                              胶囊在这条线靠 {type:"decor", shape:"pill", mode:"band"} 触发
                                            │
                          两条路径都可能调用 ▼
                          ┌─────────────────────────────┐
                          │ base._draw_pill()  圆角底块原语 │  ← 不是路径，是零件
                          └─────────────────────────────┘
```

| 名称 | 是什么 | 层级 |
|---|---|---|
| builtin 路径 | 一整套固定渲染流程 | 渲染路径（与 effects 二选一） |
| effects 路径 | 声明式 handler 管线 | 渲染路径（与 builtin 二选一） |
| 胶囊 pill | 画圆角底块的函数/原语 | 被路径调用的零件，**不是路径** |

### 「阴影」有三处，别名撞车

「阴影」这个词在三个位置各有一套参数，互相独立、互不复用，最容易绕晕：

| 阴影 | 归属 | 参数 | 投影对象 |
|---|---|---|---|
| 文字阴影（builtin） | builtin 路径 | `TextStyle.shadow_offsets` / `shadow_alpha` / `shadow_blur` / `shadow_rgb`（见「六」） | 文字字形 |
| 文字阴影（effects） | effects 路径 | `{type:"shadow", offset, blur, color, stroke_width_frac}`（见「八」） | 文字字形 |
| 胶囊投影 | 胶囊原语 | `PillStyle.shadow_blur` / `shadow_alpha`；decor band 的 `shadow_alpha`（见「七」/「八」） | 圆角底块本身 |

要点：
- **同一张图里文字阴影只会有一套**——走 builtin 就是第一行、走 effects 就是第二行，取决于路径。effects 模板里写 `TextStyle.shadow_*` 不生效，得用 `type:"shadow"`。
- **胶囊投影和文字阴影是两码事**，可同时存在（底块一层投影 + 文字一层投影）。
- 关胶囊投影必须显式 `shadow_alpha:0`（不写回落默认，照样出投影）。
- 另有 `long_shadow`（沿方向叠加的扁平长影带）是第四种、专属 effects 路径，与上面三者又不同。
- effects 路径的四个 handler（`fill`/`stroke`/`glow`/`shadow`）现可用 `which:"sub"` 渲染副标题（默认 `"main"` 只画强调段），从而在 effects 模板里给副标题也声明填充/描边/发光/投影，不再丢失。

## 二、字体与排版几何

| 字段 | 类型 | 默认值 | 说明 |
|---|---|---|---|
| `font_id` | str \| null | `null` | 仓库字体注册表 id（`assets/fonts/` 下文件名去扩展名，如 `Smiley.ttf` → `"Smiley"`）。命中时优先于 `font_candidates`；未命中记 warning 后降级。 |
| `font_candidates` | tuple[str] | 三个系统 Arial Rounded / SF Rounded 路径 | 字体绝对路径候选链，逐级降级到系统默认。`font_id` 落空时用它。 |
| `main_size_frac` | float | `0.115` | 强调段（大字）字号相对画布宽 `W`。 |
| `sub_size_frac` | float | `0.052` | 普通段（副标题）字号相对 `W`。 |
| `min_main` | int | `36` | 强调段字号像素下限。 |
| `min_sub` | int | `18` | 普通段字号像素下限。 |
| `line_gap_frac` | float | `0.25` | 行间距系数，相对**副标题字号** `sub_size`。见下方「行间距怎么算」。 |
| `side_margin_frac` | float | `0.12` | 文本可用宽 = `W * (1 - side_margin_frac)`，超宽自动换行。 |

> **行间距怎么算**：渲染层把整句拍平成若干行（强调段在前、普通段在后），逐行堆叠，每行之间留 `line_gap` 像素：
> ```
> sub_size = max(min_sub, W * sub_size_frac)   # 副标题字号
> line_gap = sub_size * line_gap_frac          # 行间距（像素）
> ```
> 例：`W=1024`、`sub_size_frac=0.10`、`line_gap_frac=0.25` → `sub_size≈102`、`line_gap≈25px`。
>
> 两点须知：
> - **`line_gap` 锚定 `sub_size`**：改 `sub_size_frac`（副标题字号）会连带改变间距，即使 `line_gap_frac` 不动。想精确控间距，调 `line_gap_frac`。
> - **主副共用同一间距**：「主标题↔副标题」的间距与「副标题各行之间」的间距是同一个 `line_gap`，渲染层不区分，无法只调其一。若需单独控制主副留白，得在内核新增参数。
> - 特例：`emphasis_mode` 为 `uniform`/`none`（无强调段、整句等大）时，`line_gap` 改按强调段字号 `main_size` 重算（无副标题字号可锚）。

## 三、强调分段（替代已废弃的 title_mode）

| 字段 | 类型 | 默认值 | 说明 |
|---|---|---|---|
| `emphasis_mode` | str | `"first_n"` | 哪几段被放大强调。<br>• `"first_n"`：前 `emphasis_n` 个词放大、其余普通字号（`emphasis_n=1` 等价旧 `first_word`）<br>• `"first_word"`：等价 `first_n` + `n=1`<br>• `"uniform"` / `"none"`：全句等大、按可用宽换行（等价旧 `block`，无强调词） |
| `emphasis_n` | int | `1` | `first_n` 模式下放大的词数。 |

> 旧字段 `title_mode` 已废弃（plan 18 删除）。仍写它的模板不报错，但走「未知字段跳过 + warning」分支被忽略，建议改写为 `emphasis_mode`。

## 四、主标题（强调段）外观

| 字段 | 类型 | 默认值 | 说明 |
|---|---|---|---|
| `main_stroke_frac` | float | `0.03` | 强调段描边宽相对 `main_size`。 |
| `main_stroke_rgba` | tuple(R,G,B,A) | `(255,255,255,255)` | 强调段描边色。 |
| `main_fill_gradient` | [top_rgb, bottom_rgb] \| null | `null` | 竖直渐变填充（顶→底），用字形当 mask 裁出。`null`=用 `accent_rgb` 纯色。纯色想覆盖主题色时可写成两端相同的 RGB（如 `[[20,20,20],[20,20,20]]`）。 |
| `main_glow_rgba` | tuple(R,G,B,A) \| null | `null` | 主标题彩色外发光色。`null`=无发光。 |
| `main_glow_blur` | int | `0` | 外发光高斯模糊半径（像素）。`main_glow_rgba` 为 null 或此值 ≤ 0 时无发光。 |
| `main_pill` | PillStyle \| null | `null` | 强调段底卡圆角胶囊（文字画在其上）。`null`=无底卡。见「七」。 |

## 五、副标题（普通段）外观

| 字段 | 类型 | 默认值 | 说明 |
|---|---|---|---|
| `sub_color_rgb` | tuple(R,G,B) \| null | `null` | 普通段文字色。`null`=按 `accent_rgb` 经 `readable_on_white` 自动派生（白底可读的压暗版）；tuple=预设固定覆盖（不跟随主题）。 |
| `sub_stroke_rgba` | tuple(R,G,B,A) \| null | `null` | 普通段描边色。`null` 或 `sub_stroke_frac=0` 时无描边。 |
| `sub_stroke_frac` | float | `0.0` | 普通段描边宽相对 `sub_size`。 |
| `pill` | PillStyle | `PillStyle()`（默认 `enabled=false`） | 普通段（副标题）横条胶囊。默认不画，需要时设 `enabled=true`。见「七」。 |

## 六、整体效果

| 字段 | 类型 | 默认值 | 说明 |
|---|---|---|---|
| `shadow_offsets` | tuple[(dx,dy)] | `((-1,-1),(1,-1),(-1,1),(1,1),(0,2))` | 文字阴影的偏移点集（多点叠出柔边）。 |
| `shadow_alpha` | int | `160` | 阴影黑色透明度。 |
| `shadow_blur` | int | `5` | 阴影高斯模糊半径。 |
| `italic_shear` | float | `0.0` | 伪斜体水平错切系数（无内置斜体字形也生效）。正值顶部右倾，典型 `0.2~0.3`（约 11°~17°）。作用于文字层及其阴影/发光。**effects 路径同样生效**：合成完整张文字图后错切（错切在整块旋转之前，pivot 口径与 builtin 一致）。 |
| `block_rotate_deg` | float | `0.0` | 整块旋转角（度）。正值=逆时针=整块向左倾。绕文字块中心旋转，画布尺寸不变；文字/底块/阴影/发光一起转。与 `italic_shear` 正交可叠加。effects 路径下顺序为「合成 → `italic_shear` 错切 → `block_rotate_deg` 旋转」。 |

## 七、PillStyle（胶囊数据类）

供 `pill`（副标题横条）/ `main_pill`（主标题底卡）复用。

| 字段 | 类型 | 默认值 | 说明 |
|---|---|---|---|
| `enabled` | bool | `false` | 是否启用本胶囊。**默认不画**——胶囊是样式自声明的装饰。`pill` 需要显式 `true`；`main_pill` 只要不为 null 默认即画（但仍读 `enabled`，写 `false` 可关）。 |
| `fill_rgba` | tuple(R,G,B,A) | `(255,255,255,235)` | 纯色填充（`fill_gradient` 为 null 时用）。 |
| `fill_gradient` | [c0_rgba, c1_rgba] \| null | `null` | 线性渐变填充，用圆角矩形/多边形当 mask 裁出。`null`=用 `fill_rgba` 纯色。方向由 `fill_gradient_angle` 决定（默认竖直，`c0`=顶、`c1`=底）。 |
| `fill_gradient_angle` | `"vertical"` \| `"horizontal"` | `"vertical"` | `fill_gradient` 的 RGB 渐变方向：`vertical`=顶→底（`c0`→`c1`，旧行为零漂移）/ `horizontal`=左→右（`c0`→`c1`）。仅 `fill_gradient` 非空时生效；与 `alpha_gradient` 的 `angle`（控透明度斜坡）正交。三条渲染路径（polygon / rounded_rect / 增量本体）都遵从。 |
| `bevel_highlight_rgba` | tuple(R,G,B,A) \| null | `null` | 立体高光：沿圆角顶部内侧描一圈浅色，模拟 3D bevel 受光边。`null`=无高光。 |
| `radius_frac` | float | `0.5` | 圆角半径相对胶囊高（`0.5`=全圆角）。 |
| `pad_x_frac` | float | `0.55` | 水平内边距相对字号/行高。 |
| `pad_y_frac` | float | `0.34` | 垂直内边距相对字号/行高。 |
| `shadow_blur` | int | `12` | 胶囊投影高斯模糊半径。 |
| `shadow_alpha` | int | `70` | 胶囊投影黑色透明度。 |
| `alpha_gradient` | dict \| null | `null` | 本体线性 **alpha 渐变**（与 `fill_gradient` 的 RGB 竖直渐变正交可叠加）。`{"start":0,"end":255,"angle":"horizontal"}`：`start`/`end` 为两端 alpha（0=透明、255=不透明），`angle`=`"horizontal"`（默认，左→右）/`"vertical"`（上→下）。`null`=不透明恒定（旧行为）。 |
| `edge_blur` | int | `0` | 本体**边缘羽化**：>0 时对本体 mask 做高斯模糊出柔边（与 `shadow_blur` 独立，后者只管投影）。`0`=硬边（旧行为）。<br>实现上羽化会向外扩到 `pad=edge_blur*3` 的留边区，**该留边区的 RGB 必须铺满本体色**（渐变按全宽生成、上下 pad 用端点色补满），否则高斯模糊会把留边的黑色糊出半透明**灰黑影**（表现为胶囊右侧/下方一圈黑边）。此坑已在 `_draw_pill` 修好。 |
| `corner_radii` | [tl,tr,br,bl] \| null | `null` | **非对称圆角**：四元组每值为相对胶囊高的 frac，某角 frac>0 则圆角、≤0 则直角（如 `[0,0.5,0.5,0]`=左直角右圆角）。`null`=四角同 `radius_frac`（旧行为）。<br>⚠️ 限制：底层 PIL 只支持「统一半径 + 四角开关」，**所有圆角共用同一半径**（取四值中最大者×胶囊高），无法逐角给不同半径。 |

## 八、effects 声明式效果列表

`effects` 是数组，每项形如 `{"type": "...", ...params}`，由 `core/text_effects/` 下注册的 handler 渲染。已注册 type：`fill` / `stroke` / `glow` / `decor` / `long_shadow` / `shadow`。

> 新增 handler 需在 **两处**登记才会被识别：`text_overlay.py` 顶部的 `from core.text_effects import <mod>  # noqa: F401`（触发 `@register`），以及 `core/text_template.py` 的 `_FALLBACK_EFFECT_TYPES`（循环 import 期的兜底镜像）。

**容错约定**：单个 effect 非 dict / 缺 type / 未知 type → 丢弃该 effect + warning，模板其余部分照常；非法 JSON / 缺 id → 跳过整个模板。

**z 序**（控制叠放层级，越大越靠上，各 effect 都可用 `z` 覆盖默认）：`Z_BG_DECOR=-30`（背景装饰）< `Z_GLOW=-10`（外发光）< `Z_SHADOW=-5`（阴影）< `Z_STROKE=10`（描边）< `Z_FILL=20`（填充）< `Z_FG_DECOR=30`（前景贴花）。

**颜色语义值**（任何 effect 的颜色参数都支持，渲染期由 `Palette` 解析）：

- `"accent"` → 当前页强调色 `accent_rgb`
- `"readable_on_white"` → `accent_rgb` 压暗到白底可读
- `[r, g, b]` 或 `[r, g, b, a]` → 直接取值（带第 4 位 alpha）
- `"palette.*"` → 引用**本页选中配色**（背景感知智能配色，见第八节末「配色语义键」）
- 其余字符串 → 回落 `accent_rgb`

**配色语义键 `palette.*`**：让 effects 模板跟随本页背景 + 主题选出的具名配色组
（`assets/text_palettes.json` 的 coral_pop / teal_fresh … 一整套），无需在模板里写死 RGB：

| 语义键 | 取自选中配色 | 说明 |
|---|---|---|
| `palette.main_fill_top` | `main_fill_gradient[0]` | 主标题渐变顶色（RGB） |
| `palette.main_fill_bottom` | `main_fill_gradient[1]` | 主标题渐变底色（RGB） |
| `palette.main_stroke` | `main_stroke_rgba` | 主标题描边色（RGBA，保留 alpha 供 stroke/shadow 用） |
| `palette.sub_color` | `sub_color_rgb` | 副标题文字色（RGB） |
| `palette.sub_stroke` | `sub_stroke_rgba` | 副标题描边色（RGBA） |
| `palette.shadow` | `shadow_rgb` | 投影色（RGB） |
| `palette.banner_fill` | `banner_fill_rgba` | 横幅（decor 胶囊带）底色（RGBA）。从本套鲜亮主色压暗到白字可读派生（「深底横幅 + 白字」口径），或在 `text_palettes.json` 的 `main.banner` 显式覆盖。供 decor band 的 `fill` 引用 |

触发规则（零漂移约束）：**仅当模板的 effects 里出现 `palette.*` 引用**，`orchestrator._apply_text_palette`
才会走「背景主色 + mood → 选一套配色库」并把 overrides 通过渲染入参 `text_palette=` 注入；
模板不写 `palette.*` 时零选色、零额外 LLM 调用、逐像素零漂移。选中配色沿背景缓存键复用并落
meta 持久化，故 recompose「纯 PIL 零 AI」约束仍成立（只复用 meta 已存配色，绝不重新采样/调 LLM）。
未选色（无背景 / recompose 老快照无配色）时 `palette.*` 回落 `accent_rgb`，不抛异常。

### type: `fill` — 字形内部填充（强调段）

| 参数 | 默认 | 说明 |
|---|---|---|
| `kind` | `"solid"` | `solid`=纯色 / `gradient`=竖直渐变 / `texture`=纹理图填充 |
| `color` | `"accent"` | 纯色填充色（`solid` / 渐变回落用） |
| `colors` | — | `[top, bottom]`（`gradient` 用，按字形 bbox 高展开） |
| `texture` / `name` | — | 纹理图（`assets/decorations/<name>.png` 或显式路径），缺失记 warning 回落纯色 |
| `which` | `"main"` | 渲染哪一段：`main`=强调段（`emphasis_mask`）/ `sub`=普通段副标题（`normal_mask`）/ `all`=全部（`text_mask`）。默认只画强调段（逐像素同旧行为） |
| `z` | `20` | 叠放档位 |

### type: `stroke` — 字形描边环（强调段，内部透明）

| 参数 | 默认 | 说明 |
|---|---|---|
| `color` | `[255,255,255,255]` | 纯色描边色（语义值，可带 alpha；不传 `gradient` 时用） |
| `gradient` | — | **渐变描边**：`{"colors":[top,bottom]}` 竖直渐变（上→下），用描边环 alpha 当 mask 裁渐变贴入。不传=走 `color` 纯色（旧行为，逐像素不变） |
| `width_frac` | `0.03` | 描边宽相对该词字号 |
| `which` | `"main"` | 渲染哪一段：`main`=强调段 / `sub`=普通段副标题 / `all`=全部词。默认只描强调段（逐像素同旧行为） |
| `z` | `Z_STROKE=10` | 叠放档位 |

### type: `glow` — 字形外发光（强调段）

| 参数 | 默认 | 说明 |
|---|---|---|
| `color` | `"accent"` | 发光色（可带 alpha） |
| `blur` | `0` | 高斯模糊半径，**≤ 0 不产层** |
| `stroke_width_frac` | `0.03` | 构建发光 mask 时的描边宽相对字号 |
| `which` | `"main"` | 渲染哪一段：`main`=强调段 / `sub`=普通段副标题 / `all`=全部词。默认只给强调段发光（逐像素同旧行为） |
| `z` | `Z_GLOW=-10` | 叠放档位 |

### type: `long_shadow` — 扁平长投影（强调段）

| 参数 | 默认 | 说明 |
|---|---|---|
| `color` | `[0,0,0,120]` | 影色（可带 alpha） |
| `length` | `0` | 投影长度（像素步数），**≤ 0 不产层** |
| `angle_deg` | `45.0` | 方向角（0=向右，90=向下） |
| `z` | `Z_SHADOW-1=-6` | 叠放档位 |

### type: `shadow` — 普通投影 / drop shadow（强调段）

字形本身的偏移柔边投影：字形（可含描边环）实心 mask → 按 `offset` 偏移 → 高斯 `blur` 柔化 → 染 `color`，垫在描边/填充之下。与 `long_shadow`（沿方向多次叠加的扁平长影带）、`glow`（对称零偏移的外发光光晕）、以及胶囊自身的 `shadow_alpha`（整块圆角矩形投影）都不同——这是「文字轮廓」的柔边投影。

| 参数 | 默认 | 说明 |
|---|---|---|
| `color` | `[0,0,0,160]` | 影色（可带第 4 位 alpha） |
| `offset` | `[0,6]` | 投影偏移 `[dx,dy]`（像素，正=右/下） |
| `blur` | `6` | 高斯模糊半径，`0`=硬边偏移影 |
| `stroke_width_frac` | `0.0` | 构建 mask 时的描边宽相对字号；`0`=只取字形本体，>0 让投影把描边环一起包进去（与同模板 `stroke.width_frac` 对齐可得整体外扩影） |
| `which` | `"main"` | 渲染哪一段：`main`=强调段 / `sub`=普通段副标题 / `all`=全部词。默认只给强调段投影（逐像素同旧行为） |
| `z` | `Z_SHADOW=-5` | 叠放档位 |

无强调段字形（`word_draws` 里没有 `emphasis` 词）时返回空层。`uniform` 强调模式下所有词都算强调段，故投影覆盖全部文字。

### type: `decor` — 装饰图案 / 贴花

公共定位：`anchor`（锚点，默认 `block.bottom`）→ `offset_frac=[dx,dy]`（相对 W 平移）→ 以锚点为中心摆放。可用锚点：`block.*` / `main.*` / `sub.*` 的九宫格（`top_left`/`top`/`top_right`/`left`/`center`/`right`/`bottom_left`/`bottom`/`bottom_right`）+ `glyph.first` / `glyph.last`。

| 参数 | 默认 | 说明 |
|---|---|---|
| `source` | `"shape"` | `shape`=程序化几何 / `asset`=PNG 素材 |
| `shape` | `"circle"` | `circle`/`block`/`pill`/`underline`/`ribbon`（自带简版）；`star`/`heart`/`note`（优先借 image_utils 精致版，借不到降级）。`source=shape` 时用 |
| `name` / `asset` | — | 素材名（`assets/decorations/<name>.png` 或显式路径），`source=asset` 时用，缺失跳过 |
| `tint` | — | `source=asset` 时为真则把素材 alpha 当 mask 染成 `color`，否则原样直贴 |
| `color` | `"accent"` | 形状/染色颜色 |
| `alpha` | `255` | 形状不透明度 |
| `size_frac` | `0.15` | 标量=正方形；`[w_frac, h_frac]`=分别指定（相对 W） |
| `anchor` | `"block.bottom"` | 定位锚点 |
| `offset_frac` | `[0,0]` | 相对 W 的平移 |
| `z` | `Z_BG_DECOR=-30` | 叠放档位（默认压字下，调成 `30` 盖字上） |

**特例：胶囊带** `{"type":"decor","source":"shape","shape":"pill","mode":"band"}` — 把文字行包进圆角胶囊带（替代 builtin 的 pill）。额外参数：`which`（`normal` 默认 / `emphasis` / `all`，兼容旧名 `sub`→`normal`、`main`→`emphasis`）、`fill`（默认 `[255,255,255,235]`）、`pad_x_frac`（左右内边距，默认 `0.30`）、`pad_y_frac`（上下内边距，默认 `0.34`）、`pad_left_frac` / `pad_right_frac` / `pad_top_frac` / `pad_bottom_frac`（单方向内边距，各自缺省回落到 `pad_x_frac` / `pad_y_frac`，用于上下或左右需要不对称留白的场景，不传即旧行为）、`radius_frac`（默认 `0.5`）、`shadow_blur`（默认 `12`）、`shadow_alpha`（默认 `70`）、`fill_gradient`、`fill_gradient_angle`（`vertical` 默认 / `horizontal`，控 `fill_gradient` 渐变方向）、`bevel_highlight_rgba`、`optical_v_center`（**垂直居中修正，默认 `"stable"` 开启**，详见下段）以及增量能力 `alpha_gradient` / `edge_blur` / `corner_radii`（语义同「七 PillStyle」，从 params 透传给 `_draw_pill`），和 `quad_offsets`（仅 decor band 可用，非 PillStyle 字段，详见下段）。<br>四个方向的 pad 都以「相对行高的倍数」为单位：胶囊总宽 = 文字行宽 + (左+右) pad，胶囊总高 = 行高 × (1 + 上 + 下) pad。<br>⚠️ **想彻底去掉胶囊投影，必须显式写 `"shadow_alpha": 0`**——`shadow_blur`/`shadow_alpha` 有代码默认值（`12`/`70`），JSON 里**不写这两个键会回落到默认值照样出投影**，删键并不等于关阴影。

`optical_v_center`（**垂直居中修正，默认 `"stable"` 开启**）：解决「文字在胶囊里上下不居中」。<br>**根因**：PIL 以字体 ascent 线为基准落字，旧逻辑把胶囊上下沿锚在「名义格子 `[y, y+lh]`」（`lh`=字号），但字形真正的墨迹带由字体自身的 ascent/descent 内部留白决定，**各字体差异极大**——竞速赛车（Racing）顶部留白大、墨迹整体偏下（字号 100 时墨迹中心比格子中心低 ~22px），LINE Seed metrics 很紧、墨迹偏上。于是同一个胶囊换个字体，文字就贴上沿或贴下沿。此外同字体有无降部（`gjpqy` vs `FLY`）墨迹中心也会上下窜十几 px。<br>**做法**：几何层（`base.py`）在排版时逐词量 `textbbox`，把每行真实墨迹带写进 `line["ink_top"]/["ink_bot"]`（content-fit，随内容变）与 `line["ink_top_stable"]/["ink_bot_stable"]`（font-stable，用取样串 `ABCEHMgjpqy0` 量字体墨迹极值，同字体同字号恒定）。胶囊开启修正时把上下沿改锚到墨迹带 + 上下对称留白（`pad_v = (pad_top+pad_bottom)/2`），**偏移是量出来的、不是写死的数，换任何字体自动正确**。取值：<br>&nbsp;&nbsp;• 不传 / `true` / `"stable"` → 锚 **font-stable** 墨迹带（默认；同字体不管打什么字胶囊都稳，不随降部跳，推荐）。<br>&nbsp;&nbsp;• `"content"` → 锚 **content-fit** 墨迹带（裹当前文字最紧，但换文字会上下跳，一般不用）。<br>&nbsp;&nbsp;• `false` / `"off"` → 关闭，退回旧行为（锚名义格子，逐像素等价历史输出）。<br>⚠️ 只作用于**垂直方向**，水平居中不受影响。只影响 `shape=pill`+`mode=band` 的胶囊带（builtin 路径已不画胶囊）。

`quad_offsets`（不规则四边形，默认 `null`）：`[[dx,dy] x4]`，角序 **tl / tr / br / bl**（与 `corner_radii` 一致），每值相对**胶囊高**的 frac、正 y = 向下（与 `pad_*_frac` 同口径）。四角各自位移后用 `ImageDraw.polygon` 画不规则四边形（如左高右低的梯形），本体与白色实心投影同形（投影按 `shadow_offset` 整体错位复制）。<br>✅ **`quad_offsets` + `corner_radii` 可叠加做「圆角斜四边形」**：传了 `corner_radii` 时，斜四边形的每个尖角会被替换成一段与两条邻边相切的圆弧（`radii[i] = corner_radii[i] × 胶囊高`，每角独立半径，投影同形跟着倒圆）；不传或全 0 时保持锐角尖点、逐像素等价。<br>⚠️ **仍与羽化/立体互斥**：走 polygon 分支时忽略 `alpha_gradient` / `edge_blur` / `bevel_highlight_rgba`，仅纯色 `fill_rgba` 与 `fill_gradient`（竖直或水平，由 `fill_gradient_angle` 控）生效。不传 `quad_offsets` 即走旧的 `rounded_rectangle` 路径（逐像素零漂移）。<br>⚠️ **方向要与 `block_rotate_deg` 同向**：`quad_offsets` 在**旋转前的坐标系**里改边的走向，`block_rotate_deg` 再把整块（文字+胶囊）刚性旋转。若梯形斜向与旋转方向**相反**会互相抵消，横幅看起来近乎平放（如样式 22 曾经的现象）；要横幅随标题一起倾斜，两者须同向叠加。

## 九、注册表元信息（非 TextStyle 字段）

JSON 模板顶层还有三个不进 `TextStyle` 的字段：

| 字段 | 说明 |
|---|---|
| `id` | 必填，预设唯一标识（与文件名解耦；缺失或非法则整个模板跳过）。 |
| `label` | 前端下拉显示名（缺失则回落 `id`）。 |
| `enabled` | 注册开关（被加载器读取，不进 TextStyle）。 |

文件名数字前缀（如 `01-`、`02-`）控制前端下拉顺序，`id` 取自 JSON 字段。

## 十、模板示例

builtin 路径（渐变立体胶囊，`templates/text_styles/11-gradient_pill.json`）：

```json
{
  "id": "gradient_pill",
  "label": "渐变立体胶囊",
  "italic_shear": 0.18,
  "main_size_frac": 0.13,
  "main_stroke_frac": 0.0,
  "main_fill_gradient": [[255, 255, 255], [255, 255, 255]],
  "main_pill": {
    "fill_gradient": [[150, 102, 240], [92, 50, 178]],
    "bevel_highlight_rgba": [230, 214, 255, 220],
    "pad_x_frac": 0.42,
    "pad_y_frac": 0.5,
    "shadow_blur": 16,
    "shadow_alpha": 90
  }
}
```

effects 路径（描边 + 渐变填充 + 外发光 + 贴花，示意）：

```json
{
  "id": "neon_effects_demo",
  "label": "声明式霓虹示例",
  "emphasis_mode": "first_n",
  "emphasis_n": 1,
  "effects": [
    {"type": "glow", "color": [255, 64, 160, 255], "blur": 18},
    {"type": "stroke", "color": [255, 255, 255, 255], "width_frac": 0.03},
    {"type": "fill", "kind": "gradient", "colors": [[255, 255, 255], [255, 150, 200]]},
    {"type": "decor", "shape": "star", "anchor": "main.top_right",
     "offset_frac": [0.02, -0.02], "size_frac": 0.08, "color": "accent", "z": 30}
  ]
}
```

effects 路径（渐变横幅：左透右实 alpha 渐变胶囊 + 羽化边 + 左直角右圆角 + 描边渐变，无投影，`templates/text_styles/20-gradient_banner.json`）：

```json
{
  "id": "gradient_banner",
  "label": "渐变横幅（左透右实+羽化+左直角）",
  "emphasis_mode": "first_n",
  "emphasis_n": 1,
  "main_size_frac": 0.16,
  "main_stroke_frac": 0.0,
  "effects": [
    {
      "type": "decor", "source": "shape", "shape": "pill", "mode": "band",
      "which": "main", "z": -30,
      "fill_gradient": [[255, 214, 140], [245, 175, 90]],
      "alpha_gradient": {"start": 0, "end": 255, "angle": "horizontal"},
      "edge_blur": 6,
      "corner_radii": [0, 0.5, 0.5, 0],
      "pad_left_frac": 0.1, "pad_right_frac": 0.1,
      "pad_top_frac": 0.1, "pad_bottom_frac": 0.1,
      "shadow_alpha": 0
    },
    {"type": "shadow", "z": -5,
     "color": [0, 0, 0, 150], "offset": [0, 6], "blur": 6,
     "stroke_width_frac": 0.06},
    {"type": "stroke", "z": 10, "width_frac": 0.06,
     "gradient": {"colors": [[210, 110, 40], [150, 70, 20]]}},
    {"type": "fill", "z": 20, "kind": "gradient",
     "colors": [[255, 255, 255], [255, 200, 90]]}
  ],
  "enabled": true
}
```

要点：`alpha_gradient.angle="horizontal"` + `start:0/end:255` 得到左透右实；`corner_radii:[0,0.5,0.5,0]` 左直角右圆角；`edge_blur:6` 羽化边；胶囊留白用四方向 `pad_left_frac`/`pad_right_frac`/`pad_top_frac`/`pad_bottom_frac`（此处四边都 `0.1`，紧贴文字），需要对称时可退回 `pad_x_frac`/`pad_y_frac`；描边环靠 `stroke.gradient` 渐变（`type:stroke` 的 `gradient.colors`）而非填充渐变；文字投影用独立的 `type:shadow`（`stroke_width_frac` 与描边同宽让投影把描边环一起包住）；**`shadow_alpha:0` 显式关掉胶囊投影**（不写会回落默认值 70 照样出黑影）——注意这里有两种阴影：`decor.shadow_alpha` 是胶囊底块的投影、`type:shadow` 是文字的投影，互相独立。
