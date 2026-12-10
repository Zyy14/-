---
id: 142-engine-blackboard-runner
title: 建 engine 三件套（Context 黑板 + runner + schema 校验 + ProjectInput + seed）
depends_on: []
max_retries: 3
---

## 背景 / 目标

`demo/collage_poster/pipeline.py` 把步骤骨架写死，新增风格必回代码加分支。本 plan 先立
「通用执行器」骨架：engine 对具体业务零感知，只认 step 的 `type/inputs/params` 和 `HANDLERS`
注册表，按序在黑板上跑。这是三层抽象（templates→handlers→engine）的地基，先有骨架，handler 与
模板迁移由后续 plan 接。本 plan **不实现任何 handler**（用假注册表测执行循环）。

## 具体改动点
- [1] 新增 `demo/collage_poster/engine/__init__.py`：包初始化，导出 `Context` / `run` / `load_template` / `ProjectInput` / `Canvas`。
- [2] 新增 `demo/collage_poster/engine/project_input.py`：`Canvas`（frozen dataclass，w/h，构造校验为正）+ `ProjectInput`（frozen dataclass：project_name/app_desc/slogan/screenshots: tuple[str,...]/canvas: Canvas；构造即校验缺字段/类型/空值报错）。字段名对齐主工具命名。
- [3] 新增 `demo/collage_poster/engine/context.py`：`Context`（黑板）持 `shared: ProjectInput`、`products: dict[str, Any]`、`ai`（口子1，注入的 AI 能力）、`resolve_asset`（口子2，路径解析回调）、`seed`（run-level）。products 只增不改（重复 id 报错）。
- [4] 新增 `demo/collage_poster/engine/schema.py`：`load_template(path)` 读 JSON + 校验——每个 step 有唯一 `id`、`type` 在传入的已知 type 集合内、`inputs` 引用的 id 在它之前的 step 已存在（禁前向/环引用）、`outputs` 每项点名的 id 存在。任一不满足抛 `ValueError` 带清晰定位。
- [5] 新增 `demo/collage_poster/engine/runner.py`：`run(template, shared, *, ai, resolve_asset, seed=None)`——构造 Context、seed 缺省则派生一个 run-level seed、按序 `resolve_inputs`(id→黑板真值，支持 str 与 id 列表两种形态)→取 `HANDLERS[type]`→执行→存回 `products[id]`、末尾 `collect_outputs` 按 `template["outputs"]` 有序收集，返回内存结果对象（含 outputs 顺序 + seed）。engine 不 import 任何 handler，`HANDLERS` 由参数或模块级可注入表提供，便于单测塞假 handler。
- [6] 新增 `demo/collage_poster/tests/test_engine.py`：喂假 handler 表覆盖 inputs 解析（单 id / id 列表 / 缺 id 报错）、outputs 有序收集、schema 校验（未注册 type / 前向引用 / outputs 点名不存在 / 重复 id 均报错）、seed 传递与派生可复现（同 seed 同结果）、ProjectInput/Canvas 构造校验（缺字段/非正 w/h 报错）。（验收：`.venv/bin/python -m pytest demo/collage_poster/tests/test_engine.py`）

## 验收标准
<!-- 纯 demo 内新增，不碰 core/app.py，无主工具回归面。只测新增 engine 的确定性行为。 -->
- `.venv/bin/python -m pytest demo/collage_poster/tests/test_engine.py` 全绿
- `demo/collage_poster/engine/` 下 runner.py 不出现任何 `import ...handlers`（`grep -n "handlers" demo/collage_poster/engine/runner.py` 无业务 handler import）
- ProjectInput 为 frozen（对实例赋值抛 `FrozenInstanceError`），构造缺字段/类型错当场报错

## 执行摘要
所有步骤完成并通过验收。


执行摘要：新增 `demo/collage_poster/engine/` 包，立起对业务零感知的通用执行器骨架（本 plan 不实现任何 handler）。包含 `project_input.py`（frozen 的 Canvas + ProjectInput，构造即校验）、`context.py`（黑板 Context，products 只增不改）、`schema.py`（模板结构校验：id 唯一 / type 已注册 / 禁前向引用 / outputs 点名存在）、`runner.py`（`run(...)` 按序解析 inputs→取 handler→存产物→有序收集 outputs，HANDLERS 为可注入表，engine 不 import 任何业务 handler）、`__init__.py`（导出）与 `tests/test_engine.py`（29 用例）。

验收：`pytest demo/collage_poster/tests/test_engine.py` → 29 passed；runner.py 无任何 `import ...handlers` 业务导入；ProjectInput/Canvas 为 frozen，缺字段/类型错/非正尺寸当场报错。
