---
name: audit-collage-template
description: 审查 `demo/collage_poster/templates/*.json` 的模板写法与运行时输入边界。用户说「检查模板合规性」「检查 title/theme/slogan 是否写死」「审计 collage 模板」「看看 demo 模板写法是否规范」或需要检查标题来源与颜色、主题分析输入、slogan 来源、模板硬编码时使用；只输出审计报告，不修改模板。
---

# Audit Collage Template

对指定模板或全部 `demo/collage_poster/templates/*.json` 做静态审计。只读文件、只报告，不改 JSON 或 handler。

## Run

先读 `engine/project_input.py`、`handlers/HANDLERS.md`、对应 handler 和被审计模板；需要理解设计意图时再读 `references/<id>/`。

运行静态检查：

```bash
python3 .claude/skills/audit-collage-template/scripts/audit_templates.py
# 或只审一个模板
python3 .claude/skills/audit-collage-template/scripts/audit_templates.py \
  demo/collage_poster/templates/four-panel-showcase.json
```

脚本只判断可机械验证的链路；随后按本规范补充语义判断，不能因脚本没有发现问题就给出 PASS。

## 审计规则

### Title：文案来源与颜色

逐个列出 `gen_title` 和 `build_prompt(template="title_decor_layer")`：step id、标题来源、渲染路径、样式/颜色来源。

- 合规标题必须显式用 `slogan_index` 从运行时 `shared.slogans[index]` 取值。`title_decor_layer` 同样适用；不得依赖 `shared.slogan` 的兼容回退。
- 缺少 `slogan_index`、非空 `params.text`，以及显式 `text: ""` 都报 `FAIL`：它们分别会回退到单独的 `shared.slogan`、写死标题，或让模型自拟而不使用项目 slogan。
- `gen_title.color_mode: "theme_title_text_color"` 表示色值来自 `analyze_theme.title_text_color`；缺省为由底图与主题氛围派生的调色板；其他颜色锁定或 instruction 中的色值逐项列出，判断是否属于固定视觉规范。
- title prompt 若让 AI 画字，要报告“准确性风险”；需逐字准确的 slogan 优先 `gen_title` 本地绘制。

### Theme：输入是否充足

对每个 `analyze_theme` 追溯 inputs 至 `load_asset(from="screenshots", index=N)`：必须覆盖 0、1、2、3 四张不同截图；少于四张为 `FAIL`，重复或无法追溯为 `REVIEW`。

`analyze_theme` 当前运行时会读取 `shared.app_desc`，所以 app 描述会进入分析 prompt；但 handler不读取或传入 `shared.project_name`。报告必须把它写为 `CAPABILITY GAP`，而不是误判某份 JSON 漏传 app 名。若产品要求 theme 必须包含 app 名，应单列 handler 改造任务（在 analyze prompt 中加入 project_name），本 skill 不越界改代码。

### Slogan：运行时输入还是写死

审查所有标题 step 与 prompt 参数：每个标题都必须有 `slogan_index`，并从 `shared.slogans` 读取；非空 `text`、`content`、`instruction` 中的具体 App 标语或功能事实均要定位并报告。模板允许固定“排版指令”，不允许固定某个项目的标语、名称、功能、品类或截图内容。

### 不应写死的内容

区分以下两类，逐条给证据、风险和最小建议：

- 可以固定：模板 id/几何、层级、比例、字体视觉风格、布局、固定视觉关系、通用生成约束、模板专属 asset 路径。
- 不应固定：App 名、App 描述/功能、行业对象、品牌色（除非明确是模板的固定视觉语言）、某项目 slogan、截图文件名/内容、项目路径，以及 prompt 中把特定品类当通用事实的措辞。

模板私有 `analyze_theme.params.derive` 允许声明需要的主题化槽位；每个派生字段必须能在后续 `build_prompt` 中找到实际消费点，否则报 `REVIEW`（无效复杂度或遗留硬编码）。

## 报告格式

按模板输出四节：`Title`、`Theme inputs`、`Slogan source`、`Hardcoding`。每条标记 `PASS`、`FAIL`、`REVIEW` 或 `CAPABILITY GAP`，附 step id/参数路径与最小修复建议。结尾给出每份模板的结论：

- `PASS`：没有 FAIL，且所有 REVIEW 已人工确认合理。
- `ITERATE`：有可由模板 JSON 解决的 FAIL/未确认 REVIEW。
- `BLOCKED`：需求依赖当前 handler 不支持的输入（例如 theme 必须包含 app 名）。

不要自动修改；用户要求修复时再交给 `refine-collage-template`。
