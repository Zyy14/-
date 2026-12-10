---
id: 47-font-desc-montserratalternates-black
title: 登记字体 MontserratAlternates-Black：解析元数据 + 看样张写 description + 注册到 font_styles.json
depends_on: [46-font-desc-lineseedsans-xbd]
max_retries: 3
---

## 背景 / 目标
字体系统代码链路（描述库 `core/font_styles.json` + 解析层 `resolve_font` + 随机底座 + AI 抉择 + 前端下拉）已由 plan 27~30 全部建好。本 plan 处理用户新放入 `assets/fonts/` 的一个字体：`assets/fonts/MontserratAlternates-Black.ttf`（附样张 `assets/fonts/MontserratAlternates-Black.png`）。目标：把它解析清楚、写好给 LLM 抉择用的 `description`、追加登记到 `core/font_styles.json`。该文件名本身已语义化，`font_id` 直接取文件主名 `MontserratAlternates-Black`，无需改名。本字体属 Montserrat Alternates 字族（plan 47~50 共 4 个变体：Black 最粗 / BlackItalic 最粗斜体 / Bold 粗 / BoldItalic 粗斜体），写描述时点明这是该字族里 **Black 最粗、非斜体** 字重，与同族其它变体区分。

## 具体改动点
- [1] 解析字体 `assets/fonts/MontserratAlternates-Black.ttf` 的元数据：用 `fontTools`（`from fontTools.ttLib import TTFont`，缺则 `.venv/bin/pip install fonttools`）读 name table —— nameID 1/2/4/6；读 `OS/2` 表 PANOSE 与 usWeightClass 确认字重档、`fsSelection` 判断是否斜体；查 `cmap` 是否覆盖 U+4E00 区段判断是否含中文。把关键信息记入本 plan 执行摘要。
- [2] 看样张 `assets/fonts/MontserratAlternates-Black.png`（用 Read 工具直接读这张 PNG）判断实际字形气质：笔画粗细（Black 应为最粗、直立不倾斜）、几何圆润感（Montserrat Alternates 的单层 a/g 等替代字形特征）、整体情绪、适合的电商品类与主题场景。元数据与样张互相印证，样张为准。
- [3] 在 `core/font_styles.json` 的 `fonts` 数组追加一项 `{"id": "MontserratAlternates-Black", "label_cn": "<中文名，含字重>", "description": "<步骤 1+2 得出的气质/适用场景描述，点明 Black 最粗、非斜体>"}`，笔法参照数组里已有条目。`id` 必须与文件主名完全一致。保持 JSON 合法。不改 `default`。
- [4] 自检（验收见下）：`.venv/bin/python -c "from core.fonts import list_fonts, valid_font_ids, resolve_font; ids=valid_font_ids(); print(ids); assert 'MontserratAlternates-Black' in ids; assert any(f['id']=='MontserratAlternates-Black' for f in list_fonts()); assert resolve_font(override='MontserratAlternates-Black')=='MontserratAlternates-Black'; print('OK')"`

## 验收标准
- `core/font_styles.json` 为合法 JSON，`fonts` 数组含 `MontserratAlternates-Black` 项，`id` 与文件主名一致。
- `.venv/bin/python -c "from core.fonts import valid_font_ids, resolve_font; print(valid_font_ids()); print(resolve_font(override='MontserratAlternates-Black'))"` 打印列表含该 id，且返回该 id。
- `.venv/bin/python -m pytest tests/test_font_styles.py tests/test_fonts.py` 全绿（既有用例零漂移）。

## 执行摘要
plan 47 已完整实现并通过全部验收。

## 执行摘要

承接 plan 34~46 的字体登记系列，处理 Montserrat Alternates 字族第一款 `MontserratAlternates-Black.ttf`（Black 最粗、非斜体），与前几个同构地解析元数据、看样张、登记。

**改了哪些文件**：`core/font_styles.json`（追加一条登记项）、`plans/47-font-desc-montserratalternates-black.md`（回写执行摘要）。文件名已语义化，`font_id` 直接取主名，不改名、不动字体文件。

**关键信息**：
- 元数据：家族名 `Montserrat Alternates Black`、`usWeightClass=900`（最粗）、`usWidthClass=5`、italic bit 均为 False（直立非斜体）、969 码点纯拉丁无 CJK。
- 样张：极粗壮的几何无衬线体，笔画厚重饱满、字形圆润直立，Montserrat Alternates 单层 a/g 替代字形特征明显，O/Q 接近正圆，整体醒目现代。元数据与样张互相印证。
- 登记 `id=MontserratAlternates-Black`、label_cn「蒙塞拉特圆体 黑（Black）」，description 点明 Black 最粗非斜体并与同族其它三款变体区分。

**验收结果**：
- one-liner 打印十四条字体 id（含 `MontserratAlternates-Black`）+ `OK`，`resolve_font(override=...)` 返回该 id ✅
- `pytest tests/test_font_styles.py tests/test_fonts.py` → 28 passed，零漂移 ✅
- `core/font_styles.json` 合法 JSON，含全部十四条登记项 ✅
