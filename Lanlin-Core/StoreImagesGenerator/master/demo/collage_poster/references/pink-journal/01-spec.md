---
template_id: pink-journal
stage: 1
status: reviewed
depends_on: ["01a-brief"]
reference_images:
  - /Users/hql/Downloads/图片/新模板/模板8/20260810-145219.jpeg
---

# pink-journal 识图规格（01-spec）

## 一、共享段（五张图共用的约束）

### 画布与模式

- 观察：参考为五个竖格组成的一套展示图；背景语言一致，主体主要落在各自格内。
- 分档：固定几何为五格同主题画布；每格仍为标准 1290×2796。手机/UI 可按运行时构图需要跨相邻接缝，但这不是参考图必须复刻的 P0 关系。
- 落地：`tiles: 5`，运行时画布为 `{w:1290,h:2796,tiles:5}`、整幅 6450×2796；最后一步 `slice_tiles` 输出五张图。已核实 `Canvas`、`resolve_layout.tile`、`stitch_tiles` 和 `slice_tiles` 都以任意正整数 `tiles` 工作；现有 `pink-beauty-diary-control.json` 也是五格实证，并非 capability gap。
- 备注：背景采用一张单格 `ai_image(size:"1456x3152")` 后以 `stitch_tiles` 重复拼五次，避免 6450 宽整幅 AI 图被放大变软；后续 PIL 图层保留可跨接缝的能力，但默认不要求跨格。

### 范式决策与视觉重点

- 最终范式：宽画布切图为主；单格背景硬拼锁死，真实 UI 一律 `resolve_layout` + `place_phone(composite)`，不确定性前景走 `gen_layer` → `overlay_layer`。
- 效果图证据与未选范式的原因：参考要求五张视觉一致的竖图，宽画布便于复用同一背景并批量切片；主体以单格确定性合成为主，同时保留可选的跨格 UI 能力。卡片层分离只适合图 2 的小卡，不足以组织整套叙事；背景锁死是本范式的局部合成策略而非替代范式。

| 视觉重点 | 优先级 | 图面证据 | JSON 消费 step | 定位方式 | 缺失后果 |
|---|---|---|---|---|---|
| 五格统一背景与批量切片 | P1 | 参考五图共用粉色视觉系统 | `wide_bg`、各 `g*`、`slice_tiles` | PIL | 失去整套图的一致节奏 |
| 护肤日志人物开场 | P0 | 图 1 人物与记录拼贴 | `hero_layer` → `overlay_layer` | AI 区域 + 骨架示意 | 首格失去情感入口 |
| 连续记录卡簇 | P1 | 图 2 三张错位小卡 | `gen_cards` + `overlay_layer` | PIL `centers/angles/z_order` | 失去“持续记录”节奏 |
| 时间回顾主机 + No.1 桂冠 | P0 | 图 3 大主机及底部桂冠 | `p2`、`badge`、`badge_place` | PIL | 中段核心叙事与强制母题消失 |
| 上主界面 / 下详情面板上溢 | P0 | 图 4 两层独立 UI | `p3`、`detail_layer`、`detail_place` | PIL layer bbox | 错读成前后对照，丢失新布局 |
| 内容流收束 | P0 | 图 5 纵向多卡内容流 | `p4` | PIL | 结尾无法表达管理/回顾 |

### 背景策略

- 观察：全幅粉色颗粒渐变、星点与圆润主题小物；标题留白与 UI 分开。
- 分档：固定为连续柔和底纹和每格顶部标题安全区；颜色、装饰物、材质随主题变化。
- 落地：`analyze_theme(derive={background_surface,floating_motif,hero_scene,journal_entry_types,progress_moments,temporal_metaphor,entry_detail_fields,library_item_scene})`；`build_prompt(clean_bg, prompt_hint:"…{background_surface}…{floating_motif}…")` → 单格 `bg_tile` → `stitch_tiles`。每个单格专属装饰层的 instruction 明写“仅在从左数第 N 格”。
- 备注：只在打底使用 `ai_image`；其后不让 AI 重画已合成背景或真实 UI。

