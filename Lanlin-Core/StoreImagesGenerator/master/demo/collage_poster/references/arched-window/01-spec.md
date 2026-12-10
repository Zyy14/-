---
template_id: arched-window
stage: 1
status: reviewed
depends_on: ["01a-brief"]
reference_images:
  - demo/collage_poster/references/arched-window/hero.jpeg
---

# arched-window 识图规格（01-spec）

> 本文档是阶段一深读产出，供阶段二逐项核、阶段三照做。几何**以数字为准**：
> 数字来自 `resolve_layout`（用真 layout 引擎按单格宽算、再平移 `tile*canvas.w`），
> 已在本机 `.venv`（Py3.13）跑 `core.layouts` 实取，非人肉量。
> handler / layout / 枚举全集一律以 HANDLERS.md 为准。
>
> **本模板性质（来自 brief 4.3/4.5，最高优先）**：最大通用化。签名装饰（拱窗/遮阳篷/晾衣绳/
> 花环）全部降级为**结构角色**，形状跟 `icon_motif`/`vibe_words` 变；标题跟 `font_style`/
> `title_text_color` 变。真正写进 JSON 的是**结构编排**（5 格并排、每格相框开口位、顶部横幅、
> 圆形照片气泡排布、荣誉徽记位、悬挂卡片簇、手机 mockup 在 2/4/5 格的摆位、标题或顶或底的固定摆位）。
> 皮肤全交给主题。
>
> 每项四字段：`观察` / `分档`（A 固定骨架·B 主题派生·C 项目输入）/ `落地`（handler+具体数字）/ `备注`。

## 一、共享段（五张图共用的约束）

### 画布与模式
- 观察：整幅 = 5 个竖版格并排（hero.jpeg 1710×718 可整齐切 5 格，单格比例 ≈ 竖屏）。
- 分档：A 固定骨架（5 格并排是本模板签名骨架）。
- 落地：`canvas: {w:1290, h:2796, tiles:5}` → `full_w = 1290×5 = 6450`。整幅在 6450×2796 上构图，
  末步 `slice_tiles` 切成 5 张 1290×2796。走 wide-canvas tiles 范式（照抄 wide-canvas.json 结构）。
- 备注：整幅底图/装饰层出图尺寸达 6450 宽，比 wide-canvas 的 5160 更宽；gpt-image 合法档由
  `canvas_to_size` 取最近档，超宽档的出图质量/耗时是风险点，交阶段 3 实跑与画廊人眼核。

### 背景策略
- 观察：贯穿所有格是一张暖纹理底（brief 4.1 亲验：暖奶油纹理底），四格共用同一底色系。
- 分档：B 主题派生（底色系由 `primary_color`/`vibe_words` 定，非写死暖色）。
- 落地：`build_prompt(clean_bg)` → `ai_image(size="canvas")` 出整幅 6450×2796 底图（读 `full_w`）。
  `clean_bg` 读 `theme` 对齐色系；`prompt_hint` 只写结构描述（呼应主题的柔和纹理底、顶部与四周留白
  供横幅/装饰/标题）。**这是全链路唯一的 `ai_image`，且只在打底这步（此后无需保护的底图尚未成型）。**
- 备注：底色系跟主题走 → 换球类社区自然出球队色底，不锁奶油色。

### 主题派生字段表（B 档逐项落到 analyze_theme 的输出字段）
> 字段以 `handlers/analyze_theme.py` schema 为准：`primary_color / accent_color / title_text_color /
> font_style / icon_motif / vibe_words`。装饰母题**现推、不硬编码具体名词**。

