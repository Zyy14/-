---
template_id: blue-security-suite
stage: 1
status: reviewed
depends_on: ["01a-brief"]
reference_images:
  - /Users/hql/Downloads/图片/新模板/模板6/20260806-151841.png
---

# blue-security-suite 识图规格（01-spec）

> 本文档只固化版式关系，不固化当前 App 的安全、清理、浏览或广告业务。手机、标题、内容对象、指标、象征图标和卡片材质均由运行时截图、`app_desc`、`slogans` 与主题分析决定。

## 一、共享段（四张图共用的约束）

### 画布与模式
- 观察：参考是连续横向竖版截图；用户将交付修订为 5 格。
- 分档：固定几何为连续的五联横画布；每格保持独立标题安全区与可切片的手机主视觉。
- 落地：`canvas: {w: 1290, h: 2796, tiles: 5}`；最后 `slice_tiles`，输出 5 张 `1290×2796`。
- 备注：参考仅提供前 4 格；第 5 格是中性的“后置手机 + 前景聚焦卡”收束关系，不指派业务功能。

### 范式决策与视觉重点
- 最终范式：宽画布切图 + `clean_bg → ai_image` 一次打底 + `resolve_layout → place_phone(composite)` 的确定性手机层；卡片用 `gen_cards → overlay_layer`，只有中心象征环绕层走带结构预演图的 `gen_layer → overlay_layer`。
- 效果图证据与未选范式的原因：连续浅底和统一的上方标题节奏要求一张宽底图；手机、浮卡的遮挡须稳定。未选“各格独立展示图”，因难维持跨格一致节奏；未选纯 `overlay_foreground`，因其在宽画布会铺满整幅，无法稳定收在单格；未选后期 `ai_image` 装饰，因其会重绘已完成底图。

| 视觉重点 | 优先级 | 图面证据 | JSON 消费 step | 定位方式（PIL / 示意图 / AI） | 缺失后果 |
|---|---|---|---|---|---|
| 五格连续留白、手机与标题节奏 | P0 | 四格共享浅色科技背景、顶部文案与中下部手机；其中第 1、2 格共用一台斜置手机 | `bg`、`g01_shared`、`phone2..phone4`、`title0..title4` | PIL | 整套不再读作统一上架图组 |
| 格 1 外溢叠卡 | P0 | 手机后、数张倾斜内容卡前压 | `overflow_cards` | `gen_cards` + PIL centers/angles | 失去最强的动态主视觉 |
| 格 2 前景概览卡压手机 | P0 | 大白卡遮住后置手机中部 | `overview_card` | `gen_cards` + PIL center | 前后信息层级消失 |
| 格 3 中心主象征与环绕 token | P0/P1 | 中央大圆符号、周边两个小圆图标 | `symbol_layer` | AI 造透明层；`01-layout-skeleton.png` 作示意图 | 失去最有辨识度的环绕关系 |
| 格 4 屏内对象与前景结果卡对照 | P0/P1 | 屏内重点块被前景卡覆盖并给出状态 | `result_card` | `gen_cards` + PIL center | 不能读出“内容—结果”的递进 |
| 格 5 后置手机与前景聚焦卡 | P0/P1 | 为五联补的中性收束关系 | `focus_card` | `gen_cards` + PIL center | 第五张退化为无签名的重复手机图 |

### 背景策略
- 观察：接近白色的浅色科技底，边缘散布光晕/点阵，主体区保持干净。
- 分档：固定为一张全宽、留白充足的底；主题化的是色相、边缘装饰母题与轻重。
- 落地：`analyze_theme` 一次消费 `shot0..shot3`；`build_prompt(template:"clean_bg", prompt_hint:"...{background_style}...") → ai_image(size:"canvas")` 仅用于最初 `bg`。后续五格装饰都以 `decor_layer → overlay_foreground` 贴回。
- 备注：`background_style` 是 derive 字段，消费者为 `bg_prompt.prompt_hint` 与每格 `decor_prompt.instruction`；不写死浅蓝、点阵或安全图标。

### 视觉转译 → JSON 表

