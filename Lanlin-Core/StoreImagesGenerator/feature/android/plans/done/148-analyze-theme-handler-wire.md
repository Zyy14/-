---
id: 148-analyze-theme-handler-wire
title: analyze_theme handler（App 主题前置生成）+ 下游 build_prompt/模板接入 + 截图调大
depends_on: [147-ai-client-llm-analyze]
max_retries: 3
---

## 背景 / 目标

当前 demo 跑出的一套有三处问题，根因是「后面三张与 heroF 各自为政、且主题来自模板硬写而非真实
App」：

1. 除 heroF 外，sc2/sc3/sc4 的字体、颜色、大小不统一——各 `decorate` step 的 instruction 各写各的、
   且都只是「取自 App 主题色」这种口头约束，没有一份**共享的确定值**让四张对齐。
2. 后三张缺主题装饰，且这个「主题」当前**来自模板私有文案**（如 dating 的心形），而非真实 App
   的主题——`build_prompt._decorate` 只读了 `ctx.shared.slogan` + `params.instruction`，**从没读
   `app_desc`**，App 主题根本到不了装饰步骤。
3. 截图（showcase 手机）偏小，用户要**调大更突出**。

解法（用户已定）：**前置一个 `analyze_theme` step**——喂 `app_desc` + 截图，经 147 的
`ai.analyze_images` 出一份结构化主题（主色/强调色/标题字色/字体风格/图标母题/氛围词），写进黑板；
下游 `decorate`（及可选 `portrait_bg`/`clean_bg`）**读这份主题产物**拼词，四张共用同一份值 → 一致。
遵循主工具「派生一次、处处复用」范式（见记忆 text-palette-derived-at-generation-only）：主题只在
本前置 step 调一次 LLM，下游 step **绝不再调 LLM**，只读黑板。

## 具体改动点

- [1] 新增 `demo/collage_poster/handlers/analyze_theme.py`：`handle_analyze_theme(ctx, inputs, params) -> dict`。
  - 输入：`inputs` 为截图黑板产物（0..N 张 PIL 图，来自模板 `inputs`）；`app_desc` 从 `ctx.shared.app_desc` 读。
  - 组 prompt（钉死「据 App 描述 + 截图分析视觉主题」，业务措辞写在这里）+ `response_schema`（字段全加：`primary_color` / `accent_color` / `title_text_color`（均 hex 串）、`font_style`（中文风格词，如「圆润无衬线」）、`icon_motif`（主题母题，如「心形/星光/定位针」）、`vibe_words`（氛围词列表）），调 `ctx.ai.analyze_images(imgs, prompt, schema)`。
  - **降级不炸**：`ai.analyze_images` 抛错（`AIClientError` 等）时，返回一份**确定性兜底 dict**（中性主题：无 hex 或安全默认色 + 空母题 + 通用字体词），保证下游 decorate 仍可拼出可用 prompt、整套不因主题分析失败而全挂。降级与否落在产物里（如 `"_fallback": true`）便于排查。
  - 产出 dict 存黑板（engine 自动 `ctx.put(step_id, dict)`），成为下游 `inputs` 可引用的产物。
- [1b] 新增 `demo/collage_poster/tests/test_handler_analyze_theme.py`：monkeypatch `ctx.ai.analyze_images`——正常返回 → 透传/规整为主题 dict（字段齐全）；抛 `AIClientError` → 返回兜底 dict 且标记 `_fallback`；断言 prompt 里带了 `app_desc`、传入的截图张数正确。**不打真实 AI**。
- [2] 改 `demo/collage_poster/handlers/build_prompt.py`：`_decorate` 支持读主题产物。
  - `handle_build_prompt` 目前签名 `(ctx, params)` 只吃 params——改为让 decorate 能拿到 `inputs` 里的主题 dict（把 `inputs` 透传进模板函数，或让 decorate 从约定的 `inputs` 位取主题 dict）。**保持既有三模板对无主题输入时的行为不变**（无主题 → 退回原「slogan + instruction + _KEEP_UNCHANGED」，老 meetup 单测不回归）。
  - `_decorate`：有主题 dict 时，把主色/强调色/标题字色/字体风格/图标母题/氛围词**格式化成确定的一段中文约束**拼进 prompt（替代原先各 instruction 里「取自 App 主题色」的口头描述），让四张 decorate 吃到**同一份具体值** → 字体/字色/装饰母题一致。`instruction` 仍保留作模板私有排布微调，但主题事实以黑板主题为准。
  - 末尾 `_KEEP_UNCHANGED` 追加逻辑不变。
