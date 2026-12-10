---
id: 36-font-desc-kronaone
title: 登记字体 KronaOne-Regular：解析元数据 + 看样张写 description 注册到 font_styles.json
depends_on: ["35-font-desc-font-2"]
max_retries: 3
---

## 背景 / 目标
承接 plan 35，处理 `assets/fonts/KronaOne-Regular.ttf`（同目录附带样张 `assets/fonts/KronaOne-Regular.png`）。该文件名本就语义化，font_id 保持 `KronaOne-Regular` 不改名，只需解析、看样张写 `description`、登记到 `core/font_styles.json`。本 plan 依赖 plan 35 已完成（同改 `core/font_styles.json`，链式串行避免追加冲突）。

## 具体改动点
- [1] 解析字体 `assets/fonts/KronaOne-Regular.ttf` 的元数据：用 `fontTools` 读 name table（nameID 1/2/4/6）、`OS/2` PANOSE 判断风格大类与字重、`cmap` 确认字符集（拉丁 / 是否含中文）。关键信息记录进本 plan 执行摘要。（Krona One 为 Google Fonts 的粗壮无衬线展示体，可印证解析结果。）
- [2] 看样张 `assets/fonts/KronaOne-Regular.png`（用 Read 工具直接读）判断字形气质：笔画粗细、字宽、是否适合做标题 / 展示用、整体情绪（厚重 / 现代 / 复古 / 工业 等）、适合的电商品类与主题场景。元数据与样张互相印证，样张为准。
- [3] font_id 保持 `KronaOne-Regular`（已语义化，不改名、不动文件）。在 `core/font_styles.json` 的 `fonts` 数组追加一项 `{"id": "KronaOne-Regular", "label_cn": "<中文名>", "description": "<气质/适用场景描述>"}`。保持 JSON 合法（保留 plan 34/35 已追加的条目，正确处理逗号）。不改 `default`。
- [4] 自检（验收命令）：`.venv/bin/python -c "from core.fonts import list_fonts, valid_font_ids, resolve_font; ids=valid_font_ids(); print(ids); assert 'KronaOne-Regular' in ids; assert any(f['id']=='KronaOne-Regular' for f in list_fonts()); assert resolve_font(override='KronaOne-Regular')=='KronaOne-Regular'; print('OK')"`。

## 验收标准
- `core/font_styles.json` 为合法 JSON，含 plan 34/35 + 本 plan 三条登记项，本项 `id` 为 `KronaOne-Regular`。
- `.venv/bin/python -c "from core.fonts import valid_font_ids, resolve_font; print(valid_font_ids()); print(resolve_font(override='KronaOne-Regular'))"` 列表含 `KronaOne-Regular` 且 `resolve_font` 返回该 id。
- `.venv/bin/python -m pytest tests/test_font_styles.py tests/test_fonts.py` 全绿。

## 执行摘要
plan 36 已完整实现并通过全部验收。

## 执行摘要

承接 plan 34/35，登记第三个字体 `KronaOne-Regular`，与前两个同构地解析、看样张、登记。文件名本就语义化，故不改名、不动文件。

**改了哪些文件**：编辑 `core/font_styles.json`（追加一条登记项）、回写 `plans/36-font-desc-kronaone.md` 执行摘要。

**关键信息**：
- 元数据：family `Krona One`、`usWeightClass=400`、`usWidthClass=5`、PANOSE `[2,1,6,...]`（无衬线大类）、411 码点、CJK 计数 0（纯拉丁+数字+基础标点，不含中文）。
- 样张：粗厚均匀的几何无衬线展示体，笔画饱满、字宽中等偏宽、字形方正现代、转角硬朗，整体厚重醒目。

**验收结果**：
- 自检 one-liner 打印 `['XinYiLogo', 'KeynoteartHans', 'KronaOne-Regular']` + `OK`，`resolve_font(override='KronaOne-Regular')` 返回该 id。
- `pytest tests/test_font_styles.py tests/test_fonts.py` → 28 passed。
