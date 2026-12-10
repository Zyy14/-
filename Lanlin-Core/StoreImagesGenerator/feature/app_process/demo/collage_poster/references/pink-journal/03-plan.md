---
template_id: pink-journal
stage: 3
status: draft
depends_on: ["01-spec", "01-layout-manifest.json"]
---

# pink-journal 编排方案（03-plan）

## 最终范式与重点映射

- **范式：宽画布切图**。画布固定为 `1290x2796 x 5 = 6450x2796`；先出一张单格背景 `1456x3152`，再由 `stitch_tiles` 重复拼五次，最后由 `slice_tiles` 交付五张图。背景可复用，所有主体均在整幅画布上按绝对坐标叠放。
- **P0/P1 映射**：`tile-0/hero-photo` → `top_hero_layer` / `top_hero_faded`；`tile-0/lower-title-and-orbit` → `lower_title_decor_layer`；`tile-1/phone` → `p1`，`tile-1/progressive-photo-cards` → `progress_cards`；`tile-2/front-phone` → `p2`，`tile-2/badge` → `no1_badge`；`tile-3/wrapped-phone` → `p3`，中间标题 → `title3`；`tile-4/feed-phone` → `p4`。
- 图 2 的手机是**唯一有意跨格**的确定性主体：右缘从 tile 1 越过 tile 1/tile 2 接缝约 20% 手机宽。其余层不跨格。
- 图 1 上层和下层可在 y=1734--1957 的区域重叠；AI 永远不生成项目标题、说明文字或 UI。

## 共享前置链

| id | type | inputs | 关键 params |
| --- | --- | --- | --- |
| `shot0`--`shot3` | `load_asset` | 无 | `from:"screenshots"`, `index:0..3`，四张不同运行时截图 |
| `local_model` | `pick_person` | 无 | `gender:"female"`, `index:0`, `distinct_group:"pink-journal-hero"`。仅图 1 Hero 与图 1 下方人物缩略图使用。`screen_model` 与 `cards_model` 分别从本地池选择不同人物。 |
| `screen_model` | `pick_person` | 无 | `gender:"female"`, `index:1`, `distinct_group:"pink-journal-screen"`。四张截图内换图统一使用该模特，框外 UI 不变。 |
| `cards_model` | `pick_person` | 无 | `gender:"female"`, `index:2`, `distinct_group:"pink-journal-cards"`。图 2 情境卡若出现人物使用该模特作为身份参考；也允许无人物物件情境。 |
| `screen0..3` | `replace_screen_photo` | `shot0..3,local_model` | 自动识别每张截图内最大的真实照片并换成本地模特主题生活照；`min_area_frac:0.05,safe_top_frac:0.08,corner_radius_frac:0.04`。只回填照片框，框外 UI 像素不变；未找到合格照片或生成失败时原样回退。手机布局与卡片参考统一消费这些处理后的 screenshot。 |
| `wheat` | `load_asset` | 无 | `path:"references/badge/wheat_laurel.png"` |
| `theme` | `analyze_theme` | `shot0,shot1,shot2,shot3` | `color_saturation:"high"`；不写死单一标题色。`gen_title` 依据同一主题样式组合 `title_text_color`（主体填充）、`accent_color`（描边）与 `primary_color`（阴影），四个 slogan 共用这套角色配色，不因所在 tile 改变。派生 `background_art_direction`、`floating_motif`、`hero_scene`、`journal_section_title`、`journal_entry_types`。 |
| `bg_prompt` | `build_prompt` | `theme` | `template:"clean_bg"`；生成一张高亮暖粉编辑底：细白星点、柔光、边缘小母题、标题与主体区安静；禁止人物、手机、卡片、UI、文字和大景物。 |
| `bg_tile` | `ai_image` | `bg_prompt` | **`size:"1456x3152"`**，单格档，不得使用 `canvas`。 |
| `wide_bg` | `stitch_tiles` | `bg_tile` 重复五次 | 从左到右硬拼成 `6450x2796`。 |

## 图 1：人物日记开场（tile 0）