- [2b] 改 `demo/collage_poster/tests/test_handler_build_prompt.py`：新增用例——传入主题 dict 时 decorate 输出含该主色 hex/字体词/母题（确定字符串）；不传主题时输出与旧行为一致（保命约束仍追加）；未知 template 仍报错。既有断言按新拼法必要时同步更新。
- [3] 改 `demo/collage_poster/handlers/__init__.py`：`HANDLERS` 注册 `"analyze_theme": handle_analyze_theme`，并加入 `__all__`。
- [3b] 改 `demo/collage_poster/tests/test_engine.py`（或对应最小链用例）：确认注册后 `analyze_theme` 可被 engine 分派（真实 HANDLERS 表含该 type，最小确定性链跑通，monkeypatch ai）。
- [4] 改 `demo/collage_poster/templates/dating.json`：
  - 新增 `theme` step（`type: analyze_theme`，`inputs: [shot1, shot2, shot3, shot4]`）置于所有 decorate 之前。
  - heroF 的 `hero_prompt` 与 sc2/sc3/sc4 的 `*dp` decorate step：`inputs` 加上 `theme` 产物；四张的 instruction **统一简化为同一份**（排布口径一致，主题事实交给黑板主题），消除 heroF 与后三张的措辞不一致。
  - 截图调大：showcase 三张 composite 的 `height_frac` 从 `0.60` 调大（如 `0.68`，并按需微调 `top_frac` 让手机整体更突出、上方仍留标题位）。具体数值在执行时按可观察产物微调，就近取更突出且不顶出画布的值。
- [5] 改 `demo/collage_poster/templates/meetup.json`：
  - 新增 `theme` step（`inputs: [shot1]`）置于 `final_prompt` 之前；`final_prompt` decorate `inputs` 加 `theme`。
  - 单帧手机 composite `height_frac` 从 `0.62` 适度调大（如 `0.68`）更突出。
- [6] 校验模板结构：跑 `demo/collage_poster` 的模板加载/校验（`load_template` 及其单测），确保新增 step 的 `inputs`/`type` 合法、`outputs` 引用不变、DAG 顺序正确（theme 在其消费者之前）。

## 验收标准

<!-- 改动集中在 demo 内新增 handler + build_prompt + 两个模板 json + 注册表；不碰 core/app.py。逐个列出触及模块对应的测试。 -->

- 逐个全绿（改到的 handler 及其直接上游）：
  `.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_analyze_theme.py demo/collage_poster/tests/test_handler_build_prompt.py demo/collage_poster/tests/test_engine.py`
- 模板校验无回归：`.venv/bin/python -m pytest demo/collage_poster/tests/test_template_loader.py`（若模板加载/校验单测文件名不同，用 `grep -rln "load_template" demo/collage_poster/tests/` 反查纳入）
- 「派生一次」不破：`analyze_theme` 是唯一调 `ai.analyze_images` 的 step；`grep -rn "analyze_images" demo/collage_poster/handlers/` 只在 `analyze_theme.py` 命中（下游 decorate 不调 LLM，只读黑板主题）
- 两个模板 JSON 合法可加载：`.venv/bin/python -c "from demo.collage_poster.engine import load_template; load_template('dating'); load_template('meetup'); print('ok')"`（按实际 load_template 签名调整）
- 可观察：dating 四张的 decorate prompt 现在都注入了同一份主题主色/字体/母题（可在 handler 单测断言四次拼词共用同值）；showcase `height_frac` 已调大（`git diff` 限于两个模板 json 可见）

## 执行摘要
所有改动落在 demo 内，未触碰 core/app.py。


## 执行摘要

