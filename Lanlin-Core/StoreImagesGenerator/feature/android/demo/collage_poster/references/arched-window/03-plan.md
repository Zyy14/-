---
template_id: arched-window
stage: 3
status: draft
depends_on: ["01-spec"]
---

# arched-window 编排方案（03-plan · 据订正 F 重跑）

> 本版**整体覆盖**旧 03-plan（旧版按「3 台手机 + tile2 社交卡」排，已被 spec 订正 F 推翻）。
> 一切以 `01-spec.md`「五、订正记录·订正 F」为最高准。几何全部用真 `core.layouts`（.venv Py3.13）
> 复算，非人肉量。范式：**宽画布切图（wide-canvas）+ 订正 A 的「单格 bg + stitch_tiles 硬拼」**。

## 硬事实（落 JSON 前必须守住的三条尺寸红线）

1. **bg 那步 `ai_image` 的 `size` 必须写死 `"1456x3152"`**——不可写 `"canvas"`。
   已核 `ai_image.py` L64-75：`size:"canvas"` 会读 `full_w=6450` → `canvas_to_size(6450,2796)="3152x1360"`
   → 平摊每格 ~630 真实细节再放大，糊底。写死档走 L77-82 直接透传出 1456×3152 满细节单格。
   （本机实测 `canvas_to_size(1290,2796)="1456x3152"`、`canvas_to_size(6450,2796)="3152x1360"`。）
2. **bg 是 txt2img**（clean_bg，无参考图），出**一张**单格 → `stitch_tiles(["bg"×5])` 拼 6450×2796。
3. **装饰层/标题层走 `overlay_foreground(size:"canvas")` 会读 full_w=6450 → 出 3152×1360 再 `_fit_cover`
   放大到 6450×2796**（已核 `overlay_foreground.py` L69-73）。装饰是稀疏元素（横幅/气泡/相框/挂卡），
   放大可容忍（design 决策 B：装饰过 AI、放大不伤）；tile1 三级标题同走此路 → 文字放大后偏软，
   属订正 F#5 已接受的代价（「字形/落点由出图模型定、可能漂」）。**这是本方案唯一画质风险点，交画廊人眼核**。

---
## 一、完整 step 链（单链 33 步，宽画布切图范式；订正 G#1 删两装饰示意图、订正 H 后 hero 也走装饰标题层）

> `canvas: {w:1290, h:2796, tiles:5}` → `full_w=6450`。inputs 严格后引前。
> 层叠总纲（wide-canvas 惯例）：**wide_bg → 背景装饰层(相框+情境照，画在手机前会被手机盖住中心，故先画)
> → 4 台手机(tile1 仰视 ai / tile2·3·4 composite) → 前景装饰层(横幅+气泡+挂卡+角标) → 徽记(tile0)
> → tile1 三级标题层 → hero(tile0) 装饰标题层 → 3 句 gen_title(tile2/3/4) → slice_tiles**。标题/徽记排在手机与装饰之后，永不被盖。

### A. 素材载入（9 步 · load_asset）
1. `shot1` `load_asset` `{from:screenshots, index:0}` —— **tile1 信息流**截图
2. `shot2` `load_asset` `{from:screenshots, index:1}` —— **tile2 社区帖子真截图**（用户名/浏览数在图内）
3. `shot3` `load_asset` `{from:screenshots, index:2}` —— **tile3 食谱库**截图
4. `shot4` `load_asset` `{from:screenshots, index:3}` —— **tile4 记录页**截图
5. `ref_worm` `load_asset` `{path:"references/arched-window/phone-worm.png"}` —— **仰视手机 mockup（用户已提供，2048×2048 透明底）**
6. `ref_title2` `load_asset` `{path:"references/arched-window/title2-schema.png"}` —— **tile1 三级标题示意图（用户提供，已就位）**
7. `ref_title0` `load_asset` `{path:"references/arched-window/title0-schema.png"}` —— **tile0/hero 二级装饰标题示意图（用户提供·首页-1·1290×519·已就位）**
8. `wheat` `load_asset` `{path:"references/badge/wheat_laurel.png"}` —— **麦穗徽记素材（复用现成）**

