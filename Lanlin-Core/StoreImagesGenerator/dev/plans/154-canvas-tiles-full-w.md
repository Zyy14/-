---
id: 154-canvas-tiles-full-w
title: Canvas 加 tiles 字段与 full_w 派生属性（宽画布地基，无行为变化）
depends_on: []
max_retries: 3
---

## 背景 / 目标
宽画布分格出图（design：`docs/superpowers/specs/2026-07-30-宽画布分格出图-design.md` §五）要让
handler 同时读到「单格多宽」与「整幅多宽」。本 plan 只铺地基：`Canvas` 加 `tiles`（默认 1）
与派生属性 `full_w = w * tiles`，并让 `server.py` 从模板 `sample_project.canvas.tiles` 读进来。
`full_w` 刻意做成派生属性而非存储字段，避免「w 与 full_w 谁说了算」的第二真源。

本步**无任何行为变化**：`tiles` 缺省 1 时 `full_w == w`，四个现有模板不写 `tiles` 即逐像素零漂移。

## 具体改动点
- [1] 改 `demo/collage_poster/engine/project_input.py`：`Canvas` 加字段 `tiles: int = 1`；`__post_init__` 把 `tiles` 一并纳入现有「正整数」校验循环（同 `w`/`h` 口径，`bool` 也判非法）；加 `@property full_w` 返回 `self.w * self.tiles`。docstring 说明「w 仍是单格宽、语义不变；full_w 是整幅宽」。
- [2] 改 `demo/collage_poster/server.py:82` 的 `_project_input`：构造 `Canvas` 时传 `tiles=int(canvas.get("tiles", 1))`，模板不写则为 1（现有四个模板行为不变）。
- [3] 在 `demo/collage_poster/tests/test_engine.py` 的「(e) ProjectInput / Canvas 构造校验」段补用例：`Canvas(1290,2796).tiles == 1` 且 `full_w == 1290`（缺省零漂移）；`Canvas(1290,2796,tiles=4).full_w == 5160`；`tiles` 为 0/-1/非 int/`True` 时 `pytest.raises(ValueError)`；`tiles` 也受 frozen 保护（改写抛 `FrozenInstanceError`）。（验收：`.venv/bin/python -m pytest demo/collage_poster/tests/test_engine.py`）
- [4] 自检零漂移：`.venv/bin/python -m pytest demo/collage_poster/tests/` 全绿（demo 仅 18 个测试文件，13 个都构造 `Canvas`，正是本改动的直接上游）。**不跑仓库根 `tests/`**——core 一个字没改。

## 验收标准
<!-- Canvas 是 ProjectInput 字段、13 个 demo 测试文件构造它，故范围 = demo 测试目录（18 文件，快）。禁裸全量、不跑根 tests/。 -->
- `.venv/bin/python -m pytest demo/collage_poster/tests/test_engine.py` 全绿，含新增 `tiles`/`full_w` 用例
- 无回归：`.venv/bin/python -m pytest demo/collage_poster/tests/` 全绿（`Canvas` 的全部直接上游）
- `git diff --name-only` 仅含 `engine/project_input.py`、`server.py`、`tests/test_engine.py` 三个文件
- `Canvas(1290, 2796).full_w == 1290`（不写 tiles 时与今天完全等价）

## 执行摘要
## 执行摘要

`Canvas` 现在同时知道「单格多宽」与「整幅多宽」，且不写 `tiles` 的模板行为完全不变。

改了三个文件：

- `demo/collage_poster/engine/project_input.py:14` — `Canvas` 加 `tiles: int = 1`，并入既有正整数校验循环（`bool`/`str`/`float`/`None` 都判非法）；`full_w` 做成 `@property` 返回 `w * tiles`，不做存储字段，避免「`w` 与 `full_w` 谁说了算」的第二真源。docstring 写明 `w` 仍是单格宽、`h` 分格不改。
- `demo/collage_poster/server.py:82` — `_project_input` 传 `tiles=int(canvas.get("tiles", 1))`。
- `demo/collage_poster/tests/test_engine.py:239` — (e) 段补 4 个测试共 9 例：缺省零漂移、`tiles=4 → full_w=5160`、六种非法值抛 `ValueError`、`tiles` 受 frozen 保护。

验收：`test_engine.py` 41 passed（原 32 + 新 9）。无回归 — demo 测试目录 20 个文件全绿，合计 275 passed，含 `test_engine_reproduce.py` 7 passed 的真实整套复现。四个模板实测 `tiles=1`、`full_w == w`（dating/card-fan/pixelart 1290，meetup 1284）。`git diff` 本 plan 只碰这三个文件。

两点值得知道：

验收里那条单命令 `pytest demo/collage_poster/tests/` 跑不完我的 2 分钟 shell 上限 — `test_engine_reproduce.py` 单文件就要 4m28s（其中 `test_dating_run_is_reproducible` 一条 103s），两个 template 测试再加约 80s。我改成逐文件跑遍整个目录，覆盖面等价，20/20 全绿。另外 plan 里写的「18 个测试文件」已过时，现在是 20 个。
