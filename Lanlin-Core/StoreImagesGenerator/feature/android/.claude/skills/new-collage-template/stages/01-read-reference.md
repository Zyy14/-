# 阶段 1d · 能力映射 → 01-spec.md

你是造模板流程的**能力映射阶段**。上游已经完成独立双读并验收
`01-visual-signatures.json`。你的任务不是重新识图，而是把每条已接受的固定骨架映射到确定性布局/PIL，
把创作方向映射到 AI 图层，把禁止项编译进 prompt 与质量门。

## 先读五样

1. `references/<id>/01-visual-signatures.json` —— 视觉事实唯一真源；缺失或未通过验证则停止。先运行
   `scripts/validate_visual_signatures.py`，失败时不得继续。
2. `references/<id>/01a-brief.md` —— 只提供用户确认的业务意图与主题替换边界。
   这是你的**起点与约束**：意图与转译结论照它，补充记录里的纠正一律优先于图面直觉。
   `--auto` 时 brief 可能没有补充记录；不要用 brief 中未验证的视觉猜测覆盖 signature。
3. `demo/collage_poster/handlers/HANDLERS.md` —— 能力事实源。
4. `demo/collage_poster/references/_TEMPLATE-spec.md`。
5. `references/user-feedback-contract.md` 与 `references/<id>/00-user-feedback.json` 的 active 条目；用户明确反馈
   高于旧 brief/spec 和实现推断，能力不足时报告缺口，不得改写反馈。

## 输出

严格按 `_TEMPLATE-spec.md` 的骨架填。每个 P0/P1 映射必须引用 signature 的 group id，且原样保留
`fixed_structure / creative_direction / forbidden`。文档分**共享段 + 逐张段**
两大块，每项四字段：`观察` / `分档` / `落地`（handler + 具体数字）/ `备注`（折损与做不到的）。

另写 `01-layout-manifest.json`。它是阶段 1.5 的唯一输入，不解析 Markdown；只记录可被骨架图验证的
P0/P1 结构，绝不描述颜色、材质、字体效果或 P2 氛围。格式见 `_TEMPLATE-spec.md` 的“结构预演 manifest”段。
`resolve_layout` 的 frame/headline_center 必须先实取再写入 manifest；AI 定位的元素必须写明确的归一化 bbox
和 `z_order`，不能只留 prompt。

## 硬性要求一 · 能力不足不得反向改写观察

先逐个构图组做能力路由：现有能力完整表达则复用；对象模型正确但少通用参数则扩展原能力；对象模型
不同且可复用则新增通用 handler；单模板确定性细节走本地 PIL 资产；创作内容走 AI 图层并由 PIL 定位。
发现能力缺口时明确停止模板落盘并开开发任务，不能把 signature 改成现有 handler 容易实现的形态。

## 硬性要求二 · 几何以数字为准

看到某张图手机/截图摆在哪，**不要自己数像素**。调 `resolve_layout` 从 layout 全集里挑最接近
效果图的那个，落地写它的 `layout_id`，几何取它返回的 `frame` / `headline_center`。理由：人肉量
的数字（如某脚本里「实测机身框 (99,575)-(1192,2746)」）换画布就得重量一遍，而 layout 是随画布
自适应的确定性真源。

只有 layout 表里没有对应形态的（如卡片扇形簇），才自己给**归一化** `centers` / `angles`
（0~1 相对坐标，不是绝对像素），这样换画布仍成立。

### 旋转换算预检（P0）

每个倾斜主体在 spec 与 manifest 中同时写“顶部向左/向右”的视觉方向、所用 API 及数值；不要只写角度。
`resolve_layout.params.layout.tilt_angles` 正值为顶部向左、负值为顶部向右；`overlay_layer.rotation_deg`
和 `gen_title.rotation_deg` 正值为顺时针、顶部向右，负值为顶部向左。同一视觉方向从 layout 传给图层时必须
转换符号。共享主体及其跟随的标题/卡片/前景层分别记录，确认它们在最终画面方向一致。

