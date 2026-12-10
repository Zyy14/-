---
template_id: journey-map
stage: 1
status: reviewed
depends_on: ["01a-brief", "01-visual-signatures"]
reference_images:
  - /Users/hql/Downloads/图片/新模板/模板9/20260810-145237.jpeg
---

# journey-map 识图规格（01-spec）

## 一、共享段

### 画布与模式

- 观察：五张竖图由窄浅色分隔带区分，共用明亮天空/云层视觉系统；背景不是像素连续全景，但空气感连续。
- 分档：固定几何为五格与分隔节奏；固定视觉关系为统一天空系统；天空颜色、云形、微型图标和场景语义为主题化槽位。
- 落地：`tiles: 5`，单格 `1290x2796`，全幅 `6450x2796`；单格背景生成后 `stitch_tiles` 为宽画布，末尾 `slice_tiles`。
- 备注：单格背景用合法单格档 `1456x3152`，避免超宽 AI 底图被压糊；背景先完成，之后不再用 `ai_image` 重画。

### 范式决策与视觉重点

- 最终范式：宽画布切图 + 背景锁死 + AI 素材分层 + PIL 确定性摆位。
- 证据：tile-0 有越界地球/飞机，tile-1 有三张倾斜人物卡压住截图，tile-2/3/4 以大截图和上下交替标题形成递进。基础展示范式无法表达 tile-0/1；整幅 AI 重画无法保证真实截图；纯卡片范式不能表达后三格大截图。

| 视觉重点 | 优先级 | 图面证据 | JSON 消费 step | 定位方式 | 缺失后果 |
|---|---|---|---|---|---|
| 地球/路径/人物环绕组 | P0 | `globe-route-portraits` | `hero_world_layer`、`hero_portrait_cards` | AI 生成形态，PIL 按 manifest 贴回 | 首格失去模板识别度 |
| 三张倾斜照片压住竖向截图 | P0 | `destination-card-collage` | `collage_cards` + `overlay_layer` | `gen_cards` 后 PIL centers/angles/z-order | 第二格退化成普通手机图 |
| 后三格大截图与上下交替标题 | P0/P1 | tile-2..4 accepted groups | `g2/g3/g4`、`p2/p3/p4`、`t2/t3/t4` | `resolve_layout` + PIL | 叙事节奏消失 |
| 编号圆圈与路线/主题物件 | P1 | 三组标题、两组装饰 | 本地编号装饰层 + 主题装饰层 | PIL/受限 AI region | 步骤感与旅行式节奏减弱 |

### 背景策略

- 观察：高明度蓝色空气背景、白云边缘、深浅交替标题带，主体始终占主导。
- 分档：背景连续性/安全区/密度为固定结构；具体场景与物件跟随主题。
- 落地：一个 `analyze_theme` 派生 `journey_background`、`world_metaphor`、`photo_scene`、`progress_motifs`；`build_prompt(clean_bg)` 消费 `journey_background` 后只生成单格底图，`stitch_tiles` 五次重复并保留窄分隔层。
- 备注：禁止可读文字、手机、人物和大地标进入背景；P0 质量门引用 `evidence/overview.png`。

### 视觉转译 → JSON 表

| 参考表现 | 设计作用 | 固定几何 / 视觉关系 | 主题化槽位与来源 | JSON 消费 step / 参数 |
|---|---|---|---|---|
| 地球、路线、三个人物圆片 | 局部经历汇入宏观主题 | 一大圆形世界位于中段，三个人物环绕，路线穿行 | `world_metaphor` + 四个独立 `pick_person` | `hero_world_prompt/layer`、`hero_portrait_prompt/cards` |
| 三张白框人物照片压住截图 | 形成浏览与发现的拼贴 | 上左、右中、下左三卡，均顶部向右，前后层叠 | `photo_scene` + 三个不同本地人物 | `collage_cards` centers/angles/z_order |
| 大截图上下交替 | 展示产品证据并形成节奏 | tile-2/4 下出血，tile-3 上出血 | 四张换人后截图 | `resolve_layout` + `place_phone(composite)` |
| 编号圆圈 + 两行标题 | 建立连续步骤 | tile-2/4 顶部，tile-3 底部 | 外部 slogans；颜色来自 theme | `gen_title(engine=pil)` + 本地编号装饰 |
| 主题小物与指标徽章 | 补充进展感 | 只占 tile-1 右下，位于照片组之后 | `progress_motifs` | `footer_decor_prompt/layer` |

### 标题风格

- 观察：首格上标题为重型圆润无衬线、关键词强调；首格下标题与后三格为白色高对比编辑式衬线，细阴影，无实心承托；后三格带线性编号圆圈。
- 分档：字形类别、行数、白字与高对比背景关系固定；具体标题文字与主题色来自项目输入。
- PIL 候选比较：`editorial_clean` 最接近白色编辑式衬线与干净两行结构；`block_caps` 的全大写粗无衬线不符；`big_first` 的首词尺寸层级过强；`soft_glow` 的发光效果不符。
- 落地：四个运行时标题槽均用 `gen_title(engine:"pil", text_style_id:"editorial_clean", color_mode:"theme_title_text_color")`，显式唯一 `slogan_index: 0..3`。tile-0 把上下双标题合并为三行主标题消费 0，tile-2/3/4 分别消费 1/2/3，以适配项目创建流程按四张截图提供四条 slogans 的输入契约。
- 备注：`theme_title_text_color` 以标题色填充、强调色描边、主色阴影，维持高对比角色关系；不使用宽画布有越界风险的 `ai_artword`。

