---
template_id: four-panel-showcase
stage: 2
status: draft
depends_on: ["01-spec"]
reference_images:
  - /Users/hql/Downloads/图片/新模板/模板3/20260731-200651.png
---

# four-panel-showcase 校验报告（02-review）

> 干净上下文重读。独立看图、独立跑能力全集，再拿 01-spec 逐项对照。
> 全集取值时间：2026-07-31（现跑 `handlers/__init__.py`、`build_prompt._TEMPLATES`、
> `core.layouts.list_layouts`、`core.text_style.list_text_styles`、`core/title_styles.json`）。

## 能力可行性核对（先取真值，机械核对）

现跑代码得到的当下全集：

- **handlers（18）**：`add_frame` `ai_image` `analyze_theme` `bottom_mask` `build_prompt` `crop_screenshot` `gen_cards` `gen_layer` `gen_theme_photos` `gen_title` `load_asset` `overlay_foreground` `overlay_layer` `photo_collage` `pick_person` `place_phone` `resolve_layout` `slice_tiles`
- **build_prompt template（7）**：`clean_bg` `decor_layer` `decorate` `decorate_only` `foreground` `portrait_bg` `title_decor_layer`
- **layout_id（23）**：`centered_top_bleed` `centered_top` `phone_bottom` `phone_bottom_extend_tilt_left` `phone_bottom_extend_receive_tilt_right` `phone_bottom_extend_more_tilt_left` `phone_bottom_extend_receive_more_tilt_right` `centered_top_tilt_left` `centered_top_overflow_tilt_left` `centered_bottom_overflow_tilt_left` `top_overflow_tilt_left` `centered_top_tilt_right` `centered_top_tilt_left_5` `centered_top_tilt_right_5` `centered_top_overflow_tilt_right` `centered_bottom_overflow_tilt_right` `top_overflow_tilt_right` `centered_top_text_bottom` `centered_top_overflow_text_bottom` `phone_extend_right_tilt_left` `phone_extend_right_flat` `phone_extend_receive_tilt_left` `phone_extend_receive_flat`
- **text_style_id（12）**：`big_first` `soft_glow` `dark_sub` `italic_neon` `block_caps` `gradient_banner` `navy_banner_white_shadow` `black_pill_rounded_tilted_banner` `white_card_purple_stars` `yellow_pill_magenta_shadow` `pink_banner_white_sub_card` `black_pill_rounded`
- **artword style_id（3）**：`chat_bubble_gradient` `comic_pop_bw` `warm_brush_banner`

逐类对照 spec 里出现的每个值：

| spec 里的值 | 类别 | 在全集里？ |
|---|---|---|
| `ai_image` `build_prompt` `resolve_layout` `place_phone` `gen_title` `gen_layer` `overlay_layer` `slice_tiles` `analyze_theme` `load_asset` | handler type | 全部 ✓ 存在 |
| `clean_bg` | build_prompt.template | ✓ 存在 |
| `foreground` | build_prompt.template | ✓ 存在 |
| `centered_top_bleed` | layout_id（栏0） | ✓ 存在 |
| `centered_top` | layout_id（栏1、栏2） | ✓ 存在 |
| `centered_top_text_bottom` | layout_id（栏3） | ✓ 存在 |
| `block_caps` | text_style_id | ✓ 存在 |

**能力可行性核对：全部通过（对照 2026-07-31 现跑全集）。** spec 未引用任何不存在的
handler / template / layout_id / text_style_id。`gen_layer`、`overlay_layer`、`slice_tiles`
三个宽画布关键 handler 均在 18 个全集内，确认存在。

> 注意：能力「名字合法」不等于「用法正确」。下面几条差异全是**合法能力被用错**（几何/文案能力误判），不是名字不存在。

---

## 差异清单（每条四字段）

### 差异 1：四栏各配一句不同标题 —— gen_title 无 per-step 文案覆盖（最重）
- 文档说的：栏0 "Save recipes instantly / All your recipes. Sorted"、栏1 "Stop searching / Start cooking"、栏2 "Save recipes your way"、栏3 "Cooking, hands-free"，即四栏四句不同文案，各走一个 `gen_title`。
- 我看到的：效果图里四栏标题确实文案各异（我独立读图也读到四句不同英文）。但读 `handlers/gen_title.py`：两条引擎（`_render_pil` 第 400 行、`_render_ai_artword` 第 357 行）画的都是 `ctx.shared.slogan`，**没有从 params 读 per-step 文案的任何入口**。`wide-canvas.json` 的 `_doc` 亦明写「四句标题画的都是同一个 shared.slogan（gen_title 无 per-step 文案覆盖）」。
- 判定：**文档编了不存在的能力**（把「按栏改文案」当成 gen_title 能做的事）。
- 建议：本 spec 最重的问题，2.5 必须定夺，二选一：
  - **(A) 认账单文案**：四栏画同一句 `shared.slogan`，靠 **text_style_id 造差异**（宽画布范式，wide-canvas 用 `block_caps` × `yellow_pill_magenta_shadow` 混排）+ layout 让某栏标题落底（栏3）。spec 四段「标题内容」都改成同一句，备注写明折损。
  - **(B) 若产品必须四句不同**：现有 handler 做不到，属能力缺口，须另立 plan 给 gen_title 加 per-step 文案参数——超出「只写 JSON 组模板」边界，需用户拍板。
  - 倾向 (A)：符合「新增模板=只写 JSON」的硬前提。