### 视觉转译 → JSON 表

| 参考表现 | 设计作用 | 固定几何 / 视觉关系 | 主题化槽位与来源 | JSON 消费 step / 参数 |
|---|---|---|---|---|
| 五格连续画布 | 连续阅读 | 5×1290 横向、最后统一切片 | `background_surface`、`floating_motif`，由 `analyze_theme.derive` | `bg_prompt.prompt_hint`、`wide_bg=stitch_tiles` |
| 人物被标题与日记条目包围 | 情感开场 | 人物上中部；底部圆形缩略与胶囊围住日记标题 | `hero_scene`、`journal_entry_types` | `hero_prompt.content` → `hero_layer`，仅 tile 0 |
| 三张斜向小卡 | 连续行动 | 左低右高递进，卡片压在 tile 1 主机前 | `progress_moments` | `progress_prompt.content`；`gen_cards.centers=[[.22,.57],[.36,.47],[.51,.64]]`、`angles=[-10,-4,7]`、`z_order=[0,2,1]` |
| 时间隐喻 | 日志回顾 | tile 2 顶部向右的主机内承载时间回顾内容 | `temporal_metaphor` | `p2` 的截图承载条件；日历可替换为时间线/进度记录 |
| 桂冠 / No.1 | 社会证明 | tile 2 下方居中，左右对称包裹动态排名文案 | 基础 `accent_color`、`font_style` | `gen_badge(inputs=[wheat,theme])` → `badge_place`；不能以固定 `text` 写死文案 |
| 主界面被详情面板向上压住 | 深入单次记录 | 主界面先在后，独立下方面板从 y=1580 向上出血，覆盖其下半部 | `entry_detail_fields` | `detail_prompt.content` → `detail_layer` → `detail_place`，仅 tile 3 |
| 纵向内容流 | 管理与回顾 | tile 4 单台手机、屏内内容卡由上至下递进 | `library_item_scene` | `p4` 的真实截图承载；轻装饰 `decor4_prompt.instruction` |
| 圆角、描边、星点 | 轻盈收藏感 | 只绕主体边缘点缀，不改变 P0 阅读路径 | 基础 `icon_motif`、`vibe_words`、主题色 | 每格 `decor_layer` instruction |

### 标题风格

- 观察：每格均有短而厚的圆润标题；图 1、2、3、5 在上部，图 4 在上方主界面之外。
- 分档：固定为每格上部标题槽位和至多两行容量；字形、颜色、文案语气主题化，文案只来自项目 `slogans`。
- 落地：五个 `gen_title(engine:"pil", text_style_id:"big_first", slogan_index:0..4)`，分别读取 `g0..g4.headline_center`。PIL 标题会按 tiles=5 正确缩放，避免宽画布 AI 艺术字跨格失控。
- 备注：`No.1` 属 `gen_badge` 的动态信任文案，不伪装为项目 slogan。

### 五张之间的一致 / 变化约束

- 必须一致：单个 `analyze_theme` 供所有 prompt 使用；底纹、圆角语言、低密度浮动母题与标题色系一致。
- 该变化：每格仅改变主体层级、标题留白和截图承载方式；不绑定任意 screenshot 或 slogan 的业务语义。

## 二、逐张段

### 图 1 · 人物日记开场（tile 0）

- 意图：以护肤情境和“今天可记录的护理条目”建立亲近入口。
- 前景主体：图 1 拆成两张独立生成图层后由 PIL 合成。上层 `top_hero_layer` 以本地模特为输入，生成融合护肤情境的透明前景，区域 `[.08,.18,.84,.52]`、z=2；生成后由 PIL 对顶部和底部施加 alpha 渐变。
- sticker / 装饰：下层 `lower_decor_layer` 只生成说明区周围的主题装饰/缩略图，区域 `[.04,.62,.92,.30]`、z=3，严格不生成可见文字。PIL 的 `lower_description_title` 从 `slogan_index:1` 渲染说明文字，区域 `[.10,.72,.80,.12]`、z=4。上层 Hero 与下层装饰允许重叠。
- 标题区域与排版：顶部为 AI 根据主题生成的短标题，不占项目 slogan 槽位，区域 `rect_norm:[.05,.02,.90,.16]`；下方说明取项目 `slogan_index:0`，使用 AI 艺术字生成并由 PIL 贴回。
- 截图承载条件：不强制本格出现整台手机；人物层只将运行时截图作为主题参考，真实 UI 不被重绘。
- 几何数字：标题按 `centered_top` 的顶部槽位放置；无倾斜。
- AI 产物落地方式：`gen_layer` 透明层 → `overlay_layer(anchor:"top-left",offset:[0,0])`。

