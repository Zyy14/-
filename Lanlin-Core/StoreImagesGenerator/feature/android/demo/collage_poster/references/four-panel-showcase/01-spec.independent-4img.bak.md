---
template_id: four-panel-showcase
stage: 1
status: reviewed
depends_on: []
reference_images:
  - /Users/hql/Downloads/图片/新模板/模板3/20260731-200651.png
---

# four-panel-showcase 识图规格（01-spec）

> 本文档是阶段一识图产出,供阶段二逐项核、阶段三照做。几何**以数字为准**,
> 数字来自 `resolve_layout`（从 layout 全集挑最接近的、取它返回的 frame/headline_center）,
> 没有对应 layout 的（如卡片簇）才自己给归一化 `centers`/`angles`。**不许人肉量像素**。
> （handler / layout / 各类枚举的全集一律以 HANDLERS.md 为准,不在本骨架里抄清单。）
>
> 每一项四字段：`观察`（图里看到什么）/ `分档`（A 固定骨架 · B 主题派生 · C 项目输入）/
> `落地`（哪个 handler + 关键参数含具体数字）/ `备注`（折损、降级、做不到的部分）。

## 一、共享段（四张图共用的约束）

### 画布与模式
- 观察：4 个独立竖幅 1242×2688 上架图（标准 6.5" 尺寸）,各自独立背景色,无跨接缝元素
- 分档：A 固定骨架
- 落地：`canvas: {w: 1242, h: 2688}` (tiles 省略 = 1)。四张独立输出,不走 `slice_tiles`
- 备注：非宽画布方案,是「1 主视觉 + 3 展示图」独立图片范式

### 背景策略
- 观察：四张各出一张纯色背景（米黄、浅绿、淡紫、米黄）,无渐变、无人像、无装饰
- 分档：B 主题派生（背景色从 `primary_color` / `accent_color` 派生淡化版）
- 落地：四张各自 `build_prompt(clean_bg, prompt_hint="单一纯色背景,颜色取自主题色的淡化高明度版本,整张均匀干净无渐变")` → `ai_image`
- 备注：效果图四张背景色不同,但都是高明度纯色,运行时由主题色派生具体色值

### 主题派生字段表（B 档逐项落到 analyze_theme 的输出字段）
> 字段以 `handlers/analyze_theme.py` 的 schema / HANDLERS.md §3 为准；下表列常见几项作填写引导,
> 若代码新增了字段,按其含义补行。装饰母题**现推、勿硬编码具体名词**。

| 效果图里的风格 | 落到哪个字段 | 备注 |
|---|---|---|
| 米黄/浅绿/淡紫色系 | `primary_color` / `accent_color` | 背景色从主题色派生淡化版 |
| 黑色 | `title_text_color` | 标题与正文统一用黑色 |
| 粗黑无衬线 | `font_style` | 推断:现代几何粗黑无衬线 |
| 社交平台图标、食材、厨具、菜品 | `icon_motif` | 按具体 App 类型推断（本参考图为食谱类 App）|
| 简洁、实用、居家 | `vibe_words` | 推断:整体氛围偏实用工具感、生活化、温馨 |

### 标题风格
- 观察：黑色粗体无衬线大标题,顶部居中,无装饰、无描边、无艺术字效果
- 分档：A 固定骨架（字体风格）+ B 主题派生（字色）
- 落地：`gen_title(engine=pil, text_style_id="big_first")`。字色从 `title_text_color` 取
- 备注：效果图标题极简纯色,不走 ai_artword,用 PIL 本地画保证位置可控

### 四张之间的一致 / 变化约束
- 必须一致：字体风格（粗黑无衬线）、标题字色（黑色）、装饰母题风格（简洁克制）——靠单个 `analyze_theme` 喂全部截图保证
- 该变化：每张背景色（从主题色不同维度派生）、每张标题文案、每张截图内容、每张装饰贴纸内容

## 二、逐张段