| 效果图里的风格（brief 4.1 亲验） | 落到哪个字段 | 备注 |
|---|---|---|
| 暖奶油纹理底 / 主色系 | `primary_color` | 底图与蒙版取色；非写死暖色 |
| 拱框/横幅/气泡描边点缀色 | `accent_color` | 装饰强调色 |
| 手写花体暖棕标题字色 | `title_text_color` | ai_artword 描边/辅色/阴影由 `_resolve_palette` 从此派生 |
| 手写花体（暖手作感） | `font_style` | 标题笔形方向锚；换主题→换字调 |
| 烘焙小图标（croissant/面包/小麦…矢量） | `icon_motif` | 角落点缀 + 所有签名装饰的形状诠释源（brief 4.2.4 定为矢量图标，不走实拍照片） |
| 手作/温暖/居家氛围 | `vibe_words` | 相框/情境照/横幅形态的语义诠释源；magnetic 兜底折损项 |

### 标题风格
- 观察：手写花体、暖棕、分行（hero 两行），各格或顶或底。
- 分档：B 主题派生（笔形/字色跟 `font_style`/`title_text_color`）。
- 落地：见「四、title 两条路」。选 `gen_title(engine="ai_artword", style_id="chat_bubble_gradient")`。
- 备注：见四节的选型理由与折损。

### 五张之间的一致 / 变化约束
- 必须一致：底色系、字体、装饰母题、横幅/气泡/徽记/挂卡的风格 —— 靠**单个** `analyze_theme`
  喂全部截图保证（下游 build_prompt / gen_title 只读同一份 theme）。
- 该变化：每格 layout（手机在 2/4/5 格摆位不同）、每格标题文案（各格 `gen_title.text` 各配一句）、
  每格标题或顶或底。

## 二、逐张段

> 意图照抄 brief 4.1（已经补充关用户确认，不重猜）。几何数字全部来自 `resolve_layout` 实取。
> **层叠总纲（wide-canvas 惯例）**：底图 → **背景装饰层**（相框+情境照+社交卡，画在手机之后会盖住手机，
> 故排在手机之前）→ 三台手机（2/4/5 格 PIL 摆位）→ **前景装饰层**（横幅+气泡+徽记+挂卡+角落图标，
> 排在手机与标题之前、飘在画面上层但不压手机脸）→ 5 句标题（排最后，永不被机身/装饰盖住）→ slice_tiles。

### 图 1（tile=0）· hero 立品牌「Find your baking tribe」
- 意图：一句话让人懂这是「记录烘焙 + 社区」的 App，亮品牌名 + 主张。
- 前景主体：
  - 观察：一个相框裹一张情境生活照（有人在裱花）；无手机 mockup。
  - 分档：A 相框「开口位」归骨架；B 相框形状 + 情境照题材跟主题变。
  - 落地：**背景装饰层**在本格开口位画「裹一张情境照的主题相框」（形状由 `icon_motif`/`vibe_words` 诠释）。位置由示意图钉死（overlay_foreground + 参考图）。
  - 备注：情境照由出图模型现画，非项目截图。
- sticker / 装饰：
  - 观察：两个圆形照片气泡（标注两款产品）；底部一枚荣誉徽记（"No.1"徽章 + 环绕花环）；四角小图标。
  - 分档：A 排布结构归骨架；B 气泡内容/徽记花环内画什么/角标图标跟 `icon_motif` 变。
  - 落地：**前景装饰层**画「两枚漂浮圆形照片气泡 + 一枚荣誉徽记 + `icon_motif` 派生角落点缀」。
  - 备注：徽记里的 "No.1"/"Baking Journal" 文本属品类文案，装饰层刻意不写字（`decor_layer` 剥标题字段）→ 徽记出无字图形；若必须带徽记文案，是折损项，留阶段 2 裁决。
- 标题内容与位置：
  - 观察：手写花体大标题，居上偏中，分两行。
  - 分档：C 文案来自 slogan（`gen_title.text`）；B 笔形/字色跟主题。
  - 落地：`gen_title(engine="ai_artword", style_id="chat_bubble_gradient")`，`headline_center=(645,234)`（来自 `resolve_layout(centered_top, tile=0)`）。
  - 备注：hero 无手机，`resolve_layout` 仍需喂一张截图取 app_size；headline_center 主要由画布定。
