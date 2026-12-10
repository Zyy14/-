---
template_id: warm-editorial-style
stage: 1
status: reviewed
depends_on: ["01a-brief"]
reference_images:
  - /Users/hql/Downloads/图片/新模板/模板7/切片.png
---

# warm-editorial-style 识图规格（01-spec）

> 本规格固化四联的阅读节奏和层级，不固化参考中的人物、服装、隐私承诺、暖棕色或英文功能文案。首格是无手机、无运行时截图的 AI 主题 Hero；它必须由 `app_desc` 与四张截图的主题分析引导，而非以 UI 充当主体。

## 一、共享段（四张图共用的约束）

### 画布与模式
- 观察：参考是四个 1290×2796 竖格拼成的一张横向连续画面，背景上的浅底与深色承托块跨越切片边界。
- 分档：固定为一张宽背景与四个独立切片；标题和主体均属于各自单格，背景绝不逐格重画。
- 落地：`canvas: {w:1290, h:2796, tiles:4}`；`build_prompt(clean_bg) → ai_image(size:"canvas")` 先出唯一的 `5160×2796` 背景，最后 `slice_tiles` 输出 4 张。
- 备注：背景是唯一允许使用 `ai_image` 的步骤，必须在所有手机、主题层、标题之前完成。

### 范式决策与视觉重点
- 最终范式：宽画布切图 + 一次性背景打底 + `gen_layer → overlay_layer` 的格级 AI 图层 + `resolve_layout → place_phone(composite)` 的确定性手机与 `gen_title` 标题层。
- 效果图证据与未选范式的原因：背景的米浅区、深色有机块和顶部节奏跨格相接，故不能分格生成；格 2 的成果照必须压在既有手机前，故不能在背景之后再用 `ai_image` 重画。未选独立单图范式，因无法保证连续背景；未选全幅 `overlay_foreground`，因前景会铺满宽图并污染相邻格。

| 视觉重点 | 优先级 | 图面证据 | JSON 消费 step | 定位方式（PIL / 示意图 / AI） | 缺失后果 |
|---|---|---|---|---|---|
| 四格连续背景与深浅承托块 | P0 | 深色区域和浅色留白跨竖向接缝连续 | `bg_prompt`、`bg`、`slice_tiles` | AI 仅打底 | 套图读成四张无关海报 |
| 无手机 Hero 的主题拼贴 | P0 | 首格是人物/成果情境拼贴和大标题，不以 UI 为主 | `hero_layer`、`hero_title` | AI 位置由 `01-layout-skeleton.png` 钉死后 PIL 贴回 | 首格重新退化为 UI 展示或没有产品主题 |
| 格 1 的手机内容证据 | P0 | 直立手机内显示可浏览的多项内容 | `g1`、`phone1` | PIL | 中段没有可信产品入口 |
| 格 2 成果照前压手机 | P0 | 略倾斜大图覆盖手机，大图强于 UI | `result_layer` | AI 由骨架示意定位，PIL 贴回 | “界面产出为现实成果”的动作消失 |
| 格 3 沉浸手机加圆形来源预览 | P0/P1 | 近满幅成果手机，小圆图压在上缘 | `g3`、`phone3`、`preview_layer` | 手机 PIL；预览 AI+示意图 | 收束没有来源到结果的呼应 |
| 深色圆角标题带与锐利标题 | P1 | 格 1-3 顶部均有高对比胶囊标题；首格有独立大标题 | `title_plaque_layer`、`title0..title3` | AI 图层 + PIL 标题 | 扫读能力和统一节奏变弱 |