> 每张一个小节。「意图」是全文档唯一不能从像素读出、须从 `app_desc` 推的一层
> ——它决定选哪张截图、标题说什么。

### 图 1 · 主视觉

- 意图：展示 App 核心价值——快速保存食谱（推断,因效果图无 app_desc,按画面元素推断这是食谱管理类 App）
- 前景主体：
  - 观察：米黄色背景,居中吸顶正放手机样机（展示食谱详情页）,左侧一列社交平台圆形图标（Facebook/TikTok/Instagram/YouTube）垂直排列,左下角圆形徽章 "No.1 Recipe Keeper"
  - 分档：C 项目输入（截图）+ A 固定骨架（手机摆位）+ B 主题派生（图标、徽章内容）
  - 落地：`resolve_layout(shot1, layout_id="centered_top")` → `place_phone(composite, 带 geom)` 贴手机;社交图标与徽章走 `overlay_foreground` 用 `foreground` 模板出一层绿幕前景（描述:"左侧垂直排列 4 个社交平台圆形图标,左下角圆形徽章,图标与徽章风格统一简洁"）
  - 备注：社交图标位置、数量、样式由 AI 出图模型控制,无法精确指定坐标
- sticker / 装饰：
  - 观察：无额外装饰贴纸
  - 分档：无
  - 落地：无单独装饰层
  - 备注：社交图标与徽章已作为前景主体处理
- 标题内容与位置：
  - 观察：顶部居中黑色大标题 "Save recipes instantly"
  - 分档：C 项目输入（slogan）+ A 固定骨架（位置来自 geom）
  - 落地：`headline_center` 来自 `resolve_layout` 产物的 `headline_center` 字段（layout_id="centered_top" 返回的顶部居中坐标）
  - 备注：标题由 `gen_title` 本地画在 `headline_center` 上,位置与手机同源不漂移
- 几何数字：
  - 落地：`layout_id: "centered_top"`（居中吸顶,正放）,`resolve_layout` 据截图原始尺寸与画布 1242×2688 计算返回 `frame` 与 `headline_center` 真值
- AI 产物落地方式：`ai_image` 打底（背景）→ `overlay_foreground` 叠前景图标层（背景像素级保留）

### 图 2 · 展示图

- 意图：传达 App 解决的痛点——不再丢失食谱、直接开始做饭
- 前景主体：
  - 观察：浅绿色背景,中部一张生活照（女性在厨房切菜的真实场景照）,右下橙色椭圆贴纸 "No more lost recipes"
  - 分档：B 主题派生（生活照内容、贴纸配色）+ A 固定骨架（构图）
  - 落地：不用手机样机,用 `overlay_foreground` 出生活照 + 贴纸层。**inputs 只给 `[bg2, 生活照prompt]`,不给参考图**——让 AI 按主题自由生成与 App 主题相近的真实生活场景照（如宠物类 App 就出宠物场景,食谱类就出厨房备菜场景）。`foreground` 模板描述:"画面中部一张与 App 主题相符的真实生活场景照片,右下角椭圆形贴纸,贴纸配色跟随主题强调色"
  - 备注：生活照风格、人物/主体姿势、贴纸位置由 AI 控制,无法像手机那样用 layout 精确定位。**不给参考图是刻意的**（订正②）:生活照内容随 App 主题变,给固定参考图反而绑死场景
- sticker / 装饰：
  - 观察：橙色椭圆贴纸已作为前景层一部分
  - 分档：B 主题派生
  - 落地：与生活照同层出图
  - 备注：贴纸与照片同层,不单独处理
- 标题内容与位置：
  - 观察：顶部居中黑色标题 "Stop searching / Start cooking" (两行)
  - 分档：C 项目输入 + A 固定骨架
  - 落地：`headline_center` 来自 `resolve_layout(shot2, layout_id="centered_top")` 产物的 `headline_center` 字段。**本张虽无手机样机,但 `gen_title` 的 inputs 签名强制要求 geom 参数,所以必须走 `resolve_layout` 拿 headline_center,只是省略 `place_phone` 步骤**（订正①）
  - 备注：标题位置仍由 layout 控制（顶部居中）,不依赖手机贴图,只借用 layout 的几何计算能力