> **订正 H（用户第五轮）：hero 标题也改装饰标题层**。tile0 由原「gen_title + headline_center 纯文字」改为 `title_decor_layer + overlay_foreground`（同 tile1），用 `title0-schema.png`（首页-1）。连带：删 `g0`（hero 不再需 headline_center）、删 `t0` gen_title；新增 `title0_prompt`+`withtitle0` 两步。资产 7→8、总步 32→33。

> **订正 G#1（用户第四轮）**：删掉 bg-decor-schema / fg-decor-schema 两张装饰示意图 —— 装饰层改**直接 AI 生图**（overlay_foreground 只给 prompt、不给版式示意图），位置交 AI。折损：相框可能不精准套开口位（已接受）。

### B. 主题（1 步）
10. `theme` `analyze_theme` inputs `["shot1","shot2","shot3","shot4"]` —— 唯一 LLM 主题分析，下游全读它

### C. 背景（订正 F#2：出一张、贴 5 格 · 3 步）
11. `bg_prompt` `build_prompt` inputs `["theme"]` params `{template:"clean_bg", prompt_hint:<结构描述,见二>}`
12. `bg` `ai_image` inputs `["bg_prompt"]` params `{size:"1456x3152"}` —— **全链路唯一 ai_image、仅打底**；txt2img；⚠️size 写死不可"canvas"
13. `wide_bg` `stitch_tiles` inputs `["bg","bg","bg","bg","bg"]` —— 同一张 ×5 拼 6450×2796（重复引用合法；N=5=tiles）

### D. 背景装饰层（相框+情境照，画在手机之前 · 2 步 · overlay_foreground 范式）
14. `bgdecor_prompt` `build_prompt` inputs `["theme"]` params `{template:"decor_layer", instruction:<相框+情境照结构角色,见二>}`
15. `bgdecor` `overlay_foreground` inputs `["wide_bg","bgdecor_prompt"]` params `{size:"canvas"}`
    —— base=wide_bg（像素级保留）；**订正 G#1：无示意图，纯 prompt 生成**，相框位置交 AI；不写字（decor_layer）

### E. 几何真源（resolve_layout · 3 步 · 仅 composite 手机格）
17. `g2` `resolve_layout` inputs `["shot2"]` params `{layout_id:"centered_top_text_bottom", tile:2}` —— tile2 手机 frame + 底部标题
18. `g3` `resolve_layout` inputs `["shot3"]` params `{layout_id:"centered_top", tile:3}` —— tile3 手机 frame + 顶部标题
19. `g4` `resolve_layout` inputs `["shot4"]` params `{layout_id:"centered_top_text_bottom", tile:4}` —— tile4 手机 frame + 底部标题
    > **不设 g0/g1**：订正 H 后 tile0 hero 标题走示意图层（非 gen_title），不再需 headline_center → 删 g0；tile1 手机走 `place_phone(ai)`（不吃 geom）、标题也走示意图层 → 无 g1。故 tile0/tile1 均无 resolve_layout。

### F. 四台手机（tile1 仰视 ai / tile2·3·4 composite · 4 步）
20. `p1` `place_phone` inputs `["bgdecor","shot1","ref_worm"]` params `{mode:"ai", backend:"gemini", temperature:0.2, scale:0.72, anchor:"bottom-left", offset_x:0.30, offset_y:-0.02}`
    —— **tile1 平躺仰视**：AI 换屏保留仰视透视；姿态 param 定位（详见「四·规则二」）；**订正 F#3+G#2：走 gemini + temperature 0.2**（低温稳透视/UI 保真；handler 已打通 temperature 透传）
21. `p2` `place_phone` inputs `["p1","shot2","g2"]` params `{mode:"composite"}` —— tile2 正面平板，frame 由 g2 定
22. `p3` `place_phone` inputs `["p2","shot3","g3"]` params `{mode:"composite"}` —— tile3 正面平板，frame 由 g3 定
23. `p4` `place_phone` inputs `["p3","shot4","g4"]` params `{mode:"composite"}` —— tile4 正面平板，frame 由 g4 定

### G. 前景装饰层（横幅+气泡+挂卡+角标，飘在手机上层 · 2 步）
24. `fgdecor_prompt` `build_prompt` inputs `["theme"]` params `{template:"decor_layer", instruction:<横幅+气泡+挂卡+角标结构角色,见二>}`
25. `fgdecor` `overlay_foreground` inputs `["p4","fgdecor_prompt"]` params `{size:"canvas"}`
    —— base=p4（已叠 4 手机）；**订正 G#1：无示意图，纯 prompt 生成**，横幅/气泡/挂卡/角标位置交 AI；不写字（decor_layer）