- 几何数字：
  - 落地：`layout_id: centered_top`, `tile: 0` → `headline_center:(645,234)`（frame 不用，本格无手机）。
- AI 产物落地方式：相框+情境照走背景装饰层（overlay_foreground 抠绿叠回）；气泡/徽记走前景装饰层；标题走 ai_artword 图层贴回。**无 ai_image**。

### 图 2（tile=1）· 信息流 + 规模「Loved by 50K+ Explorers」
- 意图：展示 Meloir 信息流（搜索、分类标签、用户帖子），用数字强调规模。
- 前景主体：
  - 观察：中央一台手机 mockup 展示信息流；手机后有相框裹情境照。
  - 分档：A 手机居中摆位 + 相框开口位归骨架；B 相框形状跟主题；C 截图来自 screenshots。
  - 落地：手机走 `resolve_layout(centered_top, tile=1)` + `place_phone(composite)`，`frame:(1419,503,1031,2236)`。相框+情境照由**背景装饰层**画在手机开口位（画在手机之前，手机盖住中心、相框边露在四周）。
  - 备注：相框须比手机略大，边框/情境照露在机身四周——由示意图钉死相框略大于手机框。
- sticker / 装饰：
  - 观察：四周飘圆形照片气泡；顶部数字强调 "50K+"。
  - 分档：A 气泡排布归骨架；B 气泡内容跟主题；数字文案属 C（slogan 已含 "50K+"）。
  - 落地：气泡走**前景装饰层**；"50K+" 作为标题文案的一部分由 `gen_title` 出。
  - 备注：装饰层不写字，规模数字交给标题层，避免 AI 自己画字漂移。
- 标题内容与位置：
  - 观察：标题偏上（数字强调在顶部）。
  - 落地：`gen_title(ai_artword, chat_bubble_gradient)`，`headline_center=(1935,234)`。
- 几何数字：
  - 落地：`layout_id: centered_top`, `tile: 1` → `frame:(1419,503,1031,2236)`, `headline_center:(1935,234)`。
- AI 产物落地方式：手机 PIL 定位（place_phone composite）；相框/情境照背景装饰层；气泡前景装饰层；标题 ai_artword 贴回。**无 ai_image**。

### 图 3（tile=2）· 社区互动「Connect With Bakers」
- 意图：展示社区——用户帖子 + 一排悬挂的记录小照片。
- 前景主体：
  - 观察：上半一张大的社交帖卡片（用户帖 + 浏览数）；无手机 mockup。
  - 分档：A 卡片开口位归骨架；B 卡片风格跟主题；C 帖子内容可用一张截图充当。
  - 落地：社交帖大卡走**背景装饰层**画在本格上半开口位（示意图钉死位置）。可选用一张 screenshot 作帖内容参考图。
  - 备注：帖子文案（用户名/浏览数）属品类文案，装饰层不写字 → 出无字卡框；文案是折损项。
- sticker / 装饰：
  - 观察：下半一根悬挂串联一排小照片卡（晾衣绳夹拍立得）；四角小图标。
  - 分档：A「一簇悬挂/串联的主题小卡片」排布归骨架；B 悬挂物形状 + 卡片内容跟主题。
  - 落地：挂卡簇走**前景装饰层**画在本格下半（示意图钉死悬挂位）；角标 `icon_motif` 派生。
  - 备注：挂卡形态（绳/挂链）由主题诠释，不写死「晾衣绳」。
- 标题内容与位置：
  - 观察：标题在底部。
  - 落地：`gen_title(ai_artword, chat_bubble_gradient)`，`headline_center=(3225,2560)`。
- 几何数字：
  - 落地：`layout_id: centered_top_text_bottom`, `tile: 2` → `headline_center:(3225,2560)`（本格无手机，frame 不用）。
- AI 产物落地方式：社交卡背景装饰层、挂卡簇前景装饰层（均 overlay_foreground 抠绿贴回）；标题 ai_artword 贴回。**无 ai_image**。

