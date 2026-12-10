---
id: 149-resolve-layout-handler
title: 新增 resolve_layout handler（几何真源单点产出，无 AI）
depends_on: []
max_retries: 3
---

## 背景 / 目标
普通展示图（sc2/3/4、meetup final）相对主工具 showcase 缺「布局系统」：截图矩形与标题
位置应同源于一个 `Layout` 对象。设计方案甲——新增独立 `resolve_layout` step 作几何真源，
产出 `{layout_id, frame, headline_center}` 存黑板，供下游 `place_phone` 与 `gen_title`
共读，天然同源、不在两处重算。本 plan 只立这块无 AI 的地基。

## 具体改动点
- [1] 新增 `demo/collage_poster/handlers/resolve_layout.py`：`handle_resolve_layout(ctx, inputs, params)`。
  - 从 inputs 取截图产物（RGBA 图），读 `app_size = 图.size`（原始宽高）。
  - `canvas = (ctx.shared.canvas.w, ctx.shared.canvas.h)`（画布尺寸从 shared 取，字段名以现有 context/schema 为准，读代码确认）。
  - `layout = core.layouts.get_layout(params["layout_id"])`；未知/缺省 id 回退 `core.layouts.DEFAULT_LAYOUT_ID`（读 core.layouts 确认常量名与 get_layout 的回退行为）。
  - `frame = layout.app_frame(canvas, app_size)` → `(ax, ay, aw, ah)`。
  - `center = layout.headline_box(canvas, frame)`（或 `layouts.resolve_headline_center`，以 core 公开 API 实际签名为准）→ `(cx, cy)`。
  - 产出 dict `{"layout_id": <解析后的实际 id>, "frame": (ax,ay,aw,ah), "headline_center": (cx,cy)}`。
  - 只调 core **公开** API，不 import core 私有函数（守 demo 隔离约定）。
- [2] 在 `demo/collage_poster/handlers/__init__.py` 注册：import `handle_resolve_layout`，加进 `HANDLERS["resolve_layout"]` 与 `__all__`，并在文件顶部 handler 表注释补一行 `resolve_layout`。
- [3] 新增 `demo/collage_poster/tests/test_handler_resolve_layout.py`：
  - 固定截图尺寸 + `layout_id` → 断言产出的 `frame`/`headline_center` 为确定性固定值（与直接调 core.layouts 计算的一致）。
  - 未知 `layout_id` → 回退 DEFAULT，产出仍合法。
  - `canvas` 确实从 shared 取（构造带 canvas 的假 ctx 验证）。
  （验收：`.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_resolve_layout.py`）

## 验收标准
- `.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_resolve_layout.py` 全绿
- 无回归：`.venv/bin/python -m pytest demo/collage_poster/tests/test_engine.py`（真实 HANDLERS 表含 resolve_layout，最小链跑通）

## 执行摘要
## 执行摘要

方案甲的几何地基已落地。新增无 AI 的 `resolve_layout` step，把截图矩形与标题中心收敛到一次 `core.layouts` 调用，产出存黑板供下游 `place_phone` / `gen_title` 共读，不在两处重算。

改了什么：

- 新增 `demo/collage_poster/handlers/resolve_layout.py:42` — `handle_resolve_layout` 从 inputs 首张截图读 `app_size`，`canvas` 取 `ctx.shared.canvas.(w,h)`，经 `layouts.get_layout` / `layout.app_frame` / `layout.headline_box` 产出 `{layout_id, frame, headline_center}`。`layout_id` 取解析后的 `layout.id`（产出即事实），未知/空/None/缺省由 core 自身回退 `DEFAULT_LAYOUT_ID`。只 import `core.layouts` 公开包，不碰 core 私有函数、不碰 `ctx.ai` 与文件系统。
- 改 `demo/collage_poster/handlers/__init__.py` — 注册进 `HANDLERS` 与 `__all__`，顶部 handler 表注释补一行。
- 新增 `demo/collage_poster/tests/test_handler_resolve_layout.py` — 14 例：与 core 直调逐值一致 + 固定值钉死、复跑一致、未知 id 四态回退、canvas 确从 shared 取、app_size 确从截图取、inputs 契约报错。
- 改 `demo/collage_poster/tests/test_engine.py` — 加真实 HANDLERS 的 `load_asset → resolve_layout` 最小链测试。

验收：`test_handler_resolve_layout.py` 14 passed，`test_engine.py` 32 passed。顺带跑 `demo/collage_poster/tests/` 全包 122 passed，无回归，`core/` 零改动。

一处我的初始假设被实测推翻并已修正：原想断言「吸底布局标题中心更靠上」，实际 `phone_bottom` 屏高更小（0.75）→ 上空白带更大 → 中心反而更靠下（306 vs `centered_top` 的 234）。测试已改为对齐 core 直调值，不猜方向。
