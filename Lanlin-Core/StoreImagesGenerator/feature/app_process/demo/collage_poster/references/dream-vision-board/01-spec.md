---
template_id: dream-vision-board
stage: 1
status: reviewed
depends_on: ["01a-brief"]
reference_images:
  - /Users/hql/Downloads/图片/新模板/模板5/20260804-195250.jpeg
  - /Users/hql/Downloads/图片/新模板/模板5/20260804-195309.png
---

# dream-vision-board 识图规格（01-spec）

> 本文档承接已补充的 01a-brief。几何以 `resolve_layout` 在标准单格 1290×2796、`tiles=5` 下实取为准；卡片簇才使用归一化几何。图 1 的用户机模原图为 1892×2217 的带透明区 PNG（主体 bbox `(336,67)-(1569,2097)`）；后续需要把它作为固定素材归档到本模板 `references/`，而不是让模型重画。

## 一、共享段（五张图共用的约束）

### 画布与模式
- 观察：参考是一张五格并排、每格独立叙事但共享海报节奏的长图。
- 分档：固定几何为五个连续竖格；固定关系为“认识目标—收集行动灵感—规划步骤—创建打卡—跟进进度”的横向故事；具体配色、照片主题与装饰母题主题化。
- 落地：`canvas: {w:1290, h:2796, tiles:5}`，整幅 `6450×2796`；最终 `slice_tiles` 从左到右切为 5 张。
- 备注：不沿用参考的 1433×579 尺寸。背景采用单格高清底图后 `stitch_tiles` ×5：五格是连续叙事而非必须跨缝的单一场景，避免整幅 AI 底图在 6450 宽时被降采样变糊。

### 范式决策与视觉重点
- 最终范式：宽画布切图 + 单格背景 `stitch_tiles` + 本地手机/卡片层分离。
- 效果图证据与未选范式的原因：五格需要一次输出并维持相邻色块和层级节奏，故不能是五条互不相关的基础展示链；图 2 的双卡及连接路径须由 `gen_cards`/PIL 固定，不能交 AI 重排；图 1 的特殊机模是用户素材，图 4 的双机必须两次 `place_phone(composite)`，故不采用 `place_phone(ai)` 或 AI 整张重画。`ai_image` 仅用于五张尚未承载主体的单格底图。

| 视觉重点 | 优先级 | 图面证据 | JSON 消费 step | 定位方式 | 缺失后果 |
|---|---|---|---|---|---|
| 五格目标行动叙事 | P0 | 横向连续的 5 张 App Store 图 | `stitch_tiles`、各 tile 的几何/标题层、`slice_tiles` | PIL | 失去套图识别度 |
| 图1给定立体斜机模压住底部功能词 | P0/P1 | 银色大机模跨中下部，字在其后 | 原样 `load_asset(hero_mockup)`→`overlay_layer` | PIL | 失去 hero 的独特可信度 |
| 图2两张主题卡的连接路径 | P0/P1 | 大小错落内容卡，连接标记与引导线 | 两次 `gen_cards(count=1)`→`overlay_layer`；连接装饰 `gen_layer`→`overlay_layer` | PIL（卡位置/层级）；AI 仅出卡内容/连接物外观 | 只剩普通照片海报 |
| 图3/5完整黑框手机 | P0 | 正面完整 UI 是主焦点 | `resolve_layout`→`place_phone(composite)` | PIL | 截图可读性下降 |
| 图4两台叠放黑框手机 | P0/P1 | 后机露边、前机压住后机，均裁边 | 两个 `resolve_layout(layout=…)`→两次 `place_phone(composite)` | PIL | 失去“创建/编辑”冲击感 |
| 图1/4独立底部功能词 | P1 | 不等同 slogan 的超大单词，被手机遮压 | 单格 `title_decor_layer`→`overlay_foreground`→`overlay_layer`，均在对应手机之前 | AI 生成字形；PIL 按格贴回 | 若复用 slogan，会错失功能海报关系 |