### 图 4（tile=3）· 食谱库「Find Daily Inspiration」
- 意图：展示 Recipe Vault 食谱库（食谱卡列表）。
- 前景主体：
  - 观察：一台手机 mockup 展示食谱库；标题在顶部。
  - 分档：A 手机摆位 + 标题顶归骨架；C 截图来自 screenshots。
  - 落地：`resolve_layout(centered_top, tile=3)` + `place_phone(composite)`，`frame:(3999,503,1031,2236)`。
  - 备注：标题在顶、手机在其下，天然分离。
- sticker / 装饰：
  - 观察：四角小图标、贯穿的暖纹理底与虚线分隔。
  - 分档：A 角落点缀排布归骨架；B 图标母题跟 `icon_motif`。
  - 落地：角落点缀走**前景装饰层**（全幅一次画，各格四角散布）。
  - 备注：虚线分隔/纹理由底图与装饰层承担，非写死。
- 标题内容与位置：
  - 落地：`gen_title(ai_artword, chat_bubble_gradient)`，`headline_center=(4515,234)`。
- 几何数字：
  - 落地：`layout_id: centered_top`, `tile: 3` → `frame:(3999,503,1031,2236)`, `headline_center:(4515,234)`。
- AI 产物落地方式：手机 PIL 定位；角落装饰前景装饰层；标题 ai_artword 贴回。**无 ai_image**。

### 图 5（tile=4）· 记录页「Record Every Loaf」
- 意图：展示 New Bake 记录页（新建一次记录：标题、Recipe & Notes、Topic 标签）。
- 前景主体：
  - 观察：一台记录页手机 mockup；标题在底部。
  - 分档：A 手机摆位 + 标题底归骨架；C 截图来自 screenshots。
  - 落地：`resolve_layout(centered_top_text_bottom, tile=4)` + `place_phone(composite)`，`frame:(5289,55,1031,2236)`。
  - 备注：标题在底、手机在上，天然分离。
- sticker / 装饰：
  - 观察：四角小图标、暖纹理底。
  - 分档：A 排布归骨架；B 图标跟 `icon_motif`。
  - 落地：角落点缀走**前景装饰层**（同图4）。
- 标题内容与位置：
  - 落地：`gen_title(ai_artword, chat_bubble_gradient)`，`headline_center=(5805,2560)`。
- 几何数字：
  - 落地：`layout_id: centered_top_text_bottom`, `tile: 4` → `frame:(5289,55,1031,2236)`, `headline_center:(5805,2560)`。
- AI 产物落地方式：手机 PIL 定位；角落装饰前景装饰层；标题 ai_artword 贴回。**无 ai_image**。

### 编排概要（供阶段 3 照做的骨架）
1. `load_asset` ×4（screenshots：格2 信息流 / 格3 社交帖 / 格4 食谱库 / 格5 记录页）
2. `analyze_theme`（喂全部截图，一次定主题）
3. `build_prompt(clean_bg)` → `ai_image(size="canvas")` 出整幅 6450×2796 底图 —— **唯一 ai_image，仅打底**
4. **背景装饰层**：`build_prompt(decor_layer, instruction=相框+情境照+社交卡)` → `overlay_foreground`（底图 + 示意图 + 相关截图）—— 画在手机之前
5. 三台手机：`resolve_layout`(tile 1/3/4，对应 layout_id) → `place_phone(composite, 带 geom)` 逐个叠
6. **前景装饰层**：`build_prompt(decor_layer, instruction=横幅+气泡+徽记+挂卡+角标)` → `overlay_foreground`（上一步产物自当底图+参考）—— 飘在手机上层
7. 5 句标题：`gen_title(engine="ai_artword", style_id="chat_bubble_gradient", text=各格文案)` 逐个叠（排在全部手机与装饰之后）
8. `slice_tiles` 切成 5 张 → `outputs:["tiles"]`
- 示意图需新建两张（背景装饰示意图、前景装饰示意图）钉死各结构角色的位置/大小/层叠——属阶段 3/素材制备，本 spec 只定角色与位置意图。

