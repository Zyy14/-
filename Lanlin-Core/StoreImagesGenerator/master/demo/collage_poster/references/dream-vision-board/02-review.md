---
template_id: dream-vision-board
stage: 2
status: draft
depends_on: ["01-spec"]
reference_images:
  - /Users/hql/Downloads/图片/新模板/模板5/20260804-195250.jpeg
  - /Users/hql/Downloads/图片/新模板/模板5/20260804-195309.png
---

# dream-vision-board 独立校验（02-review）

## 视觉重点基线（盲读效果图后、未读 01-spec）

参考为一张 5 格横向连续的 App Store 上架图。每格是独立的竖版叙事，浅青纹理底与蓝色块面形成统一节奏；不是一张必须有跨格主体的连续场景。最合适的范式是「单格高清底图 → `stitch_tiles` → 在宽画布以 PIL 定位元素 → `slice_tiles`」。机模参考图是透明底的立体斜手机，应作为固定素材层，不应让 AI 重画。

| 图 | 一眼焦点 | P0 | P1 | P2 | 不可丢失关系（至多三条） |
|---|---|---|---|---|---|
| 1 | 大幅银色斜机模与其后被遮住的底部大词 | 立体机模 | 大词在机模后、顶部两行短标题 | 星点/浅纹 | 机模从上中部斜贯到底；底词位于最底色块；机模压住底词 |
| 2 | 两张由路线/节点串起的照片愿景卡 | 两张内容卡 | 上小下大、错位递进；虚线路线连接卡与标签 | 圆环/图钉/贴纸 | 卡片尺度必须不同；上卡在左上、下卡在右下；路线引导穿过两卡 |
| 3 | 完整正面手机与顶部两行标题 | 完整手机 | 标题在手机上方；卡片墙 UI 可读 | 星点/小铅笔 | 手机居中且几乎通高；标题不压手机；上浅下深背景 |
| 4 | 两台近景倾斜手机与底部大词 | 前后两台手机 | 前机压后机；底部词在手机后 | 小角标 | 后机偏左上；前机偏右下；两机均裁到画面边缘 |
| 5 | 完整正面手机与顶部两行标题 | 完整手机 | 标题在手机上方；详情页内的大图—状态—进度连续 | 跑步小人/星点 | 手机居中；标题不压手机；底部仍保留深色块面 |

## 差异与核对

### 差异 1：共享段 · 图 2 的卡片尺寸递进
- 文档说的：`gen_cards(count:2, card_w_frac:0.116, centers:[[0.274,0.35],[0.328,0.68]])`；两张卡使用同一个 `card_w_frac`。
- 我看到的：图 2 上方左侧卡明显较小（约单格宽的 52%），下方右侧卡明显更大（约单格宽的 76%）；「上小下大」是 P1 固定关系。
- 判定：不一致。
- 建议：不能用一次 `gen_cards` 维持这个关系，因为该 handler 每次只接受一个共享 `card_w_frac`。改为两次 `gen_cards(count:1)`（约 `0.104` 与 `0.152`，均按整幅 6450 宽口径）后依次 `overlay_layer`，或改用一张由示意图钉住层内比例的 `gen_layer`；保留后画的大卡压在小卡前的层级。

### 差异 2：图 2 · 卡片素材与 `gen_cards` 的输入链
- 文档说的：`build_prompt(theme_photo)` → `gen_theme_photos(theme_count:2)` → `gen_cards`，并由后者摆放双卡。
- 我看到的：图面确实需要主题化照片卡，但 `gen_cards` 只接收一条 `foreground` prompt 与一个或多个 `Image` 参考；`gen_theme_photos` 的产物是 `list[Image.Image]`，不能作为 `gen_cards` 的输入项。
- 判定：文档编了不存在的能力。
- 建议：为卡片另建 `build_prompt(template:"foreground")`，并让 `gen_cards` 输入该 prompt 加至少一张真实 `Image` 参考（可为单张运行时截图或固定的卡片长相示意图）；不要将 `gen_theme_photos` 列表直接传给 `gen_cards`。若要让 `context_photo_subject` 真正影响卡片，须在该 `foreground.content` 中消费它。

