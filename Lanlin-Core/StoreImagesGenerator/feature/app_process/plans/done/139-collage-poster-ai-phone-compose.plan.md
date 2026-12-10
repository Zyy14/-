---
id: 139-collage-poster-ai-phone-compose
title: renderer 新增 AI 手机叠背景 + pipeline 步骤2 按 phone.mode 分派
depends_on: [138-collage-poster-ai-phone-mockup]
max_retries: 3
---

## 背景 / 目标
138 产出「贴好截图的透明底手机图」。本 plan 把它按指定几何叠到步骤1 的人物+场景背景上，
并让 pipeline 步骤2 按 `phone.mode` 在两条路间分派：`composite`（现有 PIL 确定性贴图，
meetup 等老 pack 继续走）/ `ai`（新分支，调 138 的 phone_screen_replace 再叠背景）。

几何（对话定稿）：手机放**左下角**、**平躺**、**约 2/3 露出画面、1/3 出界（左侧+下方）**，
手机图不必完整显示。用透明底 alpha 直贴，出界部分由画布裁掉。参数走 phone_cfg，给合理默认。

## 具体改动点
- [1] 在 demo/collage_poster/renderer.py 新增 `compose_ai_phone(bg_im, phone_im, phone_cfg) -> Image.Image`：把透明底 phone_im 按 phone_cfg 的几何（缩放占比 + 左下锚定 + 出界偏移 + 可选旋转/倾斜）用 `alpha_composite` 叠到 bg_im 上，出界部分由画布边界自然裁切，返回 RGBA。纯内存不落盘。
- [2] 几何解析：新增内部 helper 把 phone_cfg 的 `scale`（手机宽占画布宽比例，默认约 0.85）、`anchor`（默认 "bottom-left"）、`overflow_x`/`overflow_y`（出界比例，默认让约 1/3 出界）、`rotate`（平躺角度，默认 0，正为顺时针）换算成粘贴坐标；纯几何、同入参恒等出参，附注释说明左下角/2-3 露出的算法。
- [3] 改 demo/collage_poster/pipeline.py 的 `run_deterministic`：读 `pack["phone"].get("mode", "composite")`；`composite` 走现有 `compose_phone`（零改动），`ai` 走「加载 mockup → `ai_client.phone_screen_replace(mockup, shot)` → `renderer.compose_ai_phone(bg_im, phone_im, phone_cfg)`」。mode 未知回退 composite。返回仍是 `{"底图_phone": ...}`。
- [4] mockup 路径解析：新增 `_resolve_mockup(pack)`（仿 `_resolve_screenshot`），读 `pack["phone"]["mockup"]` 相对 demo/collage_poster 解析；ai 模式缺 mockup 时抛清晰 RuntimeError（由上游 persist 落 .error.txt）。
- [5] 在 demo/collage_poster/tests/test_pipeline.py 增用例：构造透明底假手机图，调 `compose_ai_phone` 断言 (a) 输出尺寸==画布，(b) 手机确实落在左下且有出界（画布右上角像素仍为背景色、左下角非背景），(c) 几何 helper 同入参恒等出参。（验收：`.venv/bin/python -m pytest demo/collage_poster/tests/test_pipeline.py -q`）

## 验收标准
- `.venv/bin/python -m pytest demo/collage_poster/tests/test_pipeline.py -q` 全绿（含新增用例）
- 老 pack（meetup，无 phone.mode）仍走 composite 分支，行为零漂移
- `compose_ai_phone` 与几何 helper 为纯内存、确定性（同入参恒等出参）

## 执行摘要
验收通过。所有改动完成。

## 执行摘要

按 plan 完整实现了 collage_poster 的 AI 手机合成分支，四个 Python 改动点全部落地、验收测试全绿。

改动文件：
- `demo/collage_poster/renderer.py`：新增 `_resolve_phone_geom`（[2] 纯几何 helper，把 `scale`/`anchor`/`overflow_x`/`overflow_y`/`rotate` 换算成缩放尺寸+粘贴左上角坐标+旋转角，同入参恒等出参，附左下角/2-3 露出算法注释）与 `compose_ai_phone`（[1] 等比缩放→可选绕中心旋转 expand→全画布透明层 paste 允许负坐标出界→`alpha_composite` 叠背景，出界由画布边界自然裁切，纯内存返回 RGBA）。
- `demo/collage_poster/pipeline.py`：新增 `_resolve_mockup`（[4] 仿 `_resolve_screenshot`，缺 mockup 抛清晰 RuntimeError）；改 `run_deterministic`（[3] 读 `phone.get("mode","composite")`，`composite` 走原 `compose_phone` 零改动、`ai` 走「加载 mockup→`ai_client.phone_screen_replace`→`compose_ai_phone`」，未知回退 composite；返回仍是 `{"底图_phone": ...}`）。
- `demo/collage_poster/tests/test_pipeline.py`：新增 [5] 两个用例——`compose_ai_phone` 断言输出尺寸==画布、右上角仍为背景色/左下角被手机覆盖（左下+出界）；`_resolve_phone_geom` 断言同入参恒等出参且左下锚定的负 paste_x/底部出界/rotate 透传。

验收结果：
- `.venv/bin/python -m pytest demo/collage_poster/tests/test_pipeline.py -q` → **23 passed**（原 21 + 新 2）。
- 老 pack（meetup，无 `phone.mode`）经 `test_run_deterministic_deterministic` 逐像素比对仍走 composite 且行为零漂移。
- `compose_ai_phone` 与几何 helper 为纯内存、确定性。
