"""resolve_layout handler：几何真源单点产出（无 AI、纯确定性）。

普通展示图缺「布局系统」的根因是截图矩形与标题位置各算一遍、两处易漂移。本 handler
把二者收敛到**一次** core.layouts 调用，产出存黑板，下游 `place_phone` 与 `gen_title`
只读它、不再重算：

    inputs:  截图产物（RGBA 图，读 app_size = 图原始宽高）
    params:  {"layout_id": "centered_top", "tile": 0}         # ① 命名预设
             或 {"layout": {"phone_anchor": "top", ...}, "tile": 2}  # ② 内联参数
             layout_id 未知/缺省 → core 的 DEFAULT_LAYOUT_ID
    产出:    {"layout_id": <解析后的实际 id>,
              "tile": <落在第几格>,
              "frame": (ax, ay, aw, ah),      # 截图内屏区矩形（画布绝对像素）
              "headline_center": (cx, cy),    # 标题块几何中心（画布绝对像素）
              "layout_spec": {...}}           # 仅内联布局带此键，供 place_phone 重建

## params.layout：内联布局（不进主工具注册表）

有些模板需要一组独特摆位参数（如宽画布某格手机右移越界），但这套参数**不该**出现在
主工具的布局下拉框里。此时不写 `layout_id`（那要在 core/layouts/spec.py 注册命名预设、
主工具 list_layouts 就会看到），改传 `layout` dict：字段即 LayoutSpec 的子集
（phone_anchor / phone_top_frac / phone_height_frac / phone_h_shift / tilt_angles /
title_center 等），走 `layouts.make_layout` 一次性构造，注册表零改动。倾斜角需要下游
一致，故内联布局把 `layout` 原样带回产物 `layout_spec`，`place_phone` 用它重建同一布局。
`layout` 与 `layout_id` 同给时优先 `layout`（内联更具体）。

canvas 尺寸从 `ctx.shared.canvas` 取（黑板只读事实），不从 params 传，避免第二真源。
同一 layout_id + 同一张截图 + 同一 tile → 确定性同一个 frame/center。

## params.tile：宽画布上「这一格」的序号

宽画布（`canvas.tiles > 1`）把整幅横向切成 tiles 格、每格宽 `canvas.w`。`tile` 就是本
step 的元素归属哪一格（0 起、`0..tiles-1`），越界/负数/非整数当场点名报错，不默默算歪。
缺省 0，故不写 tile 的模板逐像素零漂移。

**必须先按单格宽算完几何、再整体平移 x**，顺序不许颠倒（别「优化」成先把画布放大到
full_w 再算）。理由在 `core/layouts/base.py`：`app_frame` 里
`max_outer_w = int(cw * APP_WIDTH_FRAC)` 与 `x = (cw - target_w)//2 + x_shift`——
把 `full_w` 当 cw 喂进去，手机会被撑大（宽度按整幅比例算）且居中到整幅正中（正压中间
两格的接缝）。所以这里 `canvas` 恒取**单格** `(w, h)`，平移只是产出上的 `frame[0]` 与
`headline_center[0]` 各加 `tile * canvas.w`，手机尺寸与不分格时逐像素一致。

平移之后下游一行不用改：`place_phone` 走 `geom_to_app_box(geom, base.size)` 把 frame
折成相对底图的比例、`gen_title` 把 `headline_center` 一乘一除成 text_pos，两者都以传入
底图的实际尺寸为基准，宽画布自动对上。

隔离：只调 core.layouts 的**公开** API（`get_layout` / `layout.app_frame` /
`layout.headline_box`），不 import core 私有函数。不碰 ctx.ai、不碰文件系统。
"""
from __future__ import annotations

from typing import Any

from core import layouts