## 三、编排硬规则的自检结论

- **规则一 · AI 产物一律作图层贴回，`ai_image` 只许打底**：
  - 结论：全链路 `ai_image` **只出现 1 次**，在第 3 步「出整幅底图」——此时尚无需保护的底图。此后
    相框/情境照/社交卡/横幅/气泡/徽记/挂卡全走 `overlay_foreground`（绿幕层抠绿贴回，底图像素级保留），
    手机走 `place_phone(composite)`，标题走 `gen_title(ai_artword)` 贴回。**无一处在底图成型后再走 ai_image
    整张重画**。合规。
- **规则二 · 位置能交给 PIL 就交给 PIL；示意图只在「位置由 AI 定」时才需要**：
  - 手机（2/4/5 格）位置由 PIL 定 —— `resolve_layout` 给 frame + `place_phone(composite)`，示意图只当长相参考。
  - 相框/情境照/社交卡/挂卡/徽记这些**结构角色的位置由 AI 定**（没有 layout 表能表达「拱窗开口 / 帖卡 / 挂卡簇」
    这种形态）→ 走 `overlay_foreground` + **示意图钉死位置/大小/层叠** + prompt 压「严格保持版式不变」。
    横幅/气泡/角标本可自由散布（类 wide-canvas sticker 层），但因与结构角色同层出，一并画进示意图统一约束。
  - 标题位置由 PIL 定 —— `headline_center` 全部来自 `resolve_layout` 实取。
  - 结论：机模走确定性 PIL；靠 layout 无法描述的结构角色才交 AI 定位并用示意图钉死。合规。
- **规则三 · 品类替换测试**（逐条列 B 档签名装饰的 `instruction` 措辞 + 换球类运动社区会变成什么，自证无品类名词）：

  | 签名装饰 | 模板 `instruction` 措辞（结构角色，无品类名词） | 烘焙 App 出 | 换「球类运动社区」出 |
  |---|---|---|---|
  | 拱顶窗框 | 「在开口位放一个裹一张情境照的主题相框，形状呼应 `icon_motif` 与 `vibe_words`」 | 拱窗裹裱花生活照 | 看台弧顶/记分屏边框裹球场照 |
  | 糖果条纹遮阳篷 | 「顶部一条横贯整幅、用 `accent_color`、呼应 `icon_motif` 的主题横幅」 | 店铺遮阳篷横幅 | 球队记分横幅/彩旗带 |
  | 圆形照片气泡 | 「四周漂浮数枚圆形照片气泡，内容呼应 App 主题」 | 产品照气泡 | 球员/球队照气泡 |
  | 月桂花环徽章 | 「一枚荣誉徽记，环内母题由 `icon_motif` 诠释」 | 麦穗环 No.1 徽章 | 奖杯绶带荣誉徽记 |
  | 晾衣绳夹拍立得 | 「一簇悬挂/串联的主题小卡片」 | 晾衣绳夹拍立得 | 记分板挂卡/奖牌串 |
  | 四角小图标 | 「四角点缀 `icon_motif` 派生的小装饰」 | 面包/小麦图标 | 篮球/哨子/奖杯图标 |
  - 结论：六项装饰的 `instruction` **无一句写死品类名词**（「面包/羊角包/遮阳篷/晾衣绳/糖果条纹」全部替换为
    「相框/横幅/气泡/徽记/悬挂卡片」结构角色 + `icon_motif`/`accent_color`/`vibe_words` 主题字段），形状语义
    交给 AI 按主题现诠释。同一份 JSON 换成球类社区可出「球队色底 + 看台相框 + 记分横幅 + 奖杯徽记 + 运动感标题」，
    而非「贴着篮球的面包店」。过 brief 4.4 判据。合规。

## 四、title 两条路的选定

