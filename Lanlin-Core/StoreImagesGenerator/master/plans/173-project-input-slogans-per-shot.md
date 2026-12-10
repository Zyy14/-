---
id: 173-project-input-slogans-per-shot
title: 数据层+分发——ProjectInput 加可选 slogans 数组，gen_title 按 slogan_index 取每张截图对应文案
depends_on: []
max_retries: 3
---

## 背景 / 目标
现在项目库（170 建的 `projects/*.json` → `ProjectInput`）只有单个 `slogan` 字符串；多格模板（four-panel/wide-canvas）的「每格一句标题」是靠模板里每个 `gen_title` 的 `params.text` **写死**实现的（`handlers/gen_title.py:_resolve_text`：`params.text` 非空则用、否则回落 `shared.slogan`）。用户要「一张截图对应一句 slogan」，且文案写在项目 JSON 里。

设计契约（已与用户确认）：
- **保留 `ProjectInput.slogan: str`（单串、非空）不动**——24 个既有测试都用 `slogan="..."` 关键字构造，绝不能改成数组，否则全线回归。
- **新增可选 `ProjectInput.slogans: tuple[str,...] = ()`**：默认空（行为同现在）；非空时每项须非空字符串。语义：`slogans[i]` = 第 i 张截图的文案（与 `screenshots` 平行）。
- `gen_title._resolve_text` 优先级改为：`params.text`（模板显式写死，最高）> `params.slogan_index` 指向的 `shared.slogans[N]` > `shared.slogan`（全局回落）。`slogan_index` 越界或 `slogans` 不够长 → 回落 `slogan`，不抛。

本 plan 只做引擎数据结构 + server 读取 + 分发逻辑；示例项目补数据、模板接线留给 174。老模板不给 `slogan_index`、老项目不给 `slogans` 时，行为逐像素不变。

## 具体改动点
- [1] 改 `demo/collage_poster/engine/project_input.py`：`ProjectInput` 新增字段 `slogans: tuple[str, ...] = ()`（放在 `slogan` 之后、有默认值故不破坏既有位置/关键字构造）。`__post_init__` 追加校验：`slogans` 必须是 tuple（非 tuple 抛 ValueError）；非空时每项须非空字符串（仿现有 screenshots 校验）；**允许为空 tuple**（默认，兼容老项目）。同步更新类 docstring 的字段说明（新增 slogans：与 screenshots 平行的每张文案，可空）。
- [2] 改 `demo/collage_poster/server.py:_project_input`：从 `project` dict 读 `slogans`——`slogans=tuple(project.get("slogans") or ())`，传给 ProjectInput。项目 JSON 无 `slogans` 键时自然为空 tuple，行为不变。
- [3] 改 `demo/collage_poster/handlers/gen_title.py:_resolve_text`：在「`params.text` 非空则优先」之后、「回落 `shared.slogan`」之前，插入 `slogan_index` 分支——`idx = params.get("slogan_index")`；若 `idx` 是有效 int 且 `0 <= idx < len(shared.slogans)` 且 `shared.slogans[idx].strip()` 非空，则返回 `shared.slogans[idx]`；否则继续回落到 `shared.slogan`。更新该函数 docstring 说明三级优先级。
- [4] 自检：`.venv/bin/python -c "from demo.collage_poster.engine import ProjectInput, Canvas; p=ProjectInput(project_name='a',app_desc='b',slogan='c',screenshots=('s.png',),canvas=Canvas(1290,2796),slogans=('x','y')); print(p.slogans)"` 应打印 `('x', 'y')`；不传 slogans 时 `p.slogans` 应为 `()`。

## 验收标准
<!-- 改动触及 engine/project_input.py（数据契约）+ handlers/gen_title.py（分发）+ server._project_input（读取）。下列测试直接测 _resolve_text 与 ProjectInput 构造/引擎跑通，验证保留 slogan 零回归。禁止裸全量 pytest。 -->
- `.venv/bin/python -m pytest tests/test_handler_gen_title.py` 全绿（`_resolve_text` 老行为——无 slogan_index 时回落 slogan——不破，新增 slogan_index 分支可加断言）
- 无回归：`.venv/bin/python -m pytest tests/test_engine.py tests/test_engine_reproduce.py` 全绿（这两个用 `slogan="..."` 关键字构造 ProjectInput，验证保留字段零回归）
- 步骤 [4] 自检输出符合预期

## 执行摘要
server.py was already modified at session start (plans 170/171), so its large diff is pre-existing. My change is the single `slogans=` line — confirmed present. All three change points are in place and every acceptance command passed.

## 执行摘要

plan 173 完整实现：给项目库加了「每张截图一句 slogan」的数据通路，`slogan` 单串字段完整保留，老项目/老模板逐像素零漂移。`core/` 零改动。

**改了 3 个文件：**

- `demo/collage_poster/engine/project_input.py` — `ProjectInput` 在 `canvas` 之后新增可选字段 `slogans: tuple[str, ...] = ()`（放末位、有默认值，既有位置/关键字构造不破）。`__post_init__` 追加校验：非 tuple 抛 `ValueError`；非空时每项须非空字符串（仿 screenshots 校验）；空 tuple 合法（默认，兼容老项目）。类 docstring 补 `slogans` 字段说明。
- `demo/collage_poster/handlers/gen_title.py` — `_resolve_text` 优先级改为三级：`params.text`（写死，最高）> `params.slogan_index` 指向的 `shared.slogans[N]` > `shared.slogan`（全局回落）。`slogan_index` 须为真 int（`bool` 排除）、在范围内且该项 strip 后非空才用，否则回落 `slogan`、不抛。docstring 同步更新三级优先级。
- `demo/collage_poster/server.py` — `_project_input` 加 `slogans=tuple(project.get("slogans") or ())`，无键自然为空 tuple。

**验收结果（全部实跑通过）：**

- `pytest tests/test_handler_gen_title.py` — **76 passed**（`_resolve_text` 老行为不破）。
- 无回归 `tests/test_engine.py` — **41 passed**；`tests/test_engine_reproduce.py` — **7 passed**（4m47s，真实整套复现，验证保留 `slogan` 关键字构造零回归）。
- 步骤 [4] 自检：传 `slogans=('x','y')` 打印 `('x', 'y')`，不传打印 `()`，符合预期。

`git diff` 中本 plan 三个目标文件均含预期改动；`server.py` 的大 diff 为 170/171 遗留（会话起始 git status 即为 M），我只加了一行 `slogans=`。
