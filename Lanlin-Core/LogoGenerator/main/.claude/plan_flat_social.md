# 新增 flat_social 主题 —— 扁平社交 logo 渲染语系

## 背景与决策

参考的 6 张图（扁平矢量 + 对话气泡轮廓 + 极简五官 + 高饱和实底/渐变背景，
现代社交 App brand-mark 风）——**主体词汇 cartoon 全有**（气泡脸 / blob / 圆球），
真正的差异在**渲染语系**：扁平、极简五官、实底背景、利落品牌感，
而不是 cartoon 那套「暖萌大头吉祥物 + 渐变 + 腮红大亮眼」。

这套差异撞在 `_CARTOON_SOCIAL_CAGE`（强制注入每个母题的笼子）上：
它锁死了 high-saturation gradient / big-head close-up / expressive glossy eyes+blush /
warm kawaii 调性——与目标图直接冲突。

**结论：新增维度解决不了**（维度是矩阵里一个轴，压不过 mandatory cage，
8 个 combo 只有 ~1 个抽中，其余仍注入冲突文本 → 半萌半扁平的四不像）。
差异发生在**笼子层**，需要一套独立的 cage + matrix + rules。

**用户已定：新建独立主题 `flat_social`（与 cartoon 平级），先手写小词库冷启动。**
理由：cartoon 现有生图路径零回归；复用 word/generic theme 的现成接线；
后续可跑 refer 分析扩库（`refer/flat_social_logo*/`）。

## 母题归纳（4 类框，对照 6 张参考图）

| 类别 | 描述 | 命中参考图 |
|------|------|-----------|
| `bubble_face` | 扁平对话/聊天气泡拟人，简化五官（点眼/竖线眼/眯眼），气泡尾巴 | 图1/3/4 |
| `blob_face` | 圆胖 blob/水滴软体 + 极简脸 + 气泡尾（扁平非立体） | 图2 |
| `orbit_ball` | 光滑圆球 + 轨道环/星球感 + 极简竖眼 | 图5 |
| `dual_bubble` | 双气泡/一大一小并置，社交陪伴语义 | 图1/3 的双主体 |

共性笼子 `_FLAT_SOCIAL_CAGE`（区别于 cartoon cage 的核心）：
- **扁平 2D 矢量**，实底或极简双色/单向渐变背景（非高饱和多色渐变）
- **极简五官**：点眼 / 竖线眼 / 眯眼弧线，禁大亮眼高光、禁腮红、禁 3D 体积
- **利落 brand-mark 调性**（非暖萌吉祥物），粗描边或无描边干净剪影
- 允许对话气泡尾 / "Hi" 短字（社交语义），禁写实人手

## 实施步骤

### 1. 数据目录 `logo_workflow/flat_social/`
- `styles.json`：3~4 个扁平向风格（flat_vector 粗描边 / flat_no_outline 无描边柔投影 /
  sticker 白边贴纸 / duotone_flat 双色扁平），全部与扁平语系兼容
- `prompt_library.json`：**手写 12~20 条**，按 4 母题分类（格式对齐 cartoon：
  `categories.{cat}[].{source,brand_name,prompt}`，source 标 `synthetic`）
- `feedback_library.json` / `splash_feedback_library.json`：初始 `{}` 空壳（approve 后自动写入）

### 2. `logo_workflow.py` 代码接线（新增，不改 cartoon）
所有新增紧邻对应 cartoon/word 定义之后：

- **`_FLAT_SOCIAL_CATEGORY_DESCS`**（仿 `_CARTOON_CATEGORY_DESCS`）：4 母题框，
  各尾部拼 `_FLAT_SOCIAL_CAGE` 常量
- **`_FLAT_SOCIAL_CATEGORY_ROTATION`** = 上述 4 类
- **`_FLAT_SOCIAL_VARIATION_MATRIX`**（仿 `_WORD_VARIATION_MATRIX`，走通用 `_assign_combo`）：
  维度设计（扁平语系专属，不复用 cartoon 的 gesture/blush/framing 全身姿态）：
  - `main_color` / `bg_style`（实底/双色/单向渐变，无多色渐变）
  - `eye_style`（dot / vertical-slit / closed-arc squint / simple-round）
  - `bubble_tail`（有尾/无尾）、`composition`（single ~75% / dual_bubble）
  - `text_typography`（复用 cartoon 的气泡/圆体/斜体几类）、`text_backdrop`
- **`_get_theme_config`**：注册 `"flat_social": (descs, rotation, matrix)`
- **`_build_direct_combo_clause`**：新增 `elif theme == "flat_social":` 分支，
  拼 Main color / Background / Eye style / Bubble tail / Composition / Text（扁平约束）
- **`_build_logo_prompt`**（llm 模式）：新增 `elif theme == "flat_social":` 分支
  （仿 cartoon 的 Step1-3 结构，但硬约束换成扁平语系那套）
- **direct 循环 suffix**（~3146）：新增 `elif theme == "flat_social":`（有/无 app_name 两处），
  锁扁平 brand-mark 基调、禁写实人手、允许气泡尾
- **category 时序**（~3058）：flat_social 是**双/多类型**（母题→matrix 目前统一，
  可走 `else` 通用分支 `_assign_combo(variation_matrix)`，category 由
  `_pick_base_prompt` 的 base_cat 决定）——最简做法，无需专属采样函数

### 3. CLI 无需改
`--theme` 无 choices 白名单，`--theme flat_social` 直接可用；
`_theme_paths` 按 theme 名拼目录，自动生效。

### 4. 文档同步（CLAUDE.md 要求）
- `docs/architecture.md`：logo_workflow 数据目录段加 flat_social 主题说明
- `docs/code-map.md`：新增符号的 file:line（`_FLAT_SOCIAL_*`、各分支行号）

### 5. 验证
- 手写词库后跑 `python logo_workflow.py generate --theme flat_social --mode direct -n 4`
  （不带飞书，本地出图），检查 prompt 组装无 KeyError、combo 注入生效
- 抽查生成的 session.json 里 prompt 文本确实是扁平语系（无 blush/glossy-eyes/多色渐变）

## 关键取舍
- **不动 cartoon**：零回归风险，符合 CLAUDE.md「外科手术式修改」
- **matrix 走通用 `_assign_combo`**（非 cartoon 的协调色采样）：扁平语系背景多为实底，
  撞色风险低，无需 `_assign_cartoon_combo` 那套 color_family 协调
- **母题暂不做 category×style 白名单**：4 母题都只配扁平风格，无「弱母题×错风格」问题
- 后续若要 refer 扩库：图放 `refer/flat_social_logo1/`，analyze_logos.py 已支持
  未知主题（`refer_prefix=flat_social_`），跑 `analyze` + `build-library` 即可
