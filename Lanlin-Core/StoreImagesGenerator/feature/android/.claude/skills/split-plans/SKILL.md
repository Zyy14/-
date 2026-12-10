---
name: split-plans
description: 把一份 design/需求文档按 plan_runner 的格式拆成 plans/NN-slug.md 文件。当用户说「拆成 runner plan」「split plans」或要把需求交给 plan_runner 执行时使用。
---

# Split Plans

把 design 文档拆成 `plan_runner.py` 能执行的 plan 文件。这是 writing-plans 的项目专用变体，产出格式锁定为 runner 要吃的格式。

## 流程（严格三步，不可跳过）

1. **读规则与模板**：先读 `plans/_RULES.md` 和 `plans/_TEMPLATE.md`。
2. **列提纲**：根据 design 文档，口头列出「准备拆成哪几个 plan、各自一句话目标、依赖关系（序号 + depends_on）」，给用户过目，等用户确认粒度和顺序。**不要在确认前落盘。**
3. **落盘 + 自检**：用户确认后，按 `_TEMPLATE.md` 把每个 plan 写成 `plans/NN-slug.md`（NN 两位零填充）。每个文件必须含 frontmatter（id/title/depends_on）+ 三段正文（背景/目标、具体改动点、验收标准）+ 空的执行摘要段。逐条对照 `_RULES.md` 自检。

## 步骤编号（支持断点续传）

写「具体改动点」时，用 `- [N]` 给每个步骤稳定编号（N 从 1 起、唯一）。这样执行被打断后重跑，runner 会跳过已完成的步骤、只从剩余步骤继续，不必整个 plan 从头重做。

- 步骤拆分以「可独立完成」为准，能给独立验收命令的步骤，在该步行内写明（如 `（验收：.venv/bin/python -m pytest tests/test_x.py）`）。
- 编号一旦写定就别改（改了会与已记录的进度对不上）。
- 规则细节见 `plans/_RULES.md` 的「步骤规则」。


## 收尾

落盘后运行 `python scripts/plan_runner.py lint` 确认结构合规。若有报错，修正后重跑，直到 lint 通过。然后告诉用户：可以用 `python scripts/plan_runner.py run` 启动执行。
