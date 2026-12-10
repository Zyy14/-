---
template_id: dream-vision-board
stage: 5
status: iterate
depends_on:
  - 01-spec.md
  - 03-plan.md
  - outputs/dream-vision-board_20260805-162857_s1
reference_images:
  - /Users/hql/Downloads/图片/新模板/模板5/20260804-195250.jpeg
---

# dream-vision-board 视觉验收（20260805-162857_s1）

## 盲读基线

五张最终切图均为 `1290×2796`。本轮的主要失真不是最终切图尺寸，而是多条 AI 图层在服务端返回了错误的原始比例，随后被 `gen_layer` 直接拉伸到单格尺寸；图 1 的 hero 手机也已被 AI 重绘，不再是给定的固定机模。

## P0

### 1. 图 1 固定机模被 `place_phone(ai)` 改写，外观与给定机模不一致

- 现象：图 1 手机的边框、透视和外形已不是参考/给定机模。
- 可见证据：源素材 `hero_mockup_source.png` 是 `1892×2217`，alpha bbox 为 `(336,67)-(1569,2097)`（`1233×2030`）；本轮 `dbg_wide_hero.fg.png` 虽被贴回 `1892×2217`，其 alpha bbox 却为 `(70,66)-(1786,2144)`（`1716×2078`）。说明它是 AI 重新产出的不同手机，而非原 PNG。
- 置信度：高。
- 最可能 step/参数：`wide_hero`：`place_phone(mode:"ai", backend:"gemini", generation_size:"2656x3120", target_size:[1892,2217])` → `phone_screen_replace` → `compose_ai_phone`。
- 最小改法：回到规格已定义的确定性链：加载 `hero_mockup_layer.png`（或原 `hero_mockup_source.png` 的预制层）后用 `overlay_layer` 原样贴回；不要在此素材事实上使用 `place_phone(ai)`。

### 2. 图 1/4 底部撕纸标题的 AI 原图是正方形，被强拉为 `1290×2796`

- 现象：图 1 `DAILY BOOST`、图 4 `Focus Mode` 的撕纸条/标题比例、字高和位置与参考不一致，且两张互不成对。
- 可见证据：两张最终透明层的画布确实均为 `1290×2796`，但其 raw AI 图均为 `1254×1254`。`gen_layer` 随后把它们直拉为 `1290×2796`：横向倍率 `1.029`、纵向倍率 `2.230`。这是明确的非等比变形。最终 alpha bbox 分别为图 1 `(0,1330)-(1290,2796)`、图 4 `(0,2071)-(1290,2796)`，顶边相差 `741px`，不能算同一底部标题条基线。
- 置信度：高。
- 最可能 step/参数：`tile0_torn_title`、`tile3_torn_title`，均为 `gen_layer(out_size:[1290,2796], size:"1456x3152", layer_scope:{kind:"tile"})`；下游分别由 `wide_after_tile0` / `wide_after_tile3` 使用 `overlay_layer(anchor:"top-left")` 贴回。
- 最小改法：先修 `gen_layer` 的原始尺寸校验/归一策略：若返回原图比例与请求的 `1456×3152` 不一致，必须拒绝本次结果或等比 contain 后报错，绝不能直接 stretch。之后复跑两个标题层；若图 1/4 要完全同款，使用一张共同的标题条几何参考，或以 PIL 固定撕纸条高度和文字基线。

### 3. 图 2 `route_layer` 同样以横向原图拉成长图，导致整格比例错误

- 现象：图 2 的卡片/路线组合被纵向拉伸，无法保持“上小下大、路线穿行”的参考比例。
- 可见证据：`dbg_route_layer.raw.png` 是 `1402×1122`，而 `dbg_route_layer.png` 是 `1290×2796`；直接缩放倍率为横向 `0.920`、纵向 `2.492`。其最终 alpha bbox 为 `(0,111)-(1290,2717)`，元素全宽占满且近整格高度，和单格竖版几何不匹配。
- 置信度：高。
- 最可能 step/参数：`route_layer`：`gen_layer(out_size:[1290,2796], size:"1456x3152", keep_debug_layers:true, layer_scope:{kind:"tile",tile:1})`，再由 `wide_route` 以 `offset:[1290,0]` 贴回图 2。
- 最小改法：与 P0-2 使用同一修复；图 2 若只需要中部路线簇，应把实际 mask 改成该局部的合法比例尺寸，并保持 `kind:"tile"` 只在其单格内贴回。不要以错误的横向 raw 图拉满整张竖图。

