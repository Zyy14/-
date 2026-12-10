---
id: 38-font-desc-alimamaagilevf-thin
title: 登记字体 AlimamaAgileVF-Thin：解析元数据 + 看样张写 description + 注册到 font_styles.json
depends_on: []
max_retries: 3
---

## 背景 / 目标
字体系统代码链路（描述库 `core/font_styles.json` + 解析层 `resolve_font` + 随机底座 + AI 抉择 + 前端下拉）已由 plan 27~30 全部建好，`core/font_styles.json` 目前已登记 `XinYiLogo` / `KeynoteartHans` / `KronaOne-Regular` / `Pilowlava-Regular` 四个字体。本 plan 处理用户新放入 `assets/fonts/` 的一个字体：`assets/fonts/AlimamaAgileVF-Thin.ttf`（附样张 `assets/fonts/AlimamaAgileVF-Thin.png`）。目标：把它解析清楚、写好给 LLM 抉择用的 `description`、追加登记到 `core/font_styles.json`，使其成为可被「随机 / AI / 前端手动」选中的字体维度。该文件名本身已语义化，`font_id` 直接取文件主名 `AlimamaAgileVF-Thin`，无需改名。

## 具体改动点
- [1] 解析字体 `assets/fonts/AlimamaAgileVF-Thin.ttf` 的元数据：用 `fontTools`（`from fontTools.ttLib import TTFont`，缺则 `.venv/bin/pip install fonttools`）读 name table —— nameID 1（家族名）、2（子家族/字重）、4（全名）、6（PostScript 名）；读 `OS/2` 表 PANOSE 判断风格大类（衬线/无衬线/手写/装饰）与字重；查 `cmap` 是否覆盖 U+4E00 区段判断是否含中文。把关键信息记入本 plan 执行摘要。
- [2] 看样张 `assets/fonts/AlimamaAgileVF-Thin.png`（用 Read 工具直接读这张 PNG）判断实际字形气质：笔画粗细（注意这是 Thin 细字重）、圆润/尖锐/手写感、整体情绪、适合的电商品类与主题场景。元数据（步骤 1）与样张（步骤 2）互相印证，样张为准。
- [3] 在 `core/font_styles.json` 的 `fonts` 数组追加一项 `{"id": "AlimamaAgileVF-Thin", "label_cn": "<中文名>", "description": "<步骤 1+2 得出的气质/适用场景描述，写给 LLM 抉择用，可中英文>"}`，笔法参照数组里已有条目（含风格/笔画/字符集/适配品类/情绪关键词）。`id` 必须与文件主名完全一致。保持 JSON 合法（注意已有 `_note` / `default` 键、数组逗号）。不改 `default`。
- [4] 自检（验收见下）：`.venv/bin/python -c "from core.fonts import list_fonts, valid_font_ids, resolve_font; ids=valid_font_ids(); print(ids); assert 'AlimamaAgileVF-Thin' in ids; assert any(f['id']=='AlimamaAgileVF-Thin' for f in list_fonts()); assert resolve_font(override='AlimamaAgileVF-Thin')=='AlimamaAgileVF-Thin'; print('OK')"`

## 验收标准
- `core/font_styles.json` 为合法 JSON，`fonts` 数组含 `AlimamaAgileVF-Thin` 项，`id` 与文件主名一致。
- `.venv/bin/python -c "from core.fonts import valid_font_ids, resolve_font; print(valid_font_ids()); print(resolve_font(override='AlimamaAgileVF-Thin'))"` 打印列表含该 id，且 `resolve_font(override='AlimamaAgileVF-Thin')` 返回该 id。
- `.venv/bin/python -m pytest tests/test_font_styles.py tests/test_fonts.py` 全绿（既有用例零漂移）。

## 执行摘要
执行摘要：承接 plan 34~37 的字体登记系列，处理用户新放入 `assets/fonts/` 的第五个字体 `AlimamaAgileVF-Thin`。

改了哪些文件：`core/font_styles.json`（追加一条登记项）、`plans/38-font-desc-alimamaagilevf-thin.md`（回写执行摘要）。文件名已语义化，不改名、不动字体文件。

关键信息：
- 元数据（fontTools）：家族名 `Alimama Agile VF`、子家族 `Thin`，usWeightClass=400`、PANOSE 无衬线大类，123 码点、CJK=0（纯拉丁+数字）。是变量字体，含 wght/wdth/slnt/SRIF 四轴。
- 样张：纤细均匀的几何无衬线体，圆润现代、字腔开阔、清爽轻盈优雅。登记为 label_cn「阿里妈妈灵动体 细」，description 写明气质与适配品类（美妆/时尚轻奢/简约家居/文艺生活）供 LLM 抉择。

验收结果：one-liner 打印五条字体 id + `OK`，`resolve_font(override='AlimamaAgileVF-Thin')` 返回该 id；`pytest tests/test_font_styles.py tests/test_fonts.py` 28 passed；JSON 合法含全部五条登记项。
