---
id: 164-stitch-tiles-handler
title: 新增 stitch_tiles handler，把 N 张单格 bg 硬拼成整幅宽 canvas（slice_tiles 的逆运算）
depends_on: []
max_retries: 3
---

## 背景 / 目标

宽画布分格出图（wide-canvas / tiles）现有 bg 来源是 `ai_image(size="canvas")` 一次性出
整幅 `full_w × h` 底图，靠 prompt 约束跨接缝连续。现需要**新的 bg 来源**：先各自生成
单格宽的 bg（可同张可多张），再横向拼成整幅宽 canvas，之后接入 wide-canvas 现有合成链
（`resolve_layout / place_phone / gen_title / slice_tiles`）——本质是 `slice_tiles` 的逆运算。

目标：新增 `stitch_tiles` handler，把调用方传入的 N 张单格 bg 从左到右**硬拼**成一整幅
`(N × canvas.w) × canvas.h` 宽图。唯一分界在 bg 这一步，下游一行不改。本 plan 只交付
handler 本体 + 注册 + 文档 + 单测，**不产出示例模板、不改 `ai_image`**。

## 具体改动点

- [1] 新建 `demo/collage_poster/handlers/stitch_tiles.py`：`handle_stitch_tiles(ctx, inputs, params)`，
  带模块级文档字符串，风格对齐 `slice_tiles.py`。要点：
  - 拆 `_stitch_images(inputs)`（取 inputs 里所有 Image、按序返回；无图 → `ValueError`；
    非 Image 混入 → `ValueError` 点名类型）与 `_check_count(n, tiles)`（`N != canvas.tiles`
    → `ValueError` 点名实际张数与 `canvas.tiles`）两个小函数。
  - 从 `ctx.shared.canvas` 只读 `canvas.w` / `canvas.h`（单格尺寸）；**绝不用 `full_w` 当输出宽**。
  - 每张入图先 `from ._common import _fit_cover` 归一到 `(canvas.w, canvas.h)`，再 `paste`
    到 `x = i * w`（i 从 0）；输出 RGBA、尺寸 `(N × w) × h`。
  - `N == 1` 干净退化：归一单张返回 `w × h`。
  - 纯 PIL 确定性、不改入图（在拷贝/新建画布上操作）。
- [2] 改 `demo/collage_poster/handlers/__init__.py`：`from .stitch_tiles import handle_stitch_tiles`；
  `HANDLERS` 注册 `"stitch_tiles": handle_stitch_tiles`；加入 `__all__`（第 77 行起的列表）；
  顶部能力表在 `slice_tiles` 行后加一行 `stitch_tiles` 说明。
- [3] 改 `demo/collage_poster/handlers/HANDLERS.md`：§三 增一个 `stitch_tiles` handler 条目
  （契约 + 尺寸归一 + N==tiles 校验理由 + 硬拼不羽化）；§五 handler 数 19→20、类型全表加一项。
- [4] 新建 `demo/collage_poster/tests/test_handler_stitch_tiles.py`（验收：`.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_stitch_tiles.py`）：
  - 变长 N（2/3/6）：拼接张数与尺寸 `(N×w)×h` 正确、逐像素落到正确的 `x = i*w` 条带；
  - 逆运算：`stitch(slice(wide))` 逐像素等于 wide（与 `slice_tiles` 配对）；
  - 归一：喂非标准尺寸（如 1456×3152）也能拼成精确 `(N×w)×h`；
  - `N == 1` 干净退化，逐像素等于归一后的单张；
  - `N != canvas.tiles` → 报错并点名两个数；
  - inputs 契约（无图 / 非图类型 / 单值与 `[单值]` 等价）；
  - 确定性（复跑逐像素一致）、不改入图；
  - 像素比对一律先 `convert("RGB")`（Pillow 12 `getbbox()` 对 RGBA 默认 `alpha_only=True` 的坑）。

## 验收标准
- `.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_stitch_tiles.py` 全绿
- 无回归（逆运算配对，一并保 slice 侧）：`.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_stitch_tiles.py demo/collage_poster/tests/test_handler_slice_tiles.py` 全绿
- `python -c "from demo.collage_poster.handlers import HANDLERS; assert 'stitch_tiles' in HANDLERS"` 无报错

## 执行摘要
All acceptance criteria pass: stitch_tiles 20 passed, paired with slice_tiles 36 passed, HANDLERS assertion ok.


---

## 执行摘要

新增 `stitch_tiles` handler —— `slice_tiles` 的逆运算：把调用方传入的 N 张单格 bg 从左到右硬拼成一整幅 `(N × canvas.w) × canvas.h` 宽图，作为 wide-canvas 方案的**另一条 bg 来源**（不再依赖 `ai_image(size="canvas")` 一次性出整幅底图），下游 `resolve_layout / place_phone / gen_title / slice_tiles` 一行不改。`core/` 零改动，未产出示例模板、未改 `ai_image`。

**改了 4 个文件**（2 新增 + 2 修改）：

- 新增 `handlers/stitch_tiles.py` — `handle_stitch_tiles(ctx, inputs, params) -> Image`。拆 `_stitch_images`（取所有 Image、按序返回；无图/非图混入点名报错）与 `_check_count`（`N != canvas.tiles` 点名两个数报错）。只读单格 `canvas.w`/`canvas.h`，**绝不用 `full_w` 当输出宽**（输出宽由入图张数 N 决定，用 full_w 会绕过 N!=tiles 校验）；每张先 `_fit_cover` 归一到 `(w,h)` 再 `paste` 到 `x=i*w`；输出 RGBA `(N×w)×h`；`N==1` 干净退化。纯 PIL 确定性，`convert("RGBA")` 保证不改入图。
- `handlers/__init__.py` — import + `HANDLERS` 注册 + `__all__` + 顶部能力表加一行。
- `handlers/HANDLERS.md` — §三加 §12b 条目（契约/尺寸归一/N==tiles 校验理由/硬拼不羽化/N==1 退化），计数 19→20（三处：intro、§三标题、§五全表并追加 `stitch_tiles`）。
- 新增 `tests/test_handler_stitch_tiles.py` — 20 例：变长 N(2/3/6) 张数+尺寸+逐像素落带、左到右顺序、逆运算 `stitch(slice(wide))==wide`（含 2/3/8 参数化）、非标准尺寸归一、N==1 退化两态、N!=tiles 点名报错、inputs 契约、确定性+不改入图。像素比对一律先 `convert("RGB")` 避开 Pillow 12 `alpha_only` 坑，并含探针自检证比对函数真能抓差异。

**验收结果**（全部实跑通过）：
- `test_handler_stitch_tiles.py` — **20 passed**。
- 无回归（逆运算配对）：`test_handler_stitch_tiles.py + test_handler_slice_tiles.py` — **36 passed**。
- `python -c "... assert 'stitch_tiles' in HANDLERS"` — 无报错。