## P1

### 4. 图 1 顶部标题的实现和尺寸策略已经改动，不能保证与参考一致

- 现象：图 1 顶部两行标题过大，压住手机；视觉上也没有保持参考的留白尺度。
- 可见证据：当前模板的 `title0_layer` 是 `gen_layer(out_size:[1290,2796], size:"1456x3152")`，之后在 `wide_hero_slogan` 以 `offset:[0,120]` 整格贴回。上一次 QA 记录的旧链为局部标题层 `out_size:[1290,600]`；当前已改成全单格层，属于实际尺寸策略变更。该 step 未启用 `keep_debug_layers`，故本轮没有 raw 图可量化确认其服务端返回比例。
- 置信度：高（实现已变）；标题精确变形程度中（缺 raw debug）。
- 最可能 step/参数：`title0_layer` 的 `out_size`、`size`、prompt 内 `title_size_frac:0.12`，以及 `wide_hero_slogan.offset:[0,120]`。
- 最小改法：先让标题生成层也落 raw debug 并沿用 P0-2 的尺寸守卫；再将标题层恢复为参考所需的局部标题区域/固定 alpha bbox，而不是交给一张全高 AI 图自定文字位置。

### 5. 当前 `gen_layer` 的比例实现是问题根因

- 现象：模板虽声明 `out_size:[1290,2796]`，但该声明只保证 handler 输出画布，不保证 AI raw 图的实际宽高或比例。
- 可见证据：`gen_layer.py` 中：调用 `foreground_on_greenscreen(... size="1456x3152")` 后，只要 `fg.size != out_size` 就执行 `layer.resize((out_w,out_h), Image.LANCZOS)`。没有检查 `fg.size` 是否等于请求尺寸或比例是否接近。OpenAI 分支也明确“门面不 resize，调用方 resize 回画布”；因此服务端返回 `1254×1254` / `1402×1122` 会被无条件拉伸。
- 置信度：高。
- 最可能 handler：`gen_layer`（raw 产物来自 `foreground_on_greenscreen`，失真发生于 `gen_layer` 的直接 resize）。
- 最小改法：为 `gen_layer` 添加严格尺寸契约：记录 requested/raw/out 三段尺寸；raw 与 requested 宽高比偏差超过小阈值时抛出可读错误并保留 raw debug，禁止非等比 resize。若允许供应商固定档，则先按比例等比缩放并明确填充/裁切策略，不能 stretch。

## 尺寸与落点事实表

| 图层 | handler 链 | 请求 AI 尺寸 | raw AI 实际 | `out_size` / 最终层 | 贴回 |
|---|---|---:|---:|---:|---|
| 图 1 hero 手机 | `place_phone(ai)` → `phone_screen_replace` → `compose_ai_phone` | `2656×3120` | `2656×3120` | `1892×2217` | bottom-left，`offset_x=0.1466666667`，`offset_y=-0.1036` |
| 图 1 顶部标题 | `gen_layer` → `overlay_layer` | `1456×3152` | 未落 raw debug | `1290×2796` | tile 0，`(0,120)` |
| 图 1 底部词 | `gen_layer` → `overlay_layer` | `1456×3152` | `1254×1254` | `1290×2796` | tile 0，`(0,0)` |
| 图 2 路线层 | `gen_layer` → `overlay_layer` | `1456×3152` | `1402×1122` | `1290×2796` | tile 1，`(1290,0)` |
| 图 4 底部词 | `gen_layer` → `overlay_layer` | `1456×3152` | `1254×1254` | `1290×2796` | tile 3，`(3870,0)` |

所有 `gen_layer` 都正确声明了 `layer_scope.kind:"tile"`，且最终 alpha bbox 没有跨出各自单格；P0 不在 scope/贴回锚点，而在 raw AI 尺寸未受约束导致的比例拉伸。

## 结论：ITERATE

交给 `refine-collage-template` 前应先做的最小修复组：

1. 修 `gen_layer` 的 raw 尺寸/比例守卫，禁止将非同宽高比 raw 图直接拉到 `out_size`；保留 raw debug。
2. 图 1 hero 回退为固定机模透明层的确定性 `overlay_layer`，不再走 `place_phone(ai)`。
3. 复跑图 1/4 撕纸词和图 2路线层，观察 raw 是否为请求的竖版比例、最终 alpha bbox 是否分别落入预期底部条/中部路线区域。
4. 为 `title0_layer` 打开 raw debug，并将其恢复为参考需要的局部标题几何后再比较字高与 y=120 基线。