| 参考表现 | 设计作用 | 固定几何 / 视觉关系 | 主题化槽位与来源 | JSON 消费 step / 参数 |
|---|---|---|---|---|
| 横向连续五联 | 统一套图节奏 | `tiles:5`，每格手机与标题各有单格坐标 | `primary_color`、`accent_color`、`vibe_words` | `theme`；`bg_prompt`；`slice_tiles` |
| 跨第 1、2 格的倾斜手机 + 外溢叠卡 | 以一台连续设备承载两格的开场动势 | 手机仅合成一次，右倾并跨越 tile 0→1；tile 0 卡片 center/angle/z-order 固定 | `managed_content_subject`、`content_card_style` derive | `g01_shared`；`overflow_cards_prompt.content` |
| 共享后置手机 + 前景概览卡 | 概览覆盖明细的递进 | tile 1 前卡固定在 [0.03,0.34,0.90,0.30]，压在共享手机前 | `overview_card_story` derive | `overview_card_prompt.content` |
| 中心主象征 + 卫星 token | 以主从与环绕表达一个主题能力 | tile 2 中央区域 + 环绕范围固定 | `hero_metaphor`、`supporting_token_set` derive | `symbol_prompt.content`；以骨架图约束位置 |
| 屏内对象 + 前景结果卡 | 对照出处理/转换结果 | tile 3 的屏内对象区与前卡区前后固定 | `before_after_subject`、`resolution_signal_style` derive | `result_card_prompt.content` |
| 手机后 + 前景聚焦卡 | 通用的收束/强调构图 | tile 4 前卡与小 token 固定 | `focus_card_story` derive | `focus_card_prompt.content` |
| 边缘轻装饰 | 留白不空、但不抢读标题 | 仅落各格边缘，绝不写字 | 基础 `icon_motif`、`vibe_words`、`background_style` | `decor_prompt_i.instruction` + `overlay_foreground`，明确只在第 i 格作画 |

### 标题风格
- 观察：参考为高对比、无衬线、多行短标题，分词粗细有变化；标题与装饰不必咬合。
- 分档：固定是每格顶部的两行以内的短标题容量与留白；文字内容、语气、色彩、字体随运行时输入变化。
- 落地：五个 `gen_title(engine:"pil", text_style_id:"big_first", slogan_index:0..4)` 各读取对应 `g0..g4.headline_center` 和 `theme`。
- 备注：选择本地标题保证 5 格宽画布中的锐利度与单格边界；`big_first` 近似参考的主副层级，不能逐词复刻粗细是可接受折损。

### 四张之间的一致 / 变化约束
- 必须一致：同一个 `theme`、一张宽底图、顶部标题带、稀疏边缘装饰的密度；第 1、2 格共享同一台手机、同一份截图内容和同一右倾角。
- 该变化：第 1、2 格的前景关系分别是外溢叠卡与概览卡；第 3–5 格各自的手机姿态、前景关系、截图承载区域与标题长度可以变化。任何格都不绑定某张截图或 slogan 的业务语义。

## 二、逐张段

### 图 1 · 外溢叠卡主视觉
- 意图：建立“App 能将一组内容组织、发现或推进”的总印象，只规定最强动势，不指定内容类型。
- 前景主体：
  - 观察：第 1、2 格是一台连续的后置手机，整体向右倾斜并跨越两格；三至四张内容卡只在第 1 格前方互相压叠。
  - 分档：固定为手机只合成一次、卡片前压共享手机；手机由 tile 0 延伸至 tile 1，卡片内容、形状内的缩略图与标签主题化。
  - 落地：`g01_shared=resolve_layout(layout:{phone_anchor:"top",phone_top_frac:0.18,phone_height_frac:0.91,phone_overflow:true,phone_extends_next:true,phone_h_shift:0.34,tilt_angles:[10.0],title_center:[0.23,0.12]},tile:0)` → `phone01=place_phone(mode:"composite",inputs:[bg,shot,g01_shared])`，在全宽底图上只执行一次；`gen_cards(count:4,card_w_frac:0.36,centers:[[0.25,0.58],[0.40,0.43],[0.57,0.55],[0.69,0.39]],angles:[-13,-6,5,11],z_order:[0,1,2,3],shadow:{blur:20,opacity:110,offset:[8,16],grow:2}) → overlay_layer`。
  - 备注：对 1290×2796 单格、等比例截图，`resolve_layout` 实取共享屏区 frame 为 `[497,503,1173,2544]`，其中 `[497,503,793,2293]` 位于 tile 0、`[0,503,380,2293]` 延至 tile 1（超出画布底部的部分自然裁切）。`phone_extends_next` 是声明标记，真正的连续性来自这一次对整幅底图的 PIL 合成；卡位置完全由 PIL 定。
