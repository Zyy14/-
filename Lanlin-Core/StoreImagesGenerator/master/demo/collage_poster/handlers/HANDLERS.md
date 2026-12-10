# collage_poster 内置 handler 说明（写模板前先读这份）

本 demo 的一张图 = 一条模板（`templates/*.json`）里的一串 `steps`。engine（`engine/runner.py`）
对业务零感知：它只按 step 的 `type` 去 `HANDLERS` 表（`handlers/__init__.py`）找 handler，
把解析后的 `inputs` 与 `params` 递进去，产物按 `step.id` 存回黑板供下游引用。

**新增模板 = 只写 JSON、组合下面已注册的 handler，不改任何 Python。**
（数目以 `handlers/__init__.py` 的 `HANDLERS` 表为准；本文档下面「三」逐个说明，勿凭记忆增删。）

---

## 一、模板与 step 的通用契约

```jsonc
{
  "id": "dating",                 // 模板标识
  "label": "展示名",
  "sample_project": { ... },      // 画廊用的示例项目输入（见「二」）
  "steps": [
    { "id": "唯一步骤名", "type": "handler类型", "inputs": <见下>, "params": { ... } }
  ],
  "outputs": ["最终要收集的 step.id", ...]   // 按序作为本模板产物
}
```

step 三个字段（`engine/schema.py` 会做结构校验，违规带 id 报错）：

- **`id`**：非空、模板内唯一。产物以它为键存黑板。
- **`type`**：必须是 `HANDLERS` 里注册过的类型之一，否则校验失败。
- **`inputs`**：引用**它之前**已出现的 step.id（禁前向引用、自引用、成环）。三种形态：
  - 省略 / `null` → handler 收到 `[]`
  - 单个字符串 `"bg"` → handler 收到那个 step 的**单个产物真值**
  - 字符串列表 `["bg", "shot1"]` → handler 收到**产物真值列表**（顺序 = 你写的顺序）
- **`params`**：该 step 的私有配置 dict，缺省 `{}`。每个 handler 各自解释 params。

`outputs` 里每个 id 必须存在，engine 按序收集成最终图列表。

---

## 二、黑板可读的只读事实（`ctx.shared` = ProjectInput）

handler 能从黑板读到的项目输入（`engine/project_input.py`，构造即校验、只读）：

| 字段 | 类型 | 说明 |
|------|------|------|
| `project_name` | str 非空 | 项目/App 名 |
| `app_desc` | str 非空 | App 描述（analyze_theme / build_prompt 会用） |
| `slogan` | str 非空 | 旧兼容主标语；新模板标题不得读取 |
| `slogans` | tuple[str,...] | 外部传入的标题槽位；新模板按唯一 `slogan_index` 读取，不得写死或复用 |
| `screenshots` | tuple[str,...] 至少一张 | 截图相对路径列表（load_asset 按 index 取） |
| `canvas` | Canvas(w,h,tiles) | 目标画布像素：`w`=**单格**宽、`h`=高、`tiles`=横向格数（缺省 1）、`full_w`=`w*tiles`=整幅宽。产整幅图的 step 读 `full_w`，算单格内几何的读 `w` |

模板 JSON 里的 `sample_project` 就是给画廊填这份 ProjectInput 的样例。

---

## 三、20 个内置 handler 逐个说明

> 签名统一 `handler(ctx, inputs, params) -> product`。下面「产物」即该 step 存回黑板的值。

### 1. `load_asset` — 读素材成 RGBA 图
把一个固定素材或 `shared` 列表里的第 index 项读成 RGBA `Image`。

- **inputs**：无
- **params**（二选一，互斥）：
  - `path`: 固定素材相对名，如 `"phones/iphone_flat.png"`
  - `from` + `index`: 从 shared 的某列表字段按下标取，如 `{"from": "screenshots", "index": 0}`
- **产物**：RGBA `Image`
- 缺文件 / 读不出 → 当场点名报错。

### 2. `pick_person` — 从模特池随机挑人像
按性别从主工具 `assets/{female,male}_models` 随机挑一张人像（rng 由 run seed 派生，同 seed 同结果）。

- **inputs**：无
- **params**：
  - `gender`: `"female"`（默认）/ `"male"`
  - `index`: 可选整数、默认 `0`；同一 run 的选择槽位。
  - `distinct_group`: 可选非空字符串；同一 `gender + distinct_group` 内按 `index` 从一次确定性洗牌的本地池取人，**保证不重复**。索引超出池大小会报错，不会复用人物。
  - `picked_path`（可选）: 给了就按此路径读回、**不再随机**（复现固化选择用）
- **产物**：RGBA `Image`，`.info` 挂 `picked_path / gender / seed`
- 池子为空 → 报错。

### 2a. `replace_screen_photo` — 屏内照片换成本地模特场景
识别截图内最大的真实照片框；存在且面积达标时，以本地模特参考生成贴 App 场景的生活照，并由 PIL
cover、圆角回填该框。框外 UI 像素不变；未找到照片、分析/生图失败时原样返回截图。

- **inputs**：`[screenshot, local_model]` 两张 Image；通常 `load_asset` 后接 `pick_person`。
- **params**：`min_area_frac`（可选，默认 `0.05`，照片面积占截图比例的下限）、
  `safe_top_frac`（可选，默认 `0`；顶部 UI 不可被识别为照片的比例）、
  `corner_radius_frac`（可选，默认 `0.06`）、`backend` / `temperature`（可选，透传图生图）。
- **产物**：已局部替换或原样回退的 RGBA screenshot，可直接作为 `resolve_layout` / `place_phone` 输入。

**模板默认规则**：所有运行时截图都必须经过本 handler。每张截图绑定不同的 `pick_person` 产物；推荐四个
`pick_person` 使用同一 `distinct_group` 和 `index:0..3`，保证同一套生成中的屏内人物不重复。原样回退只
表示能力降级，不满足模板交付验收；quality gate / visual QA 必须检查屏内已换人、人物彼此不同、UI 其它
像素未被改写。

### 2aa. `add_scene_labels` — 给 Hero 情景窗添加确定性说明

从主题分析派生字段读取 4 条以 `|` 分隔的英文短说明，由 PIL 绘制成带主题色描边、圆角和完整阴影的标签；
不让出图模型生成文字，因此不会出现空标签、乱码或伪文字。

- **inputs**：`[hero_image, theme]`。
- **params**：`field`（主题字段名，默认 `hero_scene_labels`）、`centers`（4 个 `[x_frac,y_frac]`）、
  `font_size_frac`。
- **产物**：已叠加 4 条非空说明标签的 RGBA Hero 图；派生字段缺失时使用通用英文短说明安全回退。

### 2b. `gen_theme_photos` — 备一批「照片素材」喂 photo_collage
按 run 开关 `ctx.options["person_grid"]` 分派照片来源，产出图片列表（供 photo_collage 拼网格）。

- **inputs**（均可选）：
  - 唯一 dict = analyze_theme 主题；主题模式据 vibe_words 对齐风格，模特模式不读。
  - 唯一 str = `build_prompt(theme_photo)` 产出的外部 prompt。主题模式**给了就用它、没给退回内部
    `_PHOTO_PROMPT`**（零回归）；模特模式忽略它（不出 AI 图）。多个 str → 报错。
  - 典型编排：`build_prompt(template=theme_photo, inputs=[theme])` → `gen_theme_photos(inputs=[theme, 那条 prompt])`。
- **params**：
  - `count`: **模特模式**备几张，默认 12（配 photo_collage 默认 4×3 网格）。
  - `theme_count`: **主题模式**一个请求要几张（n），默认 4。
  - `female_ratio`: 模特模式女性占比，默认 0.75（女:男≈3:1）。
  - `square_size`: 主题模式单张出图边长档，默认 1024（就近取合法方档）。
- **两种模式**：
  - 开关**关**（默认，主题模式）：本地无主题图库，用 AI 文生图现生成方形真实照。
    **只发一个请求、`n=theme_count`（默认 4）**，拿回几张就几张，由 photo_collage
    循环复用铺满网格——比一格一张省下大半调用次数，代价是网格里同一张会重复出现。
  - 开关**开**（模特模式）：从主工具 `assets/{female,male}_models` 按 3:1 挑 count 张真人像，
    零额度。复用 pick_person 的 `(seed,gender,index)` 派生 rng——同 seed 同结果、同性别多张不撞。
- **产物**：`list[Image.Image]`（RGBA），顺序确定可复现。
- 主题模式请求失败或返回空 / 模特模式两池皆空 → 报错。

### 3. `analyze_theme` — 前置一次性视觉主题分析（唯一调 `ai.analyze_images`）
喂 `app_desc` + 若干截图，产出一份结构化主题 dict。**整套只在这一步调一次 LLM**，
下游（build_prompt / gen_title）只读这份产物，保证四张图字体/字色/母题一致。

