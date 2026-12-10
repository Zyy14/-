---
id: 19-geometry-segment-rewrite
title: 内核 Geometry 重写——按 emphasis_mode/n 字内分段 + 自动换行
depends_on: [18-text-style-emphasis-model]
max_retries: 3
---

## 背景 / 目标
`core/text_effects/base.py` 的 `Geometry._build` 现在硬编码「首单词当主标题大字、其余当副标题小字」，并接收 `show_subtitle` 入参决定是否丢弃其余词。本 plan 重写排版核心：按 plan 18 引入的 `emphasis_mode + emphasis_n` 做「字内分段」——前 n 个词为强调段（大字），其余为普通段（小字）；`emphasis_mode="none"` 时整句等大、按可用宽自动换行。移除 `show_subtitle` 入参。新分段 mask（强调段 / 普通段）替代历史 `main_mask / sub_mask`，但保留旧属性名作别名以缩小 plan 20 的改动面（plan 20 再正式切换语义）。本 plan 不动定位接口（`band`/`headline_box` 仍是旧 band 三元组），定位语义统一留给 plan 22。

## 具体改动点
- [1] 改 `core/text_effects/base.py` 的 `Geometry.__init__`：移除 `show_subtitle` 入参；新增按 `style.emphasis_mode/emphasis_n` 分段的内部状态。保留 `main_mask/sub_mask/text_mask` 属性名（语义改为「强调段/普通段/全部」，plan 20 再统一改名），避免本 plan 大面积连锁改动。
- [2] 重写 `Geometry._build` 的分段逻辑：
  - 按 `title.split()` 取词；强调段 = 前 `emphasis_n` 个词（`emphasis_mode` 为 `first_word`→n=1、`first_n`→n=emphasis_n、`none`→n=0 全部普通段且等大自动换行）。
  - `emphasis_mode="none"`：整句用统一字号（沿用现 `block` 模式的「最长行超宽则等比缩小」逻辑），按 `max_text_w` 自动换行，不分大小。
  - 有强调段时：强调段用 `main_size`、普通段用 `sub_size`，普通段按 `max_text_w` 自动换行（沿用 `_wrap_words`）。
  - 不再有 `show_subtitle` 的丢弃分支——所有词都参与排版。
- [3] 同步 `Geometry` 的 `lines / word_draws / glyphs` 的 `is_main` 字段语义：`is_main=True` 表示「强调段词」（即原首词大字语义在 n=1 时完全等价），保证 plan 20 之前各 handler 的 `is_main` 判断仍按「强调段」工作、行为连续。
- [4] 改 `core/text_effects/__init__.py` 的 `render_text_layer`：移除 `show_subtitle` 形参与透传，构造 `Geometry` 时不再传该参数。
- [5] 改 `text_overlay.add_headline / add_headline_im`：移除 `show_subtitle` 形参（签名收窄）。调用方（orchestrator/app）暂仍传该参数会报错——故本 plan 同步把 `core/orchestrator.py`（约 465、1069 行两处 `add_headline` 调用）与 `core/image_utils.py`（约 1924 行 headline dict 取 `show_subtitle`）的 `show_subtitle` 透传删除（overrides/meta 的 `show_subtitle` 全链路删除留给 plan 23，本步仅断开对内核的传参以保证导入与调用不炸）。
- [6] 新增/改 `tests/test_text_effects_core.py`（或新增 `tests/test_geometry_segment.py`）：验证 `emphasis_mode=first_word/n=1` 与历史首词大字分段结果一致（强调段=首词、普通段=其余）；`first_n/n=2` 前两词进强调段；`none` 全部等大且能多行换行；不再接受 `show_subtitle` 入参（传入应 TypeError 或被忽略，以实现为准）。（验收：`.venv/bin/python -m pytest tests/test_text_effects_core.py`）

## 验收标准
- `.venv/bin/python -m pytest tests/test_text_effects_core.py` 全绿
- `.venv/bin/python -c "from core.text_effects.base import Geometry; from core.text_style import get_text_style; g=Geometry((1080,1920),'Capture Color Anchors',get_text_style(None),(100,600,540)); print(len(g.lines), len(g.word_draws))"` 不抛异常
- `.venv/bin/python -c "import text_overlay, inspect; assert 'show_subtitle' not in inspect.signature(text_overlay.add_headline).parameters"` 不抛异常（show_subtitle 入参已移除）
- `.venv/bin/python -m pytest tests/test_text_effects_handlers.py` 全绿（handler 仍按「强调段=is_main」工作，行为连续）

## 执行摘要
plan 19 已完整实现并通过全部验收。

进入时核对工作树，发现步骤 1-5 的代码改动已在工作树 WIP 中落地（`base.py` 移除 `show_subtitle`、按 `emphasis_mode/emphasis_n` 分段重写 `_build`、内核与 `text_overlay` 签名收窄、orchestrator/image_utils 断开对内核传参），我逐条核对无误。本次补齐了步骤 6 缺失的 6 个分段强调测试，并跑通全部验收命令。

验收结果：
- `tests/test_text_effects_core.py`：18 passed（12 旧 + 6 新）
- `Geometry(...)` 一行命令输出 `2 3`，不抛异常
- `add_headline` 签名已无 `show_subtitle`
- `tests/test_text_effects_handlers.py`：12 passed（handler 按「强调段=is_main」行为连续）