- sticker / 装饰：
  - 观察 / 分档：小型完成标记贴在前卡角落是 P1 的“被管理”反馈；其符号不固定。
  - 落地：在 `overflow_cards_prompt.content` 要求每张卡仅可有一个主题化状态微标；`decor_layer` 只在 tile 0 边缘加少量 `{icon_motif}` 装饰。
  - 备注：不写盾牌、勾选或任何安全行业图标。
- 标题区域与排版：`headline_center=(645,234)`，`title_zone=[0.06,0.03,0.42,0.22]`；标题在左上，两行以内；次级文字仅作为 P1 区域 `[0.48,0.73,0.46,0.16]`，阶段 3 决定是否由 slogan 之外的非文字装饰替代。
- 截图承载条件：手机屏幕保持可辨、允许被卡簇遮住中部；不要求清理页或任何固定功能页。
- 几何数字：共享内联 layout 如上，`frame:[497,503,1173,2544]`（由实际 `resolve_layout` 对 1290×2796 截图取得）；卡片数字如上。标题仍为 tile 0 独立安全区，不从共享手机 geom 取标题位置。
- AI 产物落地方式：`ai_image` 只出共享背景；卡片走绿幕 `gen_cards` 后由 PIL 贴回。

### 图 2 · 前景概览卡
- 意图：让用户一眼看到“概览在前、具体内容在后”的信息层级，不预设概览的业务指标。
- 前景主体：
  - 观察：第 1 格延续来的共享手机在后，横向圆角概览卡压在 tile 1 中上部。
  - 分档：前卡位置与覆盖共享手机的关系固定；卡片内中心母题、指标、图标和文案主题化。
  - 落地：不再生成 `phone1`；`overview_card=gen_cards(count:1,card_w_frac:0.90,centers:[[0.50,0.49]],angles:[0],z_order:[0],shadow:{blur:24,opacity:100,offset:[0,16],grow:2}) → overlay_layer`，叠在 `phone01` 之上。
  - 备注：`overview_card_prompt.content` 消费 `{overview_card_story}`；PIL 中心对应 manifest `[0.03,0.34,0.90,0.30]` 的中心。
- sticker / 装饰：
  - 观察 / 分档：卡内一个比其他信息更大的圆形/仪表式母题；固定主从，不固定仪表、盾牌或设备数值。
  - 落地：prompt 要求中心 motif 占卡宽约 30%，其余留给主题化简短指标；装饰层只在 tile 1 的右边缘。
  - 备注：单卡素材的位置由 PIL 定，内部版面由 AI；阶段 1.5 骨架不验内部字。
- 标题区域与排版：`headline_center=(1935,318)`；tile 局部 `title_zone=[0.06,0.03,0.88,0.18]`，两行以内。
- 截图承载条件：后置手机应呈现结构化界面、在前卡边缘仍可读；不要求工具网格或特定功能页。
- 几何数字：后置手机沿用图 1 的共享 `frame:[497,503,1173,2544]` 并在 tile 1 显示其右侧续段；tile 1 标题使用独立 `title_geom1`（只消费其 `headline_center`，不合成第二部手机）；卡中心为 tile 局部 `[0.50,0.49]`。
- AI 产物落地方式：背景后不再 `ai_image`；单张前卡由 `gen_cards → overlay_layer`。

### 图 3 · 中心象征环绕
- 意图：以一个主题核心和周边支撑点表达“中心能力被辅助元素围绕”，不固定隐私、浏览或任何图标语义。
- 前景主体：
  - 观察：手机中部有大圆形主象征，左上与右下各有一个较小圆形 token。
  - 分档：主象征最大、卫星 token 环绕的关系固定；象征物、材质与数量（2–3）主题化。
  - 落地：`g2=resolve_layout(layout_id:"centered_top_bleed",tile:2)` → `phone2`；`build_prompt(foreground,content:"...{hero_metaphor}...{supporting_token_set}...") → gen_layer(out_size:[1290,2796],layer_scope:{kind:"tile",tile:2},contain_anchor:"top") → overlay_layer(anchor:"top-left",offset:[2580,0])`。
  - 备注：这层的最终视觉位置由 AI 决定；阶段 4 必须把 `01-layout-skeleton.png` 作为首个参考图，并要求严格遵守 manifest 的 hero/token bbox 与 z-order。