- **inputs**：截图产物列表，如 `["shot1","shot2","shot3","shot4"]`
- **params**：
  - `override`（可选 dict）：模板钉死若干主题字段（如 card-fan 固定紫色主题色），覆盖发生在 AI 派生
    与降级兜底**之后**——无论分析成功与否，被钉字段都取 override 值。
  - `derive`（可选 dict）：模板声明的**派生字段**——key = 字段名（模板作者自定，如 `background_style` /
    `decoration_style` / `frame_style`），value = 一句话「槽位 + 角色」。运行时把每个 key 动态并入
    schema（STRING + required；与 6 基础字段重名则跳过），并把「产出具体、详细、紧贴品类、可直接入画」
    的引擎级要求 + 逐字段角色句追加进分析 prompt（详细度由引擎保证，作者只给一句话角色）。缺省 / 非 dict
    → 只出 6 基础字段，行为完全不变（零回归）。
  - `color_saturation: "high"`（可选）：要求高饱和主题色（primary HSV S≥70%、accent HSV S≥78%）；
    合法 HEX 返回值偏低时由 handler 确定性提升，缺省不改变旧模板。
  - `contrast_pairs`（可选 list）：对派生的背景色/文字色做 WCAG 对比度校验。每项声明
    `background`、`foreground`、可选 `min_ratio`（默认 4.5）和 `background_fallback`
    （默认 `primary_color`）；文字色非法或对比不足时，确定性回退到纯白/近黑中对比更高者。
- **产物**：dict，字段 `primary_color / accent_color / title_text_color / font_style /
  icon_motif / vibe_words / _fallback`，外加 `derive` 声明的每个派生字段（模型漏给则空串）。
- **降级不炸**：分析失败返回中性兜底 dict（`_fallback=True`），下游照常可用。中性兜底**不含**派生字段
  （AI 挂时派生字段自然缺席），由下游 build_prompt 的占位符负责移除。

### 3b. `analyze_screenshot_features` — 读取单张截图的可放大功能区

运行时视觉分析一张真实 App 截图，输出 1–5 个按重要度排序的候选功能区；用于决定“放大哪块真实 UI”，
不用于生成或重绘 UI。

- **inputs**：一张截图 Image。
- **params**：`max_candidates`（可选，1..5，默认 3）。
- **产物**：`{"candidates":[...] ,"_fallback":bool}`；每个候选含 `id / bbox_norm:[x,y,w,h] /
  summary / visual_type / presentation / importance / safe_to_enlarge`。`presentation` 是运行时建议的
  `magnifier`（小功能放大镜）、`framed_zoom`（完整功能区放大框）或 `result_showcase`（可见结果展示）；bbox 均为 0..1 的截图归一化坐标。
- **降级**：模型失败或返回非法 bbox 时，输出避开状态栏与底部导航的中央内容区候选。

### 3c. `compose_focus_callout` — 合成截图焦点或摄影情景卡（纯 PIL）

从 `analyze_screenshot_features` 的候选 bbox 裁取原截图像素，确定性合成为透明圆角放大卡；不会调用 AI，
不会生成新 UI、手机或文字。

- **inputs**：`[screenshot, feature_analysis]`，可追加第三张透明摄影情景层作为 fallback。
- **params**：`out_size:[w,h]`（必填）、`candidate_index`（默认 0）或 `candidate_id`、可选
  `style:auto|magnifier|framed_zoom|result_showcase`（默认 auto）、`fit:contain|cover`（默认 contain）、
  `padding_frac`（0..0.25，默认 0.03）与 `corner_radius_frac`（默认 0.08）。`hide_on_fallback=true`
  且输入含第三张情景层时，不隐藏增强位，而是改用情景层；`context_fit` 可独立控制情景层 contain/cover。
- **产物**：指定尺寸的透明 RGBA 强调层。放大镜把真实局部做成圆形镜头；放大框完整保留功能区；结果展示以真实的截图结果为主体并加克制强调点。产物 `.info`
  记录实际使用的 `focus_candidate / focus_style / focus_fit`，server 会随 debug 输出写 `dbg_<id>.focus.json`。

### 3d. `stitch_reference` — 拼运行时截图为联合 AI 参考

将 1 张或多张运行时截图分别规整到单格尺寸后横向拼接。它只供 AI 读取跨格内容关系，不是交付画布，
因此允许输入数量少于模板总 tiles（例如 p1/p2 的两格联合参考）。

### 4. `build_prompt` — 拼出图 prompt（不出图）
按命名模板把「项目输入 + 模板私有风格字段」拼成一条 prompt 字符串。保命硬约束由命名模板
自动追加，模板作者不用自己写。

- **inputs**（可选）：主题产物，如 `["theme"]`——命名模板会读它对齐四张风格；不给则退回中性行为
- **params**：`template` 指定命名模板（**必填**），其余为该模板的私有风格字段：
  | `template` | 用途 | 常用 params 字段 | 自动追加的硬约束 |
  |------------|------|------------------|------------------|
  | `portrait_bg` | 人像图生图背景 | framing/pose/scene/relight/gradient/whitespace/style/exclude | 保脸（同一人、不生成文字） |
  | `clean_bg` | 干净展示背景（无人像） | prompt_hint（缺省给通用干净渐变句） | 无（本就无人物） |
  | `decorate` | 补装饰 + 让出图模型写标题 | instruction | 「只加不改」保手机/背景 |
  | `decorate_only` | 只补装饰、**绝不写字** | instruction（缺省给克制点缀句） | 加强版「连已有文字都不动」 |
  | `foreground` | 前景（绿幕底）出图，配 `overlay_foreground` | content（前景内容描述） | 「前景以外纯绿 + 照抄截图不重绘 + 不写字」 |
  | `semantic_foreground` | 情景图/功能意象绿幕层，配 `gen_layer` | content（情景内容描述） | 「纯绿底 + 不复制截图/UI/手机 + 不写字」 |
  | `decor_layer` | **装饰绿幕层**（不写字），配 `overlay_foreground` | instruction（缺省给留白点缀句） | 「纯绿底 + 不重画主体 + 本层不写字」 |
  | `title_decor_layer` | **标题 + 装饰同层的绿幕层**，配 `overlay_foreground` | instruction（排布指令）/ text / title_size_frac | 「纯绿底 + 不重画主体」 |
  | `theme_photo` | **主题照片 prompt**，供 `gen_theme_photos` 主题模式吃 | instruction（可选，可含派生占位符如 `{photo_subject}`） | 无（末尾按 theme 填占位符） |
- **产物**：str（prompt）
- 未知 `template` → 报错并列出可用值。
- **`title_decor_layer` 的 `text` 三态 + `title_size_frac`**（宽画布一图多标题靠这俩解耦）：
  - `text`：**无此键** → 回落全局 `shared.slogan`（老单标题模板如 card-fan 零改动）；**给非空串** →
    写这句（同一张图里多个标题层各写各的，不再全撞同一句 slogan）；**给显式空串 `""`** → 不写任何
    预设文案句、也不回落 slogan，文案完全交给 `instruction` 让出图模型按主题自拟（社会证明型标题
    「Loved by 50K+…」这类不该写死英文、又不是 slogan 的场景用它）。
  - `title_size_frac`（float，可选）：标题字高占画布高的比例；**不给** → 用 hero 缺省 `_HERO_TITLE_SIZE_SPEC`
    （12%，护 card-fan 单张 hero）。宽画布把多个标题切进单格时 12% 会撑爆单格，需按单格观感调小
    （如 0.06~0.07）。
- **主题约束的两档口径**：写字的模板（`decorate` / `title_decor_layer`）注入**完整**主题约束——含标题字体、字色与 `_TITLE_SIZE_SPEC` 字号锚点（四张吃同一份 → 字号不漂）；不写字的模板（`decorate_only` / `decor_layer` / `foreground`）只注入**装饰维度**（主色/强调色/母题/氛围），刻意不给标题相关字段，免得诱导出图模型自己画标题。
- **占位符能力**：命名模板的文本字段（`prompt_hint` / `instruction` / `content`）里可写 `{字段名}` 占位符，运行时由 inputs 里的 theme dict 填值，两条规则不同：
  - 三个**颜色占位符** `{primary_color}` / `{accent_color}` / `{title_text_color}`：有值填入，**空则保留字面量**（一眼看出主题没给这个色，与旧版一致）。
  - **任意 analyze_theme 派生字段名**（如 `{background_style}`）：有值填入，**空 / 缺失则移除该占位符**（不留字面量，避免生图 prompt 里蹦出 `{xxx}`）。
  - 走「`analyze_theme.derive` 声明 → `build_prompt` 占位符消费」这条统一链路即可给背景/装饰/相框/情境照做模板专属个性化。
- **配套记忆（选哪个模板）**：
  - 配 `ai_image` 图生图的是 `decorate` / `decorate_only`：整张重画，只能靠 prompt 求模型别改背景——实测四张里往往只有个别命中，背景复杂时尤其容易漂。
  - 配 `overlay_foreground` 绿幕层的是 `decor_layer` / `title_decor_layer` / `foreground`：底图根本不进 AI（只作参考图让模型看清留白在哪），抠绿后 PIL 叠回，**背景像素级保留**。要锁住背景就走这条。
  - 让 AI 写标题用 `decorate` / `title_decor_layer`；标题已由 `gen_title` 本地画好（或本就无标题）用 `decorate_only` / `decor_layer`。
