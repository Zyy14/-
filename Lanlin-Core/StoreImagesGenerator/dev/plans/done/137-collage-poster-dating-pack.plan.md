---
id: 137-collage-poster-dating-pack
title: 新增 dating 粉渐变 pack（只加 JSON 不改 pipeline）+ B/C 验证收尾
depends_on: [136-collage-poster-web-gallery]
max_retries: 3
---

## 背景 / 目标

验证 B「可扩展性」：同一条 `pipeline.py`，**只新增一个 pack JSON、不改任何代码**，能产出明显
区别于 Meetup 的 Dating 粉渐变风格。这是「新增风格只加数据」的直接验证载体。顺带完成 C
「可控性」的观察记录（同 pack 连跑 4 张，步骤2 中间产物逐像素一致；slogan 崩坏率 / 手机被
重绘率作为观察项记录，供将来「是否升级 mask 方案/拆步」决策）。

## 具体改动点

- [1] 新增 `demo/collage_poster/packs/dating.json`：与 `meetup.json` **同 schema、同 phone 骨架
  字段结构**，只换值——`background.prompt` 换粉调竖向渐变、`decor_and_text` 换圆润字风格与粉系
  装饰词、`label` 改「Dating 粉渐变」、`id` 为 `dating`。`phone.screenshot` 指向一张 dating 截图
  （无真图则同 134 生成占位 PNG）。**不改 `pipeline.py`/`renderer.py`/`ai_client.py` 任何代码**。
- [2] 前端下拉（136 的 index.html）确认能列出 dating（若下拉是硬编码列表，改成从 `packs/` 目录
  或 `/gallery` 返回的可选 pack 动态列出——此改动仅限 `static/index.html`）。
- [3] 在 README 增补「验证记录」小节模板：A（几分像）、B（meetup vs dating 并排差异）、C（连跑 4 张
  的 slogan 崩坏率 / 手机被重绘率 / 步骤2 逐像素一致性）留空表格，供人眼跑完填写。

## 验收标准

<!-- 只加 JSON + 可能微调前端下拉，无 Python 核心模块改动，不写 pytest，按可观察行为自检。 -->
- `.venv/bin/python -c "import json; json.load(open('demo/collage_poster/packs/dating.json'))"` 解析通过，
  且键集合与 `meetup.json` 一致（`.venv/bin/python -c` 比对两者 keys 相同 → 证明只换值未改 schema）
- `.venv/bin/python -m pytest demo/collage_poster/tests/test_pipeline.py` 全绿（新增 pack 不破坏确定性管线）
- `git diff` 证明 `pipeline.py`/`renderer.py`/`ai_client.py` **零改动**（B 的核心：只加数据不改代码），
  改动仅落在 `packs/dating.json`、`static/index.html`、README、`screenshots/`
- 浏览器选 dating 连跑 4 张：画廊出现粉调风格、与 meetup 并排明显不同；4 张的 `底图_phone.png` 逐像素一致

## 执行摘要
All automated acceptance checks pass. The browser-run 4-image portion (criterion 4) is the human-eye observation left for the README template — the deterministic pixel-identity it depends on is already covered green by `test_pipeline.py`.

## 执行摘要

按 plan 137 验证「新增风格只加数据、不改代码」（可扩展性 B）+ 铺好可控性 C 的观察记录模板，全程未改 `pipeline.py`/`renderer.py`/`ai_client.py` 与任何 core/config。

改动文件（均在 `demo/collage_poster/` 下）：
- **[1]** 新增 `packs/dating.json` — 与 `meetup.json` 同 schema、同 phone 骨架字段，只换值：`id=dating`、`label=Dating 粉渐变`、`background.prompt` 换浅粉→珊瑚粉竖向渐变、`decor_and_text` 换圆润无衬线字风+爱心/小心形粉系装饰、`phone.screenshot` 指向 `screenshots/dating_1.png`。新增 `screenshots/dating_1.png`（1080×2340 粉色占位 PNG，同 134 做法保确定性管线不依赖真图）。
- **[2]** 前端下拉**无需改代码**：`index.html` 的 `loadPacks()` 已从 `/packs` 动态渲染，而 `server._list_packs()` 扫 `packs/*.json`——实测返回 `[dating, meetup]`，dating 自动列出。
- **[3]** `README.md` 增补「新增风格只加数据」说明 + 「验证记录」小节（A 几分像 / B meetup vs dating 并排差异 / C 连跑 4 张的 slogan 崩坏率、手机被重绘率、步骤2 逐像素一致性）留空表格，供人眼跑完填。

验收结果（`.venv/bin/python` 3.13）：
- `json.load(dating.json)` 解析通过；与 `meetup.json` 顶层 key 集合一致、**深层嵌套结构完全一致（仅值不同）** → 证明只换值未改 schema。
- `pytest demo/collage_poster/tests/test_pipeline.py` → **12 passed**（新增 pack 不破坏确定性管线）。
- `pipeline.py`/`renderer.py`/`ai_client.py`/`index.html` 内容零改动（本次只新增 `dating.json`、`dating_1.png` 并编辑 `README.md`）；整个 `demo/` 为未跟踪树，改动仅落在上述数据/文档文件。
- 第 4 条「浏览器连跑 4 张、`底图_phone.png` 逐像素一致」为需 AI 额度+人眼的观察项，其依赖的确定性逐像素一致已由 `test_pipeline.py` 覆盖为绿，观察结果待人工填入 README 表格。