### 差异 3：图 2 · 顶部文案的形态与位置
- 文档说的：顶部用 `resolve_layout(centered_top,tile:1)` → `gen_title(pil,block_caps)`，以 `headline_center:(1935,234)` 承载全局 slogan 的精简两行版本。
- 我看到的：图 2 顶部是一条窄的圆角提示/搜索条（约格宽 78%、单行），不是图 3/5 那种占上方大面积的两行海报标题；其余文字是贴在路线节点旁的小标签。
- 判定：不一致。
- 建议：将图 2 标为独立的单行胶囊标题/提示条关系；以单格 `title_decor_layer(text="")` 或本地可定位的预制透明层实现，并把它贴回 tile 1。若仍使用全局 slogan，必须限制为单行窄条，不能复用 `block_caps` 的大标题路线。

### 差异 4：图 1 · 机模倾角方向
- 文档说的：固定机模「逆时针约 10°」。
- 我看到的：机模上端向左、下端向右偏，视觉上为顺时针右倾（约 10°）；机模从接近顶部延至底边。
- 判定：不一致。
- 建议：制备脚本将机模设为顺时针约 10°（以 PIL 的实际旋转符号为准，用生成的透明层目视确认），并使上缘约从 y=80–120 开始、下缘裁到画布底边。单格目标宽约 0.83–0.88；`0.92` 仅在实际 bbox 试贴后保留。

### 差异 5：共享段 / 图 1、4 · 单格 AI 标题层的落地链未写完整
- 文档说的：图 1、4 用各自单格 `title_decor_layer` → `overlay_foreground` 后「贴回」宽图，避免宽画布 AI 字软。
- 我看到的：这个选择符合图面（两处底部大词必须独立于 slogan），但文档没有声明取得单格底图、生成标题层、再按 tile 坐标贴回整幅图的实际 handler 链。
- 判定：文档漏了。
- 建议：在阶段 3 明确为 `slice_tiles(index=0|3)` 取单格 → `build_prompt(title_decor_layer, text="")` → `overlay_foreground`（单格 base、明确安全的竖版 `size`）→ `overlay_layer(anchor:"top-left", offset:[0|3870,0])` 贴回 running wide base；或以等价的 `gen_layer(out_size=[1290,2796])` + `overlay_layer` 完成。不可直接把 `overlay_foreground` 用在 6450 宽底图上，否则它会按整幅拟合，AI 标题会变软且无法限制在单格。

### 差异 6：图 2 · 连接路线的 AI prompt 来源
- 文档说的：`gen_layer(out_size:[1290,2100])` 生成连接节点和路线，但只在叙述中写到 `foreground.content`。
- 我看到的：路线及节点是图 2 的 P1；`gen_layer` 必须收到唯一字符串 prompt，不能自行解释 `foreground.content`。
- 判定：文档漏了。
- 建议：显式增加 `build_prompt(template:"foreground", inputs:[theme], content:"…{connection_motif}…")`，并将该 prompt 作为 `gen_layer` 的字符串输入；让连接层保持无字、原尺寸贴到 `offset:[1290,480]`。

### 差异 7：图 3、5 · 主体/标题/底色块关系
- 文档说的：`centered_top` 的完整正面手机，顶部 `gen_title(pil, block_caps)`，背景为浅上深下的主题色块。
- 我看到的：两图均是顶部两行海报标题、居中的完整正面手机、下部深蓝色场；图 3 的小铅笔/星点、图 5 的跑步小人均为稀疏次要装饰。
- 判定：一致。
- 建议：保持 `resolve_layout` → `place_phone(composite)` → `gen_title(pil)` 的确定性链；装饰只走无字图层，避免覆盖 UI。

### 差异 8：图 4 · 双机层级与底部功能词
- 文档说的：两个内联 layout 的 `place_phone(composite)` 后贴，前机最后以保证压住后机；底部独立功能词在两机之前生成。
- 我看到的：两台近景斜手机的前后遮挡和被压住的底部大词是图 4 的 P0/P1，位置关系与上述层级一致。
- 判定：一致。
- 建议：保留「先底词、后机、前机」顺序，并让后机偏左上、前机偏右下；不要改为 `place_phone(ai)`。

### 差异 9：运行时输入边界
- 文档说的：不绑定截图索引或截图功能语义；仅给各手机提出完整、可读、信息密度等视觉承载条件，图 1 固定机模则明确为用户提供素材。
- 我看到的：效果图不能证明任何运行时截图的索引或业务功能；图 1 的内屏亦属于给定机模素材。
- 判定：一致。
- 建议：保持当前输入边界。图 2 的主题化情境卡不要被表述成必须取某张 runtime screenshot。

## 能力可行性核对（2026-08-05，第 1 次）

按阶段规则运行注册表命令，当前真值为：