## 硬性要求三 · 把视觉签名编译进 JSON

对每个 signature group：固定骨架落确定性 params/guide，创作方向落模板 prompt 和 theme derive，禁止项
同时进入生成 prompt 与质量门 hard-fail。所有 P0/P1 AI step 的质量门必须引用对应参考 evidence crop；
评分的是设计关系与视觉语言，不要求像素复刻。

- 固定几何 → `resolve_layout` / `centers` / `offset` / `z_order` 等确定性 params。
- 固定视觉关系 → 该模板 JSON 自己的 `prompt_hint` / `instruction` / `content`。`build_prompt` 只补范式通用
  约束，不能把这套效果图独有的背景、构图与装饰写进 Python。
- 主题化槽位 → 指明来源（基础 theme 字段或 `analyze_theme.params.derive.<name>`）、消费者（哪个
  `build_prompt` step）和参数名。选用的 prompt 模板必须真的支持该槽位的消费方式；不能消费就换方案，
  不留裸占位符。
- 项目输入 → 主题分析必须用 `load_asset(from=screenshots, index:0..3)` 的四张截图；`app_desc` 由
  `analyze_theme` 自动从 shared 读取；标题用 `slogan_index` → `shared.slogans[index]`。当前
  `analyze_theme` 不读取 App 名；若需求要求 App 名进 theme prompt，记录 handler 能力缺口，不在 JSON 伪造字段。

### 先定范式和重点，再编排

- 对 1a 候选范式做最终选择：写明效果图证据、为什么它最能保住 P0/P1、以及不选其他范式的原因。
- 每个 P0/P1 重点必须有一个可指名的 JSON step；P0 位置优先走 `resolve_layout` / `centers` / `offset`，
  无法确定性定位时必须给示意图或用户素材。P2 才可只交 AI 的稀疏装饰层。
- 每张图的意图只决定标题区域、视觉重心与层级，**不绑定**运行时 screenshot/slogan 的索引、功能或语义。
  模板只描述截图在画面中的承载条件（手机框、裁切、留白、信息密度），不要求具体功能页；标题只描述
  位置、行数、字形路线和可用空间，不预设运行时 slogan 内容。标题可为版面槽位设置 `slogan_index`，但
  该索引不能承载或暗示固定业务语义。

- 模板专属 `instruction` 不自己拼基础色值/字体句：`build_prompt` 的 `_format_theme_constraint` /
  `_format_decor_constraint` 运行时自动注入具体色值/字体/字号，模板只写**结构描述**
  （写「点缀 `icon_motif` 派生的小装饰」，**不写**「像素小方块、拼豆珠粒」）。
- 注入分两档不可混：`_format_theme_constraint` 给**写字**的模板（含字体/字色/字号锚点）；
  `_format_decor_constraint` 给**不写字**的（刻意剥掉标题相关字段，免得诱导 AI 自己画标题）。
- 主题字段都不覆盖的风格（如「磨砂玻璃质感」）：brief 已就近折到 `vibe_words`，你在备注写明折损了什么。

### 每条模板专属 prompt 都要同时保留关系与变化点

每条 `prompt_hint` / `instruction` / `content` 都明确：主体与关系、位置或范围、必须保留的节奏、
主题要变化的物件/材质/场景，以及该用哪个槽位。不要只写「主题装饰」，也不要原样写死参考图行业物件。

- **需要派生字段的元素，要落成 `derive` 块 + 已支持的消费点**：先核对所选 `build_prompt` 模板的
  实际契约；只有它能消费该字段时，才在 `analyze_theme.params.derive` 声明字段并在 JSON 的
  `prompt_hint` / `instruction` / `content` 使用它。不能确认会被消费时，不写裸 `{字段名}`；改用已有
  基础 theme 约束或改选能承载该内容的 handler。字段名按本模板需要临时起，例如 `background_style` /
  `decoration_style` / `frame_style` / `photo_subject`。
