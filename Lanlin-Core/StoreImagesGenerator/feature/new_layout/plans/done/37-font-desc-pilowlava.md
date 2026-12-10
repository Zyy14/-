---
id: 37-font-desc-pilowlava
title: 登记字体 Pilowlava-Regular：解析元数据 + 看样张写 description 注册到 font_styles.json
depends_on: ["36-font-desc-kronaone"]
max_retries: 3
---

## 背景 / 目标
承接 plan 36，处理最后一个字体 `assets/fonts/Pilowlava-Regular.otf`（同目录附带样张 `assets/fonts/Pilowlava-Regular.png`）。该文件名本就语义化，font_id 保持 `Pilowlava-Regular` 不改名，只需解析、看样张写 `description`、登记到 `core/font_styles.json`。本 plan 依赖 plan 36 已完成（同改 `core/font_styles.json`，链式串行避免追加冲突），是字体登记系列的收尾。

## 具体改动点
- [1] 解析字体 `assets/fonts/Pilowlava-Regular.otf` 的元数据：用 `fontTools` 读 name table（nameID 1/2/4/6）、`OS/2` PANOSE 判断风格大类与字重、`cmap` 确认字符集（拉丁 / 是否含中文）。关键信息记录进本 plan 执行摘要。（Pilowlava 为 Velvetyne 出品的实验性流体 / 熔岩感装饰展示体，可印证解析结果。）
- [2] 看样张 `assets/fonts/Pilowlava-Regular.png`（用 Read 工具直接读）判断字形气质：笔画形态（流动 / 扭曲 / 不规则）、是否适合做标题 / 装饰用、整体情绪（前卫 / 叛逆 / 潮流 / 艺术 等）、适合的电商品类与主题场景。元数据与样张互相印证，样张为准。
- [3] font_id 保持 `Pilowlava-Regular`（已语义化，不改名、不动文件）。在 `core/font_styles.json` 的 `fonts` 数组追加一项 `{"id": "Pilowlava-Regular", "label_cn": "<中文名>", "description": "<气质/适用场景描述>"}`。保持 JSON 合法（保留 plan 34/35/36 已追加的条目，正确处理逗号）。不改 `default`。
- [4] 自检（验收命令）：`.venv/bin/python -c "from core.fonts import list_fonts, valid_font_ids, resolve_font; ids=valid_font_ids(); print(ids); assert 'Pilowlava-Regular' in ids; assert any(f['id']=='Pilowlava-Regular' for f in list_fonts()); assert resolve_font(override='Pilowlava-Regular')=='Pilowlava-Regular'; print('OK')"`。

## 验收标准
- `core/font_styles.json` 为合法 JSON，含全部四条登记项（plan 34/35/36 + 本 plan），本项 `id` 为 `Pilowlava-Regular`。
- `.venv/bin/python -c "from core.fonts import valid_font_ids, resolve_font; print(valid_font_ids()); print(resolve_font(override='Pilowlava-Regular'))"` 列表含 `Pilowlava-Regular` 且 `resolve_font` 返回该 id。
- `.venv/bin/python -m pytest tests/test_font_styles.py tests/test_fonts.py` 全绿。

## 执行摘要
plan 37 已完整实现并通过全部验收，字体登记系列收尾完成。

执行摘要：登记最后一个字体 `Pilowlava-Regular`，与 plan 34/35/36 同构地解析元数据、看样张、登记。元数据确认 family `Pilowlava`、字重 400、PANOSE 未分类、359 码点纯拉丁无 CJK；样张确认是流动熔岩感的实验性装饰展示体（字形圆润臃肿、扭曲融化、前卫艺术气质）。font_id 保持原名不改文件，在 `core/font_styles.json` 追加第四条登记项（label_cn「熔岩流体装饰体」+ 气质/适用场景 description），`default` 未改。仅改 `core/font_styles.json` 一个文件 + 回写本 plan 执行摘要。

验收：one-liner 打印四条字体 id + `OK`，`resolve_font(override='Pilowlava-Regular')` 返回该 id；`pytest tests/test_font_styles.py tests/test_fonts.py` 28 passed；JSON 合法含全部四条登记项。