### 背景策略
- 观察：浅色主底之上有连续的深色有机承托区；材质平面、低存在感。
- 分档：承托块的跨格轮廓固定；色相、轻微纸感/颗粒与具体装饰母题主题化，但不引入金属、玻璃、强纹理或奢华材质。
- 落地：`theme=analyze_theme(inputs:[shot0,shot1,shot2,shot3], derive:{background_style,...})`；`bg_prompt=build_prompt(template:"clean_bg", inputs:[theme], include_app_desc:true, prompt_hint:"...{background_style}...") → bg=ai_image(inputs:[bg_prompt,shot0,shot1,shot2,shot3], size:"canvas")`。
- 备注：`background_style` 的来源为 `analyze_theme.derive`，实际消费者为 `bg_prompt.prompt_hint`；prompt 明写“横向一整幅、无分栏线或接缝”。

### 视觉转译 → JSON 表

| 参考表现 | 设计作用 | 固定几何 / 视觉关系 | 主题化槽位与来源 | JSON 消费 step / 参数 |
|---|---|---|---|---|
| 横向四联连续底 | 将故事从主题介绍推进到 UI、成果与收束 | `tiles:4`；一张整幅 bg 后再切片 | `background_style` ← `derive`；基础 `primary_color`、`accent_color`、`vibe_words` | `bg_prompt.prompt_hint` |
| 首格无手机的拼贴 Hero | 先说清 App 服务的内容与氛围 | AI 主体仅限 tile 0；标题留在 `[.08,.40,.48,.25]` | `hero_scene`、`hero_collage_style` ← `derive` | `hero_prompt.content` → `gen_layer(layer_scope:{kind:"tile",tile:0})` |
| 手机内真实 UI | 让后三格有运行时证据 | 格 1/2/3 的 `centered_top_bleed` frame 固定 | `screenshots`；不承载固定业务语义 | `load_asset(index:1..3)` → `place_phone(composite)` |
| 前景成果照压住手机 | 把 UI 的能力转换成可感知结果 | tile 2 前景 `[.05,.29,.90,.61]`，视觉“顶部向左”约 4 度，位于手机前 | `result_scene` ← `derive`；基础 `vibe_words` | `result_prompt.content` → `gen_layer` → `overlay_layer(rotation_deg:-4)` |
| 小圆预览压手机上缘 | 表达来源/前后关联 | tile 1/3 的圆形允许区分别 `[.60,.19,.27,.16]`、`[.03,.18,.30,.18]` | `preview_scene` ← `derive` | `preview_prompt.content` → tile-scoped `gen_layer` |
| 胶囊标题带、稀疏方向标记 | 强化每格可扫描性与编辑感 | 格 1-3 上带 `[.08,.03,.84,.17]`；首格转换标记在右下 | `decoration_style` ← `derive`；`icon_motif`、`accent_color` | `plaque_prompt` / `decor_prompt.instruction`；标题 `slogan_index:0..3` |

### 标题风格
- 观察：短句、粗体、白色高对比字位于深色圆角承托带；首格大标题位于拼贴的留白中。
- 分档：四个标题内容仅来自 `shared.slogans[0..3]`，字形、字色、承托带颜色随 `theme`；标题与背景装饰不必由同一 AI 层写出。
- 落地：`gen_title(engine:"pil", text_style_id:"block_caps", slogan_index:0..3)`；`g0` 用内联 `title_center:[0.31,0.54]`，`g1..g3` 用 `centered_top_bleed` 的 headline centers。无字的圆角承托带走 `decor_layer → gen_layer → overlay_layer`。
- 备注：`block_caps` 最接近参考的厚实、清晰、多行短标题；PIL 保证宽画布切片后文字锐利。标题带由 AI 生成无字形状，位置须受阶段 1.5 骨架约束。

