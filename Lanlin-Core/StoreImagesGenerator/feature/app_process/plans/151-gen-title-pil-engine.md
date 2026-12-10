---
id: 151-gen-title-pil-engine
title: 新增 gen_title handler（PIL 引擎 + 内置配色）
depends_on: [149-resolve-layout-handler]
max_retries: 3
---

## 背景 / 目标
普通展示图缺「标题系统」，现靠 decorate→ai_image 让出图模型把 slogan 画进画面。本 plan
新增 `gen_title` handler 的第一条引擎——PIL（复用主工具 `text_overlay.add_headline`），
在 `geom.headline_center` 画字，配色内置（复用 `core/text_palette` 从底图背景派生，
对齐主工具在标题步内派生的做法）。艺术字引擎留到 152。

## 具体改动点
- [1] 新增 `demo/collage_poster/handlers/gen_title.py`：`handle_gen_title(ctx, inputs, params)`。
  - inputs 契约 `[base, geom]`：base 为已叠手机的底图，geom 为 149 产出。
  - 标题文案取 `ctx.shared.slogan`；主/副拆分沿用主工具 `_split_headline_text` 口径（以 core 公开 API 实际入口为准，读代码确认）。
  - 配色（内置）：`bg_rgb = text_palette.sample_bg_dominant(base 背景)`（采样函数名以 core.text_palette 公开 API 为准）；mood 取 theme 产物的 vibe_words（模板有则用，缺省中性）；`palette = text_palette.derive_text_palette(bg_rgb, mood, client=ctx.ai/None)`。**配色失败降级**：derive 返回 None/抛错 → 用 `text_style.get_text_style` 预设默认配色，标题照出（整段包 try，失败仅 warning）。
  - engine 分派骨架：`params["engine"]` 读值；本 plan 只实现 `"pil"`（缺省也走 pil），`"ai_artword"` 先留占位 raise NotImplementedError 或临时回退 pil（152 补全）。
  - pil：`style = text_style.get_text_style(params.get("text_style_id"))`；调 `add_headline`（在 geom.headline_center 画字，传 layout_obj/app_size 按其签名），产出叠好标题的 RGBA 图。
  - 只调 core 公开 API，不 import 私有函数。
- [2] 在 `demo/collage_poster/handlers/__init__.py` 注册 `HANDLERS["gen_title"]` + `__all__` + 顶部注释表。
- [3] 新增 `demo/collage_poster/tests/test_handler_gen_title.py`（PIL 部分）：
  - monkeypatch 掉真实 `add_headline`/`derive_text_palette` 内核，只断言 engine=="pil" 走 add_headline、配色派生被调用且结果传入。
  - 配色失败（derive 抛错）→ 降级到预设默认、标题仍产出（不炸）。
  - 贴字几何用 `geom.headline_center`（断言传给内核的中心坐标 == geom 的）。
  - **不打真实出图**。
  （验收：`.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_gen_title.py`）

## 验收标准
- `.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_gen_title.py` 全绿
- 无回归：`.venv/bin/python -m pytest demo/collage_poster/tests/test_engine.py`

## 执行摘要
## 执行摘要

新增 `gen_title` handler 的 PIL 引擎，标题从「靠出图模型画进画面」收回本地确定性渲染，落点直接吃 149 的 `geom.headline_center`。`core/` 零改动。

改了三个文件：

- 新增 `demo/collage_poster/handlers/gen_title.py:66` — `handle_gen_title` 按 `params.engine` 分派，`pil`（缺省）走主工具 PIL 内核，`ai_artword` 抛 NotImplementedError（152 补），未知值 warning 后回退 pil。落点不重算，把 `geom.headline_center` 折成 `text_pos` 透传内核（命中 `resolve_headline_center` 第 ① 优先级），与 `place_phone` 共用同一份几何。配色 `sample_bg_dominant` → `derive_text_palette` → 按有无 effects 分别注入（builtin replace 进 TextStyle、effects 只作渲染入参），并剔除 `sub_stroke_frac`；任一环节失败仅 warning、回落预设配色，标题必出。
- 改 `handlers/__init__.py` — 注册 `HANDLERS` / `__all__` / 顶部表。
- 新增 `tests/test_handler_gen_title.py` — 30 例，内核与配色都是探针，不打真实出图、不走网络；另有一条用真实 PIL 内核验证像素改动包住 geom 中心。

验收：`test_handler_gen_title.py` 30 passed，`test_engine.py` 32 passed，`demo/collage_poster/tests/` 全包 160 passed。

三处与 plan 字面的差异（已写进 plan 的执行摘要）：

1. 调 `add_headline_im` 而非 `add_headline` —— 后者签名吃路径、要存盘，与 handler 只吃/吐内存图的契约冲突；它自己就是 `add_headline_im` 的薄壳，渲染口径一致。
2. 不用 `_split_headline_text` 预切主/副 —— 读代码确认它是 orchestrator 私有函数且**AI 艺术字专用**（docstring 明说 PIL 侧永不传），PIL 的拆分本就由 `style.emphasis_mode/emphasis_n` 在内核内部完成。整句交给内核才是沿用主工具口径。
3. `derive_text_palette(client=None)`，没传 `ctx.ai` —— `ctx.ai` 是出图适配层，形状不是 derive 需要的 `client.models.generate_content`，传进去必然抛错、每次白走一轮降级。有测试钉住 `client is None`。

plan 要求的「空标题不炸」改成钉前置契约：`ProjectInput` 构造期就拒空 slogan，空标题在黑板层不可达，handler 无需特判。

一点提醒：`derive_text_palette` 在 core 里标了「已废弃，plan 74」，主工具生成期已改走本地精选配色库 + `pick_palette`。本 plan 按字面用了 derive，能跑通且降级完备，但要与主工具口径彻底对齐应换成 `pick_palette` + `text_palette_library.get_palette`（确定性、免费）。未擅自改，留给 152/153 定夺。