### 差异 2：栏1 装饰层 `overlay_layer(anchor="center", offset=[1242,294])` 落不到栏1（几何硬错误）
- 文档说的：栏1 生活照层 `overlay_layer(anchor="center", offset=[1242, 294])`，注称「anchor=center 让层在栏1垂直居中，offset x=1242 定位到栏1左缘」。
- 我看到的：读 `overlay_layer.py` 的 `_anchor_xy`（第 52-74 行）——anchor 相对**整幅底图**（full 4968×2688）算，不是相对某个 tile。`"center"` → x=(4968−1290)//2=1839，再 +offset 1242 = **3081**，1290 宽层的左缘落在 x≈3081（栏2/栏3 交界），根本不在栏1（栏1 是 x1242–2484）。「anchor=center 让层在栏1居中」的因果不成立：center 是对整幅居中。
- 判定：**不一致**（对 overlay_layer 的 anchor 语义理解错误）。
- 建议：照 wide-canvas 范式——用**左基锚点 + offset 平移进目标格**：`anchor="top-left"`（或 `"bottom-left"`）+ `offset=[1*格宽+格内x, 格内y]`。要层在栏1水平居中（层宽≈格宽），offset x≈`1242+(1242−1290)/2≈1218`。垂直居中改用底/顶基锚 + 显式 y offset，别指望 `center` 帮你在单格内居中。

### 差异 3：栏2 按钮贴纸 `overlay_layer(anchor="top-right", offset=[3384,400])` 飞出画布（几何硬错误）
- 文档说的：栏2 黄色按钮 `overlay_layer(anchor="top-right", offset=[2484+900, 400])`，即 offset=[3384,400]，注称「贴到手机右上方附近」。
- 我看到的：`"top-right"` 已把 400 宽层的右缘钉到整幅右缘 x=4968−400=4568；再 +offset 3384 = **7952**，整层飞到画布外（右缘 4968），PIL paste 整块裁掉，**栏2 不会出现任何贴纸**。同差异 2，作者把 anchor 当「相对 tile」，又叠了绝对 offset，双重偏移。
- 判定：**不一致**（anchor 相对整幅 + offset 再叠绝对量，飞出界）。
- 建议：改左基锚 + offset：`anchor="top-left"` + `offset=[2*1242+格内x, 格内y]`，格内 x 取手机右侧空位（如 800–1000），得 offset x≈3284–3484、y≈300–500，且须保证 `offset_x + 400 ≤ 4968` 不越界。offset 以 `2*1242` 为基准而非 `2484+900`。

### 差异 4：栏0 徽章位置正确（anchor 唯一用对的一处）
- 文档说的：栏0 徽章 `overlay_layer(anchor="bottom-left", offset=[50, 50])` 贴整幅左下角。
- 我看到的：栏0 是最左格（x0–1242），左下角锚 = 整幅左下角 = 栏0 内，`bottom-left`+小 offset 落 x[50,650] y[2038,2638]，确实在栏0。**这一处 anchor 用对了**，恰因目标格是 tile0（左基锚天然对齐 x=0）。
- 判定：一致。
- 建议：无需改。反衬差异 2/3：只有目标是 tile0 时「不加 tile 偏移的锚点」才对；tile1/2/3 必须显式加 `tile*格宽` 的 offset。

### 差异 5：画布单格 1242×2688（与 wide-canvas 的 1290×2796 不同，但合法）
- 文档说的：`canvas: {w:1242, h:2688, tiles:4}`，full_w=4968。
- 我看到的：效果图确为 4968×2688，4968/4=1242、h=2688，spec 分格算术与图一致。canvas.w 只要是合法单格宽即可；`ai_image(size="canvas")` 读 full_w=4968 取最近合法档，`slice_tiles` 按 tiles=4 切，链路成立。
- 判定：一致。
- 建议：无。仅提示 1242 非 16 倍数（不直接当出图档用，出图走 canvas_to_size 取最近合法档，不阻塞），阶段三留意实测切片宽。

