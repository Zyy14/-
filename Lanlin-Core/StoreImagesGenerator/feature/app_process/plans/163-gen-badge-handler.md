---
id: 163-gen-badge-handler
title: 新增 gen_badge handler——内部两次 AI 调用产透明徽章层（麦穗+文案），注册并写文档
depends_on: []
max_retries: 3
---

## 背景 / 目标

collage_poster 需要「徽章」上架图元素：两侧对称麦穗/桂冠 + 中间排名/信任型文案
（如 `No.1`+`Baking Journal`、`Trusted by 60K+`+`Bakers`）。新增自成一体的 handler
`gen_badge`，产出一张**透明徽章层**（麦穗+文案），由下游 `overlay_layer` 摆位。
文案由 handler 内部一次 LLM 判断自主选型+生成，麦穗与文字一起由出图模型画进绿幕层、抠绿转透明。
本次交付**只含 handler 本身**，不落地任何模板 JSON（模板由使用者后续自行编排）。
设计文档见 `docs/superpowers/specs/2026-08-03-gen-badge-handler-design.md`。

## 具体改动点

- [1] 新增 `demo/collage_poster/handlers/gen_badge.py`：实现 `handle_gen_badge(ctx, inputs, params) -> Image`。
  - **inputs 拆分**：所有 `Image` → refs（依序喂 AI，典型是麦穗参考素材，可选并入 App 截图）；
    可选一个 `dict` → theme（取 `accent_color`/字体风格喂出图 prompt）；不吃 prompt 字符串。
  - **params 校验**：`out_size`（`[w,h]` 必填，缺失/形状错/非正数当场报错）；`size` 可选出图档；
    `main_text`/`sub_text` 可选（**两个都给**则走覆盖捷径、完全跳过①②的 LLM）；
    `category_hint` 可选方向提示；`keep_debug_layers` 默认 False；`backend` 可选透传。
  - **① LLM 选型+文案**（`ctx.ai.analyze_images`）：喂 `ctx.shared.app_desc`+App 截图；
    response_schema 三字段 `badge_type`(ranking/trust)/`main`/`sub`；prompt 内嵌完整公式库常量
    （两大类型、各方向、禁忌：避免 `World's No.1`/`Best App Ever`/绝对全球第一，优先垂直类目）。
  - **② 出图+抠绿**（`ctx.ai.foreground_on_greenscreen`）：喂麦穗参考图+内部拼的出图 prompt
    （两侧对称麦穗参照参考图形态与描边；中间上方大号衬线写 main、下方小号写 sub；有 theme 则统一用
    accent_color+衬线风格；文字完整清晰不裁切）；抠绿→透明层→复用 gen_layer 缩放范式
    （取最接近合法档、resize 到精确 out_size 不裁边）。
  - **降级**（对齐 analyze_theme）：LLM 失败/返回非法 dict → 回落中性文案 `main="No.1"`、
    `sub=<app 名或通用类目词>`，徽章必出，降级与否落 log。
  - **debug 层**：`keep_debug_layers=True` 时挂抠绿前 AI 原图到 `.info["greenscreen_raw"]`；
    缺省不给 ai 传 keep_raw。`backend` 透传给 `foreground_on_greenscreen`。
  （验收：`.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_gen_badge.py`）
- [2] 改 `demo/collage_poster/handlers/__init__.py`：import `handle_gen_badge` + 注册 `"gen_badge"` 进 HANDLERS 表。
- [3] 新增 `demo/collage_poster/tests/test_handler_gen_badge.py`：全 monkeypatch `ctx.ai`，覆盖——
  inputs 拆分（Image 归 refs、dict 归 theme、app 截图并入 refs）；LLM 文案路径（analyze_images 收到的
  prompt 含公式库关键词+app_desc、schema 三字段齐全，返回 main/sub 拼进出图 prompt）；文案覆盖捷径
  （两 text 都给→断言 analyze_images 未被调用、直接用覆盖值）；降级（LLM 抛异常/返回非 dict→中性文案、
  仍出、标降级）；出图档与尺寸（缺省按 out_size 取合法档、给 size 透传、产物尺寸恰为 out_size）；
  theme 注入（给 dict→accent_color 进 prompt，不给→中性默认）；out_size 校验（缺失/形状错/非正数报错）；
  keep_debug_layers（挂 greenscreen_raw；缺省不传 keep_raw）；backend 透传。
  （验收：`.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_gen_badge.py`）
