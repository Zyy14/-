---
id: 144-five-handlers
title: 实现 5 个 handler（load_asset/pick_person/build_prompt/ai_image/place_phone）+ 注册表
depends_on: [142-engine-blackboard-runner, 143-ai-client-core-robustness]
max_retries: 3
---

## 背景 / 目标

engine 骨架（142）与增强后的 ai_client（143）就绪后，本 plan 补齐「系统提供的一批能力」：5 个
handler。每个同签名 `handle_xxx(ctx, params: dict, inputs: dict) -> Any`，是唯一碰 AI/PIL/core 的
地方。确定性 4 个（load_asset/pick_person/build_prompt/place_phone）写单测；`ai_image` 输出非确定，
只测分派逻辑（refs 空→文生图、非空→图生图）。`pipeline.py` 里的确定性逻辑（`_fit_cover`、三段
prompt 拼法、几何计算）下沉到对应 handler 或 `_common.py`；本 plan 不删 pipeline.py（迁移在 145/146）。

## 具体改动点
- [1] 新增 `demo/collage_poster/handlers/_common.py`：中性工具下沉——`_fit_cover`、绿幕抠图相关等（从 pipeline.py 搬拷，不改行为）。demo 自留绿幕抠图，不用 core/matting。
- [2] 新增 `demo/collage_poster/handlers/load_asset.py`：`handle_load_asset`——`from`+`index` 从 `ctx.shared` 列表字段按下标取；`path` 直接取固定素材；路径经 `ctx.resolve_asset`；缺文件抛清晰错误。产出 RGBA Image。（验收：`.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_load_asset.py`）
- [2b] 新增 `demo/collage_poster/tests/test_handler_load_asset.py`：from/index 取值、path 取值、缺文件报错、越界 index 报错。
- [3] 新增 `demo/collage_poster/handlers/pick_person.py`：`handle_pick_person`——按 `params.gender` 从池随机挑（provider 直读主工具 `config.ASSETS_DIR/{female,male}_models`，复用池与随机语义）；注入 run-level rng；产出 Image + 元信息 `{picked_path,gender,seed}`；已有固化选择时按 picked_path 读回不重掷。（验收：`.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_pick_person.py`）
- [3b] 新增 `demo/collage_poster/tests/test_handler_pick_person.py`：注入固定 rng→选中确定；元信息正确；复现读回不重掷（重跑不再调 rng）。
- [4] 新增 `demo/collage_poster/handlers/build_prompt.py`：`handle_build_prompt`——三个内置命名模板 `portrait_bg`/`clean_bg`/`decorate`（迁 `build_background_prompt`/`render_showcase_bg` hint/`_build_step3_prompt` 的拼法）；模板私有风格字段从 params 读，项目输入（app_desc/slogan）从 `ctx.shared` 读；保命约束 `_KEEP_PORTRAIT`/`_KEEP_UNCHANGED` 由命名模板自动追加。产出 str。（验收：`.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_build_prompt.py`）
- [4b] 新增 `demo/collage_poster/tests/test_handler_build_prompt.py`：三个命名模板固定输入→固定字符串；保命约束确被追加；未知 template 报错。
- [5] 新增 `demo/collage_poster/handlers/ai_image.py`：`handle_ai_image`——`inputs.refs` 空→`ctx.ai` 文生图、非空→图生图；prompt 完全由 inputs 提供（不拼词不追约束）；`params.size=="canvas"` 按 `ctx.shared.canvas` 取合法档并 `_fit_cover` 归一，或取具体档。产出 Image。（验收：`.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_ai_image.py`）
- [5b] 新增 `demo/collage_poster/tests/test_handler_ai_image.py`：monkeypatch `ctx.ai`，只测分派（refs 空/非空各走哪条）与 size=="canvas" 的档位/归一，不打真实 AI。
- [6] 新增 `demo/collage_poster/handlers/place_phone.py`：`handle_place_phone`——`mode` 分派：`composite`→`renderer.compose_phone`(anchor/tilt/top_frac/height_frac)、`ai`→`ai_client.phone_screen_replace`+`renderer.compose_ai_phone`(scale/anchor/rotate/offset)；base/screenshot/mockup 全取自 inputs 黑板产物，不碰文件系统。产出 Image。（验收：`.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_place_phone.py`）
- [6b] 新增 `demo/collage_poster/tests/test_handler_place_phone.py`：喂固定 PIL 图断言 composite 模式几何逐像素可复现（复刻旧 test_pipeline 对 `底图_phone` 的断言）；ai 模式 monkeypatch 掉抠屏后断言合成位置。
- [7] 新增 `demo/collage_poster/handlers/__init__.py`：`HANDLERS` 注册表映射 5 个 type→handler 函数，供 engine 注入。