### 差异 6：栏1「无手机仍 resolve_layout 拿 headline_center」用法正确
- 文档说的：栏1 无手机样机，但为拿 headline_center 仍走 `resolve_layout(shot2, centered_top, tile=1)`，frame 返回但不用。
- 我看到的：与 wide-canvas 的 `g1` 一致（那里 g1 也只取 headline_center、手机不摆）。gen_title 强制要 geom.headline_center（gen_title.py 第 123-135 行校验 inputs[1] 必须含 headline_center），故这个「借 resolve_layout 拿中心」的手法成立。
- 判定：一致。
- 建议：无。

### 差异 7：栏0/栏2 都在打完整幅底后又「gen_layer 出 AI 层」——不违规，但要说清顺序
- 文档说的：栏0「ai_image 打底 → gen_layer 徽章 → place_phone → gen_title」；栏2「place_phone → gen_layer 贴纸 → gen_title」。
- 我看到的：这些 `gen_layer` 走的是 `foreground` 模板出**绿幕透明层**再 `overlay_layer` 贴回，属图层路线，不是 `ai_image` 图生图，背景像素级保留。规则一（ai_image 只许打底）不违反。但 spec 把 gen_layer 排在 place_phone **之前/之后**不统一（栏0 徽章在 place_phone 前，栏2 贴纸在 place_phone 后），且贴纸盖手机可能遮界面。
- 判定：一致（无硬违规），提示排序。
- 建议：参照 wide-canvas「标题一律排在全部手机与贴纸之后」的编排纪律——装饰层与手机的前后叠放顺序在阶段三要显式定，避免贴纸压住手机屏幕关键 UI。

### 差异 8：栏1 生活照层 `out_size=[1290,2100]` 与栏1 无手机的构图匹配，尺寸合理
- 文档说的：栏1 生活照 `gen_layer(out_size=[1290,2100])`。
- 我看到的：层宽 1290≈格宽，2100 高约占 h 的 78%，与效果图栏1「中部一张生活照、上下留白给标题」构图相符。gen_layer 的 out_size 由模板作者定、不读 canvas（gen_layer.py 第 26-27 行注释），故 1290 宽合法。
- 判定：一致。
- 建议：无（但落点 offset 见差异 2 需修）。

---

## 两条硬规则核对

### 规则一 · `ai_image` 只许打底
- 结论：**符合**。全 spec 里 `ai_image` 只出现一次——共享段背景策略 `ai_image(size="canvas")` 打整幅 4968×2688 底（那时黑板上还没有需保护的底图）。此后所有 AI 产物全走图层路线：`gen_layer`+`overlay_layer`（徽章/生活照/贴纸，绿幕抠图透明层贴回，背景像素保留）、`place_phone(composite)`（纯 PIL 贴手机）、`gen_title(pil)`（本地画字）。无「底图成型后再 ai_image 图生图」。规则一自检结论（spec 第 154 行）我独立复核一致。

### 规则二 · 位置能交给 PIL 就交给 PIL；示意图只在「位置由 AI 定」时才需要
- 结论：**混合，方向正确但个别落点算错（见差异 2/3）**。手机走 PIL 定位（resolve_layout+place_phone(composite)，tile 参数落格），100% 可控，正确。徽章/生活照/贴纸走 gen_layer 纯 prompt（不给示意图）+ overlay_layer 锚点定位——方向对（装饰位置容忍近似，无需示意图），但**锚点+offset 的具体数值在 tile1/tile2 上算错**（把 anchor 当相对 tile）。spec 第 159 行「装饰近似、手机精确」的定性判断正确，但需修正落点算法：非 tile0 的装饰层，offset 必须 = `tile*格宽 + 格内偏移`。

---

## 宽画布模式专项核对（四个重点）

### 重点 1：宽画布模式是否正确落地（canvas tiles=4 + 整幅背景 + slice_tiles）
- 核对：**正确**。`canvas:{w,h,tiles:4}` + `ai_image(size="canvas")` 出整幅 + 末尾 `slice_tiles` 切 4 张，与 wide-canvas.json 的范式（`bg` 整幅 → 依次叠元素 → `wide_final` → `slice_tiles`）一致。spec 也说明了「outputs:["tiles"]，server 展开成多张」。这套链路对。
- 唯一提醒：spec 未明确列出 `outputs` 和 `slice_tiles` 那个 step 的写法，阶段三要补 `{"id":"tiles","type":"slice_tiles","inputs":[<最后一个gen_title产物>]}` + `outputs:["tiles"]`。

