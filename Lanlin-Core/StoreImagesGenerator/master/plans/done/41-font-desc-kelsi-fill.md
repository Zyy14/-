---
id: 41-font-desc-kelsi-fill
title: 登记字体 Kelsi-fill：解析元数据 + 看样张写 description + 注册到 font_styles.json
depends_on: [40-font-desc-kelsi-regular]
max_retries: 3
---

## 背景 / 目标
字体系统代码链路（描述库 `core/font_styles.json` + 解析层 `resolve_font` + 随机底座 + AI 抉择 + 前端下拉）已由 plan 27~30 全部建好。本 plan 处理用户新放入 `assets/fonts/` 的一个字体：`assets/fonts/Kelsi-fill.otf`（附样张 `assets/fonts/Kelsi-fill.png`）。目标：把它解析清楚、写好给 LLM 抉择用的 `description`、追加登记到 `core/font_styles.json`。该文件名本身已语义化，`font_id` 直接取文件主名 `Kelsi-fill`，无需改名。注意同字族另有 `Kelsi-Regular`（plan 40 处理），写描述时点明二者区别（填充 fill 变体 vs 常规）。

## 具体改动点
- [1] 解析字体 `assets/fonts/Kelsi-fill.otf` 的元数据：用 `fontTools`（`from fontTools.ttLib import TTFont`，缺则 `.venv/bin/pip install fonttools`）读 name table —— nameID 1/2/4/6；读 `OS/2` 表 PANOSE 判断风格大类与字重；查 `cmap` 是否覆盖 U+4E00 区段判断是否含中文。把关键信息记入本 plan 执行摘要。
- [2] 看样张 `assets/fonts/Kelsi-fill.png`（用 Read 工具直接读这张 PNG）判断实际字形气质：笔画粗细、圆润/尖锐/手写感、是否为填充/实心字效、整体情绪、适合的电商品类与主题场景。元数据与样张互相印证，样张为准。
- [3] 在 `core/font_styles.json` 的 `fonts` 数组追加一项 `{"id": "Kelsi-fill", "label_cn": "<中文名>", "description": "<步骤 1+2 得出的气质/适用场景描述，写给 LLM 抉择用，可中英文>"}`，笔法参照数组里已有条目，并与 `Kelsi-Regular` 做区分。`id` 必须与文件主名完全一致。保持 JSON 合法。不改 `default`。
- [4] 自检（验收见下）：`.venv/bin/python -c "from core.fonts import list_fonts, valid_font_ids, resolve_font; ids=valid_font_ids(); print(ids); assert 'Kelsi-fill' in ids; assert any(f['id']=='Kelsi-fill' for f in list_fonts()); assert resolve_font(override='Kelsi-fill')=='Kelsi-fill'; print('OK')"`

## 验收标准
- `core/font_styles.json` 为合法 JSON，`fonts` 数组含 `Kelsi-fill` 项，`id` 与文件主名一致。
- `.venv/bin/python -c "from core.fonts import valid_font_ids, resolve_font; print(valid_font_ids()); print(resolve_font(override='Kelsi-fill'))"` 打印列表含该 id，且返回该 id。
- `.venv/bin/python -m pytest tests/test_font_styles.py tests/test_fonts.py` 全绿（既有用例零漂移）。

## 执行摘要
全部步骤完成，验收通过。

执行摘要：登记第八个字体 `Kelsi-fill`，与 plan 34~40 同构。元数据确认家族名 `Kelsi`、字重 400、56 码点纯拉丁无 CJK；样张确认是与 `Kelsi-Regular` 同字族的实心填充变体（字形圆滚膨胀、笔画厚重，字心实心填充而非描边中空）。在 `core/font_styles.json` 追加第八条登记项（label_cn「气泡涂鸦实心体」+ 与 Kelsi-Regular 描边版做区分的 description），不改名、不动 default。改动 `core/font_styles.json` + 回写 plan 执行摘要两个文件。

验收：one-liner 打印八条字体 id + `OK`，`resolve_font(override='Kelsi-fill')` 返回该 id；`pytest tests/test_font_styles.py tests/test_fonts.py` 28 passed；JSON 合法含全部八条登记项。