### 背景策略
- 观察：每格有轻盈的浅色留白与高对比底部/中部色块；并非必须锁定天蓝与皇家蓝。
- 分档：固定“明浅上区 + 主题主色的块面/渐变 + 主体前压”的关系；`primary_color`、`accent_color`、`vibe_words` 决定色彩和材质。
- 落地：`build_prompt(clean_bg, inputs=[theme], prompt_hint="单张竖版、上方有干净标题留白，中下部有一块主题主色的柔和高对比色场；带轻盈细纹/空气感，不画文字、手机、卡片或人物")` → `ai_image(size="1456x3152")` 一次，再 `stitch_tiles(inputs=[bg,bg,bg,bg,bg])`。`analyze_theme` 不设 `override`。
- 备注：单张底图重复拼接会保住纹理风格，但不会伪造跨格物体；跨格连续性由相邻色块、同主题装饰和五格层级实现。

### 视觉转译 → JSON 表
| 参考表现 | 设计作用 | 固定几何 / 视觉关系 | 主题化槽位与来源 | JSON 消费 step / 参数 |
|---|---|---|---|---|
| 蓝白分区与底部撞色 | 给标题和机模建立前后层 | 上浅下深/局部色块，主体压在色块上 | 基础 `primary_color`/`accent_color`/`vibe_words` | `bg_prompt.prompt_hint`，由 `clean_bg` 消费 |
| 五格认识→收集→规划→创建→跟进 | 形成连续产品故事 | 每格一个焦点，首/四格底部功能词，三/五格顶部标题 | `story_role`（derive：为目标打卡产品给可画的短功能叙事）；全局 slogan | 各标题层 instruction 使用 `{story_role}`；常规标题 `gen_title` 使用 slogan |
| 图1特殊立体手机 | 建立 hero 可信度 | 倾斜大机模从中段压至底边，底部字在其后 | 用户机模是项目输入；截图显示内容不由模型替换 | `hero_mockup_layer` 固定透明层 → `overlay_layer` |
| 图2内容卡—连接标记—进展路径 | 将灵感转成行动 | 两张卡上小下大、错位重叠；连接物落在卡边/路径节点 | `context_photo_subject`、`connection_motif`（derive），基础 `accent_color`/`icon_motif` | `theme_photo.instruction`、`foreground.content` 填 `{…}`；`gen_cards.centers/angles/z_order` |
| 图3/5手机内的卡片/进度详情 | 让截图成为信息主角 | 上方标题、下方完整竖直手机；图5大图—状态—进度连续 | 截图是项目输入，不额外生成图5照片 | `place_phone(composite)`；`gen_title` |
| 图4双机叠放 | 强化创建/编辑动作 | 后机偏左上，前机偏右下，后→前层叠；底部词在二者后 | 两张任意运行时截图；`story_role` 提供词义 | 两组内联 `resolve_layout` + `place_phone`；先合成功能词层 |
| 手帐式散点 | 给视线提供节奏而非锁定手帐皮肤 | 只保留“内容周边的少量主题节点/路线”；不锁图钉、虚线、白边 | `connection_motif`、`icon_motif`、`vibe_words` | `gen_layer(foreground)` 与 `decor_layer` 的无字 instruction |

### 主题化槽位与标题风格
- 观察：参考中各格有不同功能文案，但 `ProjectInput` 只有一个 `slogan`；用户特别要求图 1、4 底词不依赖 slogan。
- 分档：`analyze_theme.params.derive` 声明 `story_role`（目标打卡的行动阶段短语）、`hero_feature_word`（1–3 词的价值/目标词）、`create_feature_word`（1–3 词的创建/记录词）、`context_photo_subject`（目标相关情境图片主体）、`connection_motif`（可替代图钉/虚线的连接与推进符号）。
- 落地：`hero_feature_word` 和 `create_feature_word` 由各自 `title_decor_layer.instruction` 真实消费，`story_role` 由图 2 连接层与图 3/5 装饰 prompt 消费，`context_photo_subject` 由 `theme_photo` 消费，`connection_motif` 由图 2 `foreground`/无字 `decor_layer` 消费。常规标题选 `gen_title(engine="pil", text_style_id="block_caps")`，从 `shared.slogan` 取字，以 `title_text_color`/主题色派生配色。
- 备注：两个独立功能词没有通用 LLM 文本 handler；采用 `title_decor_layer(text="")`，让该层依据 derive 字段生成短词和艺术字。它是专属图层、不会改变底图；若模型拼字不稳，阶段 4 可回退为由项目方在 JSON `text` 固定的词，但会牺牲自动主题化。