```text
handlers: add_frame, ai_image, analyze_theme, bottom_mask, build_prompt, crop_screenshot, edge_fade, gen_badge, gen_cards, gen_layer, gen_theme_photos, gen_title, load_asset, overlay_foreground, overlay_layer, photo_collage, pick_person, place_phone, resolve_layout, slice_tiles, stitch_tiles, top_fade
build_prompt: clash_bg, clean_bg, decor_layer, decorate, decorate_only, foreground, portrait_bg, theme_photo, title_decor_layer
layout_id: centered_top_bleed, centered_top, phone_bottom, phone_bottom_extend_tilt_left, phone_bottom_extend_receive_tilt_right, phone_bottom_extend_more_tilt_left, phone_bottom_extend_receive_more_tilt_right, centered_top_tilt_left, centered_top_overflow_tilt_left, centered_bottom_overflow_tilt_left, top_overflow_tilt_left, centered_top_tilt_right, centered_top_tilt_left_5, centered_top_tilt_right_5, centered_top_overflow_tilt_right, centered_bottom_overflow_tilt_right, top_overflow_tilt_right, centered_top_text_bottom, centered_top_overflow_text_bottom, phone_extend_right_tilt_left, phone_extend_right_flat, phone_extend_receive_tilt_left, phone_extend_receive_flat
text_style_id: big_first, soft_glow, dark_sub, italic_neon, block_caps, gradient_banner, navy_banner_white_shadow, black_pill_rounded_tilted_banner, white_card_purple_stars, yellow_pill_magenta_shadow, pink_banner_white_sub_card, black_pill_rounded
artword style: chat_bubble_gradient, comic_pop_bw, warm_brush_banner
```

- Step types：文档提出的 `load_asset`、`analyze_theme`、`build_prompt`、`ai_image`、`stitch_tiles`、`slice_tiles`、`gen_theme_photos`、`gen_cards`、`gen_layer`、`overlay_layer`、`overlay_foreground`、`resolve_layout`、`place_phone`、`gen_title` 均有对应注册能力；无不存在的 handler type。
- `build_prompt.template`：`clean_bg`、`theme_photo`、`foreground`、`decor_layer`、`title_decor_layer` 全部存在。
- `resolve_layout.layout_id`：`centered_top`、`centered_top_text_bottom` 全部存在；图 4 使用合法的 `params.layout` 内联布局，不依赖未注册 id。
- `gen_title(engine="pil")` 的 `text_style_id:"block_caps"` 存在。
- 未使用 `gen_title(engine="ai_artword")`，故无 `style_id` 待核。
- 结论：枚举/注册表均通过；差异 2 是 handler **输入契约**不成立，而不是枚举不存在。

## 两条硬规则核对

- 规则一（`ai_image` 只打底）：通过。文档仅用 `ai_image(size:"1456x3152")` 生成尚无主体的单格背景；手机、卡片、连接物、装饰、底词均声明走绿幕/PIL 图层。阶段 3 须保持这一点。
- 规则二（位置清晰、示意图与范式匹配）：部分通过。图 1 机模、图 3/5 单机、图 4 双机均有 PIL 坐标；图 2 连接层有尺寸/offset。但图 2 卡片的大小递进未被现有一次 `gen_cards` 表达，且图 1/4 单格 AI 标题层的 slice/贴回链缺失（差异 1、5）。这些订正前不能称全部 P0/P1 已有确定性落点。

## 多实例复用同一 handler / 全局单值陷阱

- `gen_title` 会在图 2、3、5 多次使用，但三个位置均计划使用同一全局 slogan，内容不要求不同，未触发 per-step `params.text` 缺失问题。
- 两个独立底词走各自 `title_decor_layer(text:"")`，不会回落到全局 slogan；它们依靠各自 derive 字段生成不同内容。此点正确，但应按差异 5 明确每个单格层的生成/贴回步骤。

## 审查结论

规格的总体范式、五格 P0、图 1 固定机模边界、图 3/5 的完整手机、图 4 的双机层级，以及 `ai_image` 只打底的策略均与盲读基线一致。需要在阶段 2.5 先订正的高优先级项为：图 2 的卡片大小递进与不可执行的 `gen_theme_photos → gen_cards` 链、图 2 顶部文案形态、图 1 倾角，以及图 1/4 单格底词层的完整合成链。

下一步：主上下文逐条与用户确认本报告，再回写 `01-spec.md` 并标记为 `reviewed`。