- **「analyze_theme.derive → build_prompt 占位符」贯通链路**：模板要个性化背景/装饰/相框/情境照，统一走这条链路——
  1. `analyze_theme` 的 `params.derive` 声明派生字段（如 `{"background_style": "描述背景风格"}`）。
  2. `build_prompt` 的命名模板（`clean_bg` / `foreground` / `theme_photo` 等）的 `prompt_hint` / `instruction` / `content` 写对应占位符（如 `{background_style}`）。
  3. 运行时 `_fill_theme_placeholders` 自动用 AI 分析结果填入；AI 挂时中性兜底不含派生字段、占位符被移除，prompt 仍可用。
  - **gen_badge 例外**：徽章文案由 `gen_badge` 内部拼，不走本链路（麦穗/桂冠为通用母题、不派生）。

### 5. `ai_image` — 唯一出图口（文生图 / 图生图）
inputs 里唯一的 str 当 prompt，其余 Image 依序作参考图；refs 空→文生图，非空→图生图。

- **inputs**：`[prompt, ref1, ref2, ...]`——顺序无所谓，按类型自动分（唯一 str=prompt）。
  - 例：`["bg_prompt", "portrait", "shot1"]` = 用 portrait+shot1 做参考图的图生图
- **params**：
  - `size`: `"canvas"`（默认，按 `shared.canvas` 出合法档再归一到精确画布）/ 具体档如 `"1456x3152"`（直接透传不归一）
- **产物**：RGBA `Image`
- 缺 prompt / 多个 str → 报错。AI 输出非确定，验收交人眼画廊。
- **⚠ 宽画布出「单格 bg」必须写死具体档、不能用 `"canvas"`**：走「单格 bg + `stitch_tiles` ×N 硬拼」范式时，
  bg 那步只想出一张**单格宽**的高清底图（如 `"1456x3152"`）。此时 `size` 若写 `"canvas"`，会按
  `shared.canvas` 读到 `full_w`（如 5 格 = 6450），出一张超宽图再被 `stitch_tiles` 的 `_fit_cover`
  压回单格 → 等效于拿超宽糊图打底，画质全毁。故这一步 **size 必须写死单格档**（`"1456x3152"`）。
  区别于 §4d 老范式（`ai_image(size="canvas")` 一次性出整幅、不经 stitch）——那条才用 `"canvas"` 读 full_w。

### 6. `resolve_layout` — 几何真源单点（无 AI、纯确定性）
一次算出「截图内屏区矩形 + 标题中心」，存黑板供 `place_phone` 与 `gen_title` 共读，避免两处各算漂移。

- **inputs**：`["截图产物"]`（读它的原始宽高作 app_size）
- **params**：
  - `layout_id`（缺省/未知 → core 的 DEFAULT_LAYOUT_ID）。**全部布局由 `core/layouts` 注册表定义**
    （`core.layouts.LAYOUTS` 的 keys 是唯一事实源，勿凭记忆列），当前 23 个，按用途分：
    - **居中吸顶**：`centered_top`（默认）/ `centered_top_bleed`（顶部出血）/ `centered_top_text_bottom`
    - **吸底**：`phone_bottom`
    - **倾斜**（页面更有动感）：`centered_top_tilt_left` / `centered_top_tilt_right`
      / `centered_top_tilt_left_5` / `centered_top_tilt_right_5`
    - **溢出出血**（手机压边、跨接缝）：`centered_top_overflow_tilt_left` / `centered_top_overflow_tilt_right`
      / `centered_bottom_overflow_tilt_left` / `centered_bottom_overflow_tilt_right`
      / `top_overflow_tilt_left` / `top_overflow_tilt_right` / `centered_top_overflow_text_bottom`
    - **吸底延展**（宽画布相邻格衔接）：`phone_bottom_extend_tilt_left`
      / `phone_bottom_extend_receive_tilt_right` / `phone_bottom_extend_more_tilt_left`
      / `phone_bottom_extend_receive_more_tilt_right`
    - **右侧延展**（宽画布横向接续）：`phone_extend_right_tilt_left` / `phone_extend_right_flat`
      / `phone_extend_receive_tilt_left` / `phone_extend_receive_flat`
    确认某 id 是否存在、看它的几何，直接读 `core/layouts/spec.py` 的 `_LAYOUT_PRESETS`。
  - `tile`（可选，缺省 0）：宽画布上本元素归属第几格，0 起、合法范围 `0..canvas.tiles-1`；
    越界/负数/非整数当场点名报错。不写 tile 的模板逐像素零漂移。
- **产物**：dict `{layout_id, tile, frame:(ax,ay,aw,ah), headline_center:(cx,cy)}`（画布绝对像素）
- **几何恒按单格宽算、算完再平移 x**（加 `tile * canvas.w`），顺序不许颠倒。别改成「先把画布
  放大到 `full_w` 再算」——`core/layouts/base.py` 的 `app_frame` 里手机宽按 `cw * APP_WIDTH_FRAC`
  取、x 按 `(cw - target_w)//2` 居中，喂 `full_w` 会把手机撑大并居中到中间两格的接缝上。
  平移后下游无需改动：`place_phone` / `gen_title` 都以传入底图的实际尺寸折算比例。

### 7. `place_phone` — 把手机叠到背景上
按 `params.mode` 分派，未知/缺省回退 `composite`。

- **`mode: "composite"`（默认，纯 PIL 确定性）**
  - **inputs**：`[base, screenshot, geom?]`
  - 给了 `geom`（resolve_layout 产出）→ 手机摆位/倾斜由布局定，与标题同源
  - 没给 geom → 回退读 params 姿态字段 `anchor / tilt / top_frac / height_frac`（兼容旧模板）
- **`mode: "ai"`（先 AI 贴屏抠绿，再 PIL 合成）**
  - **inputs**：`[base, screenshot, mockup]`
  - **params** 姿态字段：`scale`（或 `target_size`）/ `anchor / rotate / offset_x / offset_y`
    - `scale`：手机**高**占画布**高**（`canvas.h`，如 2796）的比例；宽随机模原始宽高比自动定。
      宽画布切图时画布高仍是单格高 2796，故 `scale` 仍按单格高算；**估太大手机会横向溢出单格宽**
      （单格宽 1290），首跑后按 debug 层非透明包围盒宽核（见 §排错）。
    - `target_size`：可选 `[w,h]`，以成品像素尺寸替代 `scale`。用于特殊机模：AI 服务返回的原始
      档位可变，但贴回海报的机模尺寸必须复用用户确认的尺寸。未给时完全沿用 `scale`。
    - `anchor`：手机**底边中点**对齐到该锚点角；`offset_x/offset_y`：锚点后再平移，单位是画布 w/h 的比例。
  - **params** 出图后端：`backend`（`"openai"`/`"gemini"`）、`temperature`（float，仅 gemini 吃，openai 忽略；
    None=模型默认）。仰视/特殊透视机模走 `backend:"gemini"` + 低 `temperature`（如 0.2）更稳。
  - `generation_size`（可选，如 `"2656x3120"`）：AI 服务实际生成机模层的合法档。缺省才按源机模比例
    自动推导；对尺寸必须审计的特殊机模，应同时写 `generation_size`（原始 debug 图尺寸）与
    `target_size`（最终贴回尺寸）。
- **产物**：RGBA `Image`

### 8. `gen_title` — 本地画标题（把 slogan 画到 geom 中心）
把 `shared.slogan` 画到 `resolve_layout` 给的 `headline_center` 上，字形/字号/落点全本地可控。

- **inputs**：`[base, geom, theme?]`——base=已叠手机的底图；geom=resolve_layout 产出；theme 可选（对齐配色/mood）
- **params**：
  - `engine`: `"pil"`（默认，主工具 PIL 标题内核）/ `"ai_artword"`（AI 画整块透明艺术字再贴回）
  - `text_style_id`: PIL 预设样式，如 `"big_first"`
  - `color_mode`：PIL 标题的颜色来源，模板应显式选择：
    - `"style_palette"`：完整保留所选 `text_style_id` 自带的填充、描边、阴影与承托色；适合参考图的
      标题配色就是该预设视觉签名的一部分。
    - `"theme_title_text_color"`：从同一份 theme 读取角色配色：`title_text_color` 作填充、
      `accent_color` 作描边、`primary_color` 作阴影；具体色相随当前 App 变化，角色关系保持稳定。
    - `"fixed_white"`：固定白填充、深蓝描边、暖金阴影，仅供明确需要该三色关系的模板。
    - 缺省：按当前合成底图动态派生配色，只为旧模板兼容；新模板不得依赖缺省。
  - `layer_size`（可选，`[w,h]`）：产出固定尺寸的透明标题层，标题自动居中；不给则保持整幅合成。
  - `rotation_deg`（可选，默认 `0`）：仅 `layer_size` 模式，围绕标题层中心旋转；正值为顺时针。
  - `text`（可选）: 本步要画的文案，非空则覆盖全局 `shared.slogan`；不给则沿用 slogan（老模板零改动）。宽画布多格模板靠它让 4 句标题各画一句不同文案。
  - `style_id`: 仅 ai_artword 用，艺术字风格（如 `"chat_bubble_gradient"`，见 `title_styles.json`）
  - `mood_tone`（可选）: 配色方向锚，缺省从 theme.vibe_words 取