### 五张之间的一致 / 变化约束
- 必须一致：同一份 `theme` 提供主题色、字体倾向、装饰母题与轻盈节奏；普通黑色手机框；无字装饰层不重复绘制标题。
- 该变化：每格手机姿态、标题位置、情境卡照片和连接物；所有 screenshot 只按“可读的完整手机承载”使用，模板不绑定其索引语义。

## 二、逐张段

### 图 1（tile=0）· hero：把目标变成可行动的打卡计划
- 意图：先让人理解这是一款围绕目标采取行动并持续打卡的 App；顶部为可选 slogan，底部为独立价值词。
- 前景主体：
  - 观察：固定银色大机模倾斜贯穿中下部；机身压住底部大字。
  - 分档：机模几何/层级是固定；机模为用户项目输入；底词主题化。
  - 落地：给定机模 PNG 的透视、位置和倾角均是用户确认的最终素材事实；阶段 4 仅把原 PNG 放入 tile0 的透明图层，不重旋转、不重排透视，随后 `load_asset`→`overlay_layer(anchor="top-left")`。底词链明确为：`slice_tiles(index=0)` 取单格底图 → `title_decor_layer(text="", instruction="只在本格底部生成一个巨大、清晰的 1–3 词 {hero_feature_word} 功能词；保持标题在手机之后的视觉层，其他区域纯绿")`→`overlay_foreground` → `overlay_layer(anchor:"top-left", offset:[0,0])` 贴回宽图，再叠机模。
  - 备注：固定机模内屏是用户给定素材，不能按运行时截图替换；机模的原始透视与位置不得改动。
- sticker / 装饰：少量 `icon_motif` 派生的星点/方向节点，只落顶部和两侧留白；`decor_layer` 无字输出。
- 标题区域与排版：顶部可用 `gen_title(pil, block_caps)` 取 slogan；底部独立功能词不取 slogan。
- 截图承载条件：机模内的既有 UI 保真；不要求某张运行时截图填入。
- 几何数字：顶部标题几何 `layout_id:"centered_top_text_bottom", tile:0`，`frame:(129,55,1031,2236)`（不用于贴机模），`headline_center:(645,2560)`（仅作底部词后备）。
- AI 产物落地方式：单格背景是唯一 `ai_image` 打底；功能词/装饰均为绿幕图层贴回，机模由 PIL 制备层叠回。

### 图 2（tile=1）· 将目标灵感串成行动路径
- 意图：表现用户把与目标有关的情境、物件或成果素材收集起来，并连接为下一步行动。
- 前景主体：
  - 观察：两张白边/圆角照片卡上下错位，上小下大。
  - 分档：双卡数量、尺度递进、重叠和卡—路径连接固定；照片主题与卡片材质随主题变。
  - 落地：为小卡和大卡各建 `build_prompt(foreground)`，内容消费 `{context_photo_subject}`，要求“独立、无文字的主题行动内容卡，圆角卡片带克制白边，主体完全分离于纯绿背景”。两次 `gen_cards(count:1)` 分别以 `card_w_frac:0.104, centers:[[0.274,0.35]], angles:[-8]` 和 `card_w_frac:0.152, centers:[[0.328,0.68]], angles:[6]` 产出透明层；依序 `overlay_layer`，后画的大卡压住小卡。两张卡均由 AI 生成与主题有关的情境内容，但位置、尺寸递进和层级由 PIL 固定。
  - 备注：效果图的拍立得白边降级为可随主题变化的圆角内容卡；这是用户确认的通用化处理。
- sticker / 装饰：`build_prompt(foreground, content="无文字的 {connection_motif} 节点与一条进展路线，连接两张卡且保持纯绿背景")`→`gen_layer(out_size:[1290,2100])`，再 `overlay_layer(anchor:"top-left",offset:[1290,480])` 固定落 tile1；不锁图钉/虚线。
- 标题区域与排版：顶部是窄的单行圆角提示条，不复用图 3/5 的大标题路线。`slice_tiles(index=1)` 取单格，`title_decor_layer(text="")` 使用 `{story_role}` 生成短提示条，经 `overlay_foreground` 后 `overlay_layer(offset:[1290,0])` 合回宽图。
- 截图承载条件：不承载 App screenshot；仅生成主题情境卡，不能把它误当作固定功能截图。
- 几何数字：标题 `frame:(1419,503,1031,2236)`（未用），`headline_center:(1935,234)`；卡中心与倾角如上，均为模板归一化数。
- AI 产物落地方式：主题照片/卡片样式由 AI 出素材，`gen_cards`/`overlay_layer` 用 PIL 摆位；连接层原尺寸由 PIL 贴到 tile1。

