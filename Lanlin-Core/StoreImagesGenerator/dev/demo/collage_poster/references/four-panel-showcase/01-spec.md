---
template_id: four-panel-showcase
stage: 1
status: reviewed
depends_on: []
reference_images:
  - /Users/hql/Downloads/图片/新模板/模板3/20260731-200651.png
---

# four-panel-showcase 识图规格（01-spec）

> 本文档是阶段一识图产出，供阶段二逐项核、阶段三照做。几何**以数字为准**，
> 数字来自 `resolve_layout`（从 layout 全集挑最接近的、取它返回的 frame/headline_center），
> 没有对应 layout 的（如卡片簇）才自己给归一化 `centers`/`angles`。**不许人肉量像素**。
> （handler / layout / 各类枚举的全集一律以 HANDLERS.md 为准，不在本骨架里抄清单。）
>
> 每一项四字段：`观察`（图里看到什么）/ `分档`（A 固定骨架 · B 主题派生 · C 项目输入）/
> `落地`（哪个 handler + 关键参数含具体数字）/ `备注`（折损、降级、做不到的部分）。

## 一、共享段（四张图共用的约束）

### 画布与模式
- 观察：整幅宽画布，由 4 个竖栏组成。内容可跨栏展示（背景小点图案在栏与栏之间对齐连续）。效果图 4968×2688 仅供参考
- 分档：A 固定骨架
- 落地：`canvas: {w: 1290, h: 2796, tiles: 4}`（整幅 full_w = 5160）。**标准宽画布尺寸**：单格 1290×2796，整幅 5160×2796。最后走 `slice_tiles` 切成 4 张上架图
- 备注：**1290×2796 是项目标准常量**，不随效果图尺寸变化。这是宽画布方案，不是 4 张独立图。整套在一幅 5160×2796 上构图，构图完成后切分交付。参照 wide-canvas.json

### 背景策略
- 观察：一整张跨栏连续背景，虽然四栏底色不同（米黄/浅绿/淡紫/米黄），但背景上有细小的点/图案，这些点和图案在栏与栏之间**对齐、连续**，不是各栏独立出的
- 分档：B 主题派生（背景色从主题色派生）+ A 固定骨架（整幅一张、横向渐变/分区过渡）
- 落地：`build_prompt(clean_bg, prompt_hint="画一张**横向宽幅全景**的干净背景（很宽、很矮的横构图，宽约为高的两倍），用随后提供的App截图提取的同系主题色：柔和同系色沿**水平方向**由左到右自然过渡形成色块分区（如米黄→浅绿→淡紫→米黄），但整幅画面从最左到最右必须是连续不断的一整块，绝对不要分成几块/几栏/几幅拼在一起，不要出现任何竖向分割线、边框、画框、拼接缝。背景上可以有细小的点状或几何图案装饰，但这些装饰必须**横跨整幅画面连续分布、在色块过渡处保持对齐连贯**，营造一体感。上半部与下半部各留出大片干净留白，简约高级、有呼吸感。画面不含任何人物、手机、卡片、手部、文字、UI控件与水印——这是一张纯净底图，后续会在其上叠加内容。")` → `ai_image(size="canvas")`，出整幅 5160×2796 背景
- 备注：**这是宽画布相对独立图方案的关键区别**——背景必须整幅一张 AI 出图（size="canvas"），让小点图案跨接缝连贯。不能各栏独立出 4 张背景

### 主题派生字段表（B 档逐项落到 analyze_theme 的输出字段）
> 字段以 `handlers/analyze_theme.py` 的 schema / HANDLERS.md §3 为准；下表列常见几项作填写引导，
> 若代码新增了字段，按其含义补行。装饰母题**现推、勿硬编码具体名词**。

| 效果图里的风格 | 落到哪个字段 | 备注 |
|---|---|---|
| 米黄/浅绿/淡紫色系 | `primary_color` / `accent_color` | 背景横向渐变/分区取色源 |
| 黑色 | `title_text_color` | 标题统一用黑色 |
| 粗黑无衬线 | `font_style` | 推断：现代几何粗黑无衬线 |
| 食材、厨具、菜品相关图形 | `icon_motif` | **推断**（无 app_desc）：效果图展示食谱类 App，母题按具体 App 主题派生（宠物 App 出宠物元素、健身 App 出运动元素等） |
| 简洁、实用、生活化 | `vibe_words` | 整体氛围偏实用工具感、温馨居家 |