- 几何数字：
  - 落地：`layout_id: "centered_top"`（仅为获取 headline_center,frame 字段虽返回但不使用）。**必须走 resolve_layout,因为 gen_title 强制需要 geom 输入**（订正①）
- AI 产物落地方式：`ai_image` 打底（背景）→ `overlay_foreground` 叠前景照片+贴纸层

### 图 3 · 展示图

- 意图：展示 App 多种输入方式——用户可以按自己喜欢的方式保存食谱
- 前景主体：
  - 观察：淡紫色背景,居中吸顶正放手机样机（展示相机扫描食谱页面）,右侧黄色椭圆按钮贴纸 "Import Recipe"
  - 分档：C 项目输入（截图）+ A 固定骨架（手机摆位）+ B 主题派生（贴纸配色）
  - 落地：`resolve_layout(shot3, layout_id="centered_top")` → `place_phone(composite, 带 geom)` 贴手机;黄色按钮贴纸走 `overlay_foreground` 出绿幕前景层（描述:"右侧椭圆形按钮贴纸,配色跟随主题"）
  - 备注：贴纸位置、大小由 AI 控制
- sticker / 装饰：
  - 观察：黄色椭圆贴纸
  - 分档：B 主题派生
  - 落地：与前景层同处理
  - 备注：贴纸作为前景层一部分
- 标题内容与位置：
  - 观察：顶部居中黑色标题 "Save recipes your way"
  - 分档：C 项目输入 + A 固定骨架
  - 落地：`headline_center` 来自 `resolve_layout` 产物（layout_id="centered_top"）
  - 备注：标题与手机同源
- 几何数字：
  - 落地：`layout_id: "centered_top"`,`resolve_layout` 返回真值
- AI 产物落地方式：`ai_image` 打底（背景）→ `place_phone` 贴手机 → `overlay_foreground` 叠贴纸层

### 图 4 · 展示图

- 意图：展示 App 烹饪辅助功能——免提模式边看边做
- 前景主体：
  - 观察：米黄色背景,居中吸顶正放手机样机（展示三文鱼烹饪步骤页面）
  - 分档：C 项目输入（截图）+ A 固定骨架（手机摆位）
  - 落地：`resolve_layout(shot4, layout_id="centered_top_text_bottom")` → `place_phone(composite, 带 geom)` 贴手机
  - 备注：**效果图手机上方那行小字 "Instructions" 按订正③去掉,不进模板**——单独出这行字成本高且内容不可控,对模板核心价值不关键
- sticker / 装饰：
  - 观察：无（原效果图顶部小字已按订正③剔除）
  - 分档：无
  - 落地：无单独装饰层
  - 备注：订正③——去掉顶部小字后,图4 只剩「背景 + 手机 + 底部主标题」三要素,更简洁
- 标题内容与位置：
  - 观察：底部居中黑色标题 "Cooking, hands-free"
  - 分档：C 项目输入 + A 固定骨架
  - 落地：底部居中,`headline_center` 来自 `resolve_layout` 产物（layout_id="centered_top",但标题实际在底部需调整为 `centered_top_text_bottom`）
  - 备注：本张标题在底部,应改用 `layout_id: "centered_top_text_bottom"` 让 `headline_center` 返回底部坐标
- 几何数字：
  - 落地：`layout_id: "centered_top_text_bottom"`（手机吸顶、标题在下）,`resolve_layout` 返回真值
- AI 产物落地方式：`ai_image` 打底（背景）→ `place_phone` 贴手机 →（订正③后无装饰层）→ `gen_title(pil)` 在底部画主标题。图4 是四张里最简的一张

## 三、两条编排硬规则的自检结论