- [默认] `gen_title(engine="ai_artword")`：AI 画整块透明艺术字 → PIL 按 `headline_center` 贴回，失败自动回退 pil。
- 仅当标题必须与装饰咬合：`title_decor_layer` + `overlay_foreground`（字形/落点不可控）——本模板**不选**（标题不需与装饰咬合）。
- 纯本地：`gen_title(engine=pil)` —— 本模板**不选**（手写花体艺术感更适合 AI 画）。
- 配对：AI 写字 → 装饰层用 `decor_layer`（不含标题字段，绝不让 AI 再写字，标题只由 gen_title 出）。本模板装饰层全部用 `decor_layer`，符合此配对。
- **本模板选**：`gen_title(engine="ai_artword", style_id="chat_bubble_gradient")`。
  - 理由：brief 4.2 定标题走 ai_artword；4.3 要求笔形/字色跟主题、不锁暖调。三个 ai_artword 风格里
    `warm_brush_banner` 锁「暖红橙渐变」、`comic_pop_bw` 锁「黑白」——都把调性写死到一个品类，违反 4.3；
    `chat_bubble_gradient` 是圆润气泡字 + **平滑竖向渐变**，而渐变主色由 `_render_ai_artword` 的
    `derive_main_color(base)` 从底图反推、描边/辅色/阴影由 `_resolve_palette` 从 `theme` 派生
    （见 gen_title.py L374-391）——**字色整体跟主题调色板走、不锁死某一色相**，最符合「跟主题变」。
  - 折损：三个 ai_artword 风格的**字形**都固定（chat_bubble 恒为圆润气泡形），无法做到「烘焙出手写花体、
    运动出粗体动感」那种字形随主题变——字形层面折损，仅色彩层面跟主题。若阶段 2/3 判定字形也须跟主题，
    需在 `title_styles.json` 扩风格（超出本模板 JSON 范围，属引擎能力），此处记为折损项。
  - 宽画布字号：ai_artword **不吃** `1/tiles` 缩放（字号由出图尺寸定，见 gen_title.py L366-368），
    整块按 `headline_center` 贴、超 6450×2796 才等比缩入——标题偏宽会自然跨格，属 wide-canvas 预期；
    ai_artword 硬失败回退 pil 时才经 `_scale_style_for_tiles` 按单格缩。

## 五、订正记录（阶段 2.5 回写，初始留空）

> 本段由主上下文（能看图 + 能跑代码）在阶段 2.5 回写，综合阶段 2 校验报告 + 用户拍板。
> **凡与上文正文冲突，一律以本段为准**；阶段 3 编排以本段为最高优先输入。status 已标 reviewed。

### 订正 A · 背景范式：整幅 ai_image 改为「单格 bg + stitch_tiles 硬拼」（用户拍板 · 架构级）

**推翻正文「共享段·背景策略」与「编排概要第 3 步」的整幅 6450 出图方案。** 原方案 `ai_image(size="canvas")`
出整幅 6450×2796，实测 `canvas_to_size(6450,2796)="3152x1360"`——平摊每格仅 ~630 宽真实细节再放大，
相框情境照/社交卡会糊。且这 5 格各自独立（独立标题/场景、无跨接缝连续需求），宽画布范式的好处用不上。

**新方案（已确认 `stitch_tiles` handler 存在、契约核对无误）**：
1. `build_prompt(clean_bg)` → `ai_image(size="canvas")` 出**一张单格 1290×2796** 底图（`canvas_to_size(1290,2796)="1456x3152"` 满细节）。
   - bg 出图仍读 `theme` 对齐主色系；`prompt_hint` 只写结构描述（呼应主题的柔和纹理底、四周留白供装饰/标题）。
   - **仍是全链路唯一 `ai_image`、仍只在打底**——规则一不破。
2. `stitch_tiles` 把这张 bg **引用 5 次**拼成整幅 6450×2796（schema 已验：重复引用同一 step id 合法，
   `inputs:["bg","bg","bg","bg","bg"]` 通过校验；handler 从 `canvas.w/h` 读单格尺寸、按入图张数 N=tiles=5 定输出宽）。
   - 这实现用户要的「出一张一样的 bg，几张结合，再以宽图模式做 PIL 拼接」。5 格底色/纹理天然一致（同一张），
     且每格都是满细节。