### 标题风格
- 观察：黑色粗体无衬线大标题，各栏顶部或底部居中，无装饰、无描边、无艺术字效果
- 分档：A 固定骨架（字体风格）+ B 主题派生（字色）
- 落地：`gen_title(engine=pil, text_style_id="block_caps")`。字色从 `title_text_color` 取。**宽画布下字号自动按 `1/tiles` 缩**（口径为「按单格 1290 算字号」）
- 备注：效果图标题极简纯色，不走 ai_artword，用 PIL 本地画保证位置可控。宽画布里 gen_title 内部已处理 tiles 缩放

### 四张之间的一致 / 变化约束
- 必须一致：背景是一整张（小点图案跨栏对齐）、字体风格（粗黑无衬线）、标题字色（黑色）、装饰母题风格——靠单个 `analyze_theme` 喂全部截图 + 整幅背景一次出图保证
- 该变化：每栏标题文案、每栏截图内容、每栏手机摆位/装饰元素（各栏在宽画布上各自 tile 位置不同）

## 二、逐张段（宽画布下为「逐栏段」，每栏对应一个 tile）

> 宽画布模式：4 栏共用一张整幅背景，各栏元素在整幅上按 tile 定位。
> 「意图」是全文档唯一不能从像素读出、须从 `app_desc` 推的一层——它决定选哪张截图、标题说什么。

### 栏 0（tile=0，x ≈ 0-1290）· 主视觉

- 意图：展示 App 核心价值——快速保存食谱（**推断**，无 app_desc，按效果图画面推断这是食谱管理类 App）
- 前景主体：
  - 观察：米黄底，居中吸顶正放手机样机（展示食谱详情页），顶部黑色大标题 "Save recipes instantly / All your recipes. Sorted"，左下角圆形徽章 "No.1 Recipe Keeper"
  - 分档：C 项目输入（截图）+ A 固定骨架（手机摆位）+ B 主题派生（徽章内容、配色）
  - 落地：`resolve_layout(shot1, layout_id="centered_top_bleed", tile=0)` → `place_phone(composite, 带 geom)` 贴手机。徽章走 `gen_layer` 出绿幕前景层（`foreground` 模板，content="左下角一个圆形徽章，徽章上是与 App 主题相关的标识文字或图案，风格简洁现代，配色跟随主题"，`out_size=[600, 600]`）→ `overlay_layer(anchor="bottom-left", offset=[50, 50])` 贴到整幅底图左下角
  - 备注：**按用户约束③删除社交平台图标**（FB/TikTok/IG/YouTube 与业务无关，不进模板）。徽章保留，作为主视觉点缀元素。徽章尺寸与位置可在阶段三实现时微调
- sticker / 装饰：
  - 观察：徽章已作为前景层处理
  - 分档：B 主题派生
  - 落地：与徽章层同处理
  - 备注：社交图标已删除
- 标题内容与位置：
  - 观察：顶部居中黑色大标题 "Save recipes instantly / All your recipes. Sorted"（两行）
  - 分档：C 项目输入（slogan）+ A 固定骨架（位置来自 geom）
  - 落地：`headline_center` 来自 `resolve_layout` 产物的 `headline_center` 字段（layout_id="centered_top_bleed"，tile=0 返回栏0的顶部居中绝对坐标）
  - 备注：标题由 `gen_title` 本地画在整幅图上的 `headline_center` 位置，与手机同源不漂移。宽画布下字号自动缩 1/4
- 几何数字：
  - 落地：`layout_id: "centered_top_bleed"`，`tile: 0`。`resolve_layout` 按单格 1290 算几何、然后 x 平移 `tile*1290=0`、返回整幅画布上的绝对坐标
- AI 产物落地方式：`ai_image(size="canvas")` 打整幅底（背景）→ `gen_layer` + `overlay_layer` 叠徽章层（背景像素级保留）→ `place_phone` 贴手机 → `gen_title` 画标题

### 栏 1（tile=1，x ≈ 1290-2580）· 展示图