- sticker / 装饰：
  - 观察 / 分档：主符号外有一条弱环，卫星 token 具有高对比但不压主符号。
  - 落地：同一个 `symbol_prompt` 明写主符号仅落 `[0.27,0.47,0.46,0.25]`、卫星仅落 `[0.10,0.39,0.80,0.49]`，且仅在第五等分中的第 3 格作画，其余纯绿。
  - 备注：不固定无痕帽、眼睛、放大镜、盾牌或颜色语义。
- 标题区域与排版：`headline_center=(3225,318)`；局部 `[0.06,0.03,0.88,0.18]`，两行以内。
- 截图承载条件：手机应留出干净的中部区域作为主象征承载；若截图信息密度高，前景层依旧优先保证象征清晰。
- 几何数字：`frame:[2709,671,1031,2236]`，`headline_center:[3225,318]`，来自 `centered_top_bleed,tile:2`；AI bbox 见 manifest。
- AI 产物落地方式：AI 仅出透明绿幕层，PIL 原尺寸贴回；结构预演图是 P0/P1 的位置约束。

### 图 4 · 屏内对象与前景结果卡
- 意图：用“屏内对象—前景结果”的两层对照传达一次主题化处理或转变，不规定问题和结果是什么。
- 前景主体：
  - 观察：手机内有醒目的对象区，前景横卡覆盖其下方/前方，并带状态符号。
  - 分档：对象在屏内、结果在前景的遮挡顺序固定；对象、结果语义与色彩主题化。
  - 落地：`g3=resolve_layout(layout_id:"centered_top_bleed",tile:3)` → `phone3`；屏内对象承载区采用 manifest `[0.18,0.38,0.64,0.26]`；`gen_cards(count:1,card_w_frac:0.91,centers:[[0.50,0.735]],angles:[3],z_order:[0],shadow:{blur:22,opacity:95,offset:[0,14],grow:2}) → result_card`。
  - 备注：`result_card_prompt.content` 消费 `{before_after_subject}` 与 `{resolution_signal_style}`，并禁止写固定行业词。
- sticker / 装饰：
  - 观察 / 分档：结果卡中有一个状态 mark；固定其“否定/解决/完成”的视觉作用，不固定禁止符号。
  - 落地：prompt 使 mark 居卡片中部 26%×10% 的区域；前景卡 z=4 高于手机 z=1。
  - 备注：不固定橙色问题、蓝色保护或广告样式。
- 标题区域与排版：`headline_center=(4515,318)`；局部 `[0.06,0.03,0.88,0.18]`，两行以内。
- 截图承载条件：任何截图可入手机，但该格最佳是中部有显著对象/卡片的页面；这是视觉建议，不是索引或功能绑定。
- 几何数字：`frame:[3999,671,1031,2236]`，`headline_center:[4515,318]`；结果卡中心 tile 局部 `[0.50,0.735]`。
- AI 产物落地方式：卡片生成与确定性 PIL 摆位；手机和背景不被后续 AI 重画。

### 图 5 · 前景聚焦卡收束
- 意图：以“后置真实界面 + 前置聚焦摘要”结束五联，作为可应用于任何主题的强调页。
- 前景主体：
  - 观察：参考没有第五格；依据用户指定五联而新增，沿用参考中的卡片压手机语法但降低信息密度。
  - 分档：后置手机、前景宽卡、卡内一个中心 token 的关系固定；聚焦内容与 token 主题化。
  - 落地：`g4=resolve_layout(layout_id:"centered_top",tile:4)` → `phone4`；`gen_cards(count:1,card_w_frac:0.84,centers:[[0.50,0.67]],angles:[-2],z_order:[0],shadow:{blur:22,opacity:95,offset:[0,16],grow:2}) → focus_card`。
  - 备注：`focus_card_prompt.content` 消费 `{focus_card_story}`，不得以当前 App 的私密空间、广告拦截等功能代填。