范式为“背景锁死的透明层 + AI 标题装饰层”，对应 `tile-0/top_hero`、`lower_title_decor`、`title`。

| id | type | inputs | 关键 params / 几何 |
| --- | --- | --- | --- |
| `hero_guide` | `load_asset` | 无 | `path:"references/pink-journal/03-hero-composition-guide.png"`；钉死全宽编辑照片域 x=0..1290、y=420..1930，照片到达左右边缘；底部标记为 PIL fade。 |
| `top_hero_prompt` | `build_prompt` | `theme` | `template:"foreground"`。详见 Prompt 编排表。 |
| `top_hero_layer` | `gen_layer` | `top_hero_prompt,hero_guide,local_model,shot0` | `out_size:[1290,2796]`、`layer_scope:{kind:"tile",tile:0}`、`contain_anchor:"top"`、`content_bounds:[0,300,1290,1930]`、`keep_debug_layers:true`。AI 决定照片内容与人物身份；PIL 裁出实际 alpha 内容后 cover 到固定照片框，消除 AI 坐标漂移。 |
| `top_hero_faded` | `edge_fade` | `top_hero_layer` | `bounds:[0,300,1290,1930],top:0.15,bottom:0.15,left:0,right:0`。照片框高 1630px，PIL 从固定框上下边各做约 244px（15%）的透明度渐变。 |
| `with_top_hero` | `overlay_layer` | `wide_bg,top_hero_faded` | `anchor:"top-left",offset:[0,0]`。 |
| `lower_title_decor_prompt` | `build_prompt` | `theme` | `template:"title_decor_layer"`、`text:""`；由 `{journal_section_title}` 指定下方英文分区标题，并与日记装饰同层生成。 |
| `lower_title_decor_layer` | `gen_layer` | `lower_title_decor_prompt,hero_guide,local_model,screen1,screen2` | `out_size:[1290,2796]`、`layer_scope:{kind:"tile",tile:0}`、`contain_anchor:"bottom"`、`keep_debug_layers:true`；恢复参考图的稀疏节奏：一条中部标题、约三个小型圆角照片/entry token、少量边缘星点，保留大面积粉色呼吸区；绝不扩展成满屏卡片墙或密集下半区。 |
| `with_lower_title_decor` | `overlay_layer` | `with_top_hero,lower_title_decor_layer` | `anchor:"top-left",offset:[0,0]`。与上层 Hero 重叠为预期。 |
| `g0` | `resolve_layout` | `shot0` | 内联 layout：`phone_anchor:"top",phone_top_frac:0.18,phone_height_frac:0.80,title_center:[0.5,0.084]`，`tile:0`。只作顶部 slogan 的几何真源。 |
| `title0` | `gen_title` | `with_lower_title_decor,g0,theme` | `engine:"pil",text_style_id:"big_first",color_mode:"theme_title_text_color",slogan_index:0`。顶部项目 slogan 由本地 PIL 渲染。 |
| `after_tile0` | `overlay_layer` | `with_lower_title_decor,title0` | `anchor:"top-left",offset:[0,0]`。下方 AI 标题装饰层与 Hero 重叠为预期。 |

图 1 没有旋转元素。`edge_fade` 是已注册的纯 PIL handler；其顶部/底部渐变直接满足本地模特 Hero 的后处理要求。

## 图 2：连续护理记录（tile 1）

范式为“宽画布上单台确定性手机 + 卡片层分离”，对应 `tile-1/phone`、`progress_cards`、`title`。

