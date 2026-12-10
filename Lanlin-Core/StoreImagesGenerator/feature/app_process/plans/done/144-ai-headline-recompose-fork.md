---
id: 144-ai-headline-recompose-fork
title: recompose 按 meta.headline_mode 分叉（AI 通路只贴回缓存图层，零 AI，缺图回退 PIL）
depends_on: [143-ai-headline-orchestrator-step-c-fork]
max_retries: 3
---

## 背景 / 目标

重合成路径是「纯 PIL 零 AI」硬约束。当 `meta.headline_mode == "ai_artword"` 时，recompose
只读缓存的 `__headline_ai.png`、用 `resolve_headline_center` 重新定位（布局可能变了）、
固定宽高居中贴回，绝不重新调 AI；图层丢失/损坏则回退 PIL `add_headline` 重画（读 meta.text_palette）。

改动点在 `core/orchestrator.py:2052` 一带的 recompose 标题段（现状纯 PIL `add_headline`）。
设计见 spec 第三节「重合成时」+ 第四节「recompose 永不因缺图崩」。

## 具体改动点

- [1] recompose 标题段（orchestrator.py:2052，`if show_headline and title:` 块）分叉：
  - `meta.get("headline_mode") != "ai_artword"`（默认/老快照）→ 完全走现状
    `_apply_text_palette(allow_derive=False)` + `add_headline`，不动（保证老项目零漂移）。
  - `meta.get("headline_mode") == "ai_artword"` → AI 图层贴回分支（整体包 try）：
    1. 读缓存图层：`meta["headline_ai_layer"]`（`__headline_ai.png`）；文件不存在/打不开 → 回退 PIL。
    2. `resolve_headline_center(画布, app_frame)` 重新算中心（布局变了要跟随）。
    3. resize 到固定宽高 → 居中锚定 center（超画布等比缩入）→ `alpha_composite` 贴到 `tmp_out`。
    4. 任一异常 → warning + 回退到现状 PIL `add_headline` 重画（读 meta.text_palette，保证有标题）。
- [2] 确认 recompose 不写/不重算 AI：本分支只做 PIL 贴图，绝不 import/调用 `title_gen.generate_title_bytes`
  （用注释显式声明零 AI 约束，与贴纸/模特 recompose 一致）。
- [3] recompose 后 meta 快照更新时保留 `headline_mode/headline_ai_layer` 等字段（不要被覆盖丢失），
  参照 orchestrator.py:2087 一带的 `meta.update(...)`。
- [4] 单测覆盖 recompose 分叉：用现有 recompose 测试骨架 + 造一个 `headline_mode="ai_artword"`
  + 存在 `__headline_ai.png` 的 meta，断言「贴回后图有该图层内容、未调 AI」；再造「图层文件缺失」
  断言回退 PIL 不崩、图仍有标题。
  （验收：用 `grep -rln "recompose" tests/` 命中的 recompose 测试文件）

## 验收标准
<!-- 改动模块：core/orchestrator.py 的 recompose 标题段。相关测试为 recompose 系列。 -->
- 用 `grep -rln "recompose_single\|recompose" tests/` 反查命中的 recompose 测试文件，全部纳入并全绿，
  例如 `.venv/bin/python -m pytest tests/test_recompose*.py`（以实际命中为准）
- 无回归（老快照 headline_mode 缺失/为 pil → 走原 PIL 重画路径像素零漂移）：上述 recompose 测试全绿
- 手动可观察：一张 `headline_mode="ai_artword"` 的图 recompose 后标题为缓存艺术字图层且位置随布局；
  删除 `__headline_ai.png` 后 recompose 不崩、回退 PIL 标题

## 执行摘要
## 执行摘要

plan 144 的 4 个改动点全部落地，验收全绿。改动文件：`core/orchestrator.py`、`tests/test_recompose.py`（142/143 建的 `core/title_gen.py`、`core/layers_store.py` 未再动）。

**[1]** recompose 标题段（`core/orchestrator.py:2267` 一带）分叉。先把 `app_size` 探测提到分叉之前供两分支共用，再按 `meta.get("headline_mode")`：

- 缺失 / 非 `"ai_artword"`（默认、老快照）→ 走原 `_apply_text_palette(allow_derive=False)` + `add_headline`，调用参数一字未改（老项目像素零漂移）。
- `"ai_artword"` → 整体包 try，调 143 已抽的公开 `paste_ai_headline_layer`（内部 `resolve_headline_center` 按新画布/新截图框重算中心 → 固定宽高居中锚定 → 超画布等比缩入 → `alpha_composite`）。图层优先 `ls.headline_ai_path(product_id, stem)`，不存在时回退按 `meta["headline_ai_layer"]` 相对 `OUTPUT_DIR` 解析。返回 False 或抛异常 → warning 并 fall through 到同段 PIL `add_headline`（读 `meta.text_palette`），保证恒有标题。

**[2]** 零 AI：该分支只做 PIL 贴图，不 import / 不调用 `title_gen`，注释显式声明此约束。

**[3]** `meta.update(...)`（`core/orchestrator.py:2334` 一带）不列标题维度四键（`headline_mode`/`title_style_id`/`main_color`/`headline_ai_layer`），靠 `dict.update` 只覆盖列出键天然保留；补注释说明写 None 会让下次 recompose 找不到图层、永久退回 PIL。`__headline_ai.png` 也不在 recompose 删缓存范围（那里只删 `__headline.png` 预览缓存）。

**[4]** `tests/test_recompose.py` 新增 6 例：品红假图层做像素判定，`_no_ai_guards` 同时把 `config.get_client` 与 `title_gen.generate_title_bytes` 设为抛断言。覆盖贴回成功且跳过 PIL、中心随布局重算（遍历全部布局断言中心不全同）、图层缺失回退 PIL、图层损坏（非法 PNG）回退 PIL、四键跨 recompose 保留且连跑两次仍走贴回、老快照无 `headline_mode` 走 PIL 且不误读图层。

验收：`grep -rln "recompose_single\|recompose" tests/` 命中 10 个文件，全部纳入 —— `tests/test_recompose.py` + `tests/test_breakout_recompose.py` **51 passed**；其余 8 个（`test_bg_preview_cache`/`test_adoption_alert`/`test_frame_style`/`test_sticker_api`/`test_text_palette`/`test_font_inject`/`test_palette_e2e`/`test_bg_prompt`，连同 `test_title_gen.py`）**155 passed**。合计 **206 passed / 0 failed**，无预先失败项。

一处自查修正：测试初稿按对象属性取 `list_layouts()` 的 id，实际该函数返回 `[{id,label}]` 字典列表，已改为按键取值。
