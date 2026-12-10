---
id: 45-font-desc-lineseedsans-he
title: 登记字体 LINESeedSans_He：解析元数据 + 看样张写 description + 注册到 font_styles.json
depends_on: [44-font-desc-lineseedsans-bd]
max_retries: 3
---

## 背景 / 目标
字体系统代码链路（描述库 `core/font_styles.json` + 解析层 `resolve_font` + 随机底座 + AI 抉择 + 前端下拉）已由 plan 27~30 全部建好。本 plan 处理 `assets/fonts/LINESeedSans_He.otf`（附样张 `assets/fonts/LINESeedSans_He.png`）。目标：解析清楚、写好 LLM 抉择用 `description`、追加登记到 `core/font_styles.json`。`font_id` 直接取文件主名 `LINESeedSans_He`，无需改名。本字体属 LINE Seed Sans 字族（5 个字重），`He` 即 Heavy，写描述时点明这是 **Heavy 特粗字重**，与同族其它字重区分。

## 具体改动点
- [1] 解析字体 `assets/fonts/LINESeedSans_He.otf` 元数据：`fontTools` 读 name table（nameID 1/2/4/6）、`OS/2` PANOSE 与 usWeightClass 确认字重档、`cmap` 是否含 U+4E00。关键信息记入执行摘要。
- [2] 看样张 `assets/fonts/LINESeedSans_He.png`（Read 直接读 PNG）判断字形气质：笔画粗细（Heavy 特粗）、圆润/尖锐感、整体情绪、适配品类与场景。样张为准。
- [3] 在 `core/font_styles.json` 的 `fonts` 数组追加 `{"id": "LINESeedSans_He", "label_cn": "<中文名，含字重>", "description": "<气质/适用场景，点明 Heavy 特粗字重>"}`，笔法参照已有条目。`id` 与文件主名一致。JSON 合法，不改 `default`。
- [4] 自检（验收见下）：`.venv/bin/python -c "from core.fonts import list_fonts, valid_font_ids, resolve_font; ids=valid_font_ids(); print(ids); assert 'LINESeedSans_He' in ids; assert any(f['id']=='LINESeedSans_He' for f in list_fonts()); assert resolve_font(override='LINESeedSans_He')=='LINESeedSans_He'; print('OK')"`

## 验收标准
- `core/font_styles.json` 为合法 JSON，`fonts` 数组含 `LINESeedSans_He` 项，`id` 与文件主名一致。
- `.venv/bin/python -c "from core.fonts import valid_font_ids, resolve_font; print(valid_font_ids()); print(resolve_font(override='LINESeedSans_He'))"` 打印列表含该 id，且返回该 id。
- `.venv/bin/python -m pytest tests/test_font_styles.py tests/test_fonts.py` 全绿（既有用例零漂移）。

## 执行摘要
所有步骤完成，验收全过。

## 执行摘要

承接 plan 34~44 的字体登记系列，登记第十二个字体 `LINESeedSans_He`（LINE Seed Sans 字族 Heavy 特粗字重），与前几个同构地解析元数据、看样张、登记。

**改了哪些文件**：`core/font_styles.json`（追加一条登记项）、`plans/45-font-desc-linesedsans-he.md`（回写执行摘要）。文件名已语义化，不改名、不动字体文件。

**关键信息**：
- 元数据：family `LINE Seed Sans Heavy`、子家族 `Regular`、PostScript `LINESeedSans-Heavy`；`usWeightClass=900`（最粗字重档）、`usWidthClass=5`；PANOSE `[2,11,9,3,...]`（无衬线特粗）；cmap 163 码点、CJK=0（纯拉丁数字、不含中文）。
- 样张：极粗壮饱满的几何无衬线体，笔画厚重、字形圆润敦实、转角柔和、字腔开阔，整体醒目有力、冲击力强而不失友好亲和。元数据（900 最粗字重）与样张互相印证。
- 登记为 `id=LINESeedSans_He`、label_cn「LINE Seed 无衬线 特粗（Heavy）」，description 点明这是字族里 Heavy 特粗字重并与同族其它字重区分，写明气质与适配品类供 LLM 抉择。`default` 未改。

**验收结果**：
- one-liner 打印十二条字体 id（含 `LINESeedSans_He`）+ `OK`，`resolve_font(override='LINESedSans_He')` 返回该 id ✅
- `.venv/bin/python -m pytest tests/test_font_styles.py tests/test_fonts.py` → 28 passed，既有用例零漂移 ✅
- `core/font_styles.json` 为合法 JSON，含全部十二条登记项 ✅