| id | type | inputs | 关键 params / 几何 |
| --- | --- | --- | --- |
| `g1` | `resolve_layout` | `shot1` | 内联 layout：`phone_anchor:"top",phone_top_frac:0.18,phone_height_frac:0.80,phone_overflow:true,phone_h_shift:0.26,tilt_angles:[-2],title_center:[0.5,0.084]`，图 2 手机顶部向右倾斜 2°。 |
| `p1` | `place_phone` | `after_tile0,shot1,g1` | `mode:"composite"`。手机正放，PIL 定位。 |
| `progress_prompt` | `build_prompt` | `theme` | `template:"foreground"`；出三张彼此完全分离、无文字的圆角绿色系记录卡素材，外观由 `{journal_entry_types}` 决定；引用 screenshot 仅作主题/UI 质感参考。 |
| `progress_cards` | `gen_cards` | `progress_prompt,local_model,screen0,screen1,screen2` | `count:3,card_w_fracs:[0.040,0.058,0.076],centers:[[0.230,0.29],[0.238,0.49],[0.252,0.73]],angles:[7,5,3],z_order:[0,1,2]`。宽度按整幅 6450 归一，对应约 258/374/490px；照片卡从左上向左下逐级变大，并以确定性层级压在手机前。卡片若出现人物必须保持 `local_model` 同一身份；允许用无人物物件情境补充不同场景。 |
| `with_progress_cards` | `overlay_layer` | `p1,progress_cards` | 无 `anchor`，卡片层已是整幅 `6450x2796` 透明层。 |
| `title1` | `gen_title` | `with_progress_cards,g1,theme` | `engine:"pil",text_style_id:"big_first",color_mode:"theme_title_text_color",slogan_index:1`。标题中心 `(1935,234)`。 |

图 2 视觉方向为正放，`tilt_angles:[0]`，不涉及符号转换。

## 图 3：时间回顾与 No.1（tile 2）

范式为“宽画布上的确定性手机 + 透明徽章层”，对应 `tile-2/phone`、`badge`。

| id | type | inputs | 关键 params / 几何 |
| --- | --- | --- | --- |
| `g2` | `resolve_layout` | `screen2` | 内联 layout：`phone_top_frac:0.00,phone_height_frac:0.80,phone_overflow:true,tilt_angles:[-7]`，图 3 机模再下移 4% 高度。无标题 step。 |
| `p2` | `place_phone` | `title1,shot2,g2` | `mode:"composite"`。手机贴顶并向上出血 336px。 |
| `no1_badge` | `gen_badge` | `wheat,theme` | `out_size:[560,330]`、`fit_mode:"alpha_contain"`；保留 provider 原始透明徽章为 `dbg_no1_badge.original.png`，再裁 alpha 内容等比 contain，禁止拉伸压缩。 |
| `after_tile2` | `overlay_layer` | `p2,no1_badge` | `anchor:"top-left",offset:[3280,2447]`，徽章底边保持在 tile 2 末端。 |

旋转口径：视觉“顶部向右 8°” → `resolve_layout.tilt_angles` 为负值，预设实际为 `-8`。本格没有跟随的 `overlay_layer.rotation_deg`，无跨 API 符号复制风险。

## 图 4：单手机纵向环绕出血（tile 3）

范式为“全确定性的单手机 + PIL 标题”：同一部手机从底部出画，其连续部分在顶部出现；中部空隙放标题。**无 `gen_layer`、`ai_image`、`overlay_foreground`、第二截图或第二手机。**

| id | type | inputs | 关键 params / 几何 |
| --- | --- | --- | --- |
| `g3` | `resolve_layout` | `shot3` | 内联 layout：`phone_anchor:"top",phone_top_frac:0.54,phone_height_frac:0.80,phone_overflow:true,wrap_axes:["y"],title_center:[0.5,0.42]`，`tile:3`。 |
| `p3` | `place_phone` | `after_tile2,shot3,g3` | `mode:"composite"`。完整手机先绘制；越过 tile 底部的部分以同一 sprite 平移一个 tile 高度，贴在该 tile 顶部。 |
| `title3` | `gen_title` | `p3,g3,theme` | `engine:"pil",text_style_id:"big_first",color_mode:"theme_title_text_color",slogan_index:2`；标题中心在 tile 内 `(645,1174)`。 |

图 4 无旋转、无 AI 层；标题位于同一部手机的上下连续截面之间。

## 图 5：内容流管理（tile 4）

范式为“宽画布上的单台确定性手机 + 本地标题”，对应 `tile-4/feed_phone`、`content_flow`、`title`。**无 AI 前景。**

