---
id: 50-font-desc-montserratalternates-bolditalic
title: 登记字体 MontserratAlternates-BoldItalic：解析元数据 + 看样张写 description + 注册到 font_styles.json
depends_on: [49-font-desc-montserratalternates-bold]
max_retries: 3
---

## 背景 / 目标
字体系统代码链路（描述库 `core/font_styles.json` + 解析层 `resolve_font` + 随机底座 + AI 抉择 + 前端下拉）已由 plan 27~30 全部建好。本 plan 处理用户新放入 `assets/fonts/` 的一个字体：`assets/fonts/MontserratAlternates-BoldItalic.ttf`（附样张 `assets/fonts/MontserratAlternates-BoldItalic.png`）。目标：把它解析清楚、写好给 LLM 抉择用的 `description`、追加登记到 `core/font_styles.json`。该文件名本身已语义化，`font_id` 直接取文件主名 `MontserratAlternates-BoldItalic`，无需改名。本字体属 Montserrat Alternates 字族（plan 47~50 共 4 个变体：Black 最粗 / BlackItalic 最粗斜体 / Bold 粗 / BoldItalic 粗斜体），写描述时点明这是该字族里 **BoldItalic 粗体斜体** 变体，比 BlackItalic 略轻、带右倾斜体，与同族其它变体区分。

## 具体改动点
- [1] 解析字体 `assets/fonts/MontserratAlternates-BoldItalic.ttf` 的元数据：用 `fontTools`（`from fontTools.ttLib import TTFont`，缺则 `.venv/bin/pip install fonttools`）读 name table —— nameID 1/2/4/6；读 `OS/2` 表 PANOSE 与 usWeightClass 确认字重档、italicAngle 确认斜体；查 `cmap` 是否覆盖 U+4E00 区段判断是否含中文。把关键信息记入本 plan 执行摘要。
- [2] 看样张 `assets/fonts/MontserratAlternates-BoldItalic.png`（用 Read 工具直接读这张 PNG）判断实际字形气质：笔画粗细（Bold 粗但比 Black 轻）、右倾斜体动感、几何圆润感与替代字形特征、整体情绪、适合的电商品类与主题场景。元数据与样张互相印证，样张为准。
- [3] 在 `core/font_styles.json` 的 `fonts` 数组追加一项 `{"id": "MontserratAlternates-BoldItalic", "label_cn": "<中文名，含字重+斜体>", "description": "<步骤 1+2 得出的气质/适用场景描述，点明 BoldItalic 粗体斜体、比 BlackItalic 略轻>"}`，笔法参照数组里已有条目。`id` 必须与文件主名完全一致。保持 JSON 合法。不改 `default`。
- [4] 自检（验收见下）：`.venv/bin/python -c "from core.fonts import list_fonts, valid_font_ids, resolve_font; ids=valid_font_ids(); print(ids); assert 'MontserratAlternates-BoldItalic' in ids; assert any(f['id']=='MontserratAlternates-BoldItalic' for f in list_fonts()); assert resolve_font(override='MontserratAlternates-BoldItalic')=='MontserratAlternates-BoldItalic'; print('OK')"`

## 验收标准
- `core/font_styles.json` 为合法 JSON，`fonts` 数组含 `MontserratAlternates-BoldItalic` 项，`id` 与文件主名一致。
- `.venv/bin/python -c "from core.fonts import valid_font_ids, resolve_font; print(valid_font_ids()); print(resolve_font(override='MontserratAlternates-BoldItalic'))"` 打印列表含该 id，且返回该 id。
- `.venv/bin/python -m pytest tests/test_font_styles.py tests/test_fonts.py` 全绿（既有用例零漂移）。

## 执行摘要
plan 50 已完整实现并通过全部验收。

## 执行摘要

承接 plan 47~49 的 Montserrat Alternates 字族登记，处理该字族第四款（最后一款）`MontseratAlternates-BoldItalic.ttf`（BoldItalic 粗体斜体），与前几个同构地解析元数据、看样张、登记。

**改了哪些文件**：`core/font_styles.json`（追加一条登记项）、`plans/50-font-desc-montserratalternates-bolditalic.md`（回写执行摘要）。文件名已语义化，`font_id` 直接取主名，不改名、不动字体文件。

**关键信息**：
- 元数据：family `Montserrat Alternates` / `Bold Italic`、usWeightClass=700（比 Black 900 轻一档）、italicAngle=-11.3°（右倾斜体）、macStyle=3（粗体+斜体位）、967 码点纯拉丁无 CJK。
- 样张：粗壮的几何无衬线斜体，明显右倾带动感，笔画饱满但比 Black 略轻，O/Q 近正圆、单层 a/g 替代字形特征明显，整体动感现代、活力时尚。元数据与样张互相印证。
- 登记 label_cn「蒙特塞拉特替代体 粗斜体（Bold Italic）」，description 点明 BoldItalic 粗体斜体、比 BlackItalic 略轻、带右倾动感，并与同族其它三款变体区分。

**验收结果**：
- one-liner 打印十七条字体 id（含 `MontserratAlternates-BoldItalic`）+ `OK`，`resolve_font(override=...)` 返回该 id ✅
- `pytest tests/test_font_styles.py tests/test_fonts.py` → 28 passed，零漂移 ✅
- JSON 合法，含全部十七条登记项 ✅
