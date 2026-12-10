"""gen_layer handler：AI 出「绿幕上的前景」→ 抠绿 → 缩放到模板指定尺寸，产出透明底图层。

与另两条绿幕链路的分工（这是本 handler 存在的理由）：
  - `overlay_foreground`：一步做完「出图 + 抠绿 + 叠底图」，且内部 `_fit_cover` 会把前景
    **摊满底图整幅**——宽画布下前景必然横跨全部分格，尺寸不可控。
  - `gen_cards`：会 `split_sprites` 按连通域裁紧再按 `card_w_frac` 归一，**原图尺寸信息被
    丢弃**，产出的是「整幅画布尺寸的卡片层」。
  - 本 handler 两件都不做：不裁紧、不摊满，只把抠绿后的整层**等比例缩放到 `out_size`**，
    产物就是这个尺寸的透明底图层。「层内元素相对本层的位置」由 AI/示意图决定并原样保留，
    「本层贴到底图哪里」交给下游 `overlay_layer` 的 `anchor` 定。职责切得干净：
    出图管长什么样，缩放管多大，摆位管在哪。

出图尺寸与 `out_size` 的关系：gpt-image 只接受「16 倍数」的合法档（见 `ai_client.canvas_to_size`），
`out_size` 通常不是合法档（如 2051×2516）。故实际链路是「按 `out_size` 取**最接近比例**的
合法档出图 → 抠绿 → resize 到精确的 `out_size`」。缩小放大同一条路，不分叉。
resize 用直接缩放而非 `_fit_cover`：`out_size` 与合法档比例极近（2051×2516 vs 2576×3152 =
0.8152 vs 0.8172，差 0.25%），非等比拉伸这点量视觉无感；而 `_fit_cover` 会**裁掉边缘**，
对「抠绿后紧贴边的前景」有切掉主体边缘的风险，宁可微拉伸也不裁。

inputs 契约（按类型自动分，顺序无所谓）：
  - 唯一 **str**：prompt（由上游 `build_prompt` 的 `foreground` 模板给全，含绿幕硬约束）。
  - 所有 **Image**：参考图 refs（版式示意图、App 截图等），依序喂 AI。

params：
  - `out_size`（必填，`[w, h]`）：产物精确尺寸。
  - `layer_scope`（新模板必填，旧模板可省）：图层坐标空间。`{"kind":"tile","tile":N}` 必须是
    单格 `canvas.w×canvas.h` 的 mask；`{"kind":"span","tiles":[start,end]}` 声明允许影响的连续格范围，
    但 `out_size` 仍是实际 mask 尺寸（可以是 1.5 格宽的局部层）。跨格层的锚点/offset 由下游
    `overlay_layer` 显式贴回。
  - `size`（可选）：AI 出图的尺寸档。缺省按 `out_size` 取最接近的合法档；给具体档
    （如 `"2576x3152"`）则直接透传。
  - `keep_debug_layers`（bool，默认 False）：把**抠绿前**的 AI 原图挂到产物
    `.info["greenscreen_raw"]`，供落盘排查「模型画了什么、绿够不够纯」。默认关闭——
    多留一张 RGBA 是实打实的内存，只在显式要 debug 时才付这份代价。
  - `contain_anchor`（可选，默认 `"center"`）：AI 原图比例和 `out_size` 不一致、需要透明补边时，
    指定原图在 mask 内的停靠位置。可用 `"top"`/`"bottom"`/`"center"` 及
    `"top-left"` 等组合。顶部标题应设 `"top"`，这样下游 `overlay_layer.offset_y`
    才是标题的真实 Y 位置，而非整张透明 mask 的 Y。
  - `content_bounds`（可选 `[left,top,right,bottom]`）：抠绿后裁出实际 alpha bbox，再由 PIL
    cover 到该固定矩形；矩形外保持透明。用于照片必须占据确定区域、不能接受 AI 坐标漂移的场景。
  - `temperature`（可选 float，默认 None）：出图温度，透传给 `foreground_on_greenscreen`。
    **只有 gemini 后端真吃**（openai/gpt-image 分支忽略）；缺省 None=模型默认，不影响
    任何未指定该参数的现有模板。低温（如 0.2）令出图更贴示意图版式、少发挥。

产物：RGBA `Image`，尺寸恰为 `out_size` 的**透明底图层**（不含底图），需配 `overlay_layer` 叠回。
"""
from __future__ import annotations

import logging
from typing import Any

from PIL import Image, ImageFilter, ImageOps

_logger = logging.getLogger("collage_poster.gen_layer")


def _split_prompt_refs(inputs: Any) -> tuple[str, list[Image.Image]]:
    """把 inputs 拆成 (prompt, refs)：唯一 str=prompt，其余 Image=参考图。

    refs 可为空列表（纯 prompt 出图、无参考）；prompt 必须非空。
    """
    items = inputs if isinstance(inputs, list) else [inputs]
    prompt: str | None = None
    refs: list[Image.Image] = []
    for it in items:
        if isinstance(it, str):
            if prompt is not None:
                raise ValueError("gen_layer 收到多个字符串输入，无法判定哪个是 prompt")
            prompt = it
        elif isinstance(it, Image.Image):
            refs.append(it)
        else:
            raise ValueError(
                f"gen_layer 输入项须为 str(prompt) 或 Image，得到 {type(it).__name__}"
            )
    if not prompt or not prompt.strip():
        raise ValueError("gen_layer 缺少非空 prompt 输入")
    return prompt, refs