def _first_image(inputs: Any):
    """取第一张截图产物（inputs 可为单值或列表）；空/非图当场点名报错。"""
    items = inputs if isinstance(inputs, list) else [inputs]
    items = [it for it in items if it is not None]
    if not items:
        raise ValueError("resolve_layout 需 inputs=[screenshot]（至少一张截图产物）")
    shot = items[0]
    if not hasattr(shot, "size"):
        raise ValueError(
            f"resolve_layout 的 inputs[0] 必须是图片产物（需 .size），"
            f"得到 {type(shot).__name__}"
        )
    return shot


def _tile_index(params: dict, tiles: int) -> int:
    """读 params.tile 并校验落在 0..tiles-1；缺省（无键或 None）为 0。"""
    raw = (params or {}).get("tile")
    if raw is None:
        return 0
    if not isinstance(raw, int) or isinstance(raw, bool):
        raise ValueError(
            f"resolve_layout 的 params.tile 必须为整数，得到 {raw!r}"
            f"（{type(raw).__name__}）"
        )
    if raw < 0 or raw >= tiles:
        raise ValueError(
            f"resolve_layout 的 params.tile={raw} 超出 canvas.tiles={tiles} "
            f"的范围 0..{tiles - 1}"
        )
    return raw


def handle_resolve_layout(ctx, inputs: Any, params: dict) -> dict:
    """解析布局 → 一次算出截图矩形与标题中心，产出 dict 存黑板供下游共读。"""
    shot = _first_image(inputs)
    app_size = (int(shot.size[0]), int(shot.size[1]))

    # 恒喂**单格**宽：full_w 会撑大手机并居中到接缝上（见模块头）。
    tile_w = int(ctx.shared.canvas.w)
    canvas = (tile_w, int(ctx.shared.canvas.h))
    tile = _tile_index(params, int(ctx.shared.canvas.tiles))

    # 布局来源两条路（互斥，优先 inline）：
    #   ① params.layout（dict）：**内联布局参数**，走 make_layout 一次性构造，不进注册表、
    #      不污染主工具下拉框——给「这套摆位只此一处用、不该做成命名预设」的模板用。
    #      产出的 geom 里带回 layout_spec，下游 place_phone 用它重建同一布局（倾斜角一致）。
    #   ② params.layout_id（str）：命名预设，走 get_layout（未知/缺省回退 DEFAULT_LAYOUT_ID）。
    inline = (params or {}).get("layout")
    if isinstance(inline, dict):
        layout = layouts.make_layout(inline)
        layout_spec = dict(inline)
    else:
        layout = layouts.get_layout((params or {}).get("layout_id"))
        layout_spec = None

    frame = layout.app_frame(canvas, app_size)
    center = layout.headline_box(canvas, frame)
    title_center = (params or {}).get("title_center")
    if title_center is not None:
        if not isinstance(title_center, (list, tuple)) or len(title_center) != 2:
            raise ValueError("resolve_layout 的 params.title_center 须为 [x_frac, y_frac]")
        try:
            tx, ty = (float(v) for v in title_center)
        except (TypeError, ValueError) as e:
            raise ValueError("resolve_layout 的 params.title_center 须为数字") from e
        if not 0 <= tx <= 1 or not 0 <= ty <= 1:
            raise ValueError("resolve_layout 的 params.title_center 须在 0..1 范围内")
        center = (int(round(tx * tile_w)), int(round(ty * canvas[1])))

    # 单格内几何算完，再整体平移到第 tile 格（只动 x，尺寸与 y 一字不变）。
    dx = tile * tile_w
    ax, ay, aw, ah = (int(v) for v in frame)
    cx, cy = (int(v) for v in center)

    out = {
        "layout_id": layout.id,
        "tile": tile,
        "frame": (ax + dx, ay, aw, ah),
        "headline_center": (cx + dx, cy),
    }
    # 内联布局：把参数带回产物，place_phone 据此重建同一布局取 phone_rotation（倾斜角）。
    if layout_spec is not None:
        out["layout_spec"] = layout_spec
    return out
