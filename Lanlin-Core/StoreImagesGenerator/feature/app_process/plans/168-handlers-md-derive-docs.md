---
id: 168-handlers-md-derive-docs
title: HANDLERS.md 更新派生字段机制（照 165-167 真实能力）
depends_on: [165-analyze-theme-derive, 166-build-prompt-derive-placeholders, 167-gen-theme-photos-external-prompt]
max_retries: 3
---

## 背景 / 目标

**为何在此**：`HANDLERS.md` 是 new-collage-template skill 全流程的**唯一事实源**——SKILL.md 明确要求「枚举值、handler 参数一律以它及其指向的代码注册表为准，别凭记忆编」。plan 165-167 给三个 handler 加了新能力（analyze_theme.derive / build_prompt 派生占位符 + theme_photo 模板 / gen_theme_photos 吃外部 prompt），HANDLERS.md 必须照**已经落地**的代码更新，否则 subagent 造模板时看不到这些能力、或照过时描述造出跑不通的 JSON。

**目标**：把三个 handler 的新能力如实写进 HANDLERS.md，措辞与代码一致，不超前描述未实现的东西。

**依赖**：必须等 165/166/167 全部合入（代码真能跑）后再做——事实源只描述存在的代码。

## 具体改动点

- [1] 先读 `demo/collage_poster/handlers/HANDLERS.md` 的 `analyze_theme`、`build_prompt`、`gen_theme_photos` 三个条目，确认现有措辞结构（inputs / params / 产物 / 范式）。同时对照 165-167 已改的三个 .py 的最终 docstring，确保描述一致。

- [2] 改 HANDLERS.md 的 `analyze_theme` 条目：补 `params.derive` 说明。
  - 内容要点：`params.derive`（可选 dict）——模板声明的**派生字段**，key = 字段名（模板作者自定，如 background_style / decoration_style / frame_style）、value = 一句话「槽位+角色」。运行时把 key 动态并入 schema（STRING + required、与 6 基础字段重名则跳过），并把「产出具体、详细、紧贴品类、可直接入画」的引擎级要求 + 逐字段角色句追加进分析 prompt。缺省 → 只出 6 基础字段（零回归）。
  - 说明兜底：AI 失败走中性兜底时**不含**派生字段（空缺），由下游 build_prompt 占位符移除。

- [3] 改 HANDLERS.md 的 `build_prompt` 条目：补占位符能力说明。
  - 内容要点：命名模板的文本字段（`prompt_hint` / `instruction` / `content`）里可写占位符。除三个颜色占位符 `{primary_color}` / `{accent_color}` / `{title_text_color}`（空则留字面量），现在还能引用 **任意 analyze_theme 派生字段名**（如 `{background_style}`），运行时由 theme dict 填值；**派生字段空/缺失则移除该占位符**（与颜色占位符行为不同，不留字面量）。
  - 新增命名模板 `theme_photo`：拼「主题照片」prompt（app_desc + vibe + 可选 instruction，支持派生占位符），供 `gen_theme_photos` 主题模式吃。补进 build_prompt 的命名模板清单。

- [4] 改 HANDLERS.md 的 `gen_theme_photos` 条目：补「可选吃外部 prompt」。
  - 内容要点：inputs 除 theme dict，可选再收一个 str（build_prompt 产出的 prompt）。主题模式：给了就用它、没给退回内部 `_PHOTO_PROMPT`（零回归）；模特模式忽略 prompt。典型编排：`build_prompt(template=theme_photo, inputs=[theme])` → `gen_theme_photos(inputs=[theme, 那条 prompt])`。

- [5] 若 HANDLERS.md 有「派生字段/占位符」的集中小节或编排范式段，补一条**贯通说明**：模板要个性化背景/装饰/相框/情境照，走「analyze_theme.derive 声明 → build_prompt 占位符消费」这条统一链路；badge 除外（gen_badge 内部拼、不吃 prompt，麦穗/桂冠为通用母题不派生）。

## 验收标准

<!-- 纯文档改动，无对应 Python 单测，按 _RULES.md 用「内容自检 + git diff 限定所改文件」验收。 -->
- HANDLERS.md 的 analyze_theme / build_prompt / gen_theme_photos 三条目均已补新能力，措辞与 165-167 已合入代码的 docstring 一致（无超前描述）。
- `theme_photo` 已出现在 build_prompt 命名模板清单里。
- `git diff --stat` 仅显示 `demo/collage_poster/handlers/HANDLERS.md` 一个文件被改。
- 人工过一遍：拿 HANDLERS.md 的新描述对照 165/166/167 的最终代码，逐条能对上（派生字段名、占位符移除规则、theme_photo、gen_theme_photos 吃 prompt 的分派）。

## 执行摘要
Plan168 已完成，所有步骤都已验证通过，不需要任务追踪了。