- 意图：传达 App 解决的痛点——不再丢失食谱、直接开始做饭
- 前景主体：
  - 观察：浅绿底，中部一张生活照（厨房备菜场景），橙色椭圆贴纸 "No more lost recipes"，顶部黑色标题 "Stop searching / Start cooking"
  - 分档：B 主题派生（生活照内容、贴纸配色）+ A 固定骨架（构图位置）
  - 落地：生活照 + 贴纸走 `gen_layer` 出绿幕前景层（`foreground` 模板，content="画面中部一张与 App 主题相符的真实生活场景照片（如食谱类 App 出厨房备菜场景、宠物类 App 出宠物互动场景、健身类 App 出运动场景等，具体题材依据主题母题自动派生），右下角或附近一个椭圆形贴纸，贴纸配色跟随主题强调色，风格活泼现代。照片占画面中部主体区域，上下留白供标题使用"，`out_size=[1290, 2100]`）→ `overlay_layer(anchor="top-left", offset=[1290, 550])` 贴到栏1中部。**【订正差异2】anchor 相对整幅底图算,不是相对 tile**：用左基锚 `top-left`(层左上角对整幅左上角) + offset 平移进栏1。offset x = 1*1290(栏1左缘,层宽1290=格宽故正好占满,不偏移);offset y = 550(上方留标题空间、层高2100 落在栏中下部,格高2796)。原写法 `anchor="center"+offset=[1242,294]` 会把层落到整幅中心以东,完全不在栏1
  - 备注：**生活照内容随 App 主题派生**，不给固定参考图。AI 按主题母题自由生成相近场景。贴纸位置/样式由 AI 控制，无法精确指定像素坐标
- sticker / 装饰：
  - 观察：橙色椭圆贴纸已作为前景层一部分
  - 分档：B 主题派生
  - 落地：与生活照同层出图
  - 备注：贴纸与照片同层，不单独处理
- 标题内容与位置：
  - 观察：顶部居中黑色标题 "Stop searching / Start cooking"（两行）
  - 分档：C 项目输入 + A 固定骨架
  - 落地：`headline_center` 来自 `resolve_layout(shot2, layout_id="centered_top", tile=1)` 产物的 `headline_center` 字段。**本栏虽无手机样机，但 `gen_title` 强制要求 geom 参数，所以必须走 `resolve_layout` 拿 headline_center**
  - 备注：标题位置由 layout 控制（顶部居中），tile=1 返回栏1的绝对坐标 x ≈ 1290+645=1935 (645=1290/2)
- 几何数字：
  - 落地：`layout_id: "centered_top"`，`tile: 1`（仅为获取 headline_center，frame 字段虽返回但本栏不贴手机、不使用）
- AI 产物落地方式：整幅背景已打底 → `gen_layer` 出生活照+贴纸层 → `overlay_layer` 叠到整幅图栏1位置 → `gen_title` 画标题

### 栏 2（tile=2，x ≈ 2580-3870）· 展示图

- 意图：展示 App 多种输入方式——用户可以按自己喜欢的方式保存食谱
- 前景主体：
  - 观察：淡紫底，居中吸顶正放手机样机（展示相机扫描食谱页面），黄色 "Import Recipe" 按钮贴纸（位于手机右侧或上方），顶部黑色标题 "Save recipes your way"
  - 分档：C 项目输入（截图）+ A 固定骨架（手机摆位）+ B 主题派生（贴纸配色）
  - 落地：`resolve_layout(shot3, layout_id="centered_top", tile=2)` → `place_phone(composite, 带 geom)` 贴手机。黄色按钮贴纸走 `gen_layer` 出绿幕前景层（`foreground` 模板，content="一个椭圆形或圆角矩形按钮贴纸，配色跟随主题强调色（如黄色、橙色等），风格简洁活泼，可以有轻微投影或光泽感"，`out_size=[400, 400]`）→ `overlay_layer(anchor="top-left", offset=[3380, 400])` 贴到栏2手机右上方附近。**【订正差异3】同差异2,anchor 相对整幅算,不能叠绝对 offset**：用左基锚 `top-left` + offset x = 2*1290(栏2左缘 2580) + 800(手机右侧空位) = 3380,层右缘 3380+400=3780 < 栏2右缘 3870(在栏内不越界);offset y = 400。原写法 `anchor="top-right"+offset=[3384,400]` 会算出画布外坐标,贴纸整块被裁掉消失
  - 备注：贴纸精确位置由 AI 控制，offset 坐标可在阶段三实现时根据手机实际 frame 微调