3. 之后接回 wide-canvas 现有链（背景装饰层 / place_phone / 前景装饰层 / gen_title / slice_tiles），下游一字不改。
- **代价与取舍**：5 格 bg 完全相同（同一张），格间无跨接缝渐变变化——但本模板本就 5 格独立，可接受；
  换来每格满细节。若日后要 5 格 bg 各异，可出 5 张不同单格 bg 再 stitch（handler 支持多张），本模板暂用同一张。
- **画质风险已解**：不再有 6450 超宽档问题；`aichmage` 单格出图与 dating/wide-canvas 单格同档，无新风险。

### 订正 B · 装饰文案启用「AI 写字」：徽记走 gen_badge、社交帖走 title_decor_layer（用户拍板）

**推翻正文「装饰层一律 decor_layer 不写字、徽记/帖卡出无字图形」的折损。** 用户选「让 AI 写装饰文案」。分两类落地：

- **荣誉徽记 → `gen_badge`**（不再用 decor_layer 画无字环）：
  - `load_asset("references/badge/wheat_laurel.png")` 读麦穗素材 → `gen_badge(inputs=[wheat, theme], out_size=[…])`
    → `overlay_layer(anchor=…)` 摆到 hero 格（tile0）底部徽记位。
  - gen_badge 内部 LLM 自选「No.1 排名型 / Trusted by 信任型」并填空——**这类文案天生通用**（任何品类都有排名/规模），
    过品类替换测试：烘焙出「No.1 Baking」、球类社区出「No.1 Sports Community / Trusted by 50K athletes」。
  - 取 `theme` 的 accent_color/字体统一风格。降级：LLM 失败回落 `main="No.1"`、`sub=<app名>`，徽章必出。
- **社交帖卡文案（用户名/浏览数）→ `title_decor_layer` + `overlay_foreground`**（tile2 那张社交帖卡）：
  - 原背景装饰层里的「社交帖卡」从 `decor_layer`（不写字）改为 `title_decor_layer`（标题+装饰同层、AI 写字）。
  - **instruction 仍守品类替换铁律**：写「一张社区动态卡片，含一个用户名占位、一句用户短评、一个互动计数」——
    结构角色，不写「Mia C. 的 My Very First Loaf」这种烘焙具体文案。AI 按 app_desc/主题现填合品类的占位文字。
  - 代价（记录在案）：title_decor_layer 的文字字形/落点由出图模型定、不可控，可能漂——用户已接受为换「有文案」的代价。
  - 其余装饰（相框/情境照/横幅/气泡/挂卡/角标）**维持 decor_layer 不写字**，只有徽记和社交帖卡两处写字。

### 订正 C · 编排概要补 tile0/tile2 的 resolve_layout（阶段2 差异7）

编排概要第 5 步改为「**5 格都各自 resolve_layout(tile 0..4)**：其中 tile 1/3/4 的 frame 喂 place_phone，
**全部 5 个 headline_center 喂各自 gen_title**」。tile0（hero）/tile2（社交帖）无手机，其 resolve_layout
产物只取 headline_center、frame 弃用。**inputs 截图来源**：tile0/tile2 无专属手机截图，其 resolve_layout
借用任一张已 load 的 shot 取 app_size 即可（阶段2 实验证明 headline_center 对 app_size 不敏感，恒得同值）。

### 订正 D · 防呆：instruction 只照规则三表抽象措辞写，禁从逐张段散文摘句（阶段2 差异8）

阶段 3 落 JSON 时，所有 `build_prompt` 的 `instruction` **一字一句照本 spec「三·规则三表」的抽象措辞写**
（相框/横幅/气泡/徽记/悬挂卡片/角落点缀 + icon_motif/accent_color/vibe_words）。**严禁**从逐张段散文
（那里有「裱花/举面包/纸杯蛋糕/法棍」等描述效果图的品类名词）摘句进 instruction。散文只为理解意图，不进 JSON。