def _out_size(params: dict) -> tuple[int, int]:
    """读 params.out_size 成 (w, h)；缺失/形状不对/非正数一律当场点名报错。"""
    raw = (params or {}).get("out_size")
    if raw is None:
        raise ValueError("gen_layer 需 params.out_size=[w, h]（产物精确尺寸）")
    if not isinstance(raw, (list, tuple)) or len(raw) != 2:
        raise ValueError(f"gen_layer params.out_size 须为 [w, h] 两项，得到 {raw!r}")
    try:
        w, h = int(raw[0]), int(raw[1])
    except (TypeError, ValueError) as e:
        raise ValueError(f"gen_layer params.out_size 两项须为整数，得到 {raw!r}") from e
    if w <= 0 or h <= 0:
        raise ValueError(f"gen_layer params.out_size 须为正整数，得到 {raw!r}")
    return w, h


def _contain_to_out_size(
    layer: Image.Image, out_size: tuple[int, int], anchor: str = "center",
) -> Image.Image:
    """等比缩放 AI 图层并按 anchor 置入精确透明 mask。"""
    if layer.size == out_size:
        return layer
    fitted = ImageOps.contain(layer, out_size, method=Image.Resampling.LANCZOS)
    out = Image.new("RGBA", out_size, (0, 0, 0, 0))
    key = (anchor or "center").lower()
    x = 0 if "left" in key else out.width - fitted.width if "right" in key else (out.width - fitted.width) // 2
    y = 0 if "top" in key else out.height - fitted.height if "bottom" in key else (out.height - fitted.height) // 2
    out.alpha_composite(fitted, (x, y))
    return out