- sticker / 装饰：
  - 观察：黄色按钮贴纸
  - 分档：B 主题派生
  - 落地：与前景层同处理
  - 备注：贴纸作为独立图层叠加
- 标题内容与位置：
  - 观察：顶部居中黑色标题 "Save recipes your way"
  - 分档：C 项目输入 + A 固定骨架
  - 落地：`headline_center` 来自 `resolve_layout` 产物（layout_id="centered_top"，tile=2），x ≈ 2580+645=3225 (645=1290/2)
  - 备注：标题与手机同源
- 几何数字：
  - 落地：`layout_id: "centered_top"`，`tile: 2`
- AI 产物落地方式：整幅背景已打底 → `place_phone` 贴手机 → `gen_layer` + `overlay_layer` 叠贴纸层 → `gen_title` 画标题

### 栏 3（tile=3，x ≈ 3870-5160）· 展示图

- 意图：展示 App 烹饪辅助功能——免提模式边看边做
- 前景主体：
  - 观察：米黄底，居中吸顶正放手机样机（展示三文鱼烹饪步骤页面），底部黑色标题 "Cooking, hands-free"
  - 分档：C 项目输入（截图）+ A 固定骨架（手机摆位）
  - 落地：`resolve_layout(shot4, layout_id="centered_top_text_bottom", tile=3)` → `place_phone(composite, 带 geom)` 贴手机
  - 备注：本栏最简洁，只有背景 + 手机 + 底部标题三要素。效果图顶部 "Instructions" 小字**不进模板**（用户未明确要求保留，且单独出这行字成本高、内容不可控）
- sticker / 装饰：
  - 观察：无
  - 分档：无
  - 落地：无单独装饰层
  - 备注：本栏无装饰元素，保持简洁
- 标题内容与位置：
  - 观察：底部居中黑色标题 "Cooking, hands-free"
  - 分档：C 项目输入 + A 固定骨架
  - 落地：底部居中，`headline_center` 来自 `resolve_layout` 产物（layout_id="centered_top_text_bottom"，tile=3），x ≈ 3870+645=4515 (645=1290/2)，y ≈ 2500+
  - 备注：本栏标题在底部，layout_id 选 `centered_top_text_bottom` 让 headline_center 返回底部坐标
- 几何数字：
  - 落地：`layout_id: "centered_top_text_bottom"`，`tile: 3`（手机吸顶、标题在下）
- AI 产物落地方式：整幅背景已打底 → `place_phone` 贴手机 → `gen_title` 在底部画标题。栏3最简洁

## 三、两条编排硬规则的自检结论

- **规则一 · AI 产物一律作图层贴回，`ai_image` 只许打底**：本 spec 里 `ai_image` 只出现在
  「还没有需要保护的底图」那步吗？此后是否全走图层路线（`overlay_foreground` / `gen_cards`+
  `overlay_layer` / `gen_title(ai_artword)` / `place_phone(ai)` / `gen_theme_photos`）？
  - 结论：✓ 符合。**整套只在第一步走 `ai_image(size="canvas")` 打整幅 5160×2796 背景底**，之后全走图层路线：`place_phone(composite)` 用 PIL 贴手机（确定性，背景保护），`gen_layer` + `overlay_layer` 叠前景层（徽章、生活照、贴纸，背景像素级保留），`gen_title(pil)` 本地画字。全链路无「底图成型后再走 `ai_image` 图生图」的情况。

