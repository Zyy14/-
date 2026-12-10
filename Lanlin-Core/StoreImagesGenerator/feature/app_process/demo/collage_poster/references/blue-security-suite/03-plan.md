---
template_id: blue-security-suite
stage: 3
status: draft
depends_on: ["01-spec"]
---

# blue-security-suite 编排方案（03-plan）

## 一、范式与不变量

- 画布：`1290×2796`, `tiles: 5`；最后统一 `slice_tiles`。
- 底图：单格干净主题背景出一次，再 `stitch_tiles` 拼为五格，避免超宽 AI 底图变糊。
- 截图：所有手机均由 `place_phone(composite)` 在 PIL 中合成；p1/p2 一部共享手机只合成一次，p3–p5 各合成一部。AI 从不重画截图。
- AI：只出纯绿幕的透明前景层；以 `01-layout-skeleton.png`、手机底图和运行时截图作参考，分别生成 p1 外溢卡簇、p2 概览卡、p3 环绕主体、p4 结果卡和 p5 聚焦卡。
- 标题：p1/p2 直接由本地 `gen_title` 画水平标题；p3–p5 用 `gen_title(layer_size:[1290,399], rotation_deg:4)` 输出透明层后，`overlay_layer` 定位到各自格。

## 二、共用步骤

1. `shot0..shot3`: `load_asset(from:"screenshots", index:0..3)`。
2. `theme`: 唯一 `analyze_theme(inputs:[shot0,shot1,shot2,shot3])`；声明 `background_style`、`managed_content_subject`、`content_card_style`、`overview_card_story`、`hero_metaphor`、`supporting_token_set`、`before_after_subject`、`resolution_signal_style`、`focus_card_story`。
3. `bg_prompt` → `bg_tile`: `build_prompt(clean_bg)` → `ai_image(size:"1456x3152")`；只做干净底图。
4. `bg`: `stitch_tiles(inputs:[bg_tile,bg_tile,bg_tile,bg_tile,bg_tile])`。
5. `layout_guide`: `load_asset(path:"references/blue-security-suite/01-layout-skeleton.png")`，仅作 AI 图层的构图参考。

## 三、p1/p2 的跨格链

1. `g01_shared`: `resolve_layout` 使用内联 layout：手机顶部上移 50px、相对初始位置累计右移 100px、`tilt_angles:[20]`、`phone_overflow:true`；只属 tile 0。
2. `p01_phone`: `place_phone(composite, inputs:[bg,shot0,g01_shared])`。这是 p1/p2 唯一的真实截图手机，之后不再交给 AI。
3. `p1_ref_tile` + `p2_ref_tile` → `p12_ref`: 先将两张运行时截图规整为单格，再拼成五格临时宽图并裁其左侧两格，得到唯一一张 `2580×2796` 的 p1/p2 联合参考图。`p12_foreground_prompt` → `p12_foreground_layer` 单次生成时只接收这张联合图、`layout_guide` 与冻结后的 `p01_phone`；在一个透明层中同时输出 p1 的 4–5 张主题内容卡与 p2 的概览卡。两者必须共享透视、光向、阴影、材质和色彩节奏，不输出手机、背景或文字。
4. `p12_foreground`: 一次 `overlay_layer(anchor:"top-left", offset:[0,0], rotation_deg:20)` 贴回，保证 p1/p2 是同一套连续前景而不是两张拼接图。
7. p1 标题：独立 `title_geom1` + `gen_title(engine:"pil", slogan_index:0)`，水平左上。
8. p2 标题：独立 `title_geom2` + `gen_title(engine:"pil", slogan_index:1)`，水平右下。

## 四、p3–p5 链

- 每格先 `resolve_layout`（手机与标题均 `tilt_angles:[4]`，p5 复用 p3/p4 的几何）→ `place_phone(composite)`；手机分别使用 `shot1`、`shot2`、`shot3`，只定义视觉承载，不表达固定业务含义。
- p3：`gen_layer(tile:2)` 只出中心主题象征与环绕 token；以骨架和 p3 手机合成图作参考，随后 `overlay_layer(offset:[2580,0])`。
- p4：`gen_layer(tile:3)` 只出前景结果卡与状态标记；随后 `overlay_layer(offset:[3870,0])`。
- p5：`gen_layer(tile:4)` 只出前景聚焦卡与 token；随后 `overlay_layer(offset:[5160,0])`。
- p3/p4/p5 标题：分别生成 `1290×399` 透明 PIL 标题层，`rotation_deg:4`，各自 `slogan_index:2/3/4`，并用 `overlay_layer` 按 tile 左上贴回。

## 五、Prompt 与降级

| 图层 | 固定关系 | 主题化内容 | 降级 |
|---|---|---|---|
| p1 卡簇 | 跨 p1/p2、20°、多卡叠压 | 卡片内对象、缩略图、状态符号 | 仅保留冻结手机与标题 |
| p2 概览卡 | p2 前景、20°、压住共享手机 | 卡内仪表/指标/图标 | 仅保留共享手机与标题 |
| p3 环绕层 | 中心主体 + 周边 token | 主象征和 token | 手机与旋转标题仍交付 |
| p4 结果卡 | 屏内主体前的结果层 | 结果对象与状态符号 | 手机与旋转标题仍交付 |
| p5 聚焦卡 | 前景卡 + 中心 token | 聚焦内容 | 手机与旋转标题仍交付 |

所有 AI prompt 均要求英文视觉素材、无可见文本、纯绿背景；运行时 slogan 只由本地标题层绘制。

## 六、自检

- `ai_image` 仅用于还未有受保护像素的单格背景；其余 AI 均为 `gen_layer` 透明层。
- 所有可见位置由 `resolve_layout`、`gen_layer.out_size`、`overlay_layer.offset` 和骨架参考共同约束。
- 每条 slogan 均显式使用 `slogan_index:0..4`；样本项目必须提供 5 条 slogans。