### H. 荣誉徽记（tile0 · gen_badge + overlay_layer · 2 步）
26. `badge` `gen_badge` inputs `["wheat","theme"]` params `{out_size:[640,640], backdrop:true}`
    —— 内部 LLM 自选 No.1/Trusted by 型文案（天生通用）；backdrop 垫暗底令徽记在 hero 情境照上可读
27. `withbadge` `overlay_layer` inputs `["fgdecor","badge"]` params `{anchor:"bottom-left", offset:[325,-300]}`
    —— 摆到 tile0（x[0,1290]）底部徽记位：左缘 325→徽记横向居中于≈645，上移 300px 离底边

### I. 装饰标题层（tile0 hero + tile1 三级 · title_decor_layer + overlay_foreground · 4 步）
28. `title2_prompt` `build_prompt` inputs `["theme"]` params `{template:"title_decor_layer", instruction:<按示意图排三级强调标题,见二>}`
29. `withtitle2` `overlay_foreground` inputs `["withbadge","title2_prompt","ref_title2"]` params `{size:"canvas"}`
    —— base=withbadge；ref_title2（用户提供）钉死三级排布（中间数字最大）；AI 按示意图在**第 2 列(tile1)**写「Loved by 50K+ Explorers」型标题
30. `title0_prompt` `build_prompt` inputs `["theme"]` params `{template:"title_decor_layer", instruction:<按示意图排二级 hero 标题,见二>}`
31. `withtitle0` `overlay_foreground` inputs `["withtitle2","title0_prompt","ref_title0"]` params `{size:"canvas"}`
    —— base=withtitle2；ref_title0（首页-1）钉死 hero 二级排布（上行常规、下行斜体强调 + 主题小图标/徽标 + 双虚线）；AI 按示意图在**第 1 列(tile0)**写「Find your …」型标题

### J. 其余 3 格标题（tile2/3/4 · gen_title ai_artword · 3 步）
32. `t2` `gen_title` inputs `["withtitle0","g2","theme"]` params `{engine:"ai_artword", style_id:"chat_bubble_gradient", text:<tile2 文案>}`
33. `t3` `gen_title` inputs `["t2","g3","theme"]` params `{engine:"ai_artword", style_id:"chat_bubble_gradient", text:<tile3 文案>}`
34. `wide_final` `gen_title` inputs `["t3","g4","theme"]` params `{engine:"ai_artword", style_id:"chat_bubble_gradient", text:<tile4 文案>}`
    > tile0/tile1 无 gen_title（其标题已由 step29/31 示意图层出）。3 句 gen_title 各喂对应 g，headline_center 见「几何」。

### K. 切片（1 步）
35. `tiles` `slice_tiles` inputs `["wide_final"]` —— 切成 5 张 1290×2796，按 tile 序返回

- `outputs: ["tiles"]`（server 展开成 5 张上架图）
- `debug_outputs`（建议）：`["bg","wide_bg","bgdecor","p1","p4","fgdecor","badge","withtitle2","withtitle0","wide_final"]`

### 几何实取值（真 core.layouts，单格算完 +tile*1290）

| 格 | layout_id | 手机 frame (ax,ay,aw,ah) | headline_center | 标题出处 |
|---|---|---|---|---|
| tile0 | —（hero 标题走示意图层，无 resolve） | 无手机（frame 弃用） | 无 headline（走示意图层） | withtitle0 示意图层 |
| tile1 | —（ai 手机，无 resolve） | 由 place_phone(ai) param 定位 | 无 headline（走示意图层） | withtitle2 示意图层 |
| tile2 | centered_top_text_bottom | **(2709,55,1031,2236)** | **(3225,2560)** | t2 gen_title（底） |
| tile3 | centered_top | **(3999,503,1031,2236)** | **(4515,234)** | t3 gen_title（顶） |
| tile4 | centered_top_text_bottom | **(5289,55,1031,2236)** | **(5805,2560)** | wide_final gen_title（底） |

