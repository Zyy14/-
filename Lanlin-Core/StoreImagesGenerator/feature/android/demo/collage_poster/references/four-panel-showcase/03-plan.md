---
template_id: four-panel-showcase
stage: 3
status: draft
depends_on: ["01-spec"]
---

# four-panel-showcase 编排方案（03-plan）

> 本文档是阶段三编排产出，供阶段四直接照做落成 JSON。

## 一、step 链（宽画布模式 - 单条链路）

**范式：宽画布切图**

整套是**一条链**：analyze_theme → bg(整幅 5160×2796) → 依次叠各栏元素层 → 各栏 resolve_layout + place_phone + gen_title → slice_tiles 切 4 张。

### 加载素材

```
shot1: load_asset(from="screenshots", index=0)  // 栏0 食谱详情页
shot2: load_asset(from="screenshots", index=1)  // 栏1（无手机，仅取 headline_center）
shot3: load_asset(from="screenshots", index=2)  // 栏2 相机扫描页
shot4: load_asset(from="screenshots", index=3)  // 栏3 烹饪步骤页
```

### 主题分析

```
theme: analyze_theme(inputs=[shot1, shot2, shot3, shot4])
```

喂全部截图，一次性确定主题色/字体/母题/氛围，后续全部步骤只读它，四栏风格一致。

### 背景（整幅一张）

```
bg_prompt: build_prompt(
  params={
    template: "clean_bg",
    prompt_hint: "画一张**横向宽幅全景**的干净背景（很宽、很矮的横构图，宽约为高的两倍），用随后提供的App截图提取的同系主题色：柔和同系色沿**水平方向**由左到右自然过渡形成色块分区（如米黄→浅绿→淡紫→米黄），但整幅画面从最左到最右必须是连续不断的一整块，绝对不要分成几块/几栏/几幅拼在一起，不要出现任何竖向分割线、边框、画框、拼接缝。背景上可以有细小的点状或几何图案装饰，但这些装饰必须**横跨整幅画面连续分布、在色块过渡处保持对齐连贯**，营造一体感。上半部与下半部各留出大片干净留白，简约高级、有呼吸感。画面不含任何人物、手机、卡片、手部、文字、UI控件与水印——这是一张纯净底图，后续会在其上叠加内容。"
  }
)

bg: ai_image(inputs=[bg_prompt, shot1], params={size: "canvas"})
```

- `size: "canvas"` 读到 `canvas.full_w=5160`、`h=2796`，取最接近的合法档出图后归一到精确 5160×2796
- 参考图给 shot1（让 AI 提取色系）
- **整幅一张 AI 出图，让小点图案跨栏连续**（宽画布核心能力）

### 栏0 元素层（左下角圆形徽章）

```
badge_prompt: build_prompt(
  inputs=[theme],
  params={
    template: "foreground",
    content: "画面左下角一个圆形徽章，徽章上是与 App 主题相关的标识文字或图案（如食谱类 App 可以是 'No.1 Recipe Keeper' 或厨具图标、宠物类可以是宠物爪印、健身类可以是奖杯等，具体题材依据主题母题自动派生），风格简洁现代，配色跟随主题强调色。徽章占画面左下角约 1/5 区域，上方与右方留出大片空白供手机与标题使用。不要画手机、手部、多余装饰，也不要写 App 名称或其他文字。"
  }
)

badge: gen_layer(
  inputs=[badge_prompt],
  params={out_size: [600, 600], keep_debug_layers: true}
)

bg_with_badge: overlay_layer(
  inputs=[bg, badge],
  params={anchor: "bottom-left", offset: [50, 50]}
)
```

- `gen_layer` 出 600×600 的透明底徽章层（纯 prompt，AI 按主题派生具体内容）
- `overlay_layer` 用左下锚 `bottom-left` + `offset=[50, 50]` 贴到整幅左下角（栏0 内）
- 徽章层**在 place_phone 之前叠**，故手机会压在徽章上方（装饰 → 手机 → 标题 的叠放纪律）

