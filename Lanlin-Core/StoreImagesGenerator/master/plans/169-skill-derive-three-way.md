---
id: 169-skill-derive-three-way
title: new-collage-template skill 加「派生字段」第三条降级路（三分表贯穿各阶段）
depends_on: [168-handlers-md-derive-docs]
max_retries: 3
---

## 背景 / 目标

**为何在此**：plan 165-168 让底层具备了「模板声明派生字段 → 运行时按品类现推 → 占位符消费」的能力，且 HANDLERS.md 已如实记录。但 new-collage-template skill 的流程文档（SKILL.md + stages/*.md）还只教 subagent「降级 = 二选一」：品类语义元素要么写死为签名、要么拍平成瘦字段（icon_motif/颜色/字体）——**拍平会把造型信息丢光**（「拱顶窗」被压成「主题相框」一句空话）。

**目标**：给铁律的「降级」加**第三条路**——整体场景/装饰群/造型（对不上瘦字段的）**声明为派生字段**，运行时按品类重推，造型信息得以保留、只是跟着品类活。把这条三分逻辑贯穿到 SKILL.md、补充关、stages 1a/1b/3。

**依赖**：必须等 168（HANDLERS.md）合入——subagent 只认 HANDLERS.md，教它用之前事实源得先准。

**三分表**（本 plan 各处要落的统一口径）：
| 元素性质 | 归宿 |
|---|---|
| 结构/几何/排布角色（顶部一条横幅、一簇悬挂卡片） | A 骨架，写进模板 |
| 品类语义，且能对上现成瘦字段（单个小图标/颜色/字体） | 降级到现有 theme 字段（icon_motif/primary_color/font_style…） |
| 品类语义，且是整体场景/装饰群/造型（对不上瘦字段） | 声明为**派生字段**，运行时按品类重推（新） |

## 具体改动点

- [1] 先读四个待改文件的相关段，确认现有措辞：
  - `.claude/skills/new-collage-template/SKILL.md`（「贯穿全流程的铁律」段 + 「补充关」段）
  - `.claude/skills/new-collage-template/stages/01a-read-brief.md`（三档摊平 B 档 / 品类替换自检 / 疑点强制项）
  - `.claude/skills/new-collage-template/stages/01-read-reference.md`（1b 深读，写 spec）
  - `.claude/skills/new-collage-template/stages/03-orchestrate.md`（规则三·品类替换测试）

- [2] 改 SKILL.md「★贯穿全流程的铁律」段：把「降级」从二选一改成三选一。
  - 在现有「降级：形状交给 icon_motif/vibe_words、颜色交给 primary/accent、字体交给 font_style」之后，补第三条：
    「**整体场景/装饰群/造型**（背景氛围、成片装饰母题、相框/容器造型、情境照题材——对不上任何瘦字段的），不要拍平丢造型，**声明为派生字段**（模板 `analyze_theme.params.derive` 里起个名 + 一句话角色），运行时由 theme 分析按当前品类现推具体皮肤，模板文本仍只留结构角色 + `{派生字段名}` 占位符。」
  - 强调判据：能对上瘦字段的走瘦字段；对不上、且是整体场景/造型的才派生（避免与 icon_motif 撞——单个小图标仍走 icon_motif，一簇道具/纹样才走 decoration_style）。

- [3] 改 SKILL.md「补充关」段：签名装饰给用户拍板的选项从 2 个变 3 个。
  - 现有「写死为签名 / 降级跟主题变」→ 改成「写死为签名 / 降级到瘦字段 / **声明为派生字段（运行时按品类重推场景/造型）**」。
  - 补一句：「降级到瘦字段」现能力撑大——整体场景/造型走派生字段能保住造型，不再只剩颜色。

- [4] 改 stages/01a-read-brief.md：三档判据 + 疑点强制项。
  - 「二、三档摊平」B 档说明补：B 有两种落法——**对得上现成瘦字段**的照旧指认字段名；**对不上、且是整体场景/装饰群/造型**的，标为「候选派生字段」并写清它该推什么（一句话角色）。
  - 「品类替换自检」小节补一句：写不出/仍是烘焙名词的元素要退回降级，**降级不再只有"拍平成瘦字段"一条——能保场景/造型的应优先标为派生字段**。
  - 「疑点」段强制项：选项从「写死为签名 / 降级成结构角色跟主题变」两个 → 三个（加「声明为派生字段」）。

- [5] 改 stages/01-read-reference.md（1b 深读）：生成 derive 块 + 占位符。
  - 补一段落点说明：对每个被 supplemented brief 定为「派生字段」的元素——在 spec 的 `analyze_theme` step 写出 `derive` 块条目（字段名 + 一句话角色），并在下游消费步骤（clean_bg / decor_layer / foreground / theme_photo 等）的 `prompt_hint` / `instruction` / `content` 里写好 `{字段名}` 占位符。
  - 提示可用示例字段名（非枚举，作者可自定）：background_style / decoration_style / frame_style / photo_subject。

- [6] 改 stages/03-orchestrate.md：规则三·品类替换测试加一项自检。
  - 在「规则三」现有条目后补：**该声明派生字段的整体场景/造型，有没有真的走 `derive` + 占位符，而不是被写死、或被拍平丢了造型？** 逐项写结论。
  - 验收口径不变：换球类 sample 跑，能不能出合品类的图（球场/球类母题）而非「贴着篮球的面包店」。

- [7] 通读四个文件，确认「三分表」口径在各处一致（同一套：结构→A / 对得上瘦字段→降级瘦字段 / 整体场景造型→派生字段），无自相矛盾或术语漂移。

## 验收标准

<!-- 纯文档改动（skill 流程文件），无 Python 单测，按 _RULES.md 用「内容自检 + git diff 限定所改文件」验收。 -->
- SKILL.md 铁律段有三选一降级、补充关有三选项。
- stages/01a、01、03 三个文件分别落了三档 B 双路 / derive 块+占位符落点 / 规则三新增自检。
- 四个文件的「三分表」口径一致，无矛盾。
- `git diff --stat` 仅显示这四个文件被改：`SKILL.md`、`stages/01a-read-brief.md`、`stages/01-read-reference.md`、`stages/03-orchestrate.md`。
- 人工过一遍：任取「拱顶窗」这类造型元素，按改后的 1a→补充关→1b→3 流程走一遍，应导向「声明为 frame_style 派生字段 + 模板写 {frame_style} 占位符」，而非被拍平成「主题相框」。

## 执行摘要
The complete walkthrough traces correctly: a molding element like "拱顶窗" (doesn't fit any thin field, is a frame/造型) → 1a 疑点 now offers the third option "声明为派生字段" → 补充关 gives user the 3-way pick → 1b lands it as a `frame_style` derive block + `{frame_style}` placeholder → 阶段 3 规则三 verifies it went via `derive`+placeholder rather than being flattened. All acceptance criteria pass.

## 执行摘要

plan 168 完整实现：给 new-collage-template skill 的降级逻辑加了**第三条路**——对不上瘦字段的整体场景/装饰群/造型，声明为派生字段（`analyze_theme.params.derive`）按品类现推、模板留 `{字段名}` 占位符，把「拍平丢造型」的老退化路补上。贯穿四个流程文档。

**改了 4 个文件**（全为 skill 流程文档，零 Python 改动）：

- **SKILL.md** — [2] 铁律段「降级」从二选一改成两条路（对上瘦字段走瘦字段 / 整体场景造型声明派生字段），补判据「能对上瘦字段就走瘦字段、对不上且是整体场景才派生」防与 `icon_motif` 撞；[3] 补充关选项 2→3（写死为签名 / 降级到瘦字段 / 声明为派生字段），并说明「降级到瘦字段」能力已撑大。
- **stages/01a-read-brief.md** — [4] B 档补「两种落法」（对上瘦字段指认字段名 / 对不上整体场景造型标为候选派生字段）；「品类替换自检」补「降级不再只有拍平一条」；疑点强制项选项 2→3；顺带把该文件自己的核心铁律段降级也改成两条路 + 判不准三选项，保口径一致。
- **stages/01-read-reference.md** — [5] 补「brief 定为派生字段的元素这一遍落成 `derive` 块 + `{字段名}` 占位符」段（含示例字段名 `background_style`/`decoration_style`/`frame_style`/`photo_subject` 与「声明了就必须有占位符消费」的约束）；B 档落地小节与文末「自检结论」同步补派生字段落点结论。
- **stages/03-orchestrate.md** — [6] 规则三·品类替换测试新增自检项「该声明派生字段的整体场景/造型，有没有真的走 `derive` + 占位符，而不是被写死或拍平丢造型」，验收口径（换球类 sample）不变、补上背景/造型维度。

**验收结果**（纯文档，按 _RULES.md 用内容自检 + git diff 限定验收）：

- SKILL.md 铁律段有三选一降级路径、补充关有三选项 —— 已 grep 确认。
- stages/01a、01、03 三个文件分别落了三档 B 双路 / derive 块+占位符落点 / 规则三新增自检 —— 已 grep 确认。
- 四个文件「三分表」口径一致（结构→A / 对得上瘦字段→瘦字段 / 整体场景造型→派生字段），无矛盾 —— 已通读 grep 全部命中核对。
- `git status --porcelain` 确认本 plan 只碰 SKILL.md、stages/01a-read-brief.md（untracked 新文件，故不在 `git diff --stat` 里，另用 status 核到）、stages/01-read-reference.md、stages/03-orchestrate.md 四个文件；02-verify.md、04-materialize.md 的脏状态为会话起始既有（150-168 遗留），我未触碰，已 grep 证其无 `派生字段` 术语渗入。
- 人工走查：「拱顶窗」经 1a 疑点（三选项）→ 补充关（三选项）→ 1b（落 `frame_style` derive 块 + `{frame_style}` 占位符）→ 阶段 3（规则三验证走 derive+占位符），导向「声明为 frame_style 派生字段」而非被拍平成「主题相框」。

一点说明：01-read-reference.md:54 保留了「降级成结构角色跟主题变」的历史措辞，因该句是在描述 brief 补充记录里既定的角色措辞约束（不得还原品类名词），非降级路径枚举，与三分口径不冲突。