- **产物**：叠好标题的 RGBA `Image`
- **标题必出**：ai_artword 任一环失败（无图/被拦截/异常）自动回退 pil；配色派生失败回落预设配色。
- **宽画布字号按 `1/tiles` 缩、口径为「按单格 1290 算字号」**：`canvas.tiles > 1` 时底图是整幅
  （4×1290=5160），而 PIL 内核按底图宽算字号/折行宽，不缩就字大 tiles 倍。渲染前缩这 4 个
  TextStyle 字段（core 里按画布宽算的仅此 4 个，其余按字号派生、自动跟着对）：

  | 字段 | 换算 |
  |---|---|
  | `main_size_frac` | `f / tiles` |
  | `sub_size_frac` | `f / tiles` |
  | `sub_offset_x_frac` | `f / tiles` |
  | `side_margin_frac` | `1 - (1 - f) / tiles` |

  `side_margin_frac` 是**留白**占比不是量占比，**别改成直接除**——可用宽 = `W*(1-f)`，直接除
  会让可用宽变成整幅近全宽。`min_main` / `min_sub` 是绝对像素下限，与画布宽无关、不缩。
  ai_artword 不吃这 4 个 frac（字号由出图尺寸定），它失败回退 pil 时经同一处缩放。
  标题排得偏宽会自然压过格子边界跨到隔壁图（`max_text_w` 只决定折不折行、不裁剪）。

### 9. `overlay_foreground` — AI 出前景 + 抠绿，叠到真底图（背景像素级保留）
`place_phone(mode=ai)` 的泛化：那个只贴「单台手机」，这个叠**任意整幅前景构图**（扇形
卡片、手捏卡片…）。链路同源——AI 出「纯绿幕背景的前景」→ 连通域抠绿转透明 → PIL 合成到
底图。**与 `ai_image` 的关键区别**：`ai_image` 图生图会把整张画面（含背景）重画；本
handler 的**背景是传入的那张底图、像素一动不动**，只把抠绿后的前景叠上。要「背景当真底图、
截图/前景叠上去」用它；要「整张重新生成」用 ai_image。

- **inputs**（按类型自动分，顺序无所谓）：唯一 **str**=prompt（由 build_prompt 的
  `foreground` 模板给，含绿幕硬约束）；第 1 张 **Image**=底图 base（像素级保留）；
  其余 **Image**=参考图 refs（构图示意图 / App 截图，喂 AI 出前景，base 不进 AI）。
  - 例：`["bg", "fg_prompt", "ref_hero", "shot1", "shot2"]`——bg 当底图，ref_hero+shot 当参考图。
- **params**：`size`：`"canvas"`（默认，按 `shared.canvas` 取合法档出前景）/ 具体档。
  前景出图后 `_fit_cover` 归一到底图尺寸再叠。
  - **⚠ 宽画布上 `size:"canvas"` 会放大变软**：宽画布底图是整幅（如 6450×2796），前景层却按
    `canvas_to_size` 出一个合法档（约 3152 高的图），再 `_fit_cover` 放大到整幅宽 → 内容被放大。
    稀疏装饰（光点/母题）放大后可容忍；**文字/细线放大后会明显发虚**。故宽画布上「AI 写字」的
    `title_decor_layer` 走这条会字软——这是选 `title_decor_layer`（而非本地 `gen_title`）在宽画布上的
    隐藏代价，权衡见阶段 1b 硬性要求四。
- **产物**：RGBA `Image`（尺寸 = 底图尺寸）。
- **配套**：底图用 `clean_bg` → `ai_image` 先出一张纯净背景（或 `photo_collage` 拼一张）；
  `foreground` 模板描述前景内容。AI 出图非确定，前景排布 / 手 / 卡片贴合质量看模型发挥，
  验收交画廊人眼。
- **也用来出「装饰层」**：模板**只给底图、不给额外 refs** 时，本 handler 把 base 自身当参考图
  喂 AI（代码里的 `refs or [base]`）——模型因此看得到主体占了哪、哪里是留白，而输出仍是绿幕层、
  合成仍由 PIL 做，背景一动不动。配 `decor_layer`（只装饰）或 `title_decor_layer`（标题+装饰）
  用，可整体替掉「`decorate_only` → `ai_image`」那条会重画背景的老路。
  - 例：`["sc1_fg", "sc1_decor_prompt"]`——sc1_fg 既是底图又是参考图，产物 = sc1_fg + 装饰层。

### 9b. `photo_collage` — 把一批照片拼成倾斜网格底图 + 主题撞色蒙版（纯 PIL 确定性）
收一批照片（gen_theme_photos 产物），在**白底**上铺成微倾斜网格（卡间露白缝），自上而下
逐行渐隐融进白底（首行实、末行虚），最后整幅压一层主题撞色蒙版（不透明度 0.8→0.4）。
**全程 PIL、不走 AI**：同批照片 + 同主题 → 像素级一致，四套网格排布不漂移。

- **inputs**（按类型自动分）：唯一 **list**=照片列表；可选 1 个 **dict**=主题（撞色取色源）。
- **params**（均有缺省）：
  - `rows`/`cols`: 网格行列，默认 4×3。
  - `gap_frac`: 缝隙占单格短边比例，默认 0.03。
  - `tilt_deg`: 整片倾角，默认 8。
  - `photo_alpha_top`/`photo_alpha_bottom`: 首/末行照片不透明度，逐行线性插值，默认 0.8→0.4。
  - `bg_color`: 缝隙/底衬色，默认白 `255,255,255`。
  - `wash_accent_key`/`wash_primary_key`: 撞色取哪个主题色（默认 accent 优先、primary 兜底）。
  - `wash_color`: 无主题时撞色兜底。
  - `wash_alpha_top`/`wash_alpha_bottom`: 撞色蒙版顶/底不透明度（0~1），默认 0.8→0.4。
- **产物**：RGBA `Image`，尺寸 = `shared.canvas`，顶部留白干净（供后续叠前景/标题）。
- **配套**：`gen_theme_photos` 出照片列表 → `photo_collage` 拼底图（当作 `bg` 用），
  下游 `add_frame`/`overlay_foreground` 照旧引它。替代原「clean_bg→ai_image」纯渐变底。

### 9c. `gen_layer` — AI 出前景 + 抠绿 → 缩到**指定尺寸**的透明底图层
和另两条绿幕链路的分工是本 handler 存在的理由：`overlay_foreground` 内部 `_fit_cover` 会把
前景**摊满底图整幅**（宽画布下必然横跨全部分格）；`gen_cards` 会按连通域**裁紧**再按
`card_w_frac` 归一，**原图尺寸信息被丢弃**。本 handler 两件都不做——只把抠绿后的整层等比缩放到
`out_size`，「层内元素的相对位置」原样保留，「这层贴到底图哪里」交给 `overlay_layer` 的 `anchor`。
职责切得干净：出图管长什么样、缩放管多大、摆位管在哪。

- **inputs**（按类型自动分，顺序无所谓）：唯一 **str**=prompt（由 `build_prompt` 的
  `foreground` 模板给，含绿幕硬约束）；所有 **Image**=参考图 refs（版式示意图 + App 截图）。
  **无 base 概念**——本 handler 只出层、不合成。
  - 例：`["stack_prompt", "ref_phones", "shot1", "shot2", "shot3", "shot4"]`
- **params**：
  - `out_size`（**必填**，`[w, h]`）：产物精确尺寸。
  - `layer_scope`（新模板必填，旧模板兼容缺省）：统一定义 AI 装饰/mask 的坐标空间。
    - `{"kind":"tile","tile":N}`：不跨图层；`out_size` **必须**为单格 `[canvas.w,canvas.h]`
      （当前标准即 `[1290,2796]`），再以该格左上角原尺寸贴回。
    - `{"kind":"span","tiles":[start,end]}`：跨连续格层；范围声明的是图层**可能影响**的连续格，
      `out_size` 是实际 mask 的精确像素尺寸，可为 1.5 格宽/局部高度，避免为了补空透明 margin 强行生成
      整段宽画布。下游 `overlay_layer` 必须显式写锚点与 offset；验收检查它是否只影响声明范围。
    handler 会校验声明与 `out_size`，不写 scope 的历史模板维持兼容；新模板与迭代模板必须补齐。
  - `size`（可选）：AI 出图档；缺省按 `out_size` 取最接近的合法档，给具体档则透传。
  - `contain_anchor`（可选，默认 `"center"`）：AI 原图比例和 `out_size` 不一致时的透明补边停靠点；
    可用 `"top"`/`"bottom"`/`"center"` 及 `"top-left"` 等组合。顶部标题层应设 `"top"`，
    令下游 `overlay_layer.offset_y` 直接控制标题的真实纵坐标。
  - `content_bounds`（可选 `[left,top,right,bottom]`）：抠绿后裁出实际 alpha bbox，由 PIL cover
    到固定矩形，矩形外透明；用于照片必须占据确定区域、不能接受 AI 坐标漂移的场景。
  - `post_shadow`（可选 object）：绿幕抠图后按透明层 alpha 用 PIL 加本地阴影，避免 AI 半透明阴影
    与绿底混色后被抠掉或留下绿边。可设 `color:[r,g,b]`（默认深灰）、`opacity`（0..255，默认 235）、
    `blur`（默认 12）、`grow`（默认 0）与 `offset:[dx,dy]`（默认 `[8,10]`）。阴影作用于整张层；
    若只应投文字，必须先将文字拆成独立图层。
  - `keep_debug_layers`（bool，默认 False）：抠绿前 AI 原图挂 `.info["greenscreen_raw"]`。