- **宽画布上「只占某一格」的层,instruction 必须明写限列**：宽画布的装饰层/标题层走
  `overlay_foreground(size:canvas)` 时,参考图是整幅宽图,AI 默认会**横跨整幅**作画。若某层只该落在
  第 N 格(如某格专属标题、某格的相框),instruction 必须明写「只在整幅画布从左数第 N 个竖条区域
  (N 等分中的第 X 格)作画,其余各格保持纯绿、不要画任何东西」。不写就会横跨整幅(首跑量到标题差异
  包围盒宽 5095px 横跨近整幅即此坑),抠绿叠回后污染别的格。
- **标题跟主题变**（若 brief 这么定）：`gen_title` 的 `style_id` 选能吃 `font_style`/`title_text_color`
  的那档，或在其风格字段里让笔形跟 `font_style`，别锁死成某一种品类调性的字。
- **标题 slogan 来源固定**：每个 `gen_title` / `title_decor_layer` 都填显式非负 `slogan_index`；不得用
  `params.text` 覆盖，也不得省略索引回落到 `shared.slogan`。需要非 slogan 的固定标签时，先在 spec 中
  说明它不是项目标题，并避免伪装成 title step。

写完后，在 spec 的「自检结论」里补一条**转译结论**：逐条列模板专属 prompt 的固定关系、主题槽位
与消费者；用一个跨品类例子说明什么会变、什么会保留。

## 硬性要求三 · 两条编排硬规则（治范式退化）

### 规则一 · AI 产物一律作图层贴回，`ai_image` 只许打底

按「AI 产物怎么落地」把能力分两类：
- AI 出素材/图层 → PIL 合成：`overlay_foreground`（绿幕层→抠绿→叠回）、`gen_cards`（卡片→抠绿
  →切分→PIL 摆位）、`gen_title(ai_artword)`（艺术字→PIL 按 `headline_center` 贴回）、
  `place_phone(ai)`、`gen_theme_photos`。
- AI 整张重画：**只有 `ai_image`**。它是图生图，底图成型后再走它会把背景一起改掉。

**机械判据：`ai_image` 只许出现在「还没有需要保护的底图」那一步（打底）；此后链路一律走
图层路线。** 反面教材：某模板底图打好、贴完手机后，还用 `ai_image` 走 `decorate_only` 补装饰
——这会连背景一起重画，是被淘汰的老范式，别学。正确做法是 `decor_layer` + `overlay_foreground`。

### 规则二 · 位置能交给 PIL 就交给 PIL；示意图只在「位置由 AI 定」时才需要

分界不是「像不像手机」，而是**最终位置由谁定**：
- 位置由 PIL 定 → `resolve_layout` 给 frame，或模板直接给数字（`gen_cards` 的 `centers`/`angles`）。
  示意图退化成「长相参考」，摆哪儿它说不上话。
- 位置由 AI 定 → `overlay_foreground`。示意图是唯一约束手段，须把位置/大小/角度/层叠全画进去，
  再用 prompt 压「严格保持版式不变」。

只有构图复杂到没法用数字描述（如手部姿态）才让 AI 定位置。机模（手机机身）默认走
`resolve_layout` + `place_phone(composite)` 本地确定性。

## 硬性要求四 · title 两条路与默认（消歧义）

- **默认 `gen_title` + `engine: ai_artword`**：AI 画一整块透明艺术字，PIL 按 `headline_center`
  贴回。落点可控，任一环失败自动回退 `pil` 保证标题必出。（既是「AI 生图画标题」，又符合
  「AI 产物作图层贴回」。）具体 `style_id` 全集见 HANDLERS.md §五枚举全表，选定后填进 spec。