### 图 3（tile=2）· 规划每一个下一步
- 意图：展示目标可拆成卡片/分类/下一步并在 App 内浏览。
- 前景主体：
  - 观察：正面完整手机居中，屏内卡片墙为重点。
  - 分档：手机居中和标题在上固定；界面完全是项目输入。
  - 落地：`resolve_layout(shot, layout_id:"centered_top", tile:2)`→`place_phone(mode:"composite")`，再绘制标题。
  - 备注：普通黑色框架由现有 composite 手机能力提供。
- sticker / 装饰：在手机外边缘少量画 `{connection_motif}`/`icon_motif` 派生的节点，`decor_layer`→`overlay_foreground`，只在整幅从左数第 3 格作画、其余格纯绿、不写任何文字。
- 标题区域与排版：`gen_title(pil, block_caps)`，`headline_center:(3225,234)`，只承载 slogan；不能假定 runtime screenshot 必然是“分类页”。
- 截图承载条件：任意信息密度较高但仍可读的完整竖版截图。
- 几何数字：`layout_id:"centered_top", tile:2`，`frame:(2709,503,1031,2236)`。
- AI 产物落地方式：手机/标题 PIL；无字装饰绿幕层贴回。

### 图 4（tile=3）· 创建一条可执行的打卡记录
- 意图：展示创建/编辑一项目标或打卡时，可输入细节并附上视觉信息；双机体现操作深度。
- 前景主体：
  - 观察：两台近景倾斜手机叠放，后机从左上露出，前机从右下压住；底部是被手机遮挡的大功能词。
  - 分档：双机数量、相对位移、倾角、后→前层级和裁边固定；两张截图、功能词具体语义主题化。
  - 落地：`slice_tiles(index=3)` 取单格底图 → `title_decor_layer(text:"", instruction:"只在本格最底部生成巨大、清晰的 1–3 词 {create_feature_word} 功能词，其他区域纯绿；词必须位于两台手机之后")` → `overlay_foreground` → `overlay_layer(anchor:"top-left", offset:[3870,0])` 合回宽图。随后两次合法 `resolve_layout` + `place_phone(composite)` 依序合成后机与前机，选定已注册 overflow tilt layout，另以 PIL 透明手机层 `overlay_layer.offset` 完成相对位移；后机先贴、前机后贴。
  - 备注：这是用户明确要求的 PIL 定位，不使用 AI 叠手机；两图不绑定具体 screenshot index。
- sticker / 装饰：只允许背景细纹和两三个 `icon_motif` 角标，不能遮挡表单/照片区域。
- 标题区域与排版：底部独立功能词；不使用全局 slogan。若 AI 字形失败，保留空白并由后续固定 `params.text` 兜底。
- 截图承载条件：两张完整竖版截图均可，优先一张表单/记录页和一张相关详情页，但模板不强制其索引或语义。
- 几何数字：后机 `frame:(3806,335,1160,2516)`，前机 `frame:(4076,699,1083,2348)`（均为 `tile:3` 的整幅绝对坐标）；两者 `headline_center` 不用于标题。最终布局 id 必须从已注册布局中选择，不能把内联伪参数写入 `resolve_layout`。
- AI 产物落地方式：底词是预先叠回的绿幕图层；双机为两次 PIL `place_phone`，前机最后贴保证遮挡。

### 图 5（tile=4）· 持续跟进目标进度
- 意图：以完整详情页收束，说明从一张目标故事入口到进度/里程碑都可持续跟踪。
- 前景主体：
  - 观察：正面完整手机，屏内上半大图、下半状态/进度信息连续；该大图是 App 截图的一部分。
  - 分档：手机构图和“故事—状态—进度”层级固定；所有内屏像素都是项目输入。
  - 落地：`resolve_layout(shot,layout_id:"centered_top",tile:4)`→`place_phone(composite)`。
  - 备注：不走 `gen_theme_photos`、不替换或重画截图内大图。