### 一致 / 变化约束

- 必须一致：天空空气感、白框照片、标题字形路线、主题色角色、编号圆圈、圆角截图框。
- 应变化：每格主体位置、截图页内容、照片场景、主题小物和标题上下节奏。
- 输入硬约束：四张截图先各自绑定 `pick_person`（同 `distinct_group`、不同 `index`）并通过 `replace_screen_photo`，再进入唯一 theme 与任何截图消费者；五个 slogans 非空、两两不同且仅由 `slogan_index` 取值。

## 二、逐张段

### 图 1 · 宏观旅程主视觉

- 意图：把个人内容放入一个更大的主题旅程，建立探索与积累的第一印象。
- 前景主体：`globe-route-portraits` 原样保留圆形世界、三个人物环绕、路线穿行和右侧出血；`world_metaphor` 只改变世界物件、场景和材质。
- 装饰：移动物件沿路线位于前景，主题化但不得变成独立大主体。
- 标题：上方三行槽使用 `slogan_index:0`，吸收参考下方标题的文案层级；下方独立标题区域作为显式输入能力折损，不再额外读取第五条文案。
- 几何：见 manifest；AI 只出透明层，PIL 按 tile-0 偏移与 z-order 贴回。
- AI 落地：`gen_layer`/`gen_cards` 后 `overlay_layer`，不重画背景。

### 图 2 · 层叠内容拼贴

- 意图：让用户感到多个内容片段能被连续浏览和串联。
- 前景主体：换人后截图 0 作为中后层竖向面板；三张不同人物主题照片以白框卡片压在其上。
- 装饰：右下主题物件与指标徽章只占 tile-1，不横跨其他格。
- 标题：本格不新增大标题，维持参考图以拼贴和指标为主的密度。
- 几何：照片顶部均向右；`gen_cards.angles` 使用最终图层口径正值 `+17/+17/+15`。因 handler 以整幅 6450 宽归一化，三卡 centers 约为 `[[0.234,0.165],[0.235,0.78],[0.358,0.435]]`、`card_w_fracs:[0.084,0.118,0.116]`，不涉及 `resolve_layout.tilt_angles` 符号复制。
- AI 落地：照片只生成形态/场景，位置由 `gen_cards` 的 centers/angles/z_order 确定。

### 图 3 · 大截图 + 顶部步骤标题

- 意图：突出创建、整理或编辑核心对象的操作心智，但不绑定截图具体语义。
- 前景主体：换人后截图 1，直立、底部出血，占 tile-2 中下区。
- 标题：顶部两行 `slogan_index:1`，线性编号圆圈在左。
- 几何：内联 `resolve_layout`，`tile:2`，`phone_top_frac:0.23`、`phone_height_frac:0.78`、`phone_overflow:true`、`title_center:[0.50,0.10]`；直立，无符号换算。
- AI 落地：无 AI 主体定位；`place_phone(composite)`。

### 图 4 · 顶部截图 + 底部步骤标题

- 意图：表达持续追踪、累积或查看进展的长期价值，不绑定具体页面。
- 前景主体：换人后截图 2，直立、顶部出血，占 tile-3 上部。
- 标题：底部两行 `slogan_index:2`，编号圆圈在左。
- 几何：内联 `resolve_layout`，`tile:3`，`phone_top_frac:-0.05`、`phone_height_frac:0.78`、`phone_overflow:true`、`title_center:[0.50,0.87]`；直立。
- AI 落地：`place_phone(composite)`。

### 图 5 · 大截图 + 顶部收束标题

- 意图：以成果或下一步行动收束整套叙事，不绑定具体转化页。
- 前景主体：换人后截图 3，直立、底部出血，占 tile-4 中下区。
- 标题：顶部两行 `slogan_index:3`；仍保持参考顺序的末格收束。
- 几何：内联 `resolve_layout`，`tile:4`，`phone_top_frac:0.23`、`phone_height_frac:0.78`、`phone_overflow:true`、`title_center:[0.50,0.10]`；直立。
- AI 落地：`place_phone(composite)`。

## 三、编排硬规则自检

- 规则一：`ai_image` 只生成尚无保护对象的背景；之后所有 AI 产物走透明层并由 PIL 合成。
- 规则二：截图、照片卡、标题、地球组最终位置均由 PIL 数字或 manifest 指定；AI 不自由决定跨格位置。
- 规则三：固定关系保留“宏观世界包裹个人片段、三卡压屏、截图/标题上下递进”；`world_metaphor`、`photo_scene`、`progress_motifs` 分别由 theme 派生并被对应 prompt 消费。换成健身 App 时，地球可变为成长轨迹盘，旅行照变为训练场景，行李物件变为里程/徽章，但圆形世界、三卡层叠和递进节奏不变。
- 规则四：每个 P0/P1 都有确定性元素或专属透明层；截图只受承载条件约束，slogan 仅绑定版面槽位，没有写死业务文案。

## 四、title 路线

- 本模板选择纯本地 `gen_title(engine=pil)`，`text_style_id: editorial_clean`，`color_mode: theme_title_text_color`。
- 理由：宽画布上本地标题清晰、落点可控；参考主体标题以干净白色编辑式字体为主，不要求标题与装饰咬合。`ai_artword` 的单格宽度约束不足，`title_decor_layer` 会在宽画布缩放后变软。

## 五、订正记录

- 2026-08-16 自动模式接受 `02-review.md` 五项建议：拆分首格双标题；换算宽画布卡片几何；明确背景接缝；以固定尺寸地球层表达跨格；将截图 frame 精确比例列入真实 QA。
