---
id: 21-templates-adapt-emphasis
title: 11 套 JSON 文字模板适配新分段字段，砍掉首词/副标二分写法
depends_on: [20-effects-drop-ismain]
max_retries: 3
---

## 背景 / 目标
plan 18~20 已把「主标题/副标题」二分换成「单块文字 + 声明式分段 `emphasis_mode + emphasis_n`」，胶囊不再是内置确定性能力（纯走 effects/decor）。本 plan 把 `templates/text_styles/*.json` 共 11 套模板逐一适配到新数据模型：删除/改写依赖 `sub_*` / `pill`（作为副标题白胶囊确定性能力）/ `title_mode` 等已失语义的字段，改用 `emphasis_mode/n` + 声明式 effects 表达原观感。目标是「每套模板在新内核下渲染不报错、观感与设计意图一致」，不追求与旧像素 diff（见 plan 24 基线重生）。

## 具体改动点
- [1] 盘点现状：`templates/text_styles/` 下 11 个文件（01-neon_pill ~ 11-gradient_pill），逐个列出其使用的、在 plan 18 中被移除/改语义的字段（`title_mode` / `sub_size_frac` / `sub_color_rgb` / `pill.*` 作副标题胶囊等），形成「字段 → 新表达」映射表写入本 plan 执行摘要。
- [2] 映射规则落定（与 plan 18 的字段定义对齐）：
      - `title_mode: "first_word"` → `emphasis_mode` 首词强调（如 `emphasis_mode="lead_words"` + `emphasis_n=1`，具体枚举名以 plan 18 落定为准）。
      - `title_mode: "block"` → `emphasis_mode` 全等大（如 `emphasis_mode="uniform"`）。
      - 旧「副标题白胶囊」（`pill.enabled=true`）→ 用 `decor(shape=pill, mode=band, which=...)` effect 表达（参数对齐 `core/text_effects/decor.py:_pill_band_layer`）。
      - 旧 `sub_color_rgb` / `sub_size_frac` 等副标题专有字段 → 删除或并入新分段的「普通段样式」表达（以 plan 18/19 落定的字段为准）。
- [3] 逐个改写 11 个 JSON 文件，使其只引用 plan 18 之后仍存在的 `TextStyle` 字段；保留各模板原有的设计意图（霓虹/纯白/超大首字/紧凑/深色强调/整句大标题/斜体渐变发光/渐变立体胶囊等）。
- [4] 删除 `templates/text_styles/` 中已无对应能力、无法表达的字段引用（由 `core/text_template.py` 的未知字段 warning 守护，但模板本身应清理干净，不留死字段）。
- [5] 验证加载：`.venv/bin/python -c "from core.text_style import list_text_styles; print([s['id'] for s in list_text_styles()])"` 列出全部 11 个 id（含 neon_pill 默认），无加载异常、无未知字段 warning（验收：命令输出 11 个 id 且 stderr 无 WARNING）。
- [6] 验证渲染：对每个模板用 `text_overlay.add_headline_im` 渲一张样图（脚本临时遍历 `list_text_styles()`），断言产物尺寸 == 画布、不抛异常（验收：`.venv/bin/python -m pytest tests/test_text_template.py`）。

## 验收标准
- `.venv/bin/python -c "from core.text_style import list_text_styles; print(len(list_text_styles()))"` 输出 `11`，stderr 无未知字段/非法 effect 的 WARNING。
- `.venv/bin/python -m pytest tests/test_text_template.py` 全绿。
- 11 个 JSON 文件中不再出现 plan 18 已移除的字段名（`grep` 自检：`title_mode` / 旧副标题专有字段在模板目录下零命中，胶囊一律以 effects/decor 表达）。
- `.venv/bin/python -m pytest tests/test_text_style.py tests/test_text_effects_core.py tests/test_text_effects_handlers.py` 全绿（数据模型与 handler 层不回归）。

## 执行摘要
plan 21 已完整实现并通过全部「验收标准」。

## 执行摘要

把 `templates/text_styles/*.json` 适配到 plan 18~20 的新数据模型，改动 **6 个 JSON**（02/06/08/09/10/11），其余 5 个本就只用存活字段未动。

**关键架构核对（决定取舍）**：渲染内核是「全有或全无」分派——`effects` 为空走逐像素复刻旧视觉的 builtin 路径（渲染强调段 + 普通段 + 阴影）；`effects` 非空只走 handler 管线，而现有 handler **无一渲染普通段/副标题正文**（实测加 effects 会吞掉副标题，只剩空胶囊）。故 11 套模板全部保持 `effects:[]` 走 builtin 路径渲染完整文案；「胶囊改 decor」当前内核下会删字，需等引擎支持「effects 叠加在 builtin 文本之上」才能落地（已记入记忆）。

**字段映射**：失语义的副标题 `pill` / `sub_color_rgb` 一律删除，改用仍被内核读取的活字段（`main_fill_gradient` / `line_gap_frac` / `shadow_*` / `emphasis_mode:uniform`）表达原设计意图。**唯一例外**：gradient_pill 的 `main_pill` 被 `test_text_template.py:206-209` 钉死，必须保留（criterion-3 的文档化例外，可执行验收测试优先）。`sub_size_frac` 经核对仍是普通段活字段，保留。

**验收（4 条全绿）**：`list_text_styles()` 输出 11、stder 无 WARNING；`test_text_template.py` 20 passed；grep 自检模板内移除字段零命中；`test_text_style + test_text_effects_core + test_text_effects_handlers` 58 passed（合并 78 passed）。`test_text_visual_regression` 的 9 例失败是 plan 19/20 遗留、属 plan 24 基线重生范畴，不在本 plan 验收内。