### 重点 2：跨栏对齐（背景小点/图案跨栏连续对齐）技术上能否成立
- 核对：**成立且是正解**。整幅背景一次 `ai_image(size="canvas")` 出图，天然是一整张连续像素，切分只是最后裁 4 刀，故小点/图案在接缝处必然连续对齐——因为它们本就是同一张图上的像素。这是宽画布相对「4 张独立出背景」的核心优势，spec 判断正确。
- 但有现实折损（须在备注写明，spec 已部分写到）：AI 能否真的画出「横跨全幅连续、无竖直分割线」的背景不完全可控，模型可能自行画出四宫格。wide-canvas.json 的 bg prompt 用了大段硬约束压这一点（「绝对不要分成几块/几栏、不要竖向分割线/拼接缝」）。spec 的 prompt_hint 已含类似约束，方向对。**这是 AI 出图的固有不确定性，非编排错误**，人眼画廊复核即可。

### 重点 3：layout_id 在宽画布下的几何（tiles=4 时 resolve_layout 能否按 tile 正确算 frame/headline_center）
- 核对：**能，且 spec 理解正确**。读 `resolve_layout.py` 第 90-130 行：canvas 恒取**单格** `(w,h)`（第 96-97 行），先按单格算 frame/center，再整体 x 平移 `tile*tile_w`（第 117 行 `dx = tile*tile_w`），返回整幅绝对坐标。所以 `centered_top_bleed`/`centered_top`/`centered_top_text_bottom` 配 `tile:0/1/2/3` 能各自落到对应格、手机尺寸与不分格逐像素一致。spec 第 80 行「按单格 1242 算几何、然后 x 平移 tile*1242、返回整幅绝对坐标」与代码完全吻合。
- 与 wide-canvas 对照：wide-canvas 也是这么给手机定位（g0 用 `centered_top_bleed`+tile0、g1 用命名预设+tile1、g2/g3 用内联 layout+tile2/3）。spec 全用命名预设，是命名预设 layout 的合法子集，没问题。
- **注意 headline_center 的 x 是「单格内居中 + tile 平移」**：spec 里 x≈`tile*1242+621`（621=1242/2）的算法与代码一致，栏1 x≈1863、栏2 x≈3105、栏3 x≈4347 都对。

### 重点 4：能力可行性核对（gen_layer/overlay_layer/slice_tiles 是否在全集）
- 核对：**三者全部在 18 handler 全集内**（见上「能力可行性核对」表），确认存在、非杜撰。用法上 gen_layer（出透明层）+ overlay_layer（锚点贴回）的配对与 wide-canvas 的 `stack`/`sticker` → `overlay_layer` 范式一致，正确。唯一问题是 overlay_layer 的 anchor+offset 数值算错（差异 2/3）。

---

## 一致项汇总（证明逐项看过）

| 项 | 判定 |
|---|---|
| 能力全集：所有 handler/template/layout_id/text_style_id 均存在 | 一致 |
| 画布 canvas 4968×2688 / tiles=4 / full_w | 一致（差异5） |
| 背景整幅一张 AI 出图、size="canvas"、跨栏连续 | 一致（重点2） |
| slice_tiles 末尾切 4 张交付 | 一致（重点1，需补 step/outputs） |
| resolve_layout 按 tile 平移 x 算几何 | 一致（重点3） |
| 三个命名 layout_id 在 tiles 下几何正确 | 一致 |
| headline_center 的 x 平移算法 | 一致 |
| 栏0 徽章 overlay_layer(bottom-left) 落点 | 一致（差异4） |
| 栏1 借 resolve_layout 拿 headline_center | 一致（差异6） |
| 栏1 生活照 out_size 尺寸 | 一致（差异8） |
| gen_title 走 pil + block_caps（极简纯黑标题） | 一致 |
| 规则一：ai_image 仅打底 | 符合 |
| 规则二：手机 PIL 精确、装饰 AI 近似（定性） | 符合（落点数值待修） |
| 标题字号宽画布下自动 1/tiles 缩 | 一致（gen_title 内部 `_scale_style_for_tiles`） |

## 不一致 / 硬错误汇总

| # | 问题 | 严重度 |
|---|---|---|
| 差异1 | 四栏四句不同文案，gen_title 无 per-step 文案能力 | **最重**（需用户拍板 A/B） |
| 差异2 | 栏1 overlay_layer anchor=center+offset 落到栏2/3 交界 | 高（栏1 装饰错位） |
| 差异3 | 栏2 overlay_layer anchor=top-right+offset 飞出画布 | 高（栏2 贴纸消失） |
| 差异7 | 装饰层与手机前后叠放顺序不统一 | 中（阶段三定序） |

---

## 下一步

主上下文读本 review，逐条与用户确认（尤其差异1 的 A/B 抉择、差异2/3 的 overlay_layer 落点算法），
确认后回写 `01-spec.md` 并把 status 标 `reviewed`（阶段 2.5）。本阶段不自动改文档。