- [4] 改 `demo/collage_poster/handlers/HANDLERS.md`：新增 gen_badge 段——含「第二个调 ai.analyze_images
  的合法例外」注明 + 模板用法示例片段（`load_asset(wheat) → analyze_theme? → gen_badge → overlay_layer`）；
  更新 handler 计数（18→19）与速查表。

<!--
说明：步骤编号 [1]~[4] 写定后勿改（改了断点续传会对不上）。
先写 [1] handler，[2] 注册后 [3] 才能 import 到；[3] 单测是本 plan 主验收门槛。
麦穗素材已就位：references/badge/wheat_laurel.png（924×414，mode P，真 alpha min=0/max=255，
不踩 mode P 墨绿坑）；模板侧用 load_asset 读进来再喂 gen_badge，本 plan 不写模板。
-->

## 验收标准
<!-- 只列本 plan「改动模块 + 其直接上游」对应测试；禁止裸 pytest 全量。 -->
- `.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_gen_badge.py` 全绿
- 无回归（同范式邻居，验证共享的 ai/缩放范式与 HANDLERS 注册没被带坏）：
  `.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_gen_badge.py demo/collage_poster/tests/test_handler_gen_layer.py demo/collage_poster/tests/test_handler_analyze_theme.py` 全绿
- `"gen_badge"` 已在 `handlers/__init__.py` 的 HANDLERS 表中可查到

## 执行摘要
All four plan files touched, nothing else. Verification complete.

## 执行摘要

plan 完整实现：新增自成一体的 `gen_badge` handler，产出「麦穗/桂冠 + 排名/信任型文案」的透明徽章层，交下游 `overlay_layer` 摆位。`core/` 零改动，未落地任何模板 JSON。

**改了 4 个文件**（2 新增 + 2 修改）：

- 新增 `handlers/gen_badge.py` — `handle_gen_badge(ctx, inputs, params) -> Image`。inputs 按类型拆分（所有 `Image`→refs、可选一个 `dict`→theme、不吃 str）；`out_size` 必填校验同 gen_layer 口径。内部串两次 AI：① `ctx.ai.analyze_images` 喂 `app_desc`+截图，按内嵌公式库（两大类型 ranking/trust、各方向、禁忌）自主选型填空，schema 三字段 `badge_type`/`main`/`sub`；② `ctx.ai.foreground_on_greenscreen` 喂麦穗参考图 + 内部拼的出图 prompt（有 theme 用 accent_color 衬线风格），抠绿→复用 gen_layer 缩放范式缩到精确 `out_size` 不裁边。`main_text`+`sub_text` 两个都给走覆盖捷径完全跳过 LLM；LLM 抛错/返回非 dict/main-sub 不全→回落中性文案 `main="No.1"`、`sub=<app 名或 "Choice">`，徽章必出、降级落 log。`keep_debug_layers`/`backend` 透传对齐 gen_layer。
- `handlers/__init__.py` — import + `HANDLERS` + `__all__` + 顶部表格注册 `"gen_badge"`。
- 新增 `tests/test_handler_gen_badge.py` — 26 例全 monkeypatch `ctx.ai`，零网络。覆盖 inputs 拆分、LLM 文案路径（prompt 含公式库关键词+app_desc+禁忌、schema 三字段齐全、main/sub 拼进出图 prompt）、覆盖捷径断言未调 LLM、三态降级、出图档与尺寸、theme 注入、out_size 校验、keep_debug_layers、backend 透传。
- `handlers/HANDLERS.md` — 新增 §9c-badge 段（含「第二个合法调 `ai.analyze_images`」例外注明 + `load_asset(wheat)→analyze_theme?→gen_badge→overlay_layer` 用法示例），计数 18→19，速查表补 `gen_badge`。

**验收结果**（全部实跑通过）：
- `test_handler_gen_badge.py` — 26 passed。
- 无回归（同范式邻居）：`test_handler_gen_badge.py + test_handler_gen_layer.py + test_handler_analyze_theme.py` — 61 passed。
- `"gen_badge"` 已在 `HANDLERS` 表中可查（`HANDLERS['gen_badge'].__name__ == 'handle_gen_badge'`）。
- `git status` 确认本 plan 只碰上述 4 个文件。

一点说明：本 plan 明确不落地模板，麦穗素材（`references/badge/wheat_laurel.png`）由使用者后续在模板里用 `load_asset` 读进来喂 gen_badge。真实出图目视属人工验收，且依赖当前不稳的第三方出图端点（见记忆），故按 CLAUDE.md 测试范围约束全程走 monkeypatch 替身做确定性验证。