def _apply_post_shadow(layer: Image.Image, config: object) -> Image.Image:
    """在绿幕抠图完成后，按透明 alpha 本地合成阴影。"""
    if not isinstance(config, dict):
        raise ValueError("gen_layer params.post_shadow 须为对象")
    raw_color = config.get("color", [64, 64, 64])
    if (not isinstance(raw_color, (list, tuple)) or len(raw_color) != 3
            or any(not isinstance(v, int) or isinstance(v, bool) or not 0 <= v <= 255
                   for v in raw_color)):
        raise ValueError("gen_layer params.post_shadow.color 须为 3 个 0..255 整数")
    opacity = config.get("opacity", 235)
    blur = config.get("blur", 12)
    grow = config.get("grow", 0)
    offset = config.get("offset", [8, 10])
    if (not isinstance(opacity, int) or isinstance(opacity, bool) or not 0 <= opacity <= 255
            or not isinstance(blur, int) or isinstance(blur, bool) or blur < 0
            or not isinstance(grow, int) or isinstance(grow, bool) or grow < 0
            or not isinstance(offset, (list, tuple)) or len(offset) != 2
            or any(not isinstance(v, int) or isinstance(v, bool) for v in offset)):
        raise ValueError("gen_layer params.post_shadow 的 opacity/blur/grow/offset 参数非法")

    alpha = layer.convert("RGBA").getchannel("A")
    if grow:
        alpha = alpha.filter(ImageFilter.MaxFilter(grow * 2 + 1))
    if blur:
        alpha = alpha.filter(ImageFilter.GaussianBlur(blur))
    alpha = alpha.point(lambda value: value * opacity // 255)
    shadow = Image.new("RGBA", layer.size, (*raw_color, 0))
    shadow.putalpha(alpha)
    out = Image.new("RGBA", layer.size, (0, 0, 0, 0))
    out.alpha_composite(shadow, tuple(offset))
    out.alpha_composite(layer.convert("RGBA"))
    return out


def _place_alpha_content(
    layer: Image.Image, out_size: tuple[int, int], raw_bounds: object,
) -> Image.Image:
    """把实际非透明内容裁出后 cover 到指定 out_size 内矩形。"""
    if not isinstance(raw_bounds, (list, tuple)) or len(raw_bounds) != 4:
        raise ValueError("gen_layer params.content_bounds 须为 [left, top, right, bottom]")
    try:
        left, top, right, bottom = (int(value) for value in raw_bounds)
    except (TypeError, ValueError) as exc:
        raise ValueError("gen_layer params.content_bounds 须为整数") from exc
    out_w, out_h = out_size
    if not (0 <= left < right <= out_w and 0 <= top < bottom <= out_h):
        raise ValueError(f"gen_layer content_bounds 超出 out_size {out_w}x{out_h}: {raw_bounds!r}")
    rgba = layer.convert("RGBA")
    bbox = rgba.getchannel("A").getbbox()
    if bbox is None:
        raise ValueError("gen_layer 指定 content_bounds 但抠绿层没有非透明内容")
    content = rgba.crop(bbox)
    target_w, target_h = right - left, bottom - top
    scale = max(target_w / content.width, target_h / content.height)
    resized = content.resize(
        (max(1, round(content.width * scale)), max(1, round(content.height * scale))),
        Image.Resampling.LANCZOS,
    )
    crop_left = max(0, (resized.width - target_w) // 2)
    crop_top = max(0, (resized.height - target_h) // 2)
    fitted = resized.crop((crop_left, crop_top, crop_left + target_w, crop_top + target_h))
    out = Image.new("RGBA", out_size, (0, 0, 0, 0))
    out.alpha_composite(fitted, (left, top))
    return out


def _validate_layer_scope(ctx, params: dict, out_size: tuple[int, int]) -> None:
    """校验新模板显式声明的图层坐标空间；缺省保持旧模板的任意尺寸兼容。"""
    scope = (params or {}).get("layer_scope")
    if scope is None:
        return
    if not isinstance(scope, dict):
        raise ValueError("gen_layer params.layer_scope 须为对象")
    kind = scope.get("kind")
    canvas = ctx.shared.canvas
    ow, oh = out_size
    if kind == "tile":
        tile = scope.get("tile")
        if not isinstance(tile, int) or isinstance(tile, bool) or not 0 <= tile < canvas.tiles:
            raise ValueError(f"gen_layer tile scope 的 tile 须在 0..{canvas.tiles - 1}")
        if (ow, oh) != (canvas.w, canvas.h):
            raise ValueError(
                f"gen_layer tile scope 的 out_size 须为 [{canvas.w}, {canvas.h}]，得到 [{ow}, {oh}]"
            )
        return
    if kind == "span":
        tiles = scope.get("tiles")
        if not isinstance(tiles, (list, tuple)) or len(tiles) != 2:
            raise ValueError("gen_layer span scope 的 tiles 须为 [start, end]")
        start, end = tiles
        if (not isinstance(start, int) or isinstance(start, bool) or not isinstance(end, int)
                or isinstance(end, bool) or not 0 <= start <= end < canvas.tiles):
            raise ValueError(f"gen_layer span scope 的 tiles 须是 0..{canvas.tiles - 1} 内连续范围")
        # span 只声明可影响的格范围，不强迫 mask 填满整段；例如 1.5 格宽的装饰层应避免
        # 先生成两格整宽再留大量透明边。out_size 已是该实际 mask 的显式像素口径。
        return
    raise ValueError("gen_layer params.layer_scope.kind 须为 'tile' 或 'span'")


def handle_gen_layer(ctx, inputs: Any, params: dict) -> Image.Image:
    """AI 出绿幕前景 → 抠绿 → 缩放到 params.out_size，产出该尺寸的透明底图层。"""
    prompt, refs = _split_prompt_refs(inputs)
    out_w, out_h = _out_size(params)
    _validate_layer_scope(ctx, params, (out_w, out_h))

    # 出图档：模板给了就透传，否则按 out_size 取最接近的合法档（16 倍数约束在那里处理）。
    size = (params or {}).get("size")
    legal = str(size) if size else ctx.ai.canvas_to_size(out_w, out_h)

    _logger.info(
        "[gen_layer] refs=%d out_size=%sx%s size=%s temperature=%s\n----- prompt -----\n%s\n------------------",
        len(refs), out_w, out_h, legal, (params or {}).get("temperature"), prompt,
    )

    # keep_raw 只在要 debug 时传，避免给 ctx.ai 替身（单测/其它注入实现）强加新参数。
    keep_debug = bool((params or {}).get("keep_debug_layers", False))
    kw = {"keep_raw": True} if keep_debug else {}
    # backend / temperature 也走关键字：None 时门面回退默认，替身用 **kwargs 吸收即可
    # （见 plan 162）。temperature 只有 gemini 后端真吃，openai 分支忽略。
    if (params or {}).get("model"):
        kw["model"] = params["model"]
    fg = ctx.ai.foreground_on_greenscreen(
        refs, prompt, size=legal, backend=(params or {}).get("backend"),
        temperature=(params or {}).get("temperature"), **kw)

    contain_anchor = str((params or {}).get("contain_anchor", "center"))
    layer = _contain_to_out_size(fg.convert("RGBA"), (out_w, out_h), contain_anchor)
    content_bounds = (params or {}).get("content_bounds")
    if content_bounds is not None:
        layer = _place_alpha_content(layer, (out_w, out_h), content_bounds)
    if (params or {}).get("post_shadow") is not None:
        layer = _apply_post_shadow(layer, (params or {})["post_shadow"])
    _logger.info("[gen_layer] 抠绿层 %s → %sx%s contain=%s content_bounds=%s",
                 fg.size, out_w, out_h, contain_anchor, content_bounds)

    if keep_debug:
        # 与 overlay_foreground 保持同一 debug 口径：当前透明层就是精确 target mask，
        # 另挂 alpha 便于单独检查抠绿毛边、漏抠和误抠。
        layer.info["foreground_layer"] = layer
        layer.info["foreground_mask"] = layer.getchannel("A")
        raw = fg.info.get("greenscreen_raw")
        if raw is not None:
            layer.info["greenscreen_raw"] = raw
    return layer