> **tile2 layout 重选理由**（订正 F 关键变更）：旧版 tile2「无手机社交卡」用 `centered_top_text_bottom` 只取 headline
> `(3225,2560)`、frame 弃。订正 F 后 tile2 变**有手机**，须让手机与标题不撞：`centered_top_text_bottom` 恰好把手机
> 吸到**顶部**（frame ay=55、机身占 y[55,2291]）、标题落**底部**（headline y=2560），天然上下分离，是最省事的选择。
> tile3 顶标题保持 `centered_top`（frame ay=503、标题 y=234，手机在标题之下）。tile2/tile4 底标题、tile0/tile3 顶标题，
> 顶底交替与 hero 效果图一致。
> **tile2 挂卡簇与标题的空档**：手机底 y=2291、标题中心 y=2560，二者间 ~269px；挂卡簇（前景装饰层）挂在手机下缘与标题之间，
> 空间偏紧——列为画廊复核点，必要时挂卡簇上移压手机下缘一点（前景层在手机之上，压一点无碍）。

---

## 二、素材清单

### 用户提供的素材（3 张，全部已就位）
- **`references/arched-window/phone-worm.png`** —— **仰视手机 mockup**。一台**平躺、镜头仰视**的手机空壳（屏幕区可换），
  2048×2048 透明底，四角 alpha=0、中心白屏。tile1 走 `place_phone(ai, gemini, 0.2)`（AI 换屏保留仰视透视）。**已就位**。
- **`references/arched-window/title2-schema.png`** —— **tile1 三级标题示意图**（订正 F#5）。钉死三级强调排布：
  **中间数字特大居中**、上/右两侧文字较小（示意图内容为「Loved by 50K+ Explorers」+ 麦穗/小图标 + 双虚线，1290×399）。
  走 title_decor_layer + overlay_foreground 让 AI 按骨架排、文字由主题填。**已就位**。
- **`references/arched-window/title0-schema.png`** —— **tile0/hero 二级装饰标题示意图**（订正 H，首页-1，1290×519）。
  钉死 hero 二级排布：**上行常规引导语、下行斜体强调主题词组** + 一枚呼应 `icon_motif` 的主题小图标/徽标 + 上下双虚线
  （示意图内容为「Find your / baking tribe」+ WHOLE GRAIN 徽标 + 面包，均为示意，AI 按主题重画/重写）。
  走 title_decor_layer + overlay_foreground。**已就位**。

> **订正 G#1（用户第四轮）：装饰层不再用示意图**。原计划的 bg-decor-schema / fg-decor-schema 两张已**取消**——
> 背景/前景装饰层改为 overlay_foreground **只给 prompt、直接 AI 生图**，相框/情境照/横幅/气泡/挂卡/角标的位置全部交 AI。
> 折损：相框可能不精准套 tile0/tile1 开口位（已接受）。故**无需新建任何素材**，3 张标题/机型示意图全部由用户提供且已就位。

### 复用现成（1 张）
- **`references/badge/wheat_laurel.png`**（924×414，真 alpha）—— gen_badge 的麦穗/桂冠参考素材，直接 load_asset 引。

### 4 张截图对应
| 截图 index | 格 | 意图 | 落地 |
|---|---|---|---|
| 0 (shot1) | tile1 | 信息流 | place_phone(ai) 仰视换屏 |
| 1 (shot2) | tile2 | **社区帖子真截图**（用户名/浏览数在图内，订正 F#6） | place_phone(composite) 正贴 |
| 2 (shot3) | tile3 | 食谱库 | place_phone(composite) |
| 3 (shot4) | tile4 | 记录页 | place_phone(composite) |
- tile0 hero **无专属截图**、**也不再 resolve_layout**（订正 H 后 hero 标题走示意图层 withtitle0，不需 headline_center）。

### 去掉的旧素材（订正 F 连锁）
- ~~social-card 示意图~~：tile2 改真截图，不再 AI 画社交卡（订正 F#6 删订正 B 的 title_decor_layer 社交卡）。

---

## 三、每个 AI 步骤的降级预案