### 栏1 元素层（生活照+贴纸）

```
lifestyle_prompt: build_prompt(
  inputs=[theme],
  params={
    template: "foreground",
    content: "画面中部一张与 App 主题相符的真实生活场景照片（如食谱类 App 出厨房备菜场景、宠物类 App 出宠物互动场景、健身类 App 出运动场景等，具体题材依据主题母题自动派生），右下角或附近一个椭圆形贴纸，贴纸配色跟随主题强调色，风格活泼现代。照片占画面中部主体区域，上下留白供标题使用。不要画手机、手部，也不要写文字。"
  }
)

lifestyle: gen_layer(
  inputs=[lifestyle_prompt],
  params={out_size: [1290, 2100], keep_debug_layers: true}
)

bg_with_lifestyle: overlay_layer(
  inputs=[bg_with_badge, lifestyle],
  params={anchor: "top-left", offset: [1290, 550]}
)
```

- `gen_layer` 出 1290×2100 的透明底生活照+贴纸层（层宽=格宽，层高 2100 < 格高 2796，上留 550 下留 146 给标题）
- `overlay_layer` 用左上锚 `top-left` + `offset=[1290, 550]`：
  - `offset[0] = 1*1290 = 1290`（栏1 左缘，层宽恰好=格宽故占满栏1、不偏移）
  - `offset[1] = 550`（上方留空供标题，层顶边在整幅 y=550 处）
- **anchor 相对整幅底图算，不是相对 tile**（订正差异2）

### 栏2 元素层（黄色按钮贴纸）

```
button_prompt: build_prompt(
  inputs=[theme],
  params={
    template: "foreground",
    content: "一个椭圆形或圆角矩形按钮贴纸，配色跟随主题强调色（如黄色、橙色等），风格简洁活泼，可以有轻微投影或光泽感。不要画手机、手部，也不要写文字。"
  }
)

button: gen_layer(
  inputs=[button_prompt],
  params={out_size: [400, 400], keep_debug_layers: true}
)

bg_with_button: overlay_layer(
  inputs=[bg_with_lifestyle, button],
  params={anchor: "top-left", offset: [3380, 400]}
)
```

- `gen_layer` 出 400×400 的透明底按钮贴纸层
- `overlay_layer` 用左上锚 `top-left` + `offset=[3380, 400]`：
  - `offset[0] = 2*1290 + 800 = 3380`（栏2 左缘 2580 + 手机右侧空位 800，层右缘 3380+400=3780 < 栏2右缘 3870，在栏内）
  - `offset[1] = 400`（手机上方附近）
- **anchor 相对整幅底图算**（订正差异3）
- 按钮层**在 place_phone 之后叠**，故按钮会压在手机上方（装饰 → 手机 → 标题 的叠放纪律）

### 几何解算（4 个 resolve_layout，各按 tile 定位）

```
g0: resolve_layout(inputs=[shot1], params={layout_id: "centered_top_bleed", tile: 0})
g1: resolve_layout(inputs=[shot2], params={layout_id: "centered_top", tile: 1})
g2: resolve_layout(inputs=[shot3], params={layout_id: "centered_top", tile: 2})
g3: resolve_layout(inputs=[shot4], params={layout_id: "centered_top_text_bottom", tile: 3})
```

- 栏0: `centered_top_bleed`（居中吸顶出血）
- 栏1: `centered_top`（虽无手机，但 gen_title 强制要 geom.headline_center，故必须走 resolve_layout）
- 栏2: `centered_top`（居中吸顶）
- 栏3: `centered_top_text_bottom`（手机吸顶、标题在底部）
- **tile 参数**：0/1/2/3，指定本元素归属第几格，resolve_layout 内部先按单格 1290 算几何、再平移 x += tile*1290

### 贴手机（栏0、栏2、栏3，栏1 无手机）