- **产物**：RGBA `Image`，尺寸**恰为** `out_size` 的透明底图层（不含底图）。
- **为何要两段尺寸**：gpt-image 只接受 16 倍数的合法档，`out_size` 通常不是（2051×2516）。
  故链路是「按 `out_size` 取最近合法档出图 → 抠绿 → resize 到精确 `out_size`」，缩小放大同一条路。
  resize 用直接缩放而非 `_fit_cover`：后者会**裁掉边缘**，对贴边的抠绿前景有切掉主体的风险，
  宁可微拉伸（2051×2516 vs 2576×3152 比例差 0.25%，视觉无感）也不裁。
- **配套**：`gen_layer` 出层 → `overlay_layer`（给 `anchor`）原尺寸贴到 bg 上。`anchor` 两维
  各支持 `left/center/right` × `top/center/bottom`（按子串判断）：宽画布压下一格用
  `"bottom-left"`，层比画布宽要左右对称裁则用 `"center"`（card-fan 首图 1958×2148 贴
  1290×2796 走的就是这条）。

### 9c-badge. `gen_badge` — AI 出「麦穗 + 排名/信任文案」→ 抠绿 → 缩到指定尺寸的透明徽章层
自成一体的一步：内部串两次 AI 调用，产出一张透明徽章层（两侧对称麦穗/桂冠 + 中间排名/信任型文案），
交下游 `overlay_layer` 摆位。与 `gen_layer` 的关键区别是**它不吃 prompt 字符串**——文案由 handler
内部一次 LLM 判断自主选型 + 生成（公式库钉在模块内），出图 prompt 全在内部拼，模板作者不写 prompt。

> **第二个合法调 `ai.analyze_images` 的地方**：`analyze_theme`（§3）曾称「唯一调用者」，
> gen_badge 是本设计明确选择的**例外**——文案生成（选「No.1 排名型」还是「Trusted by 信任型」并
> 填空）收进本徽章 handler、不单开通用 LLM step（这不是通用逻辑）。见本段与 `gen_badge.py` docstring。

内部两步：① `ctx.ai.analyze_images`（喂 `app_desc` + 截图，按内嵌公式库选型填空，返回
`badge_type`/`main`/`sub`）→ ② `ctx.ai.foreground_on_greenscreen`（喂麦穗参考图 + 内部拼的出图
prompt，抠绿 → 透明层 → 复用 gen_layer 缩放范式缩到 `out_size` 不裁边）。

> **② 的出图 prompt 内部已追加纯绿幕硬约束**（徽章以外铺纯绿 RGB(0,255,0)、麦穗/文字本身
> 不用绿色），下游 `_chroma_key_green` 才能把背景抠成透明。没有这条模型会把徽章画在白底上
> （白底 `g-r≈0` 抠不掉），产物就是「没抠图」的白块。此约束由 handler 内部拼，模板作者不用管。

- **inputs**（按类型自动分，顺序无所谓）：所有 **Image**=refs（麦穗参考素材 + 可选 App 截图），
  依序喂 AI；可选一个 **dict**=theme（`analyze_theme` 产出，取 `accent_color`/字体风格喂出图 prompt，
  不给走中性默认）。**不吃 prompt 字符串**（给了 str 当场报错）。
- **params**：
  - `out_size`（**必填**，`[w, h]`）：徽章层精确尺寸（同 `gen_layer` 口径，缺失/形状错/非正数报错）。
  - `size`（可选）：AI 出图档；缺省按 `out_size` 取最接近的合法档。
  - `main_text` / `sub_text`（可选 str）：**两个都给**则走覆盖捷径、**完全跳过 ① 的 LLM**（复现固化 / 手动指定）。
  - `category_hint`（可选 str）：给 ① 的方向提示（如「垂直兴趣类」），不给则 LLM 全自主。
  - `keep_debug_layers`（bool，默认 False）：抠绿前 AI 原图挂 `.info["greenscreen_raw"]`。
  - `backdrop`（可选 bool | dict，默认无）：抠绿后在徽章层**之下**垫一块半透明暗色圆角底板，
    令麦穗/文字在杂底照片（如生活照）上更可读。`True`=默认（暗色 `rgb(20,20,24)`、`alpha=150`、
    圆角 `min(w,h)*0.12`、铺满）；dict 可覆盖 `color`(`'#RRGGBB'`/`'r,g,b'`/`[r,g,b]`)、`alpha`(0-255)、
    `radius_frac`、`padding_frac`（四周内缩比例，0=铺满）。产物尺寸不变（仍 = `out_size`）。
  - `backend`（可选 str）：出图后端透传（openai/gemini，对齐 plan 162）。
- **产物**：RGBA `Image`，尺寸**恰为** `out_size` 的透明徽章层（不含底图）。
- **降级**：① 抛错 / 返回非法 dict（非 dict、main/sub 不全）→ 回落中性文案 `main="No.1"`、
  `sub=<app 名或通用类目词>`，徽章必出，降级与否落 log。
- **麦穗素材接入**：走现成 `load_asset` 读 `references/badge/wheat_laurel.png`（924×414，真 alpha，
  不踩 mode P 墨绿坑）成 RGBA，再作 input 喂 gen_badge；透明区由 `_flatten_ref` 铺纯绿后上传。
- **模板用法示例**：`load_asset(wheat)`（+ 可选 `analyze_theme`）→ `gen_badge` → `overlay_layer`（给 `anchor` 摆位）。

### 9d. `gen_cards` — AI 出绿幕卡片 → 抠绿 → 切分 → PIL 按几何摆位成透明卡片层
和 `overlay_foreground` 的分工是本 handler 存在的理由：`overlay_foreground` 一步做完
「出图 + 抠绿 + 叠底图」，卡片摆在哪**完全由 AI 画出来的位置决定**——不可调、也拿不到纯卡片层。
本 handler 只做「出素材 + 摆位」：AI 只管卡片长什么样（画在哪无所谓），摆位交给
`renderer.compose_cards` 用 PIL 按模板给的几何数字精确执行。故**卡片位置由模板数字定、不由 AI 定**
——这是它与「位置交给 AI」的绿幕链路的根本区别。产物是**透明底卡片层**（不含底图），
可单独落盘查看，再由 `overlay_layer` 叠到 bg+手机上。

- **inputs**（按类型自动分，顺序无所谓）：唯一 **str**=prompt（由 `build_prompt` 的
  `foreground` 模板给，含绿幕硬约束）；所有 **Image**=参考图 refs（版式示意图、App 截图）。
  - 例：`["cards_prompt", "ref_cards", "shot1"]`
- **params**：
  - `count`（int，默认 3）：期望卡片张数；切分多于此数时按面积取最大的前 N 个。
  - `card_w_frac`（float，默认 0.34）：每张卡统一宽度占**整幅**画布宽的比例（同宽 → 同尺寸）。
  - `card_w_fracs`（list[float]，可选，须给满 count 项）：逐卡宽度占整幅画布宽的比例；
    给出后覆盖 `card_w_frac`，用于严格控制递增、递减或主次尺寸节奏。
  - `centers`（list[[x_frac, y_frac]]，**须给满 count 项**）：每张卡中心的归一化坐标，
    **从左到右**给。卡片行的 Y 就在这里调（如对齐手机机身垂直中点）。
  - `angles`（list[float]，**须给满 count 项**）：每张卡倾角，CSS 顺时针为正，与 centers 一一对应。
  - `z_order`（list[int]，可选）：绘制顺序（须为 `0..count-1` 的排列，后画的压在前面）。
    缺省按 centers 顺序；给 `[0,2,1]` 即「左→右→中」，中间那张压在左右上面。
  - `shadow`（dict，可选）：给每张卡加投影，缺省不加。字段 `blur`/`opacity`/`offset:[dx,dy]`/`grow`/`color:[r,g,b]`，
    含义见 `renderer.compose_cards`；投影按卡自身 alpha 形状生成，倾斜的卡投影也跟着斜。
  - `size`（可选）：AI 出图档，`"canvas"`（默认）按 `canvas.full_w × h` 取合法档。
  - `keep_debug_layers`（bool，默认 False）：抠绿前 AI 原图挂 `.info["greenscreen_raw"]`，供排查绿够不够纯。