| id | type | inputs | 关键 params / 几何 |
| --- | --- | --- | --- |
| `g4` | `resolve_layout` | `shot3` | `layout_id:"centered_top",tile:4`；预计 frame `[5289,503,1031,2236]`，标题中心 `(5805,234)`。 |
| `p4` | `place_phone` | `after_tile3,shot3,g4` | `mode:"composite"`。手机完整正放；截图自身的纵向信息密度承载内容流。 |
| `title4` | `gen_title` | `p4,g4,theme` | `engine:"pil",text_style_id:"big_first",color_mode:"theme_title_text_color",slogan_index:3`。 |
| `tiles` | `slice_tiles` | `title4` | 输出 5 张 `1290x2796` 图。 |

图 5 无旋转、无 AI 前景，也不绑定任何 screenshot 的业务语义。

## 素材清单

| 路径 / 输入 | 用途 | 阶段 4 工作 |
| --- | --- | --- |
| `references/pink-journal/03-hero-composition-guide.png` | 图 1 两个 AI 层的共同位置示意图；固定标题安全区、Hero bbox、下层装饰 bbox、重叠区，禁止写行业物件。 | 新建 PIL 示意图及其 `_make_hero_composition_guide.py`。 |
| `references/badge/wheat_laurel.png` | 图 3 强制 No.1 桂冠的形态素材。 | 已存在，直接复用。 |
| 本地 female model 池 | 全套人物身份参考。 | `pick_person` 运行时选一位；Hero、屏内照片、图 1 下方人物缩略图及图 2 情境卡只要出现人物都必须保持同一身份，不能新增第二位人物。 |
| 四张运行时 screenshots | 唯一 theme 输入；手机内容、图 2 卡片主题参考、图 4 两块 UI 的确定性裁切。 | 至少四张；不绑定固定业务页面；应有一张纵向信息较密的截图可供图 5。 |
| `shared.slogans[0..3]` | 图 1 顶部、图 2 标题、图 4 中部标题、图 5 顶部标题。 | `sample_project.slogans` 必须提供四条非空样例；不提供 `params.text`。图 1 下方分区标题由 AI 的 `journal_section_title` 生成，不属于项目 slogan。 |

## AI Prompt 编排表

| step | 模板 / 参数 | 模板专属 prompt 与固定关系 | 主题化槽位、素材、交付语言 |
| --- | --- | --- | --- |
| `bg_prompt` | `clean_bg.prompt_hint` | 明亮高饱和的连续 App Store 背景，颗粒、星点和圆润边缘母题稀疏漂浮；没有人物、手机、UI、卡片、logo 或文字。 | `{background_surface}` / `{floating_motif}` 来自 `theme`；不生成文字。 |
| `top_hero_prompt` | `foreground.content` | “Use the composition guide exactly. On pure green, create one friendly adult local-model person in the app-specific moment suggested by `{hero_scene}`. Keep the same identity as the supplied local model. Person fills only x=8–92%, y=18–70% of the tile; leave the upper title band and lower slogan band clear. Natural editorial lighting, no phone, no UI, no logos, no labels, no letters, no extra person.” | `{hero_scene}` 来自 `theme`；`hero_guide` 钉位置、`local_model` 钉身份、`shot0` 仅作主题参考；不生成文字。 |
| `lower_title_decor_prompt` | `title_decor_layer.text:""` | “Use the composition guide exactly. On pure green, render `{journal_section_title}` as one large English-only 2–5 word title in a bold, rounded display sans with substantial stroke weight and solid letterforms. Never use thin, light, hairline, narrow, condensed, or delicate lettering; the title must survive alpha extraction and compositing. Generate its surrounding entry tokens, tiny photo-like thumbnails and floating motifs in the same layer. No other readable words, UI, phones, or person.” | `{journal_section_title}` / `{journal_entry_types}` / `{floating_motif}` 来自 `theme`；`hero_guide` 固定区域，`shot1/shot2` 只作主题参考；标题和装饰同层生成。 |
| `hero_title_prompt` | `title_decor_layer.text:""` | “Within the guide's top title zone, render `{hero_top_title}` as a large English-only 1–3 word theme title. Do not add any other words, letters, numbers, UI, phones, or person.” | `{hero_top_title}` 来自 `theme`；AI 自拟标题不属于项目 slogan。 |
| `progress_prompt` | `foreground.content` | “On pure green, make exactly three separate rounded record-card objects, each with a green-dominant theme-colored surface, distinct silhouette and shadow-free edge; ample green gaps between every object. No text, no digits, no phone, no person, no connected card edges.” | `{journal_entry_types}` 来自 `theme`；`shot0..2` 只作视觉参考；不生成文字。 |