| step | AI 环节 | 失败/被拦 → |
|---|---|---|
| `bg`(12) | txt2img 打底 | 底图缺 = 全废。ai_image 无自动回退 → 重跑该 step；连挂则本张交付失败（底图是地基，无降级）。 |
| `bgdecor`(15) | 相框+情境照绿幕层 | **可降级**：抠绿失败/被拦 → 跳过这层，5 格仍有 bg+手机+标题，只是少了相框情境照装饰，**照常交付**（hero 会稍空）。 |
| `p1`(20) | 仰视换屏抠绿 | tile1 手机是该格主体，缺则 tile1 空。建议重跑；连挂可临时回退 `place_phone(composite)`+`iphone_flat`（丢仰视透视、退正面平板），**保 tile1 有手机**（视觉降级但不空格）。 |
| `fgdecor`(25) | 横幅+气泡+挂卡+角标 | **可降级**：失败 → 跳过，交付图少装饰不影响达意，**照常交付**。 |
| `badge`(26) | gen_badge 双段 LLM | **内建降级**：① LLM 失败回落 `main="No.1"/sub=<app名>`，徽章必出；② 出图抠绿失败 → 可跳过 overlay_layer(27)，hero 少徽记仍交付。 |
| `withtitle2`(29) | tile1 三级标题层 | tile1 标题缺则该格无标题。建议重跑；**无本地回退**（title_decor_layer 不像 gen_title 有 pil 兜底）——连挂则 tile1 交付缺标题，属订正 F#5 已知代价，画廊复核决定是否补。 |
| `withtitle0`(31) | tile0 hero 装饰标题层 | 同 withtitle2：缺则 hero 无标题、**无本地回退**（订正 H 引入）。建议重跑；连挂则 hero 交付缺标题，画廊复核决定是否补（或临时回退 gen_title 纯文字 hero 标题）。 |
| `t2/t3/wide_final`(32-34) | gen_title ai_artword | **内建降级**：ai_artword 任一环失败自动回退 pil 本地画字，**标题必出**（现成先例）。 |

**总结**：地基（bg）与三处主体标题/手机（p1、withtitle2、withtitle0）无自动兜底、须重跑；装饰层（bgdecor/fgdecor）可跳过照常交付；
gen_badge 与 3 句 gen_title 有内建降级、必出。

---

## 四、三条硬规则自检结论

### 规则一 · `ai_image` 只在打底出现吗？此后全图层路线吗？
**合规**。全链路 `ai_image` **只出现 1 次**（step12 `bg`，txt2img 打底、size 写死 1456×3152）。此后：
- 背景拼接走 `stitch_tiles`（纯 PIL）；
- 相框/情境照/横幅/气泡/挂卡/角标全走 `overlay_foreground`（绿幕抠绿贴回，base 像素级保留）；
- 手机走 `place_phone`（tile1 ai 换屏抠绿 / tile2·3·4 composite 纯 PIL）；
- 徽记走 `gen_badge`（内部出图后抠绿缩到 out_size，不整张重画底图）；
- tile0 hero + tile1 三级标题走 `title_decor_layer`+`overlay_foreground`（绿幕层贴回）；
- 其余 3 句标题走 `gen_title(ai_artword)`（艺术字层贴回）。
**无一处在底图成型后再走 `ai_image` 整张重画**。

### 规则二 · 每张位置由谁定、示意图需求是否匹配？
- **手机 tile2/3/4**：位置由 **PIL 定**——`resolve_layout` 出 frame + `place_phone(composite)`。无需示意图钉位。
- **手机 tile1（仰视）**：位置由 **place_phone(ai) 的姿态 param 定**（scale/anchor/offset），确定性 PIL 合成；
  `ref_worm` 只提供**仰视透视的机型长相**，不定位置（AI 换屏不改机身摆位，摆位由 compose_ai_phone 按 param 算）。
  定位说明：anchor=bottom-left（底边中点贴左下角 x=0,y=2796）+ offset_x=0.30（右移 0.30×6450≈1935，落 tile1 横向中心）
  + scale=0.72（机身高≈0.72×2796，仰视机身在 tile1 中下部）+ offset_y=-0.02（略上抬离底边）。**这几个数是估算起点，
  首跑后按画廊实测微调**（ai 模式无 resolve_layout 精确 frame，属 place_phone(ai) 固有特性，dating hero 同样靠试）。
- **相框/情境照/横幅/气泡/挂卡/徽记**：位置由 **AI 定**（layout 表无法表达「拱窗开口/悬挂卡簇」这类形态）→ 走
  `overlay_foreground`（bgdecor/fgdecor）**只给 prompt、直接 AI 生图**（订正 G#1：不再用示意图钉位，位置全交 AI，相框可能不精准，已接受）。
  徽记特例：`gen_badge` 出透明层 + `overlay_layer(anchor+offset)` 由**模板数字定位**，更精确。
