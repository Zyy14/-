---
id: 158-slice-tiles-handler
title: 新增 slice_tiles handler 切宽图为 4 张，server.py outputs 认列表落盘
depends_on: [154-canvas-tiles-full-w]
max_retries: 3
---

## 背景 / 目标
design §六：宽画布构图完成后，最后一步把 5160×2796 切成 4 张 1290×2796 交付。这是本方案
**唯一新增的 handler**——元素跨接缝是白拿的（design §三），不需要新摆位 handler。

`server.py:138` 现假设每个 outputs id 对应**一张**图；`slice_tiles` 产出列表，故落盘处要认列表。
四个现有模板 outputs 全是单图 id，走原分支、落盘文件名一个字不变。

## 具体改动点
- [1] 新增 `demo/collage_poster/handlers/slice_tiles.py`：`handle_slice_tiles(ctx, inputs, params) -> list[Image.Image]`。取 inputs 里唯一一张 Image（沿用 `resolve_layout._first_image` 那套「无图/类型不对当场点名」的口径）；按 `ctx.shared.canvas` 的 `w`/`h`/`tiles` 切 `crop((i*w, 0, (i+1)*w, h))`，返回 `tiles` 张、按 tile 序从左到右。纯 PIL 确定性、不调 AI。
- [2] 同文件加宽度校验：入图宽 ≠ `canvas.full_w` → 抛 `ValueError` 点名实际宽与期望宽（不默默切歪），口径同 `load_asset` 缺文件。高度不等于 `canvas.h` 时同样点名。模块头 docstring 写明 inputs/产物契约。
- [3] 注册：`demo/collage_poster/handlers/__init__.py` 加 import、`HANDLERS["slice_tiles"]`、`__all__`，并在模块头的 type→handler 表格补一行；`demo/collage_poster/handlers/HANDLERS.md` 补条目（含模板写法示例 `{"id":"tiles","type":"slice_tiles","inputs":["wide_final"]}`）。
- [4] 改 `demo/collage_poster/server.py:138` 交付图落盘循环：产物是 `list` 时展开成 `01_tiles_1.png`…`04_tiles_4.png`（`{i:02d}_{oid}_{j}.png`，i 为 outputs 序号、j 为 1 起的片序）；是单图则照旧 `{i:02d}_{oid}.png`。debug_outputs 分支（`:145`）保持只认单图——宽图本身是单图，走现成机制落 `dbg_wide_final.png`，不新增机制。
- [5] 顺手确认 `_persist_snapshot`（`server.py:169`）对 list 产物不炸：它 `getattr(val, "info", None)` 取 picked_path，list 没有 `.info` 返回 None、自然跳过，无需改；`_persist_prompts` 只收 `str` 产物，同样不受影响。在步骤里跑一次实际验证而非只读代码。
- [6] 新写 `demo/collage_poster/tests/test_handler_slice_tiles.py`：切片正确性——`tiles=4` 时返回 4 张、各张 `size == (1290, 2796)`；第 i 张像素 == 大图 `[i*w:(i+1)*w]` 逐像素相等。**比对前须 `convert('RGB')`**——Pillow 12 的 `getbbox()` 对 RGBA 默认 `alpha_only=True`，否则像素相等断言恒过、测试是假的（见 `test_engine_reproduce.py` 的既有坑）。再补：入图宽 ≠ `full_w` 抛 `ValueError`；`tiles=1` 时返回 1 张且等于原图；inputs 无图/类型不对抛 `ValueError`。（验收：`.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_slice_tiles.py`）
- [7] 自检：`git diff --stat` 仅含 `handlers/slice_tiles.py`(新)、`handlers/__init__.py`、`handlers/HANDLERS.md`、`server.py`、`tests/test_handler_slice_tiles.py`(新)。

## 验收标准
<!-- 范围 = 新 handler 自身 + 注册表上游（engine 按 HANDLERS 分派）。server.py 落盘 demo 无测试，靠步骤 5/6 的实跑 + 159 画廊人眼。禁裸全量、不跑根 tests/。 -->
- `.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_slice_tiles.py` 全绿，含切片逐像素正确性（已 `convert('RGB')`）、宽度不符报错、`tiles=1` 退化
- 无回归（注册表 / 分派上游）：`.venv/bin/python -m pytest demo/collage_poster/tests/test_engine.py demo/collage_poster/tests/test_engine_reproduce.py` 全绿
- 现有模板落盘文件名零变化：跑一套现有模板（或用最小模板模拟单图 outputs），产物仍为 `01_<oid>.png` 形式
- `python -c "from demo.collage_poster.handlers import HANDLERS; assert 'slice_tiles' in HANDLERS"` 通过（或等价 import 自检）

## 执行摘要
## 执行摘要

宽画布方案的最后一步已落地：`slice_tiles` 把整幅宽图切成 `canvas.tiles` 张上架图，`server.py` 的交付图落盘循环认列表产物。四个现有模板走原分支，文件名一个字没变。

改了 5 个文件（2 新增 + 3 修改）：

- 新增 `demo/collage_poster/handlers/slice_tiles.py` — 取 inputs 第一张 Image、校验尺寸恰为 `full_w × h`、`crop` 出 tiles 张从左到右。纯 PIL 确定性，不碰 AI 与文件系统。
- `handlers/__init__.py` — import + `HANDLERS` + `__all__` + 模块头表格。
- `handlers/HANDLERS.md` — 补第 11 条（模板写法示例、报错约定、落盘命名、`tiles==1` 退化），并把「二」的 `canvas` 一行更新成 `Canvas(w,h,tiles)` 说明 `full_w`。
- `server.py:145` — 列表产物展开成 `NN_<oid>_j.png`，单图照旧。
- 新增 `tests/test_handler_slice_tiles.py` — 16 例。

验收：新测试 16 passed；`test_engine.py` 41 passed、`test_engine_reproduce.py` 7 passed（3m39s 真实整套复现）；`HANDLERS` 注册自检通过。步骤 4/5 用临时脚本实跑 `_run_one_set` 验证——宽模板落 `01_tiles_1..4.png` 且四张与大图条带逐像素相等，单图模板仍是 `01_shot1.png`，`_persist_snapshot` / `_persist_prompts` 对 list 产物不炸；脚本与临时产物已清理。

两点值得知道：一是把 crop 起点故意 +1 像素做变异验证，16 例里 5 例立刻红，证明像素断言没踩 Pillow 12 `getbbox()` 的 `alpha_only=True` 假过坑；二是画廊 `_scan_runs` 按文件名排序，切片天然按片序展示，无需改动。
