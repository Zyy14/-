---
id: 42-font-desc-lineseedsans-th
title: 登记字体 LINESeedSans_Th：解析元数据 + 看样张写 description + 注册到 font_styles.json
depends_on: [41-font-desc-kelsi-fill]
max_retries: 3
---

## 背景 / 目标
字体系统代码链路（描述库 `core/font_styles.json` + 解析层 `resolve_font` + 随机底座 + AI 抉择 + 前端下拉）已由 plan 27~30 全部建好。本 plan 处理用户新放入 `assets/fonts/` 的一个字体：`assets/fonts/LINESeedSans_Th.otf`（附样张 `assets/fonts/LINESeedSans_Th.png`）。目标：把它解析清楚、写好给 LLM 抉择用的 `description`、追加登记到 `core/font_styles.json`。该文件名本身已语义化，`font_id` 直接取文件主名 `LINESeedSans_Th`，无需改名。本字体属 LINE Seed Sans 字族（plan 42~46 共 5 个字重：Th 细 / Rg 常规 / Bd 粗 / He 特粗 / XBd 超粗），写描述时点明这是该字族里 **Thin 最细字重**，与同族其它字重区分。

## 具体改动点
- [1] 解析字体 `assets/fonts/LINESeedSans_Th.otf` 的元数据：用 `fontTools`（`from fontTools.ttLib import TTFont`，缺则 `.venv/bin/pip install fonttools`）读 name table —— nameID 1/2/4/6；读 `OS/2` 表 PANOSE 与 usWeightClass 确认字重档；查 `cmap` 是否覆盖 U+4E00 区段判断是否含中文。把关键信息记入本 plan 执行摘要。
- [2] 看样张 `assets/fonts/LINESeedSans_Th.png`（用 Read 工具直接读这张 PNG）判断实际字形气质：笔画粗细（Thin 应为最细）、圆润/尖锐感、整体情绪、适合的电商品类与主题场景。元数据与样张互相印证，样张为准。
- [3] 在 `core/font_styles.json` 的 `fonts` 数组追加一项 `{"id": "LINESeedSans_Th", "label_cn": "<中文名，含字重>", "description": "<步骤 1+2 得出的气质/适用场景描述，点明 Thin 最细字重>"}`，笔法参照数组里已有条目。`id` 必须与文件主名完全一致。保持 JSON 合法。不改 `default`。
- [4] 自检（验收见下）：`.venv/bin/python -c "from core.fonts import list_fonts, valid_font_ids, resolve_font; ids=valid_font_ids(); print(ids); assert 'LINESeedSans_Th' in ids; assert any(f['id']=='LINESeedSans_Th' for f in list_fonts()); assert resolve_font(override='LINESeedSans_Th')=='LINESeedSans_Th'; print('OK')"`

## 验收标准
- `core/font_styles.json` 为合法 JSON，`fonts` 数组含 `LINESeedSans_Th` 项，`id` 与文件主名一致。
- `.venv/bin/python -c "from core.fonts import valid_font_ids, resolve_font; print(valid_font_ids()); print(resolve_font(override='LINESeedSans_Th'))"` 打印列表含该 id，且返回该 id。
- `.venv/bin/python -m pytest tests/test_font_styles.py tests/test_fonts.py` 全绿（既有用例零漂移）。

## 执行摘要
全部验收通过。


## 执行摘要

承接 plan 34~41 的字体登记系列，处理用户放入 `assets/fonts/` 的第九个字体 `LINESeedSans_Th.otf`（LINE Sed Sans 字族里 Thin 最细字重），与前几个同构地解析元数据、看样张、登记到 `core/font_styles.json`。

**改了哪些文件**：`core/font_styles.json`（追加一条登记项）、`plans/42-font-desc-lineseedsans-th.md`（回写本执行摘要）。文件名已语义化，`font_id` 直接取主名 `LINESeedSans_Th`，不改名、不动字体文件。

**关键信息**：
- 元数据（fontTools 读 name/OS2/cmap）：家族名 `LINE Seed Sans Thin`，子家族 `Regular`，PostScript 名 `LINESeedSans-Thin`；`usWeightClass=250`（极细字重档）、`usWidthClass=5`（中等）；PANOSE `[2,11,3,...]`（无衬线大类）；cmap 共 163 码点，CJK 计数 0 — 纯拉丁+数字+基础标点，不含中文。
- 样张：极细均匀的几何无衬线体，笔画纤细统一、字形圆润现代、字腔开阔、清爽轻盈优雅、友好亲和。元数据（250 超细字重）与样张（最细字重）互相印证。
- 登记为 `id=LINESeedSans_Th`、label_cn「LINE Seed 黑体 极细」，description 点明这是 LINE Seed Sans 字族里 **Thin 最细字重**，写明气质与适配品类（科技数码、简约家居、时尚轻奢、生活方式等需要清爽轻盈现代感的场景）供 LLM 抉择，并提示同族另有 Rg/Bd/He/XBd 更粗字重。`default` 未改。

**验收结果**：
- 自检 one-liner 打印九条字体 id（含 `LINESedSans_Th`）+ `OK`，`resolve_font(override='LINESeedSans_Th')` 返回该 id。
- `.venv/bin/python -m pytest tests/test_font_styles.py tests/test_fonts.py` → **28 passed**，既有用例零漂移。
- `core/font_styles.json` 为合法 JSON，含全部九条登记项，`id` 与文件主名一致。