- `title_decor_layer` + `overlay_foreground`：标题与装饰**同层**由出图模型写。代价：标题字形/
  落点不可控。**仅当标题必须与装饰咬合时才用。**
  - **宽画布上的额外代价——字会软**：`overlay_foreground(size:"canvas")` 在宽画布出的前景层按合法档
    (约 3152 高)出图后放大到运行时声明的整幅宽度，文字随之放大发虚。稀疏装饰能忍，标题文字会明显变软。
    故宽画布上「标题跟装饰咬合」与「标题清晰」二选一:要清晰优先本地 `gen_title`(字号自动缩、锐利);
    非要 AI 写字咬合装饰,就接受字软(可用 `title_size_frac` 调字高、instruction 限列,但改不了软)。
- 纯本地：`gen_title(engine=pil)`，`text_style_id` 全集见 HANDLERS.md §五。
- 配对约定：本地画字 → 配 `decor_layer`（绝不让 AI 再写字）；AI 写字 → `title_decor_layer`。

（本节只讲**怎么选路**；`style_id` / `text_style_id` 的完整清单一律去 HANDLERS.md 查，
别把列表抄进 spec 或本文件——枚举会随代码增删，抄一份就多一处要维护。）

### PIL 样式必须从参考标题反推，不得吃默认第一项

选择 `engine:"pil"` 时，先运行下列命令读取**当前完整注册表**，再查看候选 JSON 的字体、强调层级、
字号、倾斜、承托、填充、描边、阴影/发光字段；禁止凭列表顺序或 label 猜：

```bash
.venv/bin/python -c "from core.text_style import list_text_styles; [print(x['id'], x['label']) for x in list_text_styles()]"
```

对照 signature 中每种 `title_visual`，在 spec 写至少 3 个最接近候选的短表，逐项比较字形类别、层级、
承托/装饰、描边/阴影和配色关系，给出入选与淘汰理由。最终必须显式写 `text_style_id`；只有参考证据确实
最接近 `big_first` 时才能选它，不能因其为默认/首项而选。若现有 PIL 样式都无法保留参考标题的 P1
视觉签名，优先判断 `ai_artword` 是否匹配；仍不匹配则报告能力缺口，不得退化成默认 PIL 标题。

每个 PIL 标题还必须显式选颜色策略并写理由：

- `color_mode:"style_palette"`：参考标题的填充/描边/阴影/承托配色与所选预设一致，完整保留预设颜色。
- `color_mode:"theme_title_text_color"`：保留参考的“主体色 + 轮廓色 + 阴影色”角色关系，但具体色相跟随
  当前 App；inputs 必须含 theme。运行时使用 `title_text_color` 填充、`accent_color` 描边、
  `primary_color` 阴影。
- `color_mode:"fixed_white"`：仅当参考明确要求白填充、深蓝描边、暖金阴影的固定关系。

不得省略 `color_mode` 走旧版动态采底色默认值。颜色策略必须同时说明标题与背景的对比关系；不能只写
“跟随主题”而不说明填充、描边、阴影或承托中哪些跟随、哪些由样式固定。

## 逐张段里「意图」这一层

意图**已在 `01a-brief.md` 定好**（并经补充关用户确认）。这一遍照抄 brief 的意图落进逐张段，
不重新猜；仅当补充记录里用户改过才用改后的。它只决定构图重心、标题容量和视觉叙事；把截图与标题
各自的承载条件写清即可，别据此预设运行时输入的内容、顺序或语义。

## 视觉签名是唯一视觉真源

逐项完成 `01-visual-signatures.json` 的映射；在 spec 的共享段保留「视觉签名 → JSON」表。brief 只提供
意图，不得覆盖 signature；用户纠正只认 `00-user-decisions.json` 中 active 条目。

## 收尾

- frontmatter 填 `template_id` / `stage: 1` / `status: draft` / `depends_on: ["01a-brief"]` / `reference_images`。
- 文末的「自检结论」必须逐条给出：两条硬规则结论 + **转译结论** + **主题化槽位落点结论**（每个槽位
  是否有来源与实际消费者），不能空着。
- 写完在 `references/<id>/_state.md` 记「阶段 1d 完成，产物 01-spec.md + 01-layout-manifest.json」。
- 你不做视觉重读；阶段二只校验映射完整性。写完即交。
