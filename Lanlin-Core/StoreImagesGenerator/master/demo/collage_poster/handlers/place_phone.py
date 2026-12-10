"""place_phone handler：把手机叠到背景底图上。base/screenshot/mockup 全取自 inputs 黑板产物。

按 `params.mode` 分派（未知/缺省回退 composite）：
  - `composite`：现有 PIL 确定性贴图 `renderer.compose_phone`（core 机身框）。
    inputs 契约（按序）：`[base, screenshot, geom?]`。
    几何优先读 `geom`（`resolve_layout` 产出）——手机与标题从此同源，摆位/倾斜角
    全由布局定：frame 折成 app_box、倾斜角走 `layout.phone_rotation`。
    `geom` 缺省时回退旧路：姿态字段从 params 读 anchor / tilt / top_frac / height_frac
    （向后兼容未迁移的模板）。
  - `ai`：`ctx.ai.phone_screen_replace(mockup, screenshot)` 出**已抠绿透明底手机**，
    再 `renderer.compose_ai_phone(base, phone, cfg)` 按几何叠上。
    inputs 契约（按序）：`[base, screenshot, mockup]`。
    姿态字段从 params 读：scale（或精确 target_size）/ anchor / rotate / offset_x / offset_y。
  - `ai_raw`：只调 Gemini 出绿幕手机原图，不抠绿、不贴背景。质量门审的就是这张图。
    inputs 契约（按序）：`[screenshot, mockup]`。
  - `ai_place`：原图已过审。抠绿后按几何贴到背景，不再调模型。
    inputs 契约（按序）：`[base, phone]`。姿态字段与 `ai` 相同。

分层：AI 那步（贴屏抠绿）走注入的 `ctx.ai`（与 ai_image 一致）；纯 PIL 合成走 renderer。
base/screenshot/mockup 全是上游 handler 产出的内存图，本 handler 不碰文件系统。产出 RGBA。
"""
from __future__ import annotations

from typing import Any

from PIL import Image

from core import layouts

from ..ai_client import _chroma_key_green
from ..renderer import compose_ai_phone, compose_phone, geom_to_app_box


def _as_list(inputs: Any) -> list:
    return inputs if isinstance(inputs, list) else [inputs]


def _geom_at(items: list, index: int) -> dict | None:
    """取 inputs[index] 作 geom（resolve_layout 的 dict 产出）；缺省/None 返回 None。

    只认「带 frame 键的 dict」，其余形态（如未迁移模板传来的图）当没给，回退旧路。
    """
    if len(items) <= index:
        return None
    cand = items[index]
    if isinstance(cand, dict) and "frame" in cand:
        return cand
    return None


def _phone_generate_kwargs(params: dict) -> dict:
    kwargs = {
        "backend": params.get("backend"),
        "temperature": params.get("temperature"),
    }
    if params.get("generation_size") is not None:
        kwargs["generation_size"] = params["generation_size"]
    if params.get("model"):
        kwargs["model"] = params["model"]
    return kwargs


def handle_place_phone(ctx, inputs: Any, params: dict) -> Image.Image:
    """按 mode 分派贴手机；composite 纯 PIL，ai 先走 ctx.ai 贴屏抠绿再 PIL 合成。产出 RGBA。"""
    mode = str(params.get("mode", "composite")).lower()
    items = _as_list(inputs)

    if mode == "ai_raw":
        if len(items) < 2:
            raise ValueError("place_phone(ai_raw) 需 inputs=[screenshot, mockup]")
        screenshot, mockup = items[0], items[1]
        return ctx.ai.phone_screen_replace(
            mockup, screenshot, keyed=False, **_phone_generate_kwargs(params),
        )

    if mode == "ai_place":
        if len(items) < 2:
            raise ValueError("place_phone(ai_place) 需 inputs=[base, phone]")
        base, raw = items[0], items[1]
        return compose_ai_phone(base, _chroma_key_green(raw), params)

    if mode == "ai":
        if len(items) < 3:
            raise ValueError("place_phone(ai) 需 inputs=[base, screenshot, mockup]")
        base, screenshot, mockup = items[0], items[1], items[2]
        kwargs = _phone_generate_kwargs(params)
        keep_debug = bool(params.get("keep_debug_layers", False))
        if keep_debug:
            kwargs["keep_raw"] = True
        phone = ctx.ai.phone_screen_replace(mockup, screenshot, **kwargs)
        out = compose_ai_phone(base, phone, params)
        if keep_debug:
            # debug 的 fg 层记录最终要贴回的机模尺寸，而 raw 仍保留服务原始返回档位。
            debug_phone = phone
            target_size = params.get("target_size")
            if isinstance(target_size, (list, tuple)) and len(target_size) == 2:
                try:
                    tw, th = int(target_size[0]), int(target_size[1])
                except (TypeError, ValueError):
                    tw = th = 0
                if tw > 0 and th > 0:
                    debug_phone = phone.resize((tw, th), Image.LANCZOS)
            out.info["foreground_layer"] = debug_phone
            raw = phone.info.get("greenscreen_raw")
            if raw is not None:
                out.info["greenscreen_raw"] = raw
        return out

    # composite（默认/未知回退）：现有确定性贴图。
    if len(items) < 2:
        raise ValueError("place_phone(composite) 需 inputs=[base, screenshot]")
    base, screenshot = items[0], items[1]

    geom = _geom_at(items, 2)
    if geom is None:
        # 未给 geom：旧路（params 姿态字段），像素零漂移。
        return compose_phone(base, screenshot, params)

    # 给了 geom：几何真源单点——app_box 由 frame 折算，倾斜角由 layout.phone_rotation
    # 决定（app_box 不带 angle，故 core 的 _resolve_phone_angle 会落到布局）。
    # 布局重建两条路，与 resolve_layout 对称：geom 带 layout_spec（内联布局）→ make_layout
    # 重建同一实例；否则按 layout_id 从注册表取命名预设。
    app_box = geom_to_app_box(geom, base.size)
    spec = geom.get("layout_spec")
    if isinstance(spec, dict):
        layout = layouts.make_layout(spec)
    else:
        layout = layouts.get_layout(geom.get("layout_id"))
    return compose_phone(
        base, screenshot, params, app_box=app_box, layout=layout,
        wrap_period=(int(ctx.shared.canvas.w), int(ctx.shared.canvas.h)),
    )