- **产物**：RGBA `Image`，**整幅**尺寸 `canvas.full_w × canvas.h` 的透明底卡片层（不含底图）。
  故按宽画布判据读 `full_w`；`tiles` 缺省 1 时 `full_w == w`。
- **切少了不炸**：AI 把两张卡画到一起而相连、切出块数少于 count 时，按实得张数循环取用摆满
  全部 centers；`centers`/`angles` 项数与 count 不符、`z_order` 非合法排列、抠绿后一块没切出 → 报错。
- **配套**：`gen_cards` 出卡片层 → `overlay_layer`（不给 anchor，整幅叠）叠到已贴手机的底图上。

### 9e. `overlay_layer` — 把透明底图层叠到底图（纯 PIL，不调 AI）
与 `overlay_foreground` 的区别：那个内部要调 AI 出图再抠绿；本 handler **完全不碰 AI**，
只做确定性合成——上游已产出透明底图层（`gen_cards` 的卡片层、`gen_layer` 的前景层），这里叠上即可。
把「出素材」与「叠合」分成两步：中间态（纯图层）作为独立产物留黑板可单独落盘，且叠合可反复重跑不烧额度。

- **inputs**（按出现顺序）：第 1 张 **Image**=底图 base（像素级保留）；第 2 张 **Image**=要叠的
  透明底图层 layer。多于两张取前两张。少于两张 → 报错。
- **params**：
  - `anchor`（可选 str）：给定走**锚点定位**——图层**保持自身尺寸不缩不裁**，按锚点角与底图对齐后
    合成，超出部分 PIL 自动裁。两维各按子串判断：含 `right`→右对齐、含 `center`→居中、否则左（默认）；
    含 `bottom`→底对齐、含 `center`→垂直居中、否则顶（默认）。故 `"center"` = 双向居中，
    `"bottom-left"` = 左+底。配 `gen_layer`（层尺寸模板指定、可宽于单格）用。
    **不给 anchor 时逐字保持历史行为**（`compose_foreground` 把层 `_fit_cover` 归一到底图尺寸再整幅叠），
    既有模板零影响；配 `gen_cards`（层已是整幅尺寸）就走这条不给 anchor。
  - `offset`（可选 `[dx, dy]`，默认 `[0,0]`）：锚点定位后再平移的像素量，正右/正下；只在给了 anchor 时生效。
  - `rotation_deg`（可选，默认 `0`）：围绕图层自身中心旋转；正值为顺时针，保持图层尺寸并透明裁切越界部分。
- **产物**：RGBA `Image`（尺寸 = 底图尺寸，两条路都是）。

### 10. `crop_screenshot` — 把截图规整到目标尺寸（纯 PIL，支持多种适配方式与锚点）
在套机模/送进 AI 出图前，先把用户截图统一到某个像素尺寸，避免截图原始比例与机模比例不符导致的形变或错位。

- **inputs**：`[screenshot]` — 待处理的截图 Image。多于一张时取第 1 张，其余忽略。
- **params**：
  - `target_size`（**必填**，`[w, h]`）：目标像素尺寸。
  - `fit`（可选，默认 `"cover"`）：适配方式
      - `"cover"`   等比缩放铺满目标，溢出按 `anchor` 裁掉（不变形、不留空）。
      - `"contain"` 等比缩放完整放入目标，不足处用 `pad_color` 补边（不变形、不裁切）。
      - `"stretch"` 直接拉伸到目标尺寸（会变形）。
  - `anchor`（可选，默认 `"center"`）：cover 裁切 / contain 补边的对齐方式
      - 纵向：`"top"` / `"center"` / `"bottom"`
      - 横向：`"left"` / `"center"` / `"right"`
      可写单值（如 `"top"` = 纵 top、横 center）或 `"top-left"` 这类组合。
  - `pad_color`（可选，仅 contain 用，默认透明 `[0,0,0,0]`）：`[r,g,b]` 或 `[r,g,b,a]`。
- **产物**：目标尺寸的 RGBA `Image`。
- **配套**：card-fan 在套机模前先裁剪截图（hero 用 867×1601、showcase 用 1125×2143），
  避免用户截图比例与机模不符时产生变形。`fit="cover"` + `anchor="top"` 保住顶部、裁掉底部
  （App 顶部通常是关键界面，底部往往是导航栏可裁）。

### 11. `add_frame` — 给截图套边框（框色可按背景和谐同系反推）
把一张截图套上主工具流同款边框（圆角描边框 + 机身 + 状态栏/灵动岛），复用 core 的
`_build_phone_sprite`，与主工具像素级一致。边框色可指定，也可按背景「和谐同系」自动反推。

- **inputs**（按类型自动分，顺序即写序）：第 1 张 **Image**=背景底图（仅取色源，不改动）；
  第 2 张 **Image**=待套框截图。少于两张 Image → 报错。
  - 例：`["bg", "shot1"]`——用 bg 主色反推框色，给 shot1 套框。
- **params**：`frame_style`（可选）：边框预设 id（见 `core/frame_style.py` 的 `_FRAME_PRESETS`，
  如 `amber_yellow` / `white` / `black_thin`）；缺省 / `"auto"` → 采样背景主色
  （`sample_bg_dominant`）后 `pick_frame_style_id_by_bg` 挑同系且对比足够的框。
- **产物**：RGBA `Image`，带框截图，**尺寸略大于入参截图**（多出描边 + 机身外扩一圈）。
- **配套**：先 `clean_bg`→`ai_image` 出干净背景，再对每张截图 `add_frame`（引同一 bg），
  四张共用一底图 → auto 反推出同一框色 → 框色一致；套框后的截图再喂 `overlay_foreground`，
  卡片就自带边框、不再是裸截图直贴。

### 12. `slice_tiles` — 整幅宽图切成多张上架图（纯 PIL 确定性，产物是列表）
宽画布方案的**最后一步**：前面所有 step 都在一整幅 `canvas.full_w × canvas.h`（如
4×1290=5160 宽）上构图，构图完成后按格切开交付。元素跨接缝是白拿的——相邻两张上架图
在货架上并排时自然连成一片，不需要额外摆位 handler。

- **inputs**：`["整幅宽图产物"]`（取第一张 Image，其余忽略）
  - 例：`{"id": "tiles", "type": "slice_tiles", "inputs": ["wide_final"]}`
- **params**：
  - 无 `index`（缺省）：切成全部 `canvas.tiles` 张，产物是**列表**（宽画布最后一步用）。
  - `index`（int，0-based）：**只裁第 index 格**，产物是**单张 `Image`**（非列表）。供
    「裁单格 → 在真格上补装饰 → 贴回原位」的**格级装饰回路**取某格当独立底图用（见
    arched-window：`slice_tiles(wide_final, index=i)` → `overlay_foreground(该格, decor prompt)`
    → `overlay_layer(running, 装饰格, offset=[i*w,0])` 贴回）。`index` 越界（<0 或 ≥tiles）
    或非整数当场点名报错。
- **产物**：`list[Image.Image]`（无 index，共 `canvas.tiles` 张、按 tile 序从左到右、每张
  `canvas.w × canvas.h`）或单张 `Image`（给 index，尺寸 `canvas.w × canvas.h`）
- **尺寸不符当场报错**：入图宽必须 == `canvas.full_w`、高必须 == `canvas.h`，否则点名实际值
  与期望值抛 `ValueError`，不默默切歪。宽图由 `ai_image(size="canvas")` 一路产出时尺寸天然对得上。
- **落盘**：产物是列表，`server.py` 的交付图循环按列表展开成 `NN_<oid>_1.png`…`NN_<oid>_4.png`
  （`NN` = outputs 序号，后缀从 1 起）。单图产物照旧 `NN_<oid>.png`。
- `tiles == 1`（四个现有模板）时返回单元素列表、内容即整幅原图，语义干净退化。
  想同时看整幅宽图，把宽图那步 id 写进 `debug_outputs` → 落 `dbg_<id>.png`。

### 12b. `stitch_tiles` — N 张单格 bg 硬拼成整幅宽图（纯 PIL 确定性，`slice_tiles` 逆运算）
宽画布方案的**另一条 bg 来源**：不再靠 `ai_image(size="canvas")` 一次性出整幅底图，而是各自
生成 N 张**单格宽** bg，交本 handler 从左到右硬拼成整幅宽 canvas，再接入 wide-canvas 现有
合成链（`resolve_layout / place_phone / gen_title / slice_tiles`），下游一行不改。本质是
`slice_tiles` 的逆运算。

- **inputs**：`[bg1, bg2, ...]`（N 张 Image，**按 inputs 顺序从左到右**拼；混入非 Image → 报错）
  - 例：`{"id": "wide_bg", "type": "stitch_tiles", "inputs": ["bg0", "bg1", "bg2", "bg3"]}`
  - **可同图引用 N 次**：`["bg","bg","bg","bg","bg"]` 合法（schema 已验重复引用），拼出「5 格同一张
    单格 bg」的整幅——最省额度（bg 只出一次）、且五格底纹天然一致。要五格各异才给 N 个不同 bg id。
