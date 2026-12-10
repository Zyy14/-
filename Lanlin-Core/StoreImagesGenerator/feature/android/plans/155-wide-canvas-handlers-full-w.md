---
id: 155-wide-canvas-handlers-full-w
title: 产整幅图的 handler 改读 canvas.full_w（photo_collage / ai_image / overlay_foreground / gen_cards）
depends_on: [154-canvas-tiles-full-w]
max_retries: 3
---

## 背景 / 目标
design §五 的判据：**产出整幅图 → 读 `full_w`；算某格里的东西该摆哪 → 读 `w`**。
本 plan 把四处「产整幅图」的读取口径切到 `full_w`，让宽画布下背景/前景/卡片层都按 5160 宽产出。
`resolve_layout.py:46` 属于「算单格内几何」，**本 plan 不动**（归 156）。

`tiles` 缺省 1 时 `full_w == w`，故四个现有模板逐像素零漂移——这是本 plan 的主要护栏。

## 具体改动点
- [1] 改 `demo/collage_poster/handlers/photo_collage.py:153`：`cw, ch = canvas.full_w, canvas.h`。下游 `oversize`/`gap`/旋转后中心裁回都按 `cw` 走，自动适配宽画布。同步更新模块头 docstring「产物尺寸 = `ctx.shared.canvas`」的措辞为整幅宽×高。（验收：`.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_photo_collage.py`）
- [2] 改 `demo/collage_poster/handlers/ai_image.py:62-70`：`size == "canvas"` 分支里 `canvas_wh = (canvas.full_w, canvas.h)`，`canvas_to_size` 也传 `full_w`。注意 `_fit_cover` 目标尺寸随之变宽——这正是「AI 出合法档后放大到 5160」的预期路径（design 决策 B：背景过 AI、放大不伤）。具体档分支不动。（验收：`.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_ai_image.py`）
- [3] 改 `demo/collage_poster/handlers/overlay_foreground.py:64-65`：`canvas_to_size(canvas.full_w, canvas.h)`。base 本身已是宽图、不进 AI，`compose_foreground` 按 base 尺寸贴，无需再改。（验收：`.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_overlay_foreground.py`）
- [4] 改 `demo/collage_poster/handlers/gen_cards.py:85,107`：`canvas_to_size(canvas.full_w, canvas.h)` 与 `Image.new("RGBA", (canvas.full_w, canvas.h), ...)` 那层空卡片层（它是整幅图层，按判据归 `full_w`）。该 handler 是 design 写作后新增的，故设计文档表格未列，判据同源。
- [5] 各 handler 测试补一条 `tiles=4` 用例：断言产物宽 == `canvas.full_w`（5160）、高 == `canvas.h`；并保留/新增 `tiles` 缺省时宽 == 1290 的零漂移断言。`gen_cards` 无独立测试文件时，用 `tests/test_compose_cards.py` 里已有的 fixture 口径补，或就近新建 `test_handler_gen_cards.py` 的最小用例（只验尺寸、不调真 AI，沿用各文件现成的 fake ai client）。
- [6] 自检：`git diff --stat` 仅含上述 4 个 handler + 其测试文件；跑本 plan 验收命令全绿。

## 验收标准
<!-- 范围 = 四个改动 handler 各自的 test_handler_*.py + 直接调它们的 engine 测试。禁裸全量、不跑根 tests/（core 零改动）。 -->
- `.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_photo_collage.py demo/collage_poster/tests/test_handler_ai_image.py demo/collage_poster/tests/test_handler_overlay_foreground.py demo/collage_poster/tests/test_compose_cards.py` 全绿
- 无回归（直接上游）：`.venv/bin/python -m pytest demo/collage_poster/tests/test_engine.py demo/collage_poster/tests/test_engine_reproduce.py` 全绿
- `tiles=4` 时四处产物宽均为 5160；不写 `tiles` 时宽仍为 1290（零漂移，逐值断言）

## 执行摘要
## 执行摘要

四处「产整幅图」的读取口径已全部切到 `canvas.full_w`，`tiles` 缺省 1 时逐像素零漂移。

改了 8 个文件（4 个 handler + 4 个测试）：

- `handlers/photo_collage.py:163` — `cw, ch = canvas.full_w, canvas.h`。下游 `oversize`/`gap`/旋转后中心裁回全部按 `cw` 走，无需逐处再改。模块头 docstring 措辞改为整幅宽×高。
- `handlers/ai_image.py:68,70` — `size == "canvas"` 分支的 `canvas_wh` 与 `canvas_to_size` 都按 `full_w`。具体档分支一字未动。
- `handlers/overlay_foreground.py:68` — `canvas_to_size(canvas.full_w, canvas.h)`。`compose_foreground` 按 base 尺寸贴，未改。
- `handlers/gen_cards.py:87,110` — 取档与空卡片层 `Image.new` 都按 `full_w`。
- 四个测试文件各补 2~3 例：`tiles=4` 断言产物宽/取档宽 == 5160（或 1200）、高不变；并新增「不写 `tiles` → 宽 == 单格宽」的逐值零漂移断言。每条 `tiles=4` 用例先断言 `(canvas.w, canvas.full_w)` 钉住前提。`gen_cards` 无独立测试文件，按 plan 写进 `test_compose_cards.py`，复用该文件现成的 `_canvas_with_blobs` 造抠绿前景，AI 走本地 `_AIStub`。

验收结果：

- plan 验收命令四个文件 **44 passed**（原 35 + 新 9）。
- 无回归（直接上游）：`test_engine.py` 41 passed、`test_engine_reproduce.py` 7 passed（5m21s，真实整套复现）。
- 另按「grep 反查引用被改模块的测试」补跑三个命中文件：`test_template_card_fan.py` + `test_template_pixelart_cards.py` + `test_handler_build_prompt.py` **47 passed**（2m14s）——两个模板测试走真实 HANDLERS 全链路，是这四个 handler 最直接的上游。

改动边界自检：`grep "canvas\.\(w\|full_w\)"` 确认四个 handler 内已无残留的整幅场景读 `w`；`resolve_layout.py:46` 仍读单格 `w`（属「算单格内几何」，按 plan 归 156），未动。git 差异只含上述 8 个文件——其中 4 个是会话起始就 untracked 的新文件，故不出现在 `git diff --stat` 里，另用 `git status --porcelain` 核对。

一点差异：`photo_collage` 的新测试沿用该文件既有的 300×600 小画布，`tiles=4` 即 1200 宽而非 5160。验的是「宽 == `full_w` 而非 `w`」这个判据本身，与 5160 等价；另三处按真实 1290×2796 验到 5160。
