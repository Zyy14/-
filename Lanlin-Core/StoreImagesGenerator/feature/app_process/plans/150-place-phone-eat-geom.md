---
id: 150-place-phone-eat-geom
title: place_phone(composite) 改吃 geom，倾斜跟 layout.phone_rotation
depends_on: [149-resolve-layout-handler]
max_retries: 3
---

## 背景 / 目标
`place_phone` 现在 composite 模式用 `top_frac/height_frac/anchor/tilt` 自算 app_box，
与标题不同源。改为读 `resolve_layout` 产出的 `geom`——用 `geom.frame` 折成
`_composite_app_layer_im` 的 app_box（frame ÷ 画布得 x_frac/y_frac/w_frac），并把 `layout`
一并传下去让倾斜角自动走 `phone_rotation`（零改 core）。`ai` 模式（平躺手机）完全不动。

## 具体改动点
- [1] 改 `demo/collage_poster/handlers/place_phone.py`：composite 分支支持从 inputs 读 `geom`。
  - inputs 契约扩为 `[base, screenshot, geom]`（geom 为 149 产出的 dict）。geom 缺省时保持旧 `top_frac/height_frac/anchor/tilt` 行为（向后兼容，便于未迁移模板过渡）。
  - 有 geom：用 `geom["frame"]` 换算 app_box 比例（除以画布尺寸），取 `layout = get_layout(geom["layout_id"])` 一并传给 renderer，使 `_composite_app_layer_im` 内部 `_resolve_phone_angle` 读 `layout.phone_rotation`。读 `renderer.compose_phone` 现有签名确认如何把 layout/几何传进去。
  - `ai` 模式分支**一行不改**。
- [2] 视需要改 `demo/collage_poster/renderer.py` 的 `compose_phone`：透传 layout 对象给 `core.image_utils._composite_app_layer_im`（若现有签名已支持则无需改）。仅包装、不改 core。
- [3] 扩 `demo/collage_poster/tests/test_handler_place_phone.py`：
  - composite 读 geom 摆手机的落点可复现（给定 geom → 断言合成落点/尺寸符合 frame 换算）。
  - geom 缺省时旧 `top_frac/height_frac` 行为仍成立（向后兼容）。
  - `ai` 模式行为不变（回归，沿用原有断言）。
  （验收：`.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_place_phone.py`）

## 验收标准
- `.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_place_phone.py` 全绿（含 ai 回归）
- 无回归：`.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_resolve_layout.py demo/collage_poster/tests/test_engine.py`

## 执行摘要
## 执行摘要

`place_phone(composite)` 已接上 149 的几何真源：inputs 第三位给 `geom` 就按布局摆手机，倾斜角走 `layout.phone_rotation`。`ai` 分支一行未改，`core/` 零改动。

改了什么：

- `demo/collage_poster/renderer.py:62` 新增 `geom_to_app_box(geom, canvas_size)` —— frame（画布绝对像素）→ 归一化 app_box。**故意不产出 `angle`**，这正是让 core 的 `_resolve_phone_angle` 落到 `layout.phone_rotation` 的开关（它优先读 `app_box.angle`）。配套 `_px_to_frac` 补半像素再除：`_app_box_to_xywh` 用 `int()` 截断，裸 `px/total` 会掉 1 像素（实测 `int(3/1284*1284) == 2`）。`compose_phone` 加 keyword-only 的 `app_box` / `layout`，两者缺省时像素与历史一致，既有调用点全都没传。
- `demo/collage_poster/handlers/place_phone.py:44` composite 分支加 `_geom_at(items, 2)`，只认「带 `frame` 键的 dict」当 geom，其余形态视作没给、回退旧 `top_frac/height_frac/anchor/tilt`。有 geom 时 `get_layout(geom["layout_id"])` 一并传下去，params 姿态字段不再参与几何。
- `demo/collage_poster/tests/test_handler_place_phone.py` +9 例。geom 走真实 `handle_resolve_layout` 而非手搓字典，落点用 core 自己的 `_app_box_to_xywh` 验算而非复刻算式；倾斜那条特意选 frame 相同、仅 `phone_rotation` 不同的两个布局，把变量隔离干净。

验收：`test_handler_place_phone.py` 13 passed（含 4 条原有 composite/ai 回归断言，未改一字）；`test_handler_resolve_layout.py` + `test_engine.py` 46 passed。另外主动跑了受签名改动影响的上游 —— `test_engine_reproduce.py` 7 passed，`tests/test_frame_style.py` 连同 `demo/collage_poster/tests/` 全包 149 passed。

一处精度边界值得知道：x / y / 宽精确还原，**屏区高不精确**。core 的 app_box 契约没有 `h_frac`，恒按截图宽高比从 `target_w` 反推高，而布局是反向从高推宽，两次截断方向不同 —— 实测 2222 → 2220（差 2px），手机落点与宽度不受影响。我把它写进 docstring 并在测试里用有界断言钉住，没假装精确。要让高也精确得给 core 加 `h_frac`，属改 core，按 plan「零改 core」的约束没做。