```
p0: place_phone(inputs=[bg_with_button, shot1, g0], params={mode: "composite"})
p2: place_phone(inputs=[p0, shot3, g2], params={mode: "composite"})
p3: place_phone(inputs=[p2, shot4, g3], params={mode: "composite"})
```

- 栏0: 在已叠徽章的底图上贴手机
- 栏2: 在栏0手机底图上继续贴栏2手机（**栏2 按钮贴纸已在 bg_with_button 里，故手机会被按钮压住，符合「装饰 → 手机」纪律**）
- 栏3: 在栏2手机底图上继续贴栏3手机
- 栏1 无手机，跳过（生活照层已叠，标题直接用 g1.headline_center）
- `mode: "composite"` 纯 PIL 确定性，背景像素级保留

### 画标题（4 个 gen_title，各按 tile 定位，四句不同文案）

```
t0: gen_title(
  inputs=[p3, g0, theme],
  params={
    engine: "pil",
    text_style_id: "block_caps",
    text: "Save recipes instantly"
  }
)

t1: gen_title(
  inputs=[t0, g1, theme],
  params={
    engine: "pil",
    text_style_id: "block_caps",
    text: "Stop searching, start cooking"
  }
)

t2: gen_title(
  inputs=[t1, g2, theme],
  params={
    engine: "pil",
    text_style_id: "block_caps",
    text: "Save recipes your way"
  }
)

wide_final: gen_title(
  inputs=[t2, g3, theme],
  params={
    engine: "pil",
    text_style_id: "block_caps",
    text: "Cooking, hands-free"
  }
)
```

- **四句不同文案**：每个 step 配独立的 `params.text`（gen_title 已支持 per-step 文案，订正①已解决）
- `engine: "pil"` + `text_style_id: "block_caps"`（粗黑无衬线全大写，符合效果图极简纯黑风格）
- 字号自动按 `1/tiles=1/4` 缩（gen_title 内部处理，口径为「按单格 1290 算字号」）
- 标题**一律排在全部手机与装饰层之后**，故标题永不被机身/贴纸盖住（统一叠放纪律）
- `wide_final` 是整幅最终图（5160×2796），叠好全部 4 栏元素

### 切片输出

```
tiles: slice_tiles(inputs=[wide_final])
```

- 按格切成 4 张 1290×2796 上架图，按 tile 序从左到右返回列表
- `outputs: ["tiles"]` → 产物是列表，server 展开成 `01_tiles_1.png`…`01_tiles_4.png`

---

## 二、素材清单

### 示意图

**无**。本模板全部装饰元素（徽章、生活照、按钮贴纸）都走纯 prompt 的 `gen_layer`，不给示意图。位置由 `overlay_layer` 的 `anchor` + `offset` 控制（PIL 锚点定位），元素内部细节（徽章文字、生活照场景、贴纸形状）由 AI 自由发挥。这是本模板固有特征：手机精确、装饰近似（效果图未提供装饰示意图，见 spec 三·规则二结论）。

### 截图（4 张，对应 spec 四栏意图）

| 索引 | 变量 | 对应栏 | 意图 |
|------|------|--------|------|
| 0 | shot1 | 栏0 | 食谱详情页（展示核心价值：快速保存食谱） |
| 1 | shot2 | 栏1 | 生活/使用场景页（仅取 headline_center，不贴手机） |
| 2 | shot3 | 栏2 | 相机扫描/保存页（"Save recipes your way"） |
| 3 | shot4 | 栏3 | 烹饪步骤/免手操作页（"Cooking, hands-free"） |

### 机模

**不单独备**。栏0/2/3 都走 `place_phone(mode="composite")` 本地贴机身，无需外部机模素材。

---

## 三、每个 AI 步骤的降级预案

本链有 5 个 AI 步骤：bg（背景）、badge（徽章层）、lifestyle（生活照层）、button（按钮层），以及 gen_title（本地 PIL，非 AI 出图不算）。