- **params**：无
- **尺寸归一**：每张入图先 `_fit_cover` 归一到 `(canvas.w, canvas.h)`（等比铺满再居中裁，绝不
  拉伸/留空），故喂非标准档尺寸（如 1456×3152）也能拼成精确 `(N × canvas.w) × canvas.h`。
- **产物**：一张 `(N × canvas.w) × canvas.h` 的 RGBA 宽图。输出宽由**入图张数 N**决定（`N × w`），
  只读单格 `canvas.w`/`canvas.h`，**绝不用 `full_w`**（否则 N != tiles 时会绕过校验）。
- **`N != canvas.tiles` 当场报错**：点名实际张数与 `canvas.tiles`，拒绝拼错。
- **硬拼不羽化**：接缝处不做渐变融合，跨接缝的连续性由调用方的 bg prompt 负责。
- `N == 1` 干净退化：归一单张返回 `canvas.w × canvas.h`。

### 13. `bottom_mask` — 成图底部叠主题色渐变蒙版（确定性 PIL，四张一致）
在成图底部叠一层主题色竖直渐变蒙版（底边最浓、向上渐透、顶部完全透明），**纯 PIL 确定性合成**，
不走 AI。为何不用 AI 画蒙版：AI 修饰与「背景完全不变」硬约束打架，四张里往往只有个别命中；
本 handler 改用 PIL 精确合成——同一主题色 → 四张像素级一致、必然出现。常用作交付图最后一步
（card-fan / pixelart-cards 都是），压在所有视觉元素之上。

- **inputs**（按类型自动分）：恰好 1 张 **Image**=待叠蒙版的成图（base）；可选 1 个 **dict**
  （analyze_theme 主题）→ 从中取蒙版颜色。没给 theme 时走 `params.color`，再兜底中性深色。
  多于一张图 → 报错（无法判定哪张是底图）。
- **params**（均有缺省）：
  - `color`（可选 str）：蒙版颜色，`#RRGGBB` 或 `r,g,b`。给了就优先用它。
  - `color_key`（可选 str）：从 theme 取哪个色，默认 `"primary_color"`，可设 `"accent_color"`。
  - `height_frac`（可选 float）：蒙版带高占画布高比例，默认 0.22。
  - `max_alpha`（可选 int）：底边最浓处 alpha（0~255），默认 200。
- **产物**：RGBA `Image`（底部带主题色渐变蒙版的成图，尺寸不变）。
- **配套**：四张的最终 step 都套 `bottom_mask(inputs=[前一步产物, theme], params={color_key, height_frac, max_alpha})`，
  同一 theme → 蒙版颜色/高度/透明度四张完全一致，视觉统一。

---

## 三·补 出图尺寸的两条硬闸（写 out_size / size 前必看）

默认后端 `chatgpt_image`（gpt-image-2）对**出图尺寸**有两条硬约束，任一越界当场 400 →
`AIGenerationError`，这一步直接失败、不是画质问题：

1. **长宽比 ≤ 3:1**（长边 / 短边）。
2. **总像素 ≤ ~8.29M**（约 3152×2632；单边另有 ≤3840 与 16 倍数约束）。

坑在 `canvas_to_size(w, h)`（`providers/openai_image.py`）：它只做「**把最长边缩到 3152** +
取 16 倍数 + 单边夹 [16,3840]」，**不检查上面两条**。凡 handler 缺省 `size`（`gen_layer` /
`gen_badge` / `ai_image(size="canvas")` / `overlay_foreground(size="canvas")`），出图档都由它
按 `out_size`（或画布）自动算，于是两类 `out_size` 会被它推爆：

| out_size 形状 | canvas_to_size 算出 | 越界 |
|---|---|---|
| 近方形且小（如徽章 640×640） | 3152×3152 = **9.93M** | 爆总像素（最长边被无谓抬到 3152） |
| 极端宽扁（如标题条 1290×399） | 3152×976 = **3.23:1** | 爆长宽比（长边顶 3152、短边太矮） |
| 细长竖图（1290×2796、1284×2778） | 1456×3152 = 2.16:1 / 4.59M | ✅ 达标（正是它调优的档） |

**规避规则（写模板时）**：给 `gen_layer` / `gen_badge` 定 `out_size`、或写任何缺省 `size` 的出图
step 前，拿 `out_size` 自己过一遍这两条闸——

- **别让近方形/小图走自动档**：`canvas_to_size` 一定把最长边抬到 3152。方形徽章想要清晰又不超
  像素，显式写 `size:"2048x2048"`（4.19M）之类的合法方档，别指望缺省。
- **宽扁标题条盯死 3:1**：`out_size` 宽 / 高 > 3 的，缺省档必爆比例。要么把 `out_size` 高度加够
  （宽/高 ≤ 3，如 1290×519=2.49:1 就安全），要么显式 `size:"3072x1024"`（正好 3:1）透传。
- **拿不准就自查**：`.venv/bin/python -c "from demo.collage_poster.providers.openai_image import canvas_to_size as c; w,h=map(int,c(OUT_W,OUT_H).split('x')); print(f'{w}x{h}', round(max(w,h)/min(w,h),2),':1', round(w*h/1e6,2),'M')"`
  ——比例 >3 或像素 >8.29 就得显式写 `size`，别用缺省。

> 治本方案（给 `canvas_to_size` 补「超 3:1 收窄长边、超 8.29M 等比缩小」两道闸）会一次修好所有
> 调用方，但那是改公共函数、需另跑其既有档位单测确认不漂；在没做治本前，模板层照上面三条规避。
> `bg` / `decor*` 这些已显式写死 `"1456x3152"` 的 step 天然安全，就是这个道理。

---

## 四、组合套路（照抄 `templates/dating.json`）

一套「1 张主视觉 + 3 张展示图」的典型编排：

1. `pick_person` / `load_asset` ×N / `load_asset`(mockup) — 备齐素材
2. `analyze_theme`（喂全部截图）— 定主题，后面都读它
3. **主视觉**：`build_prompt(portrait_bg)` → `ai_image`(图生图) → `place_phone(ai)` →
   `build_prompt(decorate)` → `ai_image`(让 AI 写标题)
4. **展示图 ×3**：`build_prompt(clean_bg)` → `ai_image` 出干净背景，然后每张：
   `resolve_layout` → `place_phone(composite, 带 geom)` → `gen_title`（本地画字）→
   `build_prompt(decorate_only)` → `ai_image`（只补装饰、不碰文字）
5. `outputs` 收 4 张最终图。

**关键约定**：
- 标题走 `gen_title` 本地画时，配套 `decorate_only`（绝不让 AI 再写字）；让 AI 写标题时用 `decorate`。
- 几何一处算（`resolve_layout`），`place_phone` 和 `gen_title` 都引它，手机与标题同源不漂移。
- 主题一处调（`analyze_theme`），下游只读，四张风格一致、不重复调 LLM。

### 4b. 变体：背景锁死的编排（照抄 `templates/card-fan.json`）

上面那套里，末尾的 `ai_image` 是图生图、会把背景一起重画——背景是纯渐变时看不出，背景一旦
复杂（如 `photo_collage` 的倾斜照片网格）就会四张各漂一套。card-fan 因此把**每一个 `ai_image`
都换成了 `overlay_foreground`**，全链路底图不进 AI：

1. `analyze_theme` → `gen_theme_photos` → `photo_collage` 拼出 `bg`（一次，四张共用）
2. 四张各自 `add_frame` 套框
3. **主视觉**：`gen_layer`(`foreground` prompt + 示意图/截图，`out_size` = 示意图尺寸)
   出卡片簇层 → `overlay_layer`(bg + 该层，`anchor: center`) 居中贴 →
   `overlay_foreground`(上一步产物 + `title_decor_layer` prompt) 出**标题+装饰同层** → `bottom_mask`
   - 卡片簇这步**刻意不用 `overlay_foreground`**：那个内部 `_fit_cover` 会把前景摊满画布，
     1958×2148 的横构图示意图被硬拉成 1290×2796 的竖构图，扇形张开幅度全变。改成
     「按示意图原尺寸出层 + 居中贴」，比例随示意图，超出画布的左右各裁一半。
     后三张手持图的示意图本就是画布比例（1610×2955 / 1290×2796），故照旧走 `overlay_foreground`。
4. **展示图 ×3**：`overlay_foreground`(bg + `foreground` prompt + 手势图/截图) →
   `overlay_foreground`(上一步产物 + `decor_layer` prompt) 出装饰层 → `bottom_mask`
5. `outputs` 收 4 张。

**这套的取舍**：
- 背景**必然**一致（PIL 合成，不是靠 prompt 求模型），主体与装饰分两层出，各层可单独重跑。
- 首图标题由出图模型写（要艺术感）且与装饰同层一次出完，故标题字形/落点仍不可控——
  要可控就换 `resolve_layout` + `gen_title` 本地画，配 `decor_layer`。
- 装饰层的代价：AI 看不到自己画的装饰与底图叠合后的效果（它只拿到底图当参考），
  故装饰与画面的「呼应感」不如图生图，胜在确定。