- sticker / 装饰：顶部/侧边只加一两个 `icon_motif` 派生的完成节点，`decor_layer`→`overlay_foreground` 限定从左数第 5 格；不写字。
- 标题区域与排版：`gen_title(pil,block_caps)` 在 `headline_center:(5805,234)`，使用 slogan。
- 截图承载条件：任意含单一目标详情、大型视觉入口和可见进度/状态的完整截图；不绑定该截图运行时索引。
- 几何数字：`layout_id:"centered_top",tile:4`，`frame:(5289,503,1031,2236)`。
- AI 产物落地方式：手机和标题均 PIL；装饰为绿幕图层贴回。

## 三、编排硬规则的自检结论

- **规则一 · AI 产物一律作图层贴回，`ai_image` 只许打底**：结论：合规。`ai_image` 只生成尚未放主体的单格背景；后续主题卡/连接物/装饰/功能词全经 `gen_theme_photos`、`gen_cards`、`gen_layer` 或 `overlay_foreground` 出透明图层，再由 PIL 合成。没有在底图或手机完成后调用 `ai_image` 重画。
- **规则二 · 位置能交给 PIL 就交给 PIL；示意图只在位置由 AI 定时才需要**：结论：图 1 机模由制备脚本的固定坐标定位；图 2 卡片由 `centers/angles/z_order` 定位，路线层由 `gen_layer.out_size`+`overlay_layer.offset` 定位；图 3/5 单机由命名 layout；图 4 双机由两组内联 layout。AI 只决定卡片照片、连接物外观和稀疏装饰内部形状，均不要求示意图。功能词层由 AI 决定字形，位置受单格底图及“只在底部”约束；若首次成图漂移，应在阶段 4 增加单格 title schema，而非改让 AI 重画底图。
- **规则三 · 转译完整性**：结论：固定的是五格叙事、卡片递进与连接、机模层级、双机叠放、底词被遮压、完整详情手机；`context_photo_subject`/`connection_motif`/颜色/材质随主题变。换成学习目标 App 时，图2可变成课程/作品的内容卡，连接物变书签或阶段节点，图5仍显示学习目标详情和完成进度；五格节奏、卡片递进和手机层级不变。
- **规则四 · 首次成图就绪**：结论：全部 P0/P1 均有消费 step 和确定性落点；唯一待制备素材是图1用户机模的整幅透明层。截图仅受“完整手机可读/详情层级”约束，没有在 JSON 固定索引与功能语义。

## 四、title 两条路的选定

- 常规顶部标题：`gen_title(engine="pil", text_style_id="block_caps")`，理由是宽画布下清晰、位置精确，且可跟 `title_text_color` 主题配色变化。
- 图 1 / 图 4 独立功能词：`title_decor_layer(text="")` + `overlay_foreground`，在**各自单格**处理后用 `overlay_layer` 贴回，避免宽图 AI 字软；理由是这两个词必须独立于 slogan 且随主题生成。
- 配对：所有其他 AI 装饰均走 `decor_layer`（明确不写字），避免重复生成标题。

## 五、订正记录（阶段 2.5 回写）

- 2026-08-05：用户确认采纳图 2 卡片/路线/顶部提示条与两处底词链的订正；图 1 给定机模保持原样。图 4 改为使用已注册 layout + PIL 图层 offset，不使用内联伪参数。

## 六、迭代事实（2026-08-05，优先于以上历史方案）

- 图 1 只读取 `hero_mockup_source.png`；`hero_mockup_layer.png` 是错误的历史中间产物，禁止作为模板输入。
  机模经 Gemini 贴入运行时第一张截图后，成品以精确 `1892×2217` 像素贴回宽画布的左边缘，垂直居中。
- 图 1、图 4 的撕纸标题和图 2 的路线/卡片组合都先按完整单格 `1290×2796` 生成，再按该格左上角原尺寸贴回；
  只有撕纸内部的可见内容落在底部区域。图 1、图 4 的撕纸必须复用相同的标题处理与尺寸口径。
- 所有模型自行生成的可见文案（功能词、slogan、胶囊和图 2 小标签）必须仅为英文，不得有中文或混排；这一
  语言约束必须同时出现在 theme derive 来源和消费它的 prompt。
- 图 1、图 3、图 5 顶部标题复用同一标题参考风格和 y 基线；图 4 双机保留后机顶部约 5% 的关系，但整体缩小。