本 plan 前置一个 `analyze_theme` step，喂 App 描述 + 截图经 147 的 `ai.analyze_images` 出一份结构化视觉主题写进黑板，下游 decorate 只读这份产物拼词，让 heroF 与后三张的字体/字色/装饰母题对齐，且主题事实来自真实 App 而非模板硬写文案；同时把 showcase 手机调大。遵循「派生一次、处复用」：主题只在前置 step 调一次 LLM，下游只读黑板。

改动文件：
- **新增 `handlers/analyze_theme.py`** [1]：`handle_analyze_theme` 从 `ctx.shared.app_desc` 读描述、`inputs` 取截图，组死钉的分析 prompt + 六字段 `response_schema`（primary/accent/title_text_color、font_style、icon_motif、vibe_words）调 `ctx.ai.analyze_images`；`_coerce_theme` 规整字段齐全；**降级不炸**——任何异常返回确定性中性兜底 dict 并标 `_fallback: True`。只碰 ctx.ai/ctx.shared，无 core/PIL 导入。
- **新增 `tests/test_handler_analyze_theme.py`** [1b]：8 用例，全 monkeypatch `ctx.ai.analyze_images`（不打真实 AI）——正常返回透传/规整、字段齐全、prompt 含 app_desc、截图张数正确、缺字段补齐、`AIClientError` → 兜底且标 `_fallback`。
- **改 `handlers/build_prompt.py`** [2]：`handle_build_prompt` 改传 `inputs` 给命名模板；新增 `_find_theme`（从 inputs 按主题字段特征识别主题 dict）+ `_format_theme_constraint`（把主色/强调色/字色/字体/母题/氛围词格式化成一段确定中文约束，四张共用同值）；`_decorate` 有主题时把该约束拼进 prompt。无主题输入时三模板行为完全不变（老 meetup 单测不回归），末尾保命约束追加逻辑不变。
- **改 `tests/test_handler_build_prompt.py`** [2b]：新增用例——传主题 dict 时 decorate 输出含主色 hex/字体词/母题（确定字符串）；不传主题时与旧行为一致（保命约束仍追加）；四次同主题拼词共用同值；未知模板仍报错。既有 7 例签名同步为 `(ctx, [], params)`。
- **改 `handlers/__init__.py`** [3]：`HANDLERS` 注册 `"analyze_theme"`、加入 `__all__`，补文档表。
- **改 `tests/test_engine.py`** [3b]：新增用例断言注册后 `analyze_theme` 可经真实 HANDLERS 表被 engine 分派（最小确定性链，monkeypatch ai）。
- **改 `templates/dating.json`** [4]：新增 `theme`(analyze_theme, inputs=四截图) 置于所有 decorate 前；heroF 的 hero_prompt 与 sc2/sc3/sc4 的三 decorate 都加 `theme` 输入、instruction 统一简化为同一份口径；showcase 三张 composite `height_frac` 0.60→0.68、`top_frac` 0.30→0.24 让手机更突出且上方仍留标题位。
- **改 `templates/meetup.json`** [5]：新增 `theme`(inputs=shot1) 置于 final_prompt 前、final_prompt 加 `theme` 输入；单帧 composite `height_frac` 0.62→0.68。

验收结果：
- `pytest test_handler_analyze_theme.py test_handler_build_prompt.py test_engine.py` → **59 passed**（8+13+31，重叠去重后合跑 59）
- 模板校验无回归 `test_engine_reproduce.py`（含 `test_templates_load_clean` 及几何/复现断言）→ **7 passed**
- 「派生一次」不破：`grep -rn "analyze_images" handlers/` 实际调用只在 `analyze_theme.py:99` 命中，其余为docstring/文档表文字
- 两模板合法可加载：`load_template('dating'); load_template('meetup')` → `ok`
- 可观察：dating 四张 decorate 现都注入同一份主题主色/字体/母题（handler 单测断言四次拼词共用同值）；`height_frac` 已由 0.60/0.62 调到 0.68（`git diff` 限于两模板 json 可见）
- `git status` 确认改动仅落在 `demo/collage_poster/` 与 `plans/`，`core/`、`app.py` 未触碰