### 图 2 · 连续护理记录（tile 1）

- 意图：表现多次护理/连续打卡的积累，而非绑定某个功能页。
- 前景主体：观察为右侧正放主手机、左侧竖直排列的绿色记录卡；主手机向右出格约自身宽度的 20%，绿色卡竖直一列且不压住手机；落地 `g1` → `p1`，再 `gen_cards`。
- sticker / 装饰：状态标签可变为主题化记录状态，只在卡簇附近 `[.03,.38,.57,.35]` 出现。
- 标题区域与排版：`g1.headline_center=(1935,234)`（本地为 `[645,234]`），上方两行，z=6。
- 截图承载条件：主机放入任意截图；三卡只承载主题化记录片段或真实截图功能区，不暗示 Day 1/2/3。
- 几何数字：`centered_top`，本格 frame `[465,503,1031,2236]`、右侧溢出约手机宽度 20%；手机正放。三张绿色卡在本格左侧竖直一列且彼此留白，中心为 `[.18,.40]`、`[.18,.59]`、`[.18,.78]`，无旋转。
- AI 产物落地方式：手机 PIL；卡片通过 `gen_cards` 分离后 PIL 精确摆位。

### 图 3 · 时间回顾与桂冠（tile 2）

- 意图：以可替换的时间回顾隐喻连接一条护肤记录与结果，并以必要的 No.1 信任徽章停顿。
- 前景主体：观察为从顶部出血的大幅倾斜主机；主机屏内承载可替换的时间回顾内容，日历本身可替换；落地 `g2`→`p2`，不生成独立 `temporal_layer`，也不生成项目 slogan 标题。
- sticker / 装饰：`gen_badge(out_size:[520,360],size:"2048x2048",backdrop:false)`，贴在 tile 2 右下（本格 `[700,2320]`），z=6。
- 标题区域与排版：无项目 slogan 标题槽位。
- 截图承载条件：主机使用任意截图；屏内内容只需可表达“可回顾记录”，不得要求日历页。
- 几何数字：`top_overflow_tilt_right`，本格 frame `[129,-336,1031,2236]`；视觉“顶部向右约 8°”，`resolve_layout.tilt_angles=-8`。无跟随图层，不涉及 rotation 符号转换。
- AI 产物落地方式：手机和徽章后续由 PIL 合成；如需时间感，仅可用不遮挡手机的低密度边缘装饰。

### 图 4 · 主界面进入独立详情（tile 3）

- 意图：表现一次护理记录能进入带附件与结构化字段的详情；不是 before/after 对照。
- 前景主体：固定为“顶部主 UI 片段—中部标题—下方独立详情 UI 向上出血并向下出画布”的关系。两层均为确定性 UI 合成，不生成 AI 前景，也不采用任何 pair/comparison handler。
- sticker / 装饰：无 AI 贴纸或主题照片。
- 标题区域与排版：`middle_title.headline_center=(4515,1105)`，位于上下 UI 片段之间，至多两行。
- 截图承载条件：顶部片段与下方独立详情均由运行时截图/其确定性裁切承载；不从同张截图裁一对对照图。
- 几何数字：顶部 UI 片段本格 rect `[129,0,1031,970]`；下方面板 rect `[60,1420,1170,1500]`，底部向画布外出血 124px；无倾斜。
- 产物落地方式：两层都以 PIL 确定性合成，不调用 `gen_layer`。

### 图 5 · 内容流管理（tile 4）

