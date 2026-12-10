---
id: 44-font-desc-lineseedsans-bd
title: 登记字体 LINESeedSans_Bd：解析元数据 + 看样张写 description + 注册到 font_styles.json
depends_on: [43-font-desc-lineseedsans-rg]
max_retries: 3
---

## 背景 / 目标
字体系统代码链路（描述库 `core/font_styles.json` + 解析层 `resolve_font` + 随机底座 + AI 抉择 + 前端下拉）已由 plan 27~30 全部建好。本 plan 处理 `assets/fonts/LINESeedSans_Bd.otf`（附样张 `assets/fonts/LINESeedSans_Bd.png`）。目标：解析清楚、写好 LLM 抉择用 `description`、追加登记到 `core/font_styles.json`。`font_id` 直接取文件主名 `LINESeedSans_Bd`，无需改名。本字体属 LINE Seed Sans 字族（5 个字重），写描述时点明这是 **Bold 粗字重**，与同族其它字重区分。

## 具体改动点
- [1] 解析字体 `assets/fonts/LINESeedSans_Bd.otf` 元数据：`fontTools` 读 name table（nameID 1/2/4/6）、`OS/2` PANOSE 与 usWeightClass 确认字重档、`cmap` 是否含 U+4E00。关键信息记入执行摘要。
- [2] 看样张 `assets/fonts/LINESeedSans_Bd.png`（Read 直接读 PNG）判断字形气质：笔画粗细（Bold 粗）、圆润/尖锐感、整体情绪、适配品类与场景。样张为准。
- [3] 在 `core/font_styles.json` 的 `fonts` 数组追加 `{"id": "LINESeedSans_Bd", "label_cn": "<中文名，含字重>", "description": "<气质/适用场景，点明 Bold 粗字重>"}`，笔法参照已有条目。`id` 与文件主名一致。JSON 合法，不改 `default`。
- [4] 自检（验收见下）：`.venv/bin/python -c "from core.fonts import list_fonts, valid_font_ids, resolve_font; ids=valid_font_ids(); print(ids); assert 'LINESeedSans_Bd' in ids; assert any(f['id']=='LINESeedSans_Bd' for f in list_fonts()); assert resolve_font(override='LINESeedSans_Bd')=='LINESeedSans_Bd'; print('OK')"`

## 验收标准
- `core/font_styles.json` 为合法 JSON，`fonts` 数组含 `LINESeedSans_Bd` 项，`id` 与文件主名一致。
- `.venv/bin/python -c "from core.fonts import valid_font_ids, resolve_font; print(valid_font_ids()); print(resolve_font(override='LINESeedSans_Bd'))"` 打印列表含该 id，且返回该 id。
- `.venv/bin/python -m pytest tests/test_font_styles.py tests/test_fonts.py` 全绿（既有用例零漂移）。

## 执行摘要
已完成 plan 44 的全部「具体改动点」并通过全部验收标准。

执行摘要：承接 plan 34~43 的字体登记系列，处理 `assets/fonts/LINESeedSans_Bd.otf`（LINE Seed Sans 字族 Bold 粗字重），与前几个同构地解析元数据、看样张、登记。元数据确认家族名 `LINE Seed Sans` / Bold、usWeightClass=700、PANOSE 无衬线、163 码点纯拉丁无 CJK；样张确认是笔画粗壮饱满的几何人文无衬线体（比 Rg 常规版明显厚重、圆润现代、稳重醒目）。在 `core/font_styles.json` 追加第十一条登记项（label_cn「LINE Seed 无衬线 粗体（Bold）」+ 点明 Bold 粗字重并与同族其它字重区分的 description），不改名、不动 default。改动 `core/font_styles.json` + 回写 plan 执行摘要两个文件。

验收结果：
- one-liner 打印十一条字体 id（含 `LINESeedSans_Bd`）+ `OK`，`resolve_font(override='LINESeedSans_Bd')` 返回该 id ✅
- `.venv/bin/python -m pytest tests/test_font_styles.py tests/test_fonts.py` → 28 passed，既有用例零漂移 ✅
- `core/font_styles.json` 为合法 JSON，含全部十一条登记项 ✅
