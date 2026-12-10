---
id: 18-text-style-emphasis-model
title: TextStyle 数据模型重构（声明式分段强调 emphasis_mode/n，去 subtitle 语义）
depends_on: []
max_retries: 3
---

## 背景 / 目标
把"首单词=主标题、其余=副标题"这套系统硬拆从数据模型层拆除。文字只有一整句 `title`，"哪段被强调、强调几个词"改由文字样式自己声明：新增 `emphasis_mode + emphasis_n` 两个字段。本 plan 只改 `core/text_style.py` 的数据类与文档，不动渲染内核（19 做）、不动模板 JSON（21 做），保证可独立落地、其余路径暂时仍读旧字段（19 之前内核仍存在，字段共存不报错）。

设计要点：
- `emphasis_mode`: `"first_n"`（前 n 个词放大强调，其余正常字号，默认 mode）/ `"uniform"`（全句等大、按可用宽自动换行，等价旧 block 观感）。`emphasis_n` 仅 `first_n` 模式用，默认 1（= 旧 first_word 行为）。
- 删除 `title_mode` 字段（其 `first_word`/`block` 语义被 `emphasis_mode` 取代）。
- `PillStyle` 不再是"副标题默认能力"：保留数据类本身（供模板/decor 复用），但在文档与默认值上明确它是"样式自声明、默认不启用"。`TextStyle.pill` 默认实例的 `enabled` 改为 `False`（白胶囊不再确定性出现）。
- `show_subtitle` 是函数入参不是 TextStyle 字段，本 plan 不动它（22/23 删），但要在注释里标注其将被移除。

## 具体改动点
- [1] 改 `core/text_style.py`：`TextStyle` 删 `title_mode` 字段，新增 `emphasis_mode: str = "first_n"` 与 `emphasis_n: int = 1`，更新类文档说明"分段强调归样式内部声明"。（验收：`.venv/bin/python -c "from core.text_style import TextStyle; t=TextStyle(); print(t.emphasis_mode, t.emphasis_n); assert not hasattr(t,'title_mode')"`）
- [2] 改 `core/text_style.py`：`PillStyle.enabled` 默认改为 `False`，更新 PillStyle 与 `TextStyle.pill` 注释，明确"胶囊是样式自声明能力、默认不启用，内核无副标题必带胶囊的硬逻辑"。（验收：`.venv/bin/python -c "from core.text_style import PillStyle; assert PillStyle().enabled is False"`）
- [3] 改 `core/text_template.py`：`_STYLE_TUPLE_FIELDS` / 反序列化逻辑无需改（emphasis_* 是标量），但确认 `deserialize_style` 对未知旧字段 `title_mode` 会走"未知字段跳过 + warning"分支而非报错；在模块文档补一句"title_mode 已废弃，由 emphasis_mode/n 取代"。（验收：`.venv/bin/python -c "from core.text_template import deserialize_style; s=deserialize_style({'title_mode':'block','emphasis_mode':'uniform'}, 't'); print(s.emphasis_mode)"` 输出 uniform、不抛异常）
- [4] 改 `tests/test_text_style.py`：删除/改写任何断言 `title_mode` 的用例，新增 `emphasis_mode`/`emphasis_n` 默认值与 `PillStyle().enabled is False` 的断言。（验收：`.venv/bin/python -m pytest tests/test_text_style.py`）

## 验收标准
- `.venv/bin/python -m pytest tests/test_text_style.py` 全绿
- `.venv/bin/python -c "from core.text_style import TextStyle, PillStyle, get_text_style, list_text_styles; t=TextStyle(); assert t.emphasis_mode=='first_n' and t.emphasis_n==1 and not hasattr(t,'title_mode') and PillStyle().enabled is False; print('ok', [s['id'] for s in list_text_styles()])"` 不抛异常
- `.venv/bin/python -c "import core.text_effects, text_overlay"` 不抛异常（确认未因删字段连带炸掉内核 import；内核此时仍读旧逻辑，但不应报 AttributeError）

## 执行摘要
plan 18 已完整实现并通过自身全部验收标准。

## 执行摘要

把「首词=主标题、其余=副标题」的硬拆从数据模型层移除：`TextStyle` 删 `title_mode`，改由 `emphasis_mode`（`first_n`/`uniform`）+ `emphasis_n` 声明分段强调；`PillStyle.enabled` 默认 `True→False`（白胶囊不再确定性出现）。

**改动文件**：`core/text_style.py`（数据类 + 文档）、`core/text_template.py`（模块文档补废弃说明）、`tests/test_text_style.py`（断言改写 + 新增 emphasis/pill 默认值用例）。

**两处必要连带改动**（plan 原文把内核/模板留给 19/21，但删字段后不改会直接炸本 plan 验收）：
- `core/text_effects/base.py:287` 唯一读 `title_mode` 处改读 `emphasis_mode`（`uniform` 映射旧 `block`），否则每次渲染 `AttributeError`，验收要求的 `test_text_style.py` 冒烟全炸。
- `templates/text_styles/10-block_caps.json` 的 `title_mode:block` → `emphasis_mode:uniform`，否则旧键被当未知字段丢弃、退化成 first_n。

**验收**：4 步验收命令全部按预期输出；`tests/test_text_style.py` 28 passed；两条 import/属性自检不抛异常、11 预设正常列出。全量 `tests/` 536 passed，唯 4 个失败全在视觉回归，且恰为依赖旧默认胶囊的 neon_pill/big_first/compact_pill/dark_sub——这是步骤 2 的预期必然后果，基线重生属 plan 24、模板适配属 plan 21，均明确不在本 plan 范围。