- 意图：以纵向内容卡收束为可管理、可回看的护理记录库。
- 前景主体：观察为一台纵向内容流主机；分档为固定内容流向下递进，具体场景主题化；落地 `g4`→`p4`。可选的跨格 UI 只作运行时构图能力，不作为本格必备线索。
- sticker / 装饰：无 AI 前景；仅允许确定性的低密度边缘点缀。
- 标题区域与排版：`g4.headline_center=(5805,234)`（本地 `[645,234]`），顶部两行，z=5。
- 截图承载条件：任意截图完整置于主机中，要求有可读的纵向信息密度但不绑定其功能。
- 几何数字：`centered_top`，frame 全幅 `[5289,503,1031,2236]`；无倾斜。
- 产物落地方式：手机及内容流均走 PIL；不调用 `gen_layer`。

## 三、编排硬规则的自检结论

- **规则一 · AI 产物一律作图层贴回，`ai_image` 只许打底**：成立。`ai_image` 仅生成 `bg_tile`；`hero_layer`、时间结果层、详情面板和装饰均以透明层贴回，真实 UI 与背景不被后续 AI 改写。
- **规则二 · 位置能交给 PIL 就交给 PIL；示意图只在「位置由 AI 定」时才需要**：手机、标题、卡簇、徽章和详情面板均由 PIL 数值定位；人物和带圆形缩略的图 1 复合层、详情层的内部形态才用示意图，同时指定 `ai_region` / 图层 bbox。
- **规则三 · 转译完整性**：`hero_scene`、`journal_entry_types`、`progress_moments`、`temporal_metaphor`、`entry_detail_fields`、`library_item_scene` 都由唯一主题分析产生且分别被 hero/progress/p2 的截图承载条件/detail/decor 消费。换成健身 App 时人物手持训练计划、连续卡变训练记录、时间隐喻变训练时间线、详情媒体变动作/数据证据；五格、卡簇、上溢详情和桂冠关系保持。
- **规则四 · 首次成图就绪**：所有 P0/P1 有可指名步骤与数值；图 1、图 4 的 AI 定位区域已进 manifest，阶段 1.5 必须生成相应示意图。截图和五条 slogans 仅分配版面槽位 `0..4`，没有业务语义绑定。

## 四、title 两条路的选定

- 本模板选：纯本地 `gen_title(engine:"pil", text_style_id:"big_first")`。
- 理由：5 格宽画布要保持每格标题锐利、受单格中心控制；标题不需要与 AI 装饰咬合。每一步显式 `slogan_index`，不用 `params.text`。

## 五、订正记录（阶段 2.5）

- 2026-08-12：`01-visual-signatures.json` 成为当前唯一视觉真源，并覆盖下列更早的冲突描述：图 1 是全宽编辑照片，AI 生成不透明照片内容、PIL 只做底部渐隐；图 2 是三张逐级变大的照片卡压在右侧出血手机前；图 4 是一台手机从底部出血后周期续接到顶部，标题在中间；图 5 的内容卡属于手机截图内部。背景恢复为 AI 生成的高亮暖粉编辑底，PIL 仅负责复用、裁切与合成。

- 2026-08-11：用户确认图 1、图 5 的运行时 slogan 都改到顶部；图 3 删除独立 `temporal_layer`，时间回顾只由手机屏内 UI 承载，No.1 桂冠保留。
- 2026-08-11：用户保留 5 格宽画布与复用背景；手机/UI **允许**跨格，但不将跨格作为必须复刻的参考 P0 关系。
- 2026-08-11：图 2 手机右移并溢出本格约手机宽度的 20%，左侧卡簇不得压住手机；图 3 无标题、手机顶部出血且顶部向右约 8°、桂冠在右下；图 4 改为纯确定性上下 UI 片段与中部标题、下方面板出血；图 5 无 AI 前景。
- 2026-08-11：图 1 改为两张独立的 AI 图层后由 PIL 叠贴：上层使用本地模特并在生成后做上下 alpha 渐变；下层为无文字的装饰图层。下方说明文字由 PIL 从独立 slogan 槽位渲染，两层允许重叠。