## 补充验收（20260805-184104_s1）

本轮 `gen_layer` 已改为等比 contain 到精确单格 mask，不再双轴拉伸或因为画幅不同中断。但 raw 回图仍不是模型对目标竖版的最近比例：

| 图层 | `out_size` | 请求 `size` | raw 实际 | 宽高比（w/h） | 最终 alpha bbox |
|---|---:|---:|---:|---:|---:|
| `route_layer` | `1290×2796` | `1456×3152` | `1402×1122` | `1.249554` | `(0,944)-(1290,1845)` |
| `tile0_torn_title` | `1290×2796` | `1456×3152` | `1254×1254` | `1.000000` | `(0,1647)-(1290,2043)` |
| `tile3_torn_title` | `1290×2796` | `1456×3152` | `1254×1254` | `1.000000` | `(0,1721)-(1290,2043)` |

目标单格比例为 `1290/2796 = 0.461373`，请求档比例为 `1456/3152 = 0.461929`，二者只差约 `0.12%`，模板配置本身正确。raw 的 `3:2` 与 `1:1` 均不接近目标竖版，说明当前默认出图端没有按请求的竖版 `size` 返回；不能把它视为正常的“最近支持比例”。等比 contain 虽避免了拉伸，却会把方图/横图的内容置于单格中部，故本轮底词没有落在底部。

结论仍为 `ITERATE`：应修正默认 GPT 出图端的尺寸能力/请求协议，至少保证返回 portrait 档；若只能用离散比例，应选最接近目标的 portrait 档（而不是 `3:2` 或 `1:1`），并把该实际档显式传给 `gen_layer`。

---

# 补充验收（20260806-104902_s1）

## 盲读基线

最终五张切图均为 `1290×2796`。图 1/3/5 的顶部主标题都意图复用同一套「两行、圆润白色粗体、右倾、厚灰阴影」处理，但成图未达成：图 1 是白色圆润字与灰阴影，图 3 变成黑色描边/橙色关键词，图 5 虽为白字却缺少与图 1 同等的灰阴影和字重。它们不能作为同款标题。

## P1

### 1. 图 1 / 图 3 / 图 5 顶部标题的共享样式未稳定生效

- 现象：图 1 `Surmount my peak`、图 3 `Quantitate a bag`、图 5 `Federate my trip` 的字色、描边、阴影与字重不同。
- 可见证据：图 1 为白色圆润粗字配明显灰阴影；图 3 为深灰/黑色字面、白描边且 `bag` 橙色；图 5 为白字但没有图 1 的厚灰投影，且有绿色抠图残留。三者的标题顶边也分别约为 `66px`、`32px`、`45px`，未形成可复用的同一基线。
- 置信度：高。
- 最可能 JSON step/参数：`title0_prompt`、`title2_prompt`、`title4_prompt` 都是独立的 AI `gen_layer`。前两段指令表面上要求白字/灰阴影，但每个展开 prompt 又追加全局主题要求「标题文字主体色为 #2B2B2B；关键词用 #D27D2D 突出」，与白字规定冲突；三个步骤也没有共享单一不可变的样式文本或确定性文字渲染。
- 最小改法：让三个标题步骤引用同一份、完全相同的标题 instruction（仅 `slogan_index` 不同），并删除/覆盖展开 prompt 中与它冲突的 `title_text_color`、`accent_color` 标题要求；若要求每次复跑都严格同款，标题应改为确定性字体/PIL 层，而非三次独立 AI 拼字。

### 2. 图 4 底部标题与图 1 的「同款」只写在自然语言中，未有确定性约束