### 四张之间的一致 / 变化约束
- 必须一致：一次 `theme`、同一整幅背景、低存在感平面材质、标题承托语言、稀疏的 `{icon_motif}` 点缀与标题字号路线。
- 该变化：首格为 phone-free 主题 Hero；格 1 为 UI 浏览证据；格 2 是成果图压手机；格 3 是沉浸式手机收束。截图与 slogan 的索引只为供给独立槽位，不预设它们的业务功能或语义。
- 用户确认：格 1-3（切片 2-4）中的 AI 图层是服务于“突出实际 App 功能”的编排手段，不是对 AI 内容大小、品类或功能流程的固定声明。运行时截图始终承担实际功能证据；主题分析依据 `app_desc` 与四张截图决定 AI 层是否作为成果、操作对象、使用情境或来源提示，同时遵守标题避让和前后层级，不得把参考图的服装/视频功能写死。

## 二、逐张段

### 图 1 · phone-free AI theme Hero（tile=0）
- 意图：不用 UI，先通过清晰的主题情境、输入/成果关系和大标题让人理解 App 服务的内容与核心氛围。
- 前景主体：
  - 观察：参考首格由多张异尺度圆形/有机裁切主题图组成，左侧大图、右上小图和底部图形成拼贴。
  - 分档：固定为没有手机的主题拼贴、左重右轻、围绕标题留白；具体人物、物品、照片内容和裁切轮廓由主题分析决定。
  - 落地：`hero_prompt=build_prompt(template:"foreground", inputs:[theme], content:"只在整幅画布从左数第 1 个竖条区域作画；依据 {hero_scene} 和 {hero_collage_style} 生成清晰的主题 Hero 情境拼贴...严格保持骨架中主体、标题留白和层叠关系...") → hero_layer=gen_layer(out_size:[1290,2796], layer_scope:{kind:"tile",tile:0}, contain_anchor:"top") → overlay_layer(anchor:"top-left", offset:[0,0])`。
  - 备注：这是用户明确要求的独立 AI 主题 Hero 步骤；不输入手机框、截图或 UI 参考，只有 `analyze_theme` 先从 `app_desc` 与四张截图派生出 `hero_scene`。
- sticker / 装饰：
  - 观察：少量星形、箭头、标签式转换标记围绕拼贴。
  - 分档：固定为右下转换提示和周边少量散点；具体符号随 `icon_motif` 与 `decoration_style` 变化。
  - 落地：`hero_decor_prompt=build_prompt(decor_layer, inputs:[theme], instruction:"只在第 1 格右下允许区画少量 {decoration_style} 的方向/转换标记...") → gen_layer(tile:0) → overlay_layer`。
  - 备注：不得写任何固定服装词、英文标签或额外文字。
- 标题区域与排版：`g0=resolve_layout(inputs:[shot0], layout:{title_center:[0.31,0.54]}, tile:0)` 实取 `headline_center=(400,1510)`；`hero_title` 容量两至四行，`slogan_index:0`。
- 截图承载条件：无；首格严禁放置手机、手机框、App UI 或截图裁切。
- 几何数字：无手机 frame；标题中心 `[(0.31×1290),(0.54×2796)] = (400,1510)`，来源为 `resolve_layout` 内联 title center；Hero AI 允许区 `[.02,.02,.96,.96]`，标题安全区 `[.08,.40,.48,.25]`。
- AI 产物落地方式：`gen_layer` 生成绿幕透明主题层，再由 `overlay_layer` PIL 贴回；无后续 `ai_image`。

### 图 2 · UI 浏览证据（tile=1）
- 意图：让用户看到 App 能承载、浏览或组织一组主题内容，不绑定任何具体页面功能。
- 前景主体：
  - 观察：一台直立手机占下半格，屏幕内容以网格/多项信息读作产品证据，右上有小圆主题预览。
  - 分档：手机正放、标题在上、圆预览压在上缘的关系固定；屏内具体页面由运行时截图决定。
  - 落地：`g1=resolve_layout(layout_id:"centered_top_bleed",tile:1)` → `phone1=place_phone(mode:"composite", inputs:[...,shot1,g1])`；实取 `frame=(1419,671,1031,2236)`、`headline_center=(1935,318)`。
  - 备注：截图 index 仅是此手机的素材槽，不暗示其必须是网格或任何业务页面。