| 步骤 | 失败/被拦时 | 结论 |
|------|-----------|------|
| `bg` (ai_image) | 整幅背景是所有元素的地基，出不来则全链无底图 | **这张废掉**，整套失败重跑（背景是必需地基，无降级） |
| `badge` (gen_layer) | 栏0 徽章层出不来 | **少个装饰照样交付**，栏0 仍有手机+标题，缺徽章不影响核心信息 |
| `lifestyle` (gen_layer) | 栏1 生活照层出不来 | **少个装饰照样交付**，但栏1 无手机、仅靠生活照+标题，缺了会显得空。可接受降级但栏1 观感下降；建议实现时若 lifestyle 失败给栏1 补一个轻量占位或容忍空栏 |
| `button` (gen_layer) | 栏2 按钮贴纸出不来 | **少个装饰照样交付**，栏2 仍有手机+标题 |
| `gen_title` (pil) | PIL 本地画字，几乎不失败 | 标题必出（本地渲染，无 AI 依赖）。若配了 `ai_artword` 才有 AI 失败自动回退 pil 的先例；本模板直接用 pil，标题恒定可出 |

**总纪律**：只有 `bg` 出不来才废整套；三个装饰层（badge/lifestyle/button）任一失败都可少个装饰照样交付。gen_title 纯本地必出。

---

## 四、两条硬规则自检结论

### 规则一 · `ai_image` 只在打底出现，此后全图层路线

**✓ 符合。** 整套只有 `bg` 一步走 `ai_image(size="canvas")` 打整幅 5160×2796 背景底。此后全走图层路线：
- 徽章/生活照/按钮走 `gen_layer`（出绿幕透明层）+ `overlay_layer`（PIL 锚点贴，背景像素级保留）
- 手机走 `place_phone(mode="composite")`（纯 PIL 贴，背景保护）
- 标题走 `gen_title(engine="pil")`（本地画字）

全链路无「底图成型后再走 `ai_image` 图生图」的情况。

### 规则二 · 位置由谁定、示意图需求是否匹配

**混合，且示意图需求匹配。**
- **手机**：位置由 PIL 定（`resolve_layout` 出 geom + `place_phone`，tile 参数定位到各栏），100% 可控，不需要示意图。
- **装饰层（徽章/生活照/按钮）**：走 `gen_layer` 纯 prompt（不给示意图），大致位置由 `overlay_layer` 的 `anchor`+`offset` 控制（PIL 锚点），元素内部细节由 AI 自由发挥。这类不用 `overlay_foreground`（那才须钉死示意图），故无示意图需求，匹配。
- **标题**：位置由 PIL 定（`gen_title` 读 geom.headline_center），不需示意图。

结论：全链无 `overlay_foreground`，故无「位置由 AI 定、须钉死示意图」的步骤，示意图需求为零，与素材清单（示意图：无）一致。

---

## 五、几何自检（宽画布关键）

- **画布**：`canvas: {w:1290, h:2796, tiles:4}`，整幅 `full_w=5160`、`h=2796`（项目标准常量，非效果图 4968×2688）
- **格边界**：栏0 x[0,1290]、栏1 x[1290,2580]、栏2 x[2580,3870]、栏3 x[3870,5160]
- **徽章** `bottom-left offset=[50,50]`：左下角，占栏0 内 → ✓
- **生活照** `top-left offset=[1290,550]`：x[1290,2580] 恰占满栏1，y[550,2650] → ✓（anchor 相对整幅算，订正差异2）
- **按钮** `top-left offset=[3380,400]`：x[3380,3780] < 栏2右缘3870，在栏内，y[400,800] → ✓（anchor 相对整幅算，订正差异3）
- **叠放顺序统一**：装饰 → 手机 → 标题（栏0 徽章在手机前、栏2 按钮在手机后压住手机、标题一律最后）→ ✓（订正差异4）

---

**阶段三编排完成**。下一步：用户确认本 plan 后进阶段四落盘 `templates/four-panel-showcase.json`。