- 现象：图 1 底部 `TRIP CONTROL` 与图 4 底部 `TRIP CONTROL` 都位于深蓝撕纸条，但图 4 的字更高、更靠上，且有绿色抠图残留；不是可验收的成对复用。
- 可见证据：图 1 撕纸标题层 alpha bbox 是 `(0,1978)-(1290,2792)`；图 4 是 `(0,1833)-(1290,2792)`，顶边相差 `145px`。图 4 文字还压在前机底部，图 1 的文字位于机模后侧而可读性更完整。
- 置信度：高。
- 最可能 JSON step/参数：`hero_word_prompt` → `tile0_torn_title` 与 `create_word_prompt` → `tile3_torn_title`，后二者均为独立 `gen_layer`；`create_word_prompt` 的确写有 `exact same bottom title-strip treatment as the hero`，但仍由第二次 AI 出图自由决定文字基线和字形。
- 最小改法：把底部撕纸条的固定几何（高度、上沿、文字基线、字重/阴影）做成共享的确定性层；只让单词槽位分别消费 `{hero_feature_word}` 与 `{create_feature_word}`。若仍保留 AI 图层，至少让两条 prompt 使用同一字面样式段，并在复跑时检查两层 alpha bbox 顶边一致。

## 图层尺寸与落点事实

| 图层 | raw AI 尺寸 | 最终层尺寸 / alpha bbox | scope / 贴回 |
|---|---:|---:|---|
| `route_layer` | `852×1846` | `1290×2796` / `(0,201)-(1290,2603)` | `tile:1`，`(1290,0)` |
| `tile0_torn_title` | `853×1844` | `1290×2796` / `(0,1978)-(1290,2792)` | `tile:0`，`(0,0)` |
| `tile3_torn_title` | `853×1844` | `1290×2796` / `(0,1833)-(1290,2792)` | `tile:3`，`(3870,0)` |
| 图 1 hero 手机 | `2880×2880` | `1892×1892` / `(411,57)-(1492,1839)` | bottom-left，`offset_x=.1466666667`、`offset_y=-.1036` |

以上已落 debug 的 `gen_layer` 均为完整单格 mask，`layer_scope.kind:"tile"` 与贴回 offset 一致，alpha bbox 没有跨格。本轮 `title0_layer`、`title2_layer`、`title4_layer` 未启用 `keep_debug_layers`，故无法量化三张顶部标题的独立 alpha bbox；这是本轮跨格标题基线无法做像素级验收的限制。

## 当前 prompt 摘录

### 图 1 / 3 / 5 顶部标题

| 图 | step | 当前专属 instruction |
|---|---|---|
| 1 | `title0_prompt` | `Follow the supplied title reference exactly: a clear two-line hero title in rounded white bold letters, a slight right tilt, thick gray shadow, and tight line spacing.` |
| 3 | `title2_prompt` | `照参考标题图的风格生成顶部两行 hero 标题：白色圆润粗体、轻微右倾、厚实灰色投影，行距紧凑；` |
| 5 | `title4_prompt` | 与图 3 完全相同。 |

三条展开 prompt 随后都追加了相冲突的全局主题文案：`标题文字主体色为 #2B2B2B；关键词用强调色 #D27D2D 突出`。这就是同一视觉要求在一次 prompt 内同时规定白字与深灰/橙字的直接证据。

### 图 4 底部标题（当前 `create_word_prompt`）

```text
English only; never use Chinese or mixed-language text. Generate one large,
readable 1–3 word {create_feature_word} title specific to this App, in the
exact same bottom title-strip treatment as the hero: place it only in the
bottom 28% of a full single-tile poster, with rounded bold lettering, a subtle
dark shadow, and one theme-colored torn-paper block spanning the full tile
width with a clear irregular torn upper edge. Keep the complete word readable.
No other elements.
```

图 1 使用的是同一段的 `hero_word_prompt`，唯一业务差别是词槽位 `{hero_feature_word}`，且句子不含 `in the exact same…` 的回指。因此可以保留图 4 的 `{create_feature_word}`（单词可不同），把两者抽成同一字面样式模板；但仅改 prompt 不能保证两次 AI 出图的字形/基线完全一致。

## 结论：ITERATE

下一步交给 `refine-collage-template` 的最小修改与复跑观察点：

1. 统一 `title0_prompt` / `title2_prompt` / `title4_prompt` 的无冲突样式 instruction，并移除主题追加段内相反的标题配色；复跑后确认均为白色圆润粗字、同等灰阴影、无描边/橙色关键词。
2. 将图 1 / 图 4 底部标题改为共享的撕纸条几何与文字基线，保留各自词槽位；复跑后两层 alpha bbox 顶边应相同，图 4 不应有绿色残留。
3. 为三个顶部 `gen_layer` 打开 `keep_debug_layers`，下轮按独立 alpha bbox 复核顶边和文字基线。
