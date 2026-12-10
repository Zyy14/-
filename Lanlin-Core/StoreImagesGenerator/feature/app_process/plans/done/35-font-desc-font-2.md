---
id: 35-font-desc-font-2
title: 登记字体 font_2：解析元数据 + 看样张写 description + 规整 font_id 注册到 font_styles.json
depends_on: ["34-font-desc-font-1"]
max_retries: 3
---

## 背景 / 目标
承接 plan 34，处理用户放进 `assets/fonts/` 的第二个字体：`assets/fonts/font_2.otf`（同目录附带样张 `assets/fonts/font_2.png`，字体文件约 10MB，疑似含大字符集 / 中文）。目标与 plan 34 同构：解析清楚、起语义化 font_id、写好给 LLM 抉择用的 `description`，追加登记到 `core/font_styles.json`。`font_2` 占位名无语义，需依字体真实家族名改名。本 plan 依赖 plan 34 已完成（同改 `core/font_styles.json`，链式串行避免追加冲突）。

## 具体改动点
- [1] 解析字体 `assets/fonts/font_2.otf` 的元数据：用 `fontTools`（`from fontTools.ttLib import TTFont`）读 name table —— nameID 1（家族名）、nameID 2（子家族 / 字重）、nameID 4（全名）、nameID 6（PostScript 名）；读 `OS/2` PANOSE 判断风格大类与字重；查 `cmap` 是否覆盖 CJK（U+4E00 区段）确认是否中文字体（10MB OTF 很可能是中文字库）。关键信息记录进本 plan 执行摘要。
- [2] 看样张 `assets/fonts/font_2.png`（用 Read 工具直接读）判断字形气质：笔画粗细、衬线 / 无衬线 / 手写 / 书法、整体情绪、适合的电商品类与主题场景；若为中文字体，重点描述其中文气质（如黑体 / 宋体 / 楷体 / 手写 / 艺术体）。元数据与样张互相印证，样张为准。
- [3] 依字体真实家族名规整出语义化 font_id（纯英文 / 数字、无空格、CamelCase 或连字符、去冗余后缀；若家族名是中文，用其拼音或对应英文名）。把 `assets/fonts/font_2.otf` 与样张 `assets/fonts/font_2.png` 同步重命名为 `<新id>.otf` / `<新id>.png`（`git mv` 优先；png 为未跟踪文件用普通 `mv`）。改名后两文件主名一致、扩展名不变。
- [4] 在 `core/font_styles.json` 的 `fonts` 数组追加一项 `{"id": "<新id>", "label_cn": "<中文名>", "description": "<气质/适用场景描述>"}`。`id` 必须与改名后的文件主名完全一致。保持 JSON 合法（保留 plan 34 已追加的条目，正确处理数组逗号）。不改 `default`。
- [5] 自检（验收命令）：`.venv/bin/python -c "from core.fonts import list_fonts, valid_font_ids, resolve_font; ids=valid_font_ids(); print(ids); assert '<新id>' in ids; assert any(f['id']=='<新id>' for f in list_fonts()); assert resolve_font(override='<新id>')=='<新id>'; print('OK')"`。

## 验收标准
- `assets/fonts/` 下不再有 `font_2.otf` / `font_2.png`，取而代之的是语义化命名的 `<新id>.otf` / `<新id>.png`，两者主名一致。
- `core/font_styles.json` 为合法 JSON，含 plan 34 + 本 plan 两条登记项，本项 `id` 与改名后文件主名一致。
- `.venv/bin/python -c "from core.fonts import valid_font_ids, resolve_font; print(valid_font_ids()); print(resolve_font(override='<新id>'))"` 列表含新 id 且 `resolve_font` 返回该 id。
- `.venv/bin/python -m pytest tests/test_font_styles.py tests/test_fonts.py` 全绿。

## 执行摘要
全部步骤完成并验收通过。

## 执行摘要

承接 plan 34，处理用户放进 `assets/fonts/` 的第二个字体 `font_2.otf`，与 plan 34 同构地解析、起名、登记。

**做了什么**

- **解析元数据**（fontTools 读 name/OS2/cmap）：家族名 `Source-KeynoteartHans`，子家族 `Regular`，PostScript 名 `Source-KeynoteartHans-Regular`；`usWeightClass=900`（黑体级超粗）、`usWidthClass=1`；cmap 共 30757 码点，其中 CJK（U+4E00–9FFF）20945 个 —— 确认是**简体中文字库**。
- **看样张 `font_2.png`：向右倾斜的粗黑体，无衬线、笔画厚重方正、字形动感张扬，兼含拉丁/数字。元数据与样张互相印证（900 字重 = 视觉超粗黑体）。
- **规整 font_id**：依家族名定为 `KeynoteartHans`（CamelCase、去 `Source-` 前缀），`git mv`/`mv` 把 `.otf`/`.png` 同步改名为 `KeynoteartHans.otf` / `KeynoteartHans.png`，主名一致。
- **登记** `core/font_styles.json`：在 `fonts` 数组追加 `KeynoteartHans` 一项，label_cn 用基于字形的描述性中文名「斜体粗黑体」（避免编造无法核实的商品名），description 写明「超粗斜体黑体、动感冲击力、适配运动/电商促销/潮流大标题」等供 LLM 抉择。保留 plan 34 的 `XinYiLogo` 条目，`default` 未改。

**改了哪些文件**：`git mv` 两个字体文件、编辑 `core/font_styles.json`、回写本 plan 执行摘要（venv 已在 plan 34 装好 fontTools）。

**验收结果**

- 自检 one-liner：打印 `['XinYiLogo', 'KeynoteartHans']` 与 `OK`，`resolve_font(override='KeynoteartHans')` 返回该 id。
- `pytest tests/test_font_styles.py tests/test_fonts.py` → **28 passed**。
- `assets/fonts/` 下已无 `font_2.*`，取而代之 `KeynoteartHans.otf` / `.png` 主名一致；`core/font_styles.json` 为合法 JSON、含两条登记项。