- sticker / 装饰：
  - 观察 / 分档：中心 token 只作为聚焦锚点，不产生额外业务叙事。
  - 落地：token 目标区域 `[0.37,0.59,0.26,0.12]`；仅 tile 4 边缘有不写字的主题小装饰。
  - 备注：该格是模板中新增的关系，须在阶段 1.5 让用户确认结构而非风格。
- 标题区域与排版：`headline_center=(5805,234)`；局部 `[0.06,0.03,0.88,0.16]`，两行以内。
- 截图承载条件：后置手机可展示任意代表性页面，前卡可遮住中下部；不绑定第五张截图的语义。
- 几何数字：`frame:[5289,503,1031,2236]`，`headline_center:[5805,234]`，来自 `centered_top,tile:4`；卡中心 tile 局部 `[0.50,0.67]`。
- AI 产物落地方式：`gen_cards → overlay_layer`；背景与手机均由确定性合成保留。

## 三、编排硬规则的自检结论

- **规则一 · AI 产物一律作图层贴回，`ai_image` 只许打底**：通过。只有共享 `bg` 是 `ai_image`；随后是 PIL 手机、`gen_cards` 卡片层、`gen_layer` 象征层及 `overlay_foreground` 装饰层。
- **规则二 · 位置能交给 PIL 就交给 PIL；示意图只在「位置由 AI 定」时才需要**：通过。第 1、2 格的共享手机由一次 `resolve_layout` + 一次 `place_phone(composite)` 在全宽底图确定性合成，卡片由 `gen_cards` 的 centers/angles/z_order 定位。仅格 3 的复杂主从环绕由 AI 定，必须消费阶段 1.5 的骨架图作示意图。
- **规则三 · 转译完整性**：外溢、覆盖、环绕、对象—结果对照、聚焦收束均保留几何关系，物件/图标/材质分别由 `managed_content_subject`、`overview_card_story`、`hero_metaphor`、`before_after_subject`、`focus_card_story` 消费。比如换成健身 App，外溢卡可变成训练记录，中心象征可变成目标/恢复隐喻，但卡片簇、环绕和遮挡关系不变。
- **规则四 · 首次成图就绪**：所有 P0/P1 都有计划消费 step 与确定性几何；格 3 例外已列出骨架示意图需求。五条 title 都将显式用 `slogan_index:0..4`；阶段 3 的 `sample_project.slogans` 必须提供至少五条，且不赋予索引业务含义。`analyze_theme` 必须唯一且消费 4 张不同 screenshot。

## 四、title 两条路的选定

- [默认] `gen_title(engine=ai_artword)`：未选；宽画布中其单格宽度约束较弱。
- 仅当标题必须与装饰咬合：`title_decor_layer`：未选；会在宽画布放大后变软。
- 纯本地：`gen_title(engine=pil, text_style_id:"big_first")`。
- 本模板选：纯本地 PIL。理由：标题需清晰、可控并受单格边界约束；装饰改走不写字的 `decor_layer`。

## 五、订正记录（阶段 1.5 结构反馈）

- 用户确认的关键更正：第 1、2 格不应各放一台独立手机。应改为**一台向右倾斜、横跨第 1 与第 2 格的共享手机**；该手机是两格之间的 P0 连续锚点，图 1 的外溢卡与图 2 的前景概览卡分别在共享手机前方建立不同层次。须回阶段 1b 重算共享手机的全宽画布 frame、裁切可读区域与两格标题避让区，并更新 manifest 后重渲染。
- 骨架图颜色仅为脚本的元素类别辅助色，并非最终模板颜色或设计决策。后续预览须附图例或以元素标签为主，避免颜色语义造成误解。
- **已确认的中间骨架（用户）**：p1/p2 为一台共享手机，围绕自身中心正向旋转 `20°`；在初始跨格位置基础上累计右移 `100px`、上移 `50px`。p1 外溢卡簇与 p2 概览卡跟随该手机使用同一 `20°` 与位移；p1/p2 标题保持水平，p2 标题在本格右下。p3/p4/p5 的手机与标题均围绕各自中心正向旋转 `4°`；p5 与 p3/p4 复用手机和标题的位置、尺寸与角度。标题最终将是每格 `1290×399` 的透明层，确定性旋转后再贴回；p1/p2 的 AI 只生成前景卡片层，真实截图作为冻结底图，并另作构图参考输入喂给 AI。