- sticker / 装饰：`preview_layer` 只在 tile 1 `[.60,.19,.27,.16]` 放一枚由 `{preview_scene}` 主题化的小圆预览，手机之后、标题之前。
- 标题区域与排版：上方 `title_zone=[.08,.03,.84,.17]`，`title1=gen_title(...slogan_index:1)`，两行以内。
- 截图承载条件：手机内需完整、可读；允许小圆预览压住右上机身边缘，但不得遮住主界面中部。
- 几何数字：`layout_id:"centered_top_bleed"`、tile 1；上述 frame/headline center 均由 `resolve_layout` 单格计算后 x 平移 1290 得出。
- AI 产物落地方式：手机由 PIL 合成；圆预览/承托带/稀疏装饰为 tile-scoped 绿幕层贴回。

### 图 3 · 前景成果压手机（tile=2）
- 意图：强调 App 可将输入转成可感知的主题成果或使用情境，不预设成果类型。
- 前景主体：
  - 观察：后置直立手机只露出边缘/顶部 UI；一张大幅竖图从前景抽出并压住它。
  - 分档：固定为前景图大于手机且盖住屏幕中下部；成果场景、人物/物件、服装、材质主题化。
  - 落地：`g2=resolve_layout(layout_id:"centered_top_bleed",tile:2) → phone2=place_phone(composite)` 后，`result_layer=gen_layer(out_size:[1290,2796],layer_scope:{kind:"tile",tile:2})`，其 prompt 消费 `{result_scene}`，阶段 1.5 骨架明确前景图 bbox `[.05,.29,.90,.61]`，随后 `overlay_layer(anchor:"top-left",offset:[2580,0],rotation_deg:-4)`。
  - 备注：`overlay_layer.rotation_deg:-4` 为逆时针、视觉“顶部向左”；这与 layout 的 tilt 口径不同，不能直接复用正负号。结果图内容默认由 AI 生成，独立贴回，不重绘背景或手机。
- sticker / 装饰：只保留左下/右下极少量 `{icon_motif}` 转换符号，避让成果图和标题。
- 标题区域与排版：`headline_center=(3225,318)`，`slogan_index:2`；上带高度不超过 `.20`。
- 截图承载条件：手机作为后层证据，至少露出顶部状态区和两侧机身；不要求特定功能页。
- 几何数字：`frame=(2709,671,1031,2236)`，来自 `centered_top_bleed` tile 2；AI result bbox 与 rotation 同 manifest。
- AI 产物落地方式：背景后仅 `gen_layer → overlay_layer`；AI 不接触底图，不可使用 `ai_image`。

### 图 4 · 沉浸式结果收束（tile=3）
- 意图：以完整、近满幅的成果屏完成叙事收束，表达查看、消费或分享完成态。
- 前景主体：
  - 观察：一台直立手机占据下半部到近满幅，屏内成果优先，左上压一枚小圆来源图。
  - 分档：固定纵向标题—手机—沉浸屏节奏及小圆呼应；屏内内容是运行时截图，预览内容随主题化。
  - 落地：`g3=resolve_layout(layout_id:"centered_top_bleed",tile:3) → phone3=place_phone(composite,shot3,g3)`，实取 `frame=(3999,671,1031,2236)`；再以 tile 3 `gen_layer` 出 `source_preview` 并叠在 x=3870 的局部坐标 `[.03,.18,.30,.18]`。
  - 备注：小圆只表达来源/结果关联，不指定人物头像或任何行业含义。
- sticker / 装饰：保持极稀疏，最多一枚角落 `{icon_motif}` 线性标记。
- 标题区域与排版：`headline_center=(4515,318)`，`slogan_index:3`；上方无手机碰撞。
- 截图承载条件：手机屏幕尽可能完整、适合沉浸阅读；小圆只压机身上缘，不能遮住结果主体。
- 几何数字：`layout_id:"centered_top_bleed"`、tile 3；frame/headline center 如上。手机无倾斜，rotation `0`。
- AI 产物落地方式：手机 PIL 定位；小圆/无字标题承托带走绿色透明图层贴回。

