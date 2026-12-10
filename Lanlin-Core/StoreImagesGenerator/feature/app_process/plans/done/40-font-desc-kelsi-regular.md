---
id: 40-font-desc-kelsi-regular
title: 登记字体 Kelsi-Regular：解析元数据 + 看样张写 description + 注册到 font_styles.json
depends_on: [39-font-desc-jellee-bold]
max_retries: 3
---

## 背景 / 目标
字体系统代码链路（描述库 `core/font_styles.json` + 解析层 `resolve_font` + 随机底座 + AI 抉择 + 前端下拉）已由 plan 27~30 全部建好。本 plan 处理用户新放入 `assets/fonts/` 的一个字体：`assets/fonts/Kelsi-Regular.otf`（附样张 `assets/fonts/Kelsi-Regular.png`）。目标：把它解析清楚、写好给 LLM 抉择用的 `description`、追加登记到 `core/font_styles.json`。该文件名本身已语义化，`font_id` 直接取文件主名 `Kelsi-Regular`，无需改名。注意同字族另有 `Kelsi-fill`（plan 41 处理），写描述时点明二者区别（常规描边 vs 填充）。

## 具体改动点
- [1] 解析字体 `assets/fonts/Kelsi-Regular.otf` 的元数据：用 `fontTools`（`from fontTools.ttLib import TTFont`，缺则 `.venv/bin/pip install fonttools`）读 name table —— nameID 1/2/4/6；读 `OS/2` 表 PANOSE 判断风格大类与字重；查 `cmap` 是否覆盖 U+4E00 区段判断是否含中文。把关键信息记入本 plan 执行摘要。
- [2] 看样张 `assets/fonts/Kelsi-Regular.png`（用 Read 工具直接读这张 PNG）判断实际字形气质：笔画粗细、圆润/尖锐/手写感、整体情绪、适合的电商品类与主题场景。元数据与样张互相印证，样张为准。
- [3] 在 `core/font_styles.json` 的 `fonts` 数组追加一项 `{"id": "Kelsi-Regular", "label_cn": "<中文名>", "description": "<步骤 1+2 得出的气质/适用场景描述，写给 LLM 抉择用，可中英文>"}`，笔法参照数组里已有条目，并与 `Kelsi-fill` 做区分。`id` 必须与文件主名完全一致。保持 JSON 合法。不改 `default`。
- [4] 自检（验收见下）：`.venv/bin/python -c "from core.fonts import list_fonts, valid_font_ids, resolve_font; ids=valid_font_ids(); print(ids); assert 'Kelsi-Regular' in ids; assert any(f['id']=='Kelsi-Regular' for f in list_fonts()); assert resolve_font(override='Kelsi-Regular')=='Kelsi-Regular'; print('OK')"`

## 验收标准
- `core/font_styles.json` 为合法 JSON，`fonts` 数组含 `Kelsi-Regular` 项，`id` 与文件主名一致。
- `.venv/bin/python -c "from core.fonts import valid_font_ids, resolve_font; print(valid_font_ids()); print(resolve_font(override='Kelsi-Regular'))"` 打印列表含该 id，且返回该 id。
- `.venv/bin/python -m pytest tests/test_font_styles.py tests/test_fonts.py` 全绿（既有用例零漂移）。

## 执行摘要
plan 40 已完整实现并通过全部验收。

## 执行摘要

承接 plan 34~39 的字体登记系列，处理用户放入 `assets/fonts/` 的第七个字体 `Kelsi-Regular.otf`，与前几个同构地解析元数据、看样张、登记到 `core/font_styles.json`。

**改了哪些文件**：`core/font_styles.json`（追加一条登记项）、`plans/40-font-desc-kelsi-regular.md`（回写执行摘要）。文件名已语义化，不改名、不动字体文件。

**关键信息**：
- 元数据：家族名 `Kelsi`、子家族 `Regular`、PostScript 名 `Kelsi-Regular`；`usWeightClass=400`、`usWidthClass=5`（中等）；PANOSE 全 0（未分类）；cmap 共 56 码点，CJK 计数 0 — 纯拉丁+数字+基础标点，不含中文。
- 样张：夸张的气泡/涂鸦风格描边展示体——字形圆滚滚膨胀如气球，笔画厚重饱满相互挤压，外缘单线描边、字心中空（hollow outline），街头涂鸦感强、张扬调皮。
- font_id `Kelsi-Regular`，label_cn「气泡涂鸦描边体」，description 点明本款为「描边中空」版与同字族 `Kelsi-fill`「实心填充」版的区别，供 LLM 抉择。`default` 未改。

**验收结果**：
- 自检 one-liner 打印七条字体 id（含 `Kelsi-Regular`）+ `OK`，`resolve_font(override='Kelsi-Regular')` 返回该 id。
- `pytest tests/test_font_styles.py tests/test_fonts.py` → **28 passed**，既有用例零漂移。
- JSON 合法，含全部七条登记项。
