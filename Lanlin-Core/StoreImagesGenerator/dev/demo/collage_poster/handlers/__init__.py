"""handlers 包：系统内置的一批能力，供 engine 通过 HANDLERS 注入。

每个 handler 同签名 `handle_xxx(ctx, inputs, params) -> Any`，是唯一碰 AI/PIL/core 的
地方（engine 对业务零感知）。HANDLERS 把「模板里写的 type 字符串」映射到具体 handler：

    type            handler                能力
    ------------    -------------------    ------------------------------
    load_asset      handle_load_asset      读固定素材 / shared 列表项 → RGBA 图
    pick_person     handle_pick_person     按性别从主工具模特池随机挑人像
    analyze_theme   handle_analyze_theme   前置一次性视觉主题分析（唯一调 ai.analyze_images）
    build_prompt    handle_build_prompt    命名模板拼 prompt（含保命约束、读主题）
    ai_image        handle_ai_image        文生图 / 图生图（唯一出图处）
    resolve_layout  handle_resolve_layout  几何真源：布局 → 截图矩形 + 标题中心
    place_phone     handle_place_phone     composite / ai 两种贴手机方式
    gen_title       handle_gen_title       在 geom 标题中心画标题（pil / ai_artword 引擎）
    overlay_foreground handle_overlay_foreground  AI 出前景+抠绿，叠到真底图（背景像素级保留）
    gen_cards       handle_gen_cards       AI 出绿幕卡片+抠绿+切分，PIL 按几何摆位成卡片层
    gen_layer       handle_gen_layer       AI 出绿幕前景+抠绿，缩到指定尺寸成透明底图层
    gen_badge       handle_gen_badge       AI 出麦穗+排名/信任文案+抠绿，缩到指定尺寸成透明徽章层
    overlay_layer   handle_overlay_layer   把透明底图层叠到底图（纯 PIL，可按 anchor 定位）
    add_frame       handle_add_frame       给截图套边框（框色可按背景和谐同系反推）
    bottom_mask     handle_bottom_mask     成图底部叠主题色渐变蒙版（确定性 PIL，四张一致）
    top_fade        handle_top_fade        图层顶部叠 alpha 渐变（顶透明→下不透明），与背景融合
    edge_fade       handle_edge_fade       图层四边（可选）叠 alpha 渐变，四周淡出溶进背景
    slice_tiles     handle_slice_tiles     整幅宽图按 canvas.tiles 切成多张上架图（产物是列表）
    stitch_tiles    handle_stitch_tiles    N 张单格 bg 从左到右硬拼成整幅宽图（slice_tiles 逆运算）

用法：`engine.run(template, shared, ai=..., resolve_asset=..., handlers=HANDLERS)`。
"""
from __future__ import annotations

from .add_frame import handle_add_frame
from .add_scene_labels import handle_add_scene_labels
from .ai_image import handle_ai_image
from .analyze_screenshot_features import handle_analyze_screenshot_features
from .analyze_theme import handle_analyze_theme
from .bottom_mask import handle_bottom_mask
from .build_prompt import handle_build_prompt
from .crop_screenshot import handle_crop_screenshot
from .compose_focus_callout import handle_compose_focus_callout
from .edge_fade import handle_edge_fade
from .gen_badge import handle_gen_badge
from .gen_cards import handle_gen_cards
from .gen_layer import handle_gen_layer
from .gen_theme_photos import handle_gen_theme_photos
from .gen_title import handle_gen_title
from .load_asset import handle_load_asset
from .overlay_foreground import handle_overlay_foreground
from .overlay_layer import handle_overlay_layer
from .photo_collage import handle_photo_collage
from .pick_person import handle_pick_person
from .place_phone import handle_place_phone
from .resolve_layout import handle_resolve_layout
from .replace_screen_photo import handle_replace_screen_photo
from .slice_tiles import handle_slice_tiles
from .stitch_tiles import handle_stitch_tiles
from .stitch_reference import handle_stitch_reference
from .top_fade import handle_top_fade

HANDLERS = {
    "load_asset": handle_load_asset,
    "add_scene_labels": handle_add_scene_labels,
    "pick_person": handle_pick_person,
    "gen_theme_photos": handle_gen_theme_photos,
    "analyze_theme": handle_analyze_theme,
    "analyze_screenshot_features": handle_analyze_screenshot_features,
    "build_prompt": handle_build_prompt,
    "ai_image": handle_ai_image,
    "resolve_layout": handle_resolve_layout,
    "replace_screen_photo": handle_replace_screen_photo,
    "place_phone": handle_place_phone,
    "gen_title": handle_gen_title,
    "crop_screenshot": handle_crop_screenshot,
    "compose_focus_callout": handle_compose_focus_callout,
    "overlay_foreground": handle_overlay_foreground,
    "gen_cards": handle_gen_cards,
    "gen_layer": handle_gen_layer,
    "gen_badge": handle_gen_badge,
    "overlay_layer": handle_overlay_layer,
    "photo_collage": handle_photo_collage,
    "add_frame": handle_add_frame,
    "bottom_mask": handle_bottom_mask,
    "slice_tiles": handle_slice_tiles,
    "stitch_tiles": handle_stitch_tiles,
    "stitch_reference": handle_stitch_reference,
    "top_fade": handle_top_fade,
    "edge_fade": handle_edge_fade,
}

__all__ = [
    "HANDLERS",
    "handle_add_frame",
    "handle_add_scene_labels",
    "handle_bottom_mask",
    "handle_top_fade",
    "handle_edge_fade",
    "handle_crop_screenshot",
    "handle_compose_focus_callout",
    "handle_gen_cards",
    "handle_gen_layer",
    "handle_gen_badge",
    "handle_overlay_layer",
    "handle_load_asset",
    "handle_pick_person",
    "handle_analyze_theme",
    "handle_analyze_screenshot_features",
    "handle_build_prompt",
    "handle_ai_image",
    "handle_resolve_layout",
    "handle_replace_screen_photo",
    "handle_place_phone",
    "handle_gen_title",
    "handle_overlay_foreground",
    "handle_gen_theme_photos",
    "handle_photo_collage",
    "handle_slice_tiles",
    "handle_stitch_tiles",
    "handle_stitch_reference",
]
