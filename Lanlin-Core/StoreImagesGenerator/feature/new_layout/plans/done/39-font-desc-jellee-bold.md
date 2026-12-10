---
id: 39-font-desc-jellee-bold
title: 登记字体 Jellee-Bold：解析元数据 + 看样张写 description + 注册到 font_styles.json
depends_on: [38-font-desc-alimamaagilevf-thin]
max_retries: 3
---

## 背景 / 目标
字体系统代码链路（描述库 `core/font_styles.json` + 解析层 `resolve_font` + 随机底座 + AI 抉择 + 前端下拉）已由 plan 27~30 全部建好。本 plan 处理用户新放入 `assets/fonts/` 的一个字体：`assets/fonts/Jellee-Bold.otf`（附样张 `assets/fonts/Jellee-Bold.png`）。目标：把它解析清楚、写好给 LLM 抉择用的 `description`、追加登记到 `core/font_styles.json`，使其成为可被「随机 / AI / 前端手动」选中的字体维度。该文件名本身已语义化，`font_id` 直接取文件主名 `Jellee-Bold`，无需改名。

## 具体改动点
- [1] 解析字体 `assets/fonts/Jellee-Bold.otf` 的元数据：用 `fontTools`（`from fontTools.ttLib import TTFont`，缺则 `.venv/bin/pip install fonttools`）读 name table —— nameID 1/2/4/6；读 `OS/2` 表 PANOSE 判断风格大类与字重；查 `cmap` 是否覆盖 U+4E00 区段判断是否含中文。把关键信息记入本 plan 执行摘要。
- [2] 看样张 `assets/fonts/Jellee-Bold.png`（用 Read 工具直接读这张 PNG）判断实际字形气质：笔画粗细、圆润/尖锐/手写感、整体情绪、适合的电商品类与主题场景。元数据与样张互相印证，样张为准。
- [3] 在 `core/font_styles.json` 的 `fonts` 数组追加一项 `{"id": "Jellee-Bold", "label_cn": "<中文名>", "description": "<步骤 1+2 得出的气质/适用场景描述，写给 LLM 抉择用，可中英文>"}`，笔法参照数组里已有条目。`id` 必须与文件主名完全一致。保持 JSON 合法（注意已有 `_note` / `default` 键、数组逗号）。不改 `default`。
- [4] 自检（验收见下）：`.venv/bin/python -c "from core.fonts import list_fonts, valid_font_ids, resolve_font; ids=valid_font_ids(); print(ids); assert 'Jellee-Bold' in ids; assert any(f['id']=='Jellee-Bold' for f in list_fonts()); assert resolve_font(override='Jellee-Bold')=='Jellee-Bold'; print('OK')"`

## 验收标准
- `core/font_styles.json` 为合法 JSON，`fonts` 数组含 `Jellee-Bold` 项，`id` 与文件主名一致。
- `.venv/bin/python -c "from core.fonts import valid_font_ids, resolve_font; print(valid_font_ids()); print(resolve_font(override='Jellee-Bold'))"` 打印列表含该 id，且 `resolve_font(override='Jellee-Bold')` 返回该 id。
- `.venv/bin/python -m pytest tests/test_font_styles.py tests/test_fonts.py` 全绿（既有用例零漂移）。

## 执行摘要
## 执行摘要

承接 plan 34~38 的字体登记系列，处理用户放入 `assets/fonts/` 的第六个字体 `Jellee-Bold.otf`，与前几个同构地解析元数据、看样张、登记到 `core/font_styles.json`。

**改了哪些文件**：`core/font_styles.json`（追加一条登记项）、`plans/39-font-desc-jellee-bold.md`（回写执行摘要）。文件名已语义化，不改名、不动字体文件。

**关键信息**：
- 元数据：家族名 `Jellee` / Bold，字重 700、字宽中等，PANOSE 超粗笔重，205 码点纯拉丁数字、CJK=0（不含中文）。
- 样张：粗壮饱满的圆体展示字，笔画厚重、终端转角全圆头收口，字形敦实可爱、亲和友好。登记为 label_cn「Jellee 圆体粗体」，description 写明气质与适配品类（母婴儿童、零食甜品、宠物用品、文创玩具等）供 LLM 抉择。

**验收结果**：
- one-liner 打印六条字体 id + `OK`，`resolve_font(override='Jellee-Bold')` 返回该 id。
- `pytest tests/test_font_styles.py tests/test_fonts.py` → 28 passed，既有用例零漂移。
- JSON 合法，含全部六条登记项。