- **规则二 · 位置能交给 PIL 就交给 PIL；示意图只在「位置由 AI 定」时才需要**：每张的最终位置由谁定？
  - 位置由 PIL 定（`resolve_layout` frame / `gen_cards` 的 `centers`）→ 示意图只当长相参考。
  - 位置由 AI 定（`overlay_foreground`）→ 示意图须钉死位置/大小/角度/层叠 + prompt 压「严格保持版式不变」。
  - 结论：**混合**。手机样机走 PIL 定位（`resolve_layout` + `place_phone(composite)`，tile 参数定位到各栏），手机位置 100% 可控；但徽章、生活照、贴纸都走 `gen_layer`（纯 prompt，不给示意图），这些元素的**大致位置**由 `overlay_layer` 的 `anchor` + `offset` 控制（PIL 锚点定位），但元素内部细节排布（徽章上的文字、生活照里人物姿势、贴纸形状）由 AI 自由发挥。这是本模板的固有特征：手机精确、装饰近似。若要精确控制装饰位置，需给示意图 + 压 prompt「严格保持版式不变」，但效果图未提供装饰示意图，阶段三实现时按纯 prompt 方案。

## 四、title 两条路的选定

- [默认] `gen_title(engine=ai_artword)`：AI 画整块透明艺术字 → PIL 按 `headline_center` 贴回，
  失败自动回退 `pil`。可选 `style_id` 见 HANDLERS.md §五，选一个填这里：__
- 仅当标题必须与装饰咬合：`title_decor_layer` + `overlay_foreground`（标题字形/落点不可控）。
- 纯本地：`gen_title(engine=pil)`，`text_style_id` 见 HANDLERS.md §五，选一个填这里：**`block_caps`**
- 配对：本地画字 → 配 `decor_layer`（绝不让 AI 再写字）；AI 写字 → `title_decor_layer`。
- 本模板选：**纯本地 `gen_title(engine=pil, text_style_id="block_caps")`**，理由：效果图标题极简纯黑粗体全大写，无任何艺术效果、渐变、描边，最符合 PIL `block_caps` 样式；且需要精确控制标题位置（各栏顶部/底部居中），不能接受 AI 写字的位置不确定性。宽画布下 `gen_title` 内部已自动处理字号缩放（按 `1/tiles=1/4` 缩）。装饰层（如有）配套用 `decor_layer` 确保 AI 不重复画标题。

## 五、订正记录（阶段 2.5 回写）

阶段 2 校验(宽画布版)发现 4 条硬错误,已按如下方式处理:

- **订正① · 四栏四句不同文案能力** ✅ 外部代码改动已解决：
  - 原 spec 给每栏配了不同标题文案,但当时 gen_title 只能画 `ctx.shared.slogan`,无 per-step 文案覆盖能力
  - 用户拍板方案B(改代码扩能力)
  - **gen_title.py 已由他人改好**:新增 `_resolve_text(ctx, params)` 函数,优先读 `params.text`,回落 `ctx.shared.slogan`。两条引擎(pil/ai_artword)都已调用
  - **本 spec 无需改动**,阶段3编排时给每个 gen_title step 配 `params.text` 即可实现四栏四句不同文案
  
- **订正② · 栏1 生活照 overlay_layer 落点算错**（已在栏1 前景主体 → 落地段改写）：
  - 原写法把 anchor 当「相对 tile」,实际 anchor 相对整幅底图算,会把层落到整幅中心以东,完全不在栏1
  - 已改为 `anchor="top-left", offset=[1290, 550]`:左基锚(层左上角对整幅左上角) + offset x = 1*1290(栏1左缘,层宽1290=格宽1290故正好占满),y=550(上留标题空间,格高2796)
  
- **订正③ · 栏2 按钮贴纸 overlay_layer 落点算错**（已在栏2 前景主体 → 落地段改写）：
  - 原写法 `anchor="top-right"` 叠了两次偏移,会飞到画布外,贴纸整块被裁掉消失
  - 已改为 `anchor="top-left", offset=[3380, 400]`:左基锚 + offset x = 2*1290(栏2左缘 2580) + 800(手机右侧空位) = 3380,层右缘 3780 < 栏2右缘 3870(在栏内),y=400
  
- **订正④ · 装饰层与手机前后叠放顺序不统一**（留阶段3编排时处理）：
  - 栏0 徽章在 place_phone 前、栏2 贴纸在 place_phone 后,未统一
  - 阶段3编排时参照 wide-canvas「标题一律排最后、装饰 → 手机 → 标题」纪律显式定序

能力可行性核对(2026-07-31 代码真值)与两条硬规则核对均全部通过,无硬错误。宽画布四大重点(tiles=4链路、跨栏对齐、resolve_layout 按 tile 定位、三关键 handler 存在)全部正确。