- **规则一 · AI 产物一律作图层贴回,`ai_image` 只许打底**：本 spec 里 `ai_image` 只出现在
  「还没有需要保护的底图」那步吗？此后是否全走图层路线（`overlay_foreground` / `gen_cards`+
  `overlay_layer` / `gen_title(ai_artword)` / `place_phone(ai)` / `gen_theme_photos`）？
  - 结论：✓ 符合。四张各自的 `ai_image` 只在第一步打背景底,之后全走图层路线:`place_phone(composite)` 用 PIL 贴手机（确定性,背景保护）,`overlay_foreground` 抠绿叠前景（背景像素级保留）,`gen_title(pil)` 本地画字。全链路无「底图成型后再走 `ai_image` 图生图」的情况。
  
- **规则二 · 位置能交给 PIL 就交给 PIL；示意图只在「位置由 AI 定」时才需要**：每张的最终位置由谁定？
  - 位置由 PIL 定（`resolve_layout` frame / `gen_cards` 的 `centers`）→ 示意图只当长相参考。
  - 位置由 AI 定（`overlay_foreground`）→ 示意图须钉死位置/大小/角度/层叠 + prompt 压「严格保持版式不变」。
  - 结论：**混合**。图 1/3/4 的手机样机走 PIL 定位（`resolve_layout` + `place_phone(composite)`）,手机位置 100% 可控;但四张的贴纸、图标、生活照都走 `overlay_foreground`,这些元素的位置由 AI 定、只能靠 prompt 描述期望位置（如"左侧垂直排列"、"右下角贴纸"）,**无法精确控制像素坐标**。这是本模板的固有特征:手机精确,装饰/照片近似。如需精确控制贴纸位置,应改走 `gen_cards` + `overlay_layer` 路线,但效果图未提供独立贴纸素材,阶段三实现时若无示意图则只能接受 AI 定位的不确定性。

## 四、title 两条路的选定

- [默认] `gen_title(engine=ai_artword)`：AI 画整块透明艺术字 → PIL 按 `headline_center` 贴回,
  失败自动回退 `pil`。可选 `style_id` 见 HANDLERS.md §五,选一个填这里：__
- 仅当标题必须与装饰咬合：`title_decor_layer` + `overlay_foreground`（标题字形/落点不可控）。
- 纯本地：`gen_title(engine=pil)`，`text_style_id` 见 HANDLERS.md §五,选一个填这里：**`big_first`**
- 配对：本地画字 → 配 `decor_layer`（绝不让 AI 再写字）；AI 写字 → `title_decor_layer`。
- 本模板选：**纯本地 `gen_title(engine=pil, text_style_id="big_first")`**,理由：效果图标题极简纯黑粗体,无任何艺术效果、渐变、描边,最符合 PIL 默认渲染;且需要精确控制标题位置（顶部/底部居中）,不能接受 AI 写字的位置不确定性。装饰层配套用 `decor_layer` 确保 AI 不重复画标题。

## 五、订正记录（阶段 2.5 回写）

阶段 2 校验发现 3 条,主上下文与用户逐条确认后回写如下:

- **订正① · 图2 标题定位链路（技术硬伤）**：原 spec 说图2「不走 resolve_layout」,但 `gen_title` 的 inputs 签名强制要 geom 参数。已改为图2 走 `resolve_layout(layout_id="centered_top")` 拿 headline_center,只省略 `place_phone`。用户认可技术建议。
- **订正② · 图2 生活照参考图**：用户拍板**不给参考图**,inputs 只给 `[bg2, 生活照prompt]`,让 AI 按 App 主题自由生成相近场景(宠物 App 出宠物图、食谱 App 出厨房图)。已在图2 前景主体落地里写明。
- **订正③ · 图4 顶部小字 "Instructions"**：用户拍板**干脆去掉**这行小字。图4 简化为「背景 + 手机 + 底部主标题」,删除原装饰文字层。已在图4 前景主体/装饰/AI 落地方式三处改写。

能力可行性核对(2026-07-31 代码真值)与两条硬规则核对均全部通过,无硬错误。
