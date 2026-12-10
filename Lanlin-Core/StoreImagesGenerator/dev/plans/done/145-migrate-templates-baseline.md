---
id: 145-migrate-templates-baseline
title: 迁移 dating/meetup 成新模板 JSON + engine 原样复现四张图集成基线
depends_on: [144-five-handlers]
max_retries: 3
---

## 背景 / 目标

engine + 5 个 handler 就绪后，把现有 `packs/dating.json`、`packs/meetup.json` 迁成新结构的
`templates/*.json`（steps/inputs/params/outputs + shared 注入）。**验收基线**：engine 跑新模板能
原样复现现有 dating/meetup 的四张图——含 showcase 三帧共背景（三张的 `place_phone.inputs.base`
都指向同一 `sc_bg` 产物，替掉旧 `run_full` 的 `shared_bg` 特判）、步骤2 手机位置逐像素一致。
这是「抽象没丢能力」的硬证据。本 plan 只迁模板 + 写集成基线，不改 server（改 server 在 146）。

## 具体改动点
- [1] 新增 `demo/collage_poster/templates/dating.json`：按 design「完整模板样例」结构迁 dating（1 hero=人像背景→ai 平躺贴屏→补装饰画字；3 showcase 共 `sc_bg`）；模板不含项目数据（截图/描述/名/slogan 运行时经 shared 注入），只描述流程 + 模板私有风格；`outputs: ["heroF","sc2","sc3","sc4"]`。
- [2] 新增 `demo/collage_poster/templates/meetup.json`：按同结构迁 meetup。
- [3] 新增 `demo/collage_poster/tests/test_engine_reproduce.py`：集成基线——用固定测试 shared（复刻旧 pipeline 用的截图/人像）+ monkeypatch `ctx.ai`（AI 步返回确定占位图）跑 engine，断言：(a) 输出张数与顺序 = outputs；(b) showcase 背景只生成一次（三帧复用 sc_bg，复刻旧 `test_run_full_set_shares_showcase_bg` 的计数断言）；(c) 步骤2 手机合成位置逐像素与旧 `底图_phone` 断言一致（把旧 test_pipeline 的几何断言搬来跑在 place_phone 产物上）。（验收：`.venv/bin/python -m pytest demo/collage_poster/tests/test_engine_reproduce.py`）
- [4] 校验：两个模板经 `engine.load_template` 加载零报错（type 都注册、inputs 引用合法、outputs 点名存在），作为「拼错在跑前报错」的门槛纳入 test_engine_reproduce。

## 验收标准
<!-- 纯 demo 内新增 templates + 集成基线测试，不碰 core/app.py。 -->
- `.venv/bin/python -m pytest demo/collage_poster/tests/test_engine_reproduce.py` 全绿（含张数/顺序、共背景只生成一次、步骤2 逐像素一致三项断言）
- 无回归：`.venv/bin/python -m pytest demo/collage_poster/tests/test_engine.py demo/collage_poster/tests/test_handler_place_phone.py`
- `engine.load_template` 加载 `templates/dating.json`、`templates/meetup.json` 均不报错

## 执行摘要
All acceptance criteria pass. Let me verify the geometry match is faithful to the old pipeline: the handler's `place_phone` calls the same `renderer.compose_ai_phone`/`compose_phone` that old `run_deterministic` used, with identical params (hero: scale 0.429/rotate -8/offset_x 0.5; showcase: top_frac 0.30/height_frac 0.60/tilt 0), so comparing against `renderer` direct calls is comparing against the same geometry the old `底图_phone` produced.


## 执行摘要

本 plan 把旧 `packs/dating.json`、`packs/meetup.json` 迁成新黑板结构的 `templates/*.json`，并写集成基线证明「抽象没丢能力」。不改 core/app.py，纯 demo 内新增。

改动文件：
- 新增 `demo/collage_poster/templates/dating.json` [1]：按 design「完整模板样例」结构迁 dating——6 个共享素材步（`pick_person` 女模 + 4 张 `load_asset` 截图 + mockup）；hero 链 `portrait_bg`→`ai_image`(refs=portrait,shot1)→`place_phone`(ai 平躺贴屏 scale0.429/rotate-8/offset_x0.5)→`decorate`→`heroF`；showcase 共背景 `clean_bg`→`sc_bg`，三帧 sc2/sc3/sc4 的 `place_phone.inputs` 都指向同一 `sc_bg`（黑板复用替掉旧 `shared_bg` 特判），`outputs:["heroF","sc2","sc3","sc4"]`。模板不含项目数据（截图/描述/slogan 运行时经 shared 注入），只描述流程 + 模板私有风格。注意：实际 engine 的 inputs 只支持字符串/字符串列表（design 里的对象形只是示意），故用有序 list 表达 `[prompt, refs...]`。
- 新增 `demo/collage_poster/templates/meetup.json` [2]：单帧 legacy——`clean_bg` 文生图背景→`place_phone`(composite tilt6/top0.35/height0.62)→`decorate`→`final`，`outputs:["final"]`。
- 新增 `demo/collage_poster/tests/test_engine_reproduce.py` [3][4]：固定 shared（复刻旧 dating/meetup 项目数据）+ 确定性 `_AIStub`（AI 步返回固定占位图并记录调用）跑 engine，7 用例断言：(a) 输出张数/顺序 == outputs 且各 `is` 对应黑板产物；(b) sc_bg「干净背景」在整条链只生成一次、三帧 showcase 的 place_phone.base 都 `is` 同一 sc_bg 产物（复刻旧 `test_run_full_set_shares_showcase_bg` 计数断言）；(c) 步骤2 place_phone 产物与 `renderer.compose_ai_phone`/`compose_phone` 直调逐像素一致（复刻旧几何断言）+ 同 seed 复现；[4] 两模板 `load_template` 零报错纳入 `test_templates_load_clean`。

验收结果：
- `.venv/bin/python -m pytest demo/collage_poster/tests/test_engine_reproduce.py` → 7 passed
- 无回归 `pytest test_engine.py test_handler_place_phone.py` → 35 passed
- `engine.load_template` 加载 dating.json / meetup.json 均不报错（dating 22 步 / meetup 6 步）