## 三、编排硬规则的自检结论

- **规则一 · AI 产物一律作图层贴回，`ai_image` 只许打底**：
  - 结论：`ai_image` 只用于尚无待保护像素的整幅 `bg`。首格 Hero、格 2 成果照、圆预览、标题承托带与装饰均为 `gen_layer → overlay_layer`；所有手机为 `place_phone(composite)`；标题为 `gen_title`。背景完成后没有任何 `ai_image`。
- **规则二 · 位置能交给 PIL 就交给 PIL；示意图只在「位置由 AI 定」时才需要**：
  - 结论：三台手机、四个标题和所有 tile 归属由 `resolve_layout` / `place_phone` / `gen_title` / `overlay_layer` 定位。Hero 拼贴、格 2 成果照、小圆预览和无字承托带内部构图必须由 AI 生成，阶段 1.5 的 `01-layout-skeleton.png` 将作为其第一个 schema 参考图，prompt 必须压“严格保持 manifest bbox、层次与留白”。
- **规则三 · 转译完整性**：
  - 结论：固定的是四格连续底、phone-free Hero、UI—前景成果的遮挡、圆预览呼应、标题带与纵向节奏；`background_style` 被 `bg_prompt` 消费，`hero_scene`/`hero_collage_style` 被 `hero_prompt` 消费，`result_scene` 被 `result_prompt` 消费，`preview_scene` 和 `decoration_style` 被各自前景/装饰 prompt 消费。换成健身 App，Hero 会是训练/成果情境拼贴、格 2 会是训练结果场景、圆预览会是训练来源，但四格布局、前后遮挡和标题节奏不变。
- **规则四 · 首次成图就绪**：
  - 结论：所有 P0/P1 均有明确 step 与 manifest 元素。AI 定位元素已有归一化 bbox、z-order 和阶段 1.5 示意图要求；截图和 slogan 仅按输入槽读取，没有将某个 index 解释为固定业务功能或文案。

## 四、title 两条路的选定

- [默认] `gen_title(engine=ai_artword)`：未选；现有三种 `style_id` 都会锁定渐变气泡、黑白波普或暖笔刷调性，偏离“粗体高对比标题”的可主题化要求。
- 仅当标题必须与装饰咬合：未选；宽画布 AI 写字会发虚且落点不稳。
- 纯本地：`gen_title(engine=pil, text_style_id="block_caps")`。
- 配对：标题由本地画字，无字承托带与装饰全部用 `decor_layer`，绝不让 AI 重复书写标题。
- 本模板选：**纯本地 `gen_title(engine:"pil", text_style_id:"block_caps")`**，理由是标题须严格读取 `slogans[0..3]`、保持清晰，并在四张切图内稳定居中。

## 五、订正记录（阶段 2.5 回写，初始留空）

- 阶段 1.5 结构确认：用户确认骨架的格序、主元素位置、大小与遮挡关系无误；第 3 格成果图维持“顶部向左”的轻微倾斜，最终合成复核可见方向。
- 用户澄清：后三格 AI 编排以突出运行时 App 的实际功能为目的；AI 层的具体主题、范围和角色须由当次主题分析与截图内容决定，固定的仅是构图层级与避让关系。
- 阶段 2.5 坐标订正：`01-layout-manifest.json` 的 scene 画布均为单格 `1290×2796`，故 tile 1-3 的 phone 预演框统一使用局部 `rect:[129,671,1031,2236]`；最终模板的 `resolve_layout(tile:1..3)` 仍会生成用于宽画布合成的绝对坐标。骨架已按局部坐标重渲染，用户确认结构无误。
