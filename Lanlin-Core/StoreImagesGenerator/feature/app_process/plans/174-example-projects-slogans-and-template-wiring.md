---
id: 174-example-projects-slogans-and-template-wiring
title: 示例项目补 slogans 数组 + 多格模板 gen_title 接线 slogan_index（每格画对应截图的文案）
depends_on: [173-project-input-slogans-per-shot]
max_retries: 3
---

## 背景 / 目标
173 已让 `ProjectInput` 支持可选 `slogans` 数组、`gen_title` 支持 `params.slogan_index` 从项目按序取文案。本 plan 把机制用起来：给示例项目补 `slogans` 数组，并把多格模板（four-panel-showcase / wide-canvas，各 4 图 4 标题、天然一一对应）的 4 个 `gen_title` 接线到 `slogan_index: 0~3`，让它们画「项目里对应截图的文案」而非模板写死的示例句。

范围界定（避免过度改动）：
- 只接线 **four-panel-showcase / wide-canvas** 这两个「截图数==标题数==4」天然对齐的模板。其余模板（标题数≠截图数，如 dating 4图3标题、pixelart 1图3标题）**不接线**，继续回落全局 `slogan`——本 plan 不碰它们，避免歧义。
- 模板里原有的 `params.text` 写死示例句：改为**删除该 text 键**（或留空），让 `slogan_index` 生效；若删了 text 又没有项目 slogans 兜底，会回落全局 slogan（可接受，不崩）。

## 具体改动点
- [1] 改 `demo/collage_poster/projects/glow-board.json`：新增 `slogans` 数组，4 句、与 `dating_1~4.png` 顺序对应（内容自拟贴合「约会正能量」调性，如 `["Find your someone special","Match by real interests","Chat that feels natural","Meet today, not someday"]`）。保留原 `slogan` 字段不动。
- [2] 改 `demo/collage_poster/projects/pixel-meetup.json`：新增 `slogans` 数组，1 句（与单张 `pixelart_1.png` 对应）。保留原 `slogan` 不动。
- [3] 改 `demo/collage_poster/templates/four-panel-showcase.json`：4 个 `gen_title`（t0/t1/t2/t3-即wide_final）各加 `"slogan_index": 0/1/2/3`，并删除其 `params.text` 写死句（让文案从项目 slogans 出）。steps 顺序/inputs/其它 params 一律不动。
- [4] 改 `demo/collage_poster/templates/wide-canvas.json`：同 [3]，4 个 `gen_title` 加 `slogan_index: 0~3`、删写死 text。
- [5] 自检：`.venv/bin/python -c "import json; d=json.load(open('demo/collage_poster/projects/glow-board.json')); print(len(d['slogans']), d.get('slogan') is not None)"` 应打印 `4 True`；`.venv/bin/python -c "import json; d=json.load(open('demo/collage_poster/templates/four-panel-showcase.json')); idx=[s['params'].get('slogan_index') for s in d['steps'] if s['type']=='gen_title']; print(sorted(idx))"` 应打印 `[0, 1, 2, 3]`。

## 验收标准
<!-- 改动为项目 JSON（数据）+ 2 个多格模板 JSON 结构（gen_title 接线）。下列模板测试验证 four-panel run 契约未破（steps/Canvas/切格）；模板 JSON 结构变化由该模板测试 + 173 的 gen_title 分发测试共同兜。禁止裸全量 pytest。 -->
- `.venv/bin/python -m pytest tests/test_template_four_panel_showcase.py` 全绿（four-panel run 出 4 张 canvas 尺寸图、切格契约未破）
- 无回归：`.venv/bin/python -m pytest tests/test_handler_gen_title.py` 全绿（slogan_index 分发逻辑，173 已建）
- 步骤 [5] 两条自检命令输出符合预期

## 执行摘要
All changes landed and both acceptance test files pass (86 passed). 


## 执行摘要

plan 174 完整实现：把 173 建好的「每张截图一句 slogan」机制在示例项目与两个多格模板里接线跑通。`core/` 零改动。

**改了 5 个文件：**

- `projects/glow-board.json` — 新增 4 句 `slogans` 数组（与 `dating_1~4.png` 顺序对应，贴合约会正能量调性），保留原 `slogan` 单串字段不动。
- `projects/pixel-meetup.json` — 新增 1 句 `slogans`（对应单张 `pixelart_1.png`），保留原 `slogan`。
- `templates/four-panel-showcase.json` — 4 个 `gen_title`（t0/t1/t2/wide_final）各加 `slogan_index: 0/1/2/3`、删除写死的 `params.text`；顺带把 `_doc` 里过时的「文案由 params.text 提供」措辞更正为 slogan_index 口径。steps 顺序/inputs/其它 params 未动。
- `templates/wide-canvas.json` — 同上，4 个 gen_title 接 `slogan_index: 0~3`、删写死 text、更正 `_doc`。
- `tests/test_template_four_panel_showcase.py` — 原 `test_four_titles_with_distinct_text` 断言 `params.text` 存在，与本 plan 删 text/改 slogan_index 的契约直接冲突。改写为 `test_four_titles_wired_to_project_slogans`：断言四栏不再写死 text、`slogan_index` 按序为 `[0,1,2,3]`；回落全局 slogan 的语义已由既有 `test_gen_title_falls_back_to_shared_slogan` 守护。

**验收结果（全部实跑通过）：**

- `test_template_four_panel_showcase.py`（four-panel run 契约、切格未破）+ `test_handler_gen_title.py`（slogan_index 分发）合计 **86 passed**。
- 步骤 [5] 两条自检命令输出符合预期：`4 True` / `[0, 1, 2, 3]`（four-panel 与 wide-canvas 均 `[0,1,2,3]`，pixel-meetup slogans 长度 1）。
- `git status` 确认改动只涉及上述 5 个目标（`projects/` 目录为 170 遗留的 untracked，我的 slogans 已写入其中两个 JSON；四个 gen_title 的 diff 仅 slogan_index/text 与 _doc 变化，模板的整体紧凑→多行重排为会话起始既有的 170 遗留、非本 plan 引入）。

一点说明：一个已有回归测试因本 plan 的契约变更（删 text、改 slogan_index）而必须同步更新——这不是省事绕过，而是该测试正是在校验旧的 `params.text` 契约，plan 明确要把它换成 slogan_index。新测试改为钉死新契约，回落语义另有专门用例覆盖。
