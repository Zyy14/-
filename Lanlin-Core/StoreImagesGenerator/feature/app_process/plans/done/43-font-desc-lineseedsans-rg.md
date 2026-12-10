---
id: 43-font-desc-lineseedsans-rg
title: 登记字体 LINESeedSans_Rg：解析元数据 + 看样张写 description + 注册到 font_styles.json
depends_on: [42-font-desc-lineseedsans-th]
max_retries: 3
---

## 背景 / 目标
字体系统代码链路（描述库 `core/font_styles.json` + 解析层 `resolve_font` + 随机底座 + AI 抉择 + 前端下拉）已由 plan 27~30 全部建好。本 plan 处理用户新放入 `assets/fonts/` 的一个字体：`assets/fonts/LINESeedSans_Rg.otf`（附样张 `assets/fonts/LINESeedSans_Rg.png`）。目标：把它解析清楚、写好给 LLM 抉择用的 `description`、追加登记到 `core/font_styles.json`。`font_id` 直接取文件主名 `LINESeedSans_Rg`，无需改名。本字体属 LINE Seed Sans 字族（5 个字重），写描述时点明这是 **Regular 常规字重**，与同族其它字重区分。

## 具体改动点
- [1] 解析字体 `assets/fonts/LINESeedSans_Rg.otf` 的元数据：用 `fontTools` 读 name table（nameID 1/2/4/6）、`OS/2` 表 PANOSE 与 usWeightClass 确认字重档、`cmap` 是否含 U+4E00 区段。把关键信息记入本 plan 执行摘要。
- [2] 看样张 `assets/fonts/LINESeedSans_Rg.png`（用 Read 工具直接读 PNG）判断字形气质：笔画粗细（Regular 常规）、圆润/尖锐感、整体情绪、适合的电商品类与主题场景。样张为准。
- [3] 在 `core/font_styles.json` 的 `fonts` 数组追加 `{"id": "LINESeedSans_Rg", "label_cn": "<中文名，含字重>", "description": "<气质/适用场景，点明 Regular 常规字重>"}`，笔法参照已有条目。`id` 与文件主名一致。JSON 合法，不改 `default`。
- [4] 自检（验收见下）：`.venv/bin/python -c "from core.fonts import list_fonts, valid_font_ids, resolve_font; ids=valid_font_ids(); print(ids); assert 'LINESeedSans_Rg' in ids; assert any(f['id']=='LINESeedSans_Rg' for f in list_fonts()); assert resolve_font(override='LINESeedSans_Rg')=='LINESeedSans_Rg'; print('OK')"`

## 验收标准
- `core/font_styles.json` 为合法 JSON，`fonts` 数组含 `LINESeedSans_Rg` 项，`id` 与文件主名一致。
- `.venv/bin/python -c "from core.fonts import valid_font_ids, resolve_font; print(valid_font_ids()); print(resolve_font(override='LINESeedSans_Rg'))"` 打印列表含该 id，且返回该 id。
- `.venv/bin/python -m pytest tests/test_font_styles.py tests/test_fonts.py` 全绿（既有用例零漂移）。

## 执行摘要
plan 43 を完了しました。

## 執行摘要

plan 34~42 の字体登记系列を承接し、用户が `assets/fonts/` に置いた第十番目の字体 `LINESeedSans_Rg.otf`（LINE Seed Sans 字族の Regular 常规字重）を、前回までと同构で解析・样張確認・登记しました。

**改了哪些文件**：
- `core/font_styles.json` — `fonts` 配列に `LINESeedSans_Rg` 一項追加
- `plans/43-font-desc-lineseedsans-rg.md` — 執行摘要を回写

**関键信息**：
- 元数据（fontTools）：家族名 `LINE Seed Sans` / Regular、PostScript `LINESeedSans-Regular`、usWeightClass=400（常规标准字重）、usWidthClass=5、PANOSE `[2,11,5,...]`（无衬线）、cmap 163 码点・CJK=0（纯拉丁数字、不含中文）。
- 様張：笔画均匀适中の几何人文无衬线体。Thin 極細版より明显厚実、标准本文字重档。圆润现代・字腔开阔・转角柔和、清爽友好亲和。元数据と様張が互相印证。
- 登记 `id=LINESedSans_Rg`、label_cn「LINE Seed 无衬线 常规（Regular）」、description は Regular 常规字重であることを明示し、同族の Th/Bd/He/XBd 其它字重との区分も記載。`default` は未変更。

**验收结果**：
- 自検 one-liner：十条 font id（`LINESeedSans_Rg` 含む）+ `OK` を打印、`resolve_font(override='LINESeedSans_Rg')` が該 id を返却 ✅
- `.venv/bin/python -m pytest tests/test_font_styles.py tests/test_fonts.py` → **28 passed**（既存ケース零漂移）✅
- `core/font_styles.json` は合法 JSON、十条全ての登记项を含み、`id` がファイル主名と一致 ✅