- 结构由 `tests/test_template_card_fan.py` 兜底：断言全链路无 `ai_image`、
  跑完一次 `image_to_image` 零调用。改模板若退回图生图，测试会红。

### 4c. 变体：卡片层分离（照抄 `templates/pixelart-cards.json`）

与 card-fan 的根本区别：card-fan 让 AI 定卡片位置（靠示意图压「严格保持版式不变」），
pixelart-cards 让 **PIL 定卡片位置**（模板 `centers`/`angles` 数字）。链路从
`overlay_foreground`（AI 出前景 + 位置）换成 `gen_cards`（AI 只画长相）+ `overlay_layer`（PIL 摆位）。

1. `analyze_theme` → `build_prompt(clean_bg)` → `ai_image` 出底图（或用 `photo_collage`）
2. `place_phone(composite)` 贴手机到底图
3. **主视觉**：`build_prompt(foreground, content="画三张卡片、彼此分开、不要排版")` →
   `gen_cards`(prompt + 示意图 + 截图，`count: 3`, `centers: [[0.28,0.59], [0.50,0.55], [0.72,0.59]]`,
   `angles: [-11, 0, 11]`, `z_order: [0,2,1]`, `card_w_frac: 0.34`, `shadow: {blur,opacity,offset,grow}`) →
   `overlay_layer`(手机底图 + 卡片层) → `build_prompt(decorate)` → `ai_image` 写标题 → `bottom_mask`
4. **展示图 ×3**：`resolve_layout`(不同 layout_id) → `place_phone(composite, 带 geom)` →
   `gen_title(engine=pil/ai_artword)` → `build_prompt(decorate_only)` → `ai_image` 补装饰 → `bottom_mask`
5. `outputs` 收 4 张。

**这套的取舍**：
- **卡片位置 100% 可控**：`centers` 改一个数字就能微调，倾角/层叠/阴影全是 PIL 参数。
- **前提是 AI 能把卡片画分开**：prompt 须明确「彼此完全分开、互不接触」，示意图画成独立块。
  AI 偶尔把两张卡画到一起（相连），`split_sprites` 切出块数少于 `count`——此时按实得张数循环取用
  摆满全部 `centers`，不炸但会重复（三张卡只切出两块就会有一张重复）。
- 示意图**只管长相、不管位置**：示意图里卡片摆哪无所谓（只要彼此分开、能切出来），最终位置由
  `centers` 决定。这是它与 card-fan 示意图（钉死位置）的根本区别。
- 主视觉末尾仍走 `ai_image` 写标题（不可控），后三张走本地 `gen_title`（可控）。

### 4d. 变体：宽画布切图（照抄 `templates/wide-canvas.json`）

整幅宽图（如 4×1290=5160 × 2796）上构图，最后切成 4 张上架图。元素可跨接缝，相邻图并排时自然连成一片。

1. `analyze_theme` → `build_prompt(clean_bg)` → `ai_image(size="canvas")` 出整幅底图
   - `canvas: {w:1290, h:2796, tiles:4}`，`ai_image` 读到 `full_w=5160` 取合法档出整幅图。
2. 四张截图各自 `resolve_layout`(同 `layout_id`、不同 `tile: 0/1/2/3`) → 得到四个 geom（frame 已平移到各格）
3. 四个 `place_phone(composite, 带 geom)` → 四台手机逐个叠到同一张整幅底图上
4. 四个 `gen_title(带 geom)` → 四条标题逐个叠到同一张整幅底图上（字号按 `1/tiles` 缩）
5. `slice_tiles`(整幅最终图) → 切成 4 张 `1290×2796`，按 tile 序返回
6. `outputs: ["tiles"]` → 产物是列表，`server.py` 展开成 `01_tiles_1.png`…`01_tiles_4.png`

**这套的取舍**：
- **接缝处元素天然连续**：标题排得宽会自然压过格子边界到隔壁图，手机倾斜也能跨格，无需人工算接缝对位。
- **四张用同一张底图、同一个 layout**：视觉最统一，代价是灵活性低（不能某张换布局）。
- **字号自动缩放**：`gen_title` 内部按 `canvas.tiles` 把 `main_size_frac` 等 4 个字段除以 tiles，
  口径是「按单格 1290 算字号」——不缩就字大 tiles 倍。
- **只在末尾切一次**：中间态全是整幅图，无法单独看某一张；想看整幅，把切分前那步 id 列进 `debug_outputs`。

### 4d-坑. 宽画布通病：元素必须按「单格宽 `w`」算，别按「整幅宽 `full_w`」

宽画布底图是整幅（如 5×1290=6450），但**每个元素的尺寸/落点该以单格 1290 为基准**。几何真源
`resolve_layout` 做对了——它按单格算完再平移 `x += tile*w`（见 §6）。凡走它的路（`place_phone
(composite, 带 geom)` / `gen_title(带 geom)`）都自动对齐单格，**这是唯一安全的路**。

危险在**绕开 resolve_layout 的旁路**：它们拿「整幅底图宽」当基准，宽画布下元素被放大/推偏
`tiles` 倍。已知两处（arched-window 实测踩中）：

| 旁路 | 病灶 | 后果（tiles=5 为例） |
|---|---|---|
| `place_phone(mode=ai)` 用 params 定位（不传 geom） | `compose_ai_phone` 里 `offset_x * cw`，`cw` 是整幅 6450 | 写 `offset_x:0.30` 本意单格 30% ≈387px，实际 0.30×6450=1935px，手机整个飞到隔壁格 |
| `gen_title(engine=ai_artword)` | 贴回时 `scale=min(1, W/lw…)`，`W` 是整幅宽 | 艺术字只有「超过整幅 6450」才缩；原生 1290 恰好=单格才没露馅，判据本身是错的 |

**根因**：这两条是宽画布之前的老代码，当年 `canvas.size==单格`，`offset*cw` 没毛病；上宽画布后
只有 `resolve_layout` 主路补了 tile 平移，这两条旁路被漏掉。与 `canvas_to_size` 同性质——
「老函数只在单格场景验证过，宽画布来了露馅」。

**写宽画布模板时的规避**：
- 手机**一律走 `resolve_layout`(带 `tile`) + `place_phone(composite, 带 geom)`**，别用 `place_phone
  (mode=ai)` 的纯 params 定位（它没有 tile 概念）。非要 ai 贴屏抠绿不可时，`offset_x` 得自己
  按整幅比例折算（想落单格 N 的 30% → 写 `(N + 0.30)/tiles`），且清楚这是权宜。
- `gen_title` 用 `pil` 引擎（它有 `_scale_style_for_tiles` 按 tiles 缩字号，是对的）；`ai_artword`
  在宽画布上要留意艺术字宽度不受单格约束，排得过宽会压过接缝（有时是想要的跨缝效果，确认是不是）。
- 通用自检：任何「元素尺寸/offset 按比例算」的 param，先问「这个比例乘的是单格还是整幅？」——
  期望单格就确认该路走了 resolve_layout，或把比例自己除以 `tiles`。

> 治本方向（未落地）：给 `place_phone(ai)` / `compose_ai_phone` 补 `tile` 入参、offset 按单格宽算
> 再平移 `tile*w`；`gen_title` 艺术字缩放基准从 `base.size` 换成 `canvas.w`。落地前照上面规避。

---

## 五、可用能力速查（枚举值全表）

写模板时需要填的枚举值，按类别速查：

**build_prompt 的 `template`**（9 个命名模板，仅此 9 个合法）：
- `portrait_bg` / `clean_bg` / `clash_bg` / `decorate` / `decorate_only` / `foreground` / `decor_layer` / `title_decor_layer` / `theme_photo`

**gen_title 的引擎与风格**：
- `engine`: `pil`（默认，主工具 PIL 内核）/ `ai_artword`（AI 画艺术字、PIL 贴回）
- `text_style_id`（pil 用，12 个）: `big_first` / `soft_glow` / `dark_sub` / `italic_neon` / `block_caps`
  / `gradient_banner` / `navy_banner_white_shadow` / `black_pill_rounded_tilted_banner`
  / `white_card_purple_stars` / `yellow_pill_magenta_shadow` / `pink_banner_white_sub_card` / `black_pill_rounded`
- `style_id`（ai_artword 用，3 个）: `chat_bubble_gradient` / `comic_pop_bw` / `warm_brush_banner`

**resolve_layout 的 `layout_id`**（23 个，见 §6 `resolve_layout` 的 params 段详细分类）

**place_phone 的 `mode`**: `composite`（默认，纯 PIL）/ `ai`（AI 贴屏抠绿）

**所有 handler 类型**（20 个，`handlers/__init__.py` 的 `HANDLERS` 表）：
`load_asset` / `pick_person` / `gen_theme_photos` / `analyze_theme` / `build_prompt` / `ai_image`
/ `resolve_layout` / `place_phone` / `gen_title` / `crop_screenshot` / `overlay_foreground` / `gen_cards` / `gen_layer`
/ `gen_badge` / `overlay_layer` / `photo_collage` / `add_frame` / `bottom_mask` / `slice_tiles` / `stitch_tiles`