### 订正 F · 用户第三轮更正（六条 · 推翻前文冲突项，本段最高优先）

> 主上下文头两轮看图核得偏粗，遗漏了「第3格是手机 / 第2格仰视手机 / 第2格三级标题」三处视觉细节，
> 由用户逐条更正。以下为最终结论，凡与订正 A~E 及正文冲突，以本段为准。

1. **手机在格 2/3/4/5（tile 1/2/3/4）都有 = 4 台手机**，只有 hero 格（tile0）无手机。
   推翻正文「3 台手机（tile 1/3/4）」与「tile2 是无手机社交卡」。tile2（第3格）改为手机格。
2. **bg 来源 = 生成一张、贴 5 个**（订正 A 的方案确认为「同一张 ×5」，非 5 张各异）。
   `ai_image(size:"1456x3152")` 出一张单格满细节 bg → `stitch_tiles(["bg","bg","bg","bg","bg"])` 拼 6450。
   我曾一度把它扩解成「5 张各异」，此处收回：就是同一张贴 5 格。样式统一天然成立，无软/硬一致问题。
3. **全部出图用 gpt-image-2，不用 gemini**。所有 ai_image / gen_layer / overlay_foreground / gen_badge
   不显式指定 gemini backend，走默认 openai。
4. **第2格（tile1）是「平躺仰视」手机 → 走 `place_phone(ai)` + 一张仰视 mockup 素材**（需新建，
   现只有 `phones/iphone_flat.png` 正面平板）。inputs=[base, shot_feed, 仰视mockup]，AI 换屏保留仰视透视。
   其余手机格（tile2/3/4）仍走 `place_phone(composite)` 正面平板。
   —— 现有 composite 只能平面框 + 平面内旋转，做不出 3D 仰视，故此格必须走 ai 模式。
5. **第2格标题「Loved by 50K+ Explorers」（三级强调，50K+ 特大）→ 用户会提供示意图，按示意图生成**。
   不走 gen_title 的两级硬拆（gen_title 只支持主大+副小两级，给不了 50K+ 比两侧都大的三级）。
   落地走「用户示意图 + AI 生成标题层」（title_decor_layer + overlay_foreground，示意图钉死三级排布）。
   其余 4 格标题仍走 `gen_title(ai_artword, chat_bubble_gradient)`。
6. **第3格（tile2）帖子用真截图**（用户名/浏览数已在截图内）→ 当普通手机 `place_phone` 贴 shot_social，
   **去掉订正 B 里的「社交卡走 title_decor_layer 让 AI 写字」**（重复了）。下半「晾衣绳小照片」仍作装饰层保留（不写字）。
   —— 全模板唯一 AI 写字点收敛为：第1格徽记（gen_badge）+ 第2格标题（示意图生成）。

**订正 F 带来的连锁影响（阶段 3 须重排）**：
- 手机数 3→4，tile2 新增手机，几何需重取（tile2 用哪个 layout、标题或顶或底须重定）。
- tile1 从 composite 改 ai 模式，素材清单加一张仰视 mockup。
- 素材清单去掉 social-card 示意图（第3格不再 AI 画卡）；加第2格标题示意图（用户提供）。
- gen_badge 仍在；title_decor_layer 的社交卡步骤删除。

### 订正 E · 未变项确认

- tiles=5、单格 1290×2796、几何数字（3 台手机 frame + 5 句标题 headline_center）——阶段2 逐值复算通过，不变。
- 标题 `gen_title(ai_artword, chat_bubble_gradient)`——不变（字形折损已记录，属引擎边界）。
- 品类替换测试六项结构角色措辞——不变（阶段2 独立复核通过）。gen_badge/title_decor_layer 两处新写字点，
  其文案也须过品类测试（见订正 B，已守）。