- **3 句标题(tile2/3/4)**：位置由 **PIL 定**（`headline_center` 全来自 resolve_layout 实取）。
- **tile1 三级标题 + tile0 hero 标题**：位置由 **AI 按示意图定**（title_decor_layer），示意图 ref_title2/ref_title0 钉死排布骨架。匹配订正 F#5/H。
**结论**：能交 PIL 的（composite 手机、gen_title、徽记摆位）全交 PIL；靠 layout 无法描述的结构角色（相框/装饰/仰视手机/
装饰标题）才交 AI，且都用示意图或姿态 param 钉住。合规。

### 规则三 · 品类替换测试（逐条过 params，确认无写死品类名词）
> 所有 `build_prompt.instruction` 一字一句照 spec「三·规则三表」抽象措辞写（订正 D 防呆），**禁**从逐张段散文摘
> 「面包/裱花/遮阳篷/晾衣绳」等品类名词。逐项：

| step | instruction 结构角色措辞（无品类名词） | 烘焙出 | 换「球类运动社区」出 |
|---|---|---|---|
| `bg_prompt`(11) | 「呼应主题的柔和纹理底，顶部与四周留白供横幅/装饰/标题；底色系取 `primary_color`」 | 暖奶油纹理底 | 球队色纹理底 |
| `bgdecor`(14) | 「在开口位放裹一张情境照的主题相框，形状呼应 `icon_motif`/`vibe_words`」 | 拱窗裹裱花照 | 看台弧顶/记分屏框裹球场照 |
| `fgdecor`(24) | 「顶部一条用 `accent_color`、呼应 `icon_motif` 的主题横幅；四周数枚圆形照片气泡；一簇悬挂/串联的主题小卡片；四角 `icon_motif` 派生小图标」 | 店铺横幅+产品气泡+挂拍立得+面包图标 | 记分横幅+球员气泡+奖牌串+奖杯图标 |
| `badge`(26) | gen_badge 内部 LLM 自选 No.1/Trusted by 型（公式库天生通用，不吃模板 instruction） | No.1 Baking | No.1 Sports Community / Trusted by 50K athletes |
| `title2_prompt`(28) | 「按示意图排一个三级强调标题：中间数字规模最大、两侧文字较小；字色/字体呼应主题」 | Loved by 50K+ Explorers | Joined by 50K+ Players |
| `title0_prompt`(30) | 「按示意图排一个 hero 二级标题：上行常规字号引导语、下行斜体强调主题词组；配一枚呼应 `icon_motif` 的主题小图标/徽标与上下双虚线；字色/字体呼应主题」 | Find your baking tribe | Find your sports crew |
| `t0/t2/t3/wide_final`(30-33) | 文案来自 slogan / 各格 text（项目输入 C 档，本就随项目变） | 各格烘焙文案 | 各格球类文案 |
- **装饰层同守（订正 G#1：无示意图）**：bgdecor/fgdecor 直接 AI 生图，prompt 只写结构角色（相框/圆形气泡/悬挂串卡/横幅/
  角落小图标），**不写死品类名词、不写字**。title2-schema 只钉三级排布骨架，文字由 AI 按主题填。
**结论**：全部 step 的 params 与 title2-schema 内容**无一处写死品类名词**，全为「结构角色 + `icon_motif`/`accent_color`/
`vibe_words`/slogan」。同一份 JSON 换球类社区可出「球队色底 + 看台相框 + 记分横幅 + 奖杯徽记 + 运动感三级标题」，
而非「贴着篮球的面包店」。过 brief 4.4 判据。合规。

---

## 收尾

- 本 plan 覆盖旧版（旧版 3 台手机 + tile2 社交卡已过期）。**默认停下等用户确认**。
- 风险点（交用户/画廊定夺）：① tile1 `place_phone(ai)` 4 个姿态 param 是估算起点、首跑后需微调；
  ② tile2 挂卡簇与底标题间空档偏紧（~269px）；③ 装饰层/tile1 标题层经 3152×1360 放大到 6450 偏软（design 决策 B 已接受）；
  ④ 徽记 overlay_layer 的 offset 摆位需实测微调。
- 下一步：用户确认 03-plan 后进阶段 4 落 JSON；入口带 `--auto` 则直连。