## AI 步骤的质量门与降级

| step | quality_gate | 降级预案 |
| --- | --- | --- |
| `top_hero_layer` | `threshold:78,max_attempts:3,strategy:"best_of_all"`；references: `hero_guide` 与本地模特；rubric：单一同身份人物、全宽编辑照片到达左右边缘、腰部以上或更近、上下安全带干净、无 AI 渐变；hard fail：小悬浮肖像、照片不够全宽、AI 自画底部渐变、多人物或身份替换。 | 评分检查参考设计语言与构图关系，而不只检查“有一个人”。 |
| `lower_title_decor_layer` | `threshold:70,max_attempts:3,strategy:"best_of_all"`；references: `hero_guide`；rubric：下层带内有一条清晰英文分区标题，与周边装饰构成同一层，无 UI/人物或额外文字；hard fail：标题缺失/不可读、多于一组可读文字、UI 或人物。 | 失败时首图不合格；保留 `dbg_lower_title_decor_layer`，阶段 5.5 修改 prompt/guide 后复跑。 |
| `progress_cards` | `threshold:78,max_attempts:3,strategy:"best_of_all"`；references: `shot0,shot1,shot2`；rubric：三张分离照片卡、三个不同当前 App 情境、白色圆角边、无文字/手机；hard fail：卡片相连、UI 面板代替照片卡、可读文字或照抄护肤内容。 | 尺寸、下行节奏和压手机关系由 PIL 的 `card_w_fracs/centers/z_order` 保证。 |
| `no1_badge` | 不配质量门：handler 内有固定麦穗参考、动态文案与自身抠绿链；首跑以 debug 层视觉验收。 | 失败时图 3 不合格，因为右下 No.1 是 P0；阶段 5.5 仅调整 badge 参数/素材后复验。 |

质量门只挂在非确定性 AI step；候选图永远是评分第一张。`hero_guide` 在阶段 4 写入上述素材路径，使资产引用可解析。

## 转译与首次成图自检

1. `ai_image` 仅用于单格背景；其后所有 AI 产物均为绿幕透明层，真实 UI 与背景不被 AI 重画。
2. 位置由 PIL 定：所有手机、图 2 卡片、图 3 桂冠、图 4 单手机周期环绕、所有运行时 slogan。AI 只决定背景/照片/卡片/装饰的视觉内容；图 1 两层由 guide 固定内部区域。
3. 固定关系保持：五格统一视觉底纹、图 1 全宽照片底部 PIL 渐隐、图 2 左侧递增卡压在右侧出血手机前、图 3 顶出血手机 + 右下桂冠、图 4 一台手机下出血并从顶部续接且标题在中间、图 5 单台底部出血手机。
4. 所有项目输入的 slogan 都用显式 `slogan_index`：图 1 顶部 `0`、图 2 `1`、图 4 `2`、图 5 `3`；没有依赖 `shared.slogan` 的设计回退。图 1 下方由 `journal_section_title` 驱动的 AI 标题装饰层，图 3 无项目 slogan。
5. 图 2 为正放；图 3 的 `tilt_angles:-8` 已按“顶部向右”为负值映射。没有把此值复制给 `overlay_layer.rotation_deg`。

## 阶段 4 交接

阶段 4 只创建 `templates/pink-journal.json`、`references/pink-journal/03-hero-composition-guide.png` 及其必要 PIL 生成脚本；不得改 Python handler。落盘后做 JSON 结构校验、真实画廊运行，并进入阶段 5 视觉 QA。
