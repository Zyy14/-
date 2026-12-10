---
id: 51-font-desc-racingsansone
title: 登记字体 RacingSansOne-Regular：解析元数据 + 看样张写 description + 注册到 font_styles.json
depends_on: [50-font-desc-montserratalternates-bolditalic]
max_retries: 3
---

## 背景 / 目标
字体系统代码链路（描述库 `core/font_styles.json` + 解析层 `resolve_font` + 随机底座 + AI 抉择 + 前端下拉）已由 plan 27~30 全部建好。本 plan 处理用户新放入 `assets/fonts/` 的一个字体：`assets/fonts/RacingSansOne-Regular.ttf`（附样张 `assets/fonts/RacingSansOne-Regular.png`）。目标：把它解析清楚、写好给 LLM 抉择用的 `description`、追加登记到 `core/font_styles.json`。该文件名本身已语义化，`font_id` 直接取文件主名 `RacingSansOne-Regular`，无需改名。

## 具体改动点
- [1] 解析字体 `assets/fonts/RacingSansOne-Regular.ttf` 的元数据：用 `fontTools`（`from fontTools.ttLib import TTFont`，缺则 `.venv/bin/pip install fonttools`）读 name table —— nameID 1/2/4/6；读 `OS/2` 表 PANOSE 与 usWeightClass 确认字重档、italicAngle 确认是否斜体；查 `cmap` 是否覆盖 U+4E00 区段判断是否含中文。把关键信息记入本 plan 执行摘要。
- [2] 看样张 `assets/fonts/RacingSansOne-Regular.png`（用 Read 工具直接读这张 PNG）判断实际字形气质：笔画粗细、是否带速度感/倾斜/工业风、整体情绪、适合的电商品类与主题场景。元数据与样张互相印证，样张为准。
- [3] 在 `core/font_styles.json` 的 `fonts` 数组追加一项 `{"id": "RacingSansOne-Regular", "label_cn": "<中文名>", "description": "<步骤 1+2 得出的气质/适用场景描述，写给 LLM 抉择用>"}`，笔法参照数组里已有条目。`id` 必须与文件主名完全一致。保持 JSON 合法。不改 `default`。
- [4] 自检（验收见下）：`.venv/bin/python -c "from core.fonts import list_fonts, valid_font_ids, resolve_font; ids=valid_font_ids(); print(ids); assert 'RacingSansOne-Regular' in ids; assert any(f['id']=='RacingSansOne-Regular' for f in list_fonts()); assert resolve_font(override='RacingSansOne-Regular')=='RacingSansOne-Regular'; print('OK')"`

## 验收标准
- `core/font_styles.json` 为合法 JSON，`fonts` 数组含 `RacingSansOne-Regular` 项，`id` 与文件主名一致。
- `.venv/bin/python -c "from core.fonts import valid_font_ids, resolve_font; print(valid_font_ids()); print(resolve_font(override='RacingSansOne-Regular'))"` 打印列表含该 id，且返回该 id。
- `.venv/bin/python -m pytest tests/test_font_styles.py tests/test_fonts.py` 全绿（既有用例零漂移）。

## 执行摘要
plan 51 全部步骤完成，验收通过。

执行摘要：承接字体登记系列，处理 `assets/fonts/RacingSansOne-Regular.ttf`。用 fontTools 解析元数据（family `Racing Sans One`、字重 400、441 码点纯拉丁无 CJK），看样张确认为粗壮右倾、带强烈速度斜切的赛车/竞速展示体。在 `core/font_styles.json` 追加一条登记项（label_cn「竞速斜体展示」+ 速度感/工业力量气质 description），不改名、不动 default。改动 `core/font_styles.json` + 回写 plan 执行摘要两个文件。

验收结果：
- one-liner 打印含 `RacingSansOne-Regular` 的 18 条字体 id 列表 + `OK`，`resolve_font(override='RacingSansOne-Regular')` 返回该 id ✅
- `pytest tests/test_font_styles.py tests/test_fonts.py` → 28 passed，零漂移 ✅
- `core/font_styles.json` 合法 JSON，含全部登记项 ✅