## 验收标准
<!-- 纯 demo 内新增 handlers + 单测，不碰 core/app.py。逐个列出本 plan 新增/触及的测试文件。 -->
- 逐个全绿：`.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_load_asset.py demo/collage_poster/tests/test_handler_pick_person.py demo/collage_poster/tests/test_handler_build_prompt.py demo/collage_poster/tests/test_handler_ai_image.py demo/collage_poster/tests/test_handler_place_phone.py`
- 无回归：`.venv/bin/python -m pytest demo/collage_poster/tests/test_engine.py`（engine 用真实 HANDLERS 表跑通一条最小链）
- handler 是唯一碰 AI/PIL/core 处；`grep -n "import" demo/collage_poster/engine/runner.py` 仍不含任何 handler import（分层不破）

## 执行摘要
All acceptance criteria pass.

## 执行摘要

本 plan 补齐 engine「系统内置的一批能力」——5 个 handler（唯一碰 AI/PIL/core 处），并把 pipeline.py 里的确定性逻辑下沉到对应 handler / `_common.py`（不删 pipeline.py，迁移留待 145/146）。

新增文件：
- `demo/collage_poster/handlers/_common.py` [1]：中性工具 `_fit_cover`（cover 归一，从 pipeline.py 原样搬拷）。绿幕抠图仍留在 ai_client（demo 自留，不用 core/matting）。
- `demo/collage_poster/handlers/load_asset.py` [2]：`handle_load_asset`——`path` 取固定素材，或 `from`+`index` 从 `ctx.shared` 列表字段按下标取；经 `ctx.resolve_asset` 解析；缺文件/越界抛清晰错误；产出 RGBA 图。
- `demo/collage_poster/handlers/pick_person.py` [3]：`handle_pick_person`——按 `params.gender` 直读主工具 `config.ASSETS_DIR/{gender}_models` 池，用 `random.Random(ctx.seed)` 挑选；元信息 `{picked_path,gender,seed}` 挂在图 `.info`；`params.picked_path` 非空则读回不重掷 rng（复现不漂移）。
- `demo/collage_poster/handlers/build_prompt.py` [4]：`handle_build_prompt`——三个命名模板 `portrait_bg`/`clean_bg`/`decorate`（迁 `build_background_prompt`/`render_showcase_bg` hint/`_build_step3_prompt` 拼法）；项目输入（app_desc/slogan）从 `ctx.shared` 读、模板私有风格字段从 params 读；保命约束 `_KEEP_PORTRAIT`/`_KEEP_UNCHANGED` 由命名模板自动追加。
- `demo/collage_poster/handlers/ai_image.py` [5]：`handle_ai_image`——refs 空→`ctx.ai` 文生图、非空→图生图；prompt 完全由 inputs 提供（不拼词不追约束）；`size=="canvas"` 按 `ctx.shared.canvas` 取合法档并 `_fit_cover` 归一，具体档直接透传。
- `demo/collage_poster/handlers/place_phone.py` [6]：`handle_place_phone`——`composite`→`renderer.compose_phone`；`ai`→`ctx.ai.phone_screen_replace`+`renderer.compose_ai_phone`；base/screenshot/mockup 全取自 inputs 黑板产物，不碰文件系统。
- `demo/collage_poster/handlers/__init__.py` [7]：`HANDLERS` 注册表映射 5 个 type→handler。
- 5 个对应单测 + 在 `test_engine.py` 追加「真实 HANDLERS 表跑通最小确定性链」用例。

验收结果：
- 5 个 handler 单测 + engine 无回归：**61 passed**（load_asset 7、pick_person 4、build_prompt 8、ai_image 7、place_phone 5、engine 30）。
- 分层不破：`grep -n "import" engine/runner.py` 不含任何 handler import；engine 层无 PIL/core/ai_client/renderer 导入（干净）。
- handler 是唯一碰 AI/PIL/core 处：AI 出图/贴屏走注入的 `ctx.ai`，PIL 合成走 `renderer`（renderer→core），engine 零感知。
