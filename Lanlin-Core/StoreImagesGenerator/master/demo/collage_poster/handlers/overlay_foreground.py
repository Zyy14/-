"""overlay_foreground handler：AI 出前景 → 抠绿 → 叠到真底图（背景像素级保留）。

`place_phone(mode=ai)` 的泛化：那个只贴「单台手机」，这个叠任意整幅前景构图（扇形卡片、
手捏卡片…）。链路一致——AI 出「纯绿幕背景的前景」，连通域抠绿转透明，再 PIL 合成到底图。
与 `ai_image` 的关键区别：`ai_image` 图生图会**整张重画**（背景被模型重绘）；本 handler
用 `renderer.compose_foreground` 做 PIL 合成，**背景是传入的那张底图、像素一动不动**，
只有前景抠绿后叠上。要「背景当真底图」时用它，要「整张重新生成」时用 ai_image。

inputs 契约（按类型自动分，顺序无所谓）：
  - 唯一 **str**：prompt（完全由上游 build_prompt 提供，含「前景以外纯绿」硬约束；本
    handler 不拼词、不追加约束）。
  - 第 1 个 **Image**：底图 base（背景，像素级保留）。
  - 其余 **Image**：参考图 refs（构图示意图、App 截图等），依序连同 base 一起喂 AI。

params：
  - `size`：AI 出前景的尺寸档。`"canvas"`（默认）按 `shared.canvas` 的**整幅**宽高
    （`full_w × h`，前景铺满全部分格）取合法档；具体档
    （如 `"1456x3152"`）直接透传。前景出图后由 compose_foreground 内 _fit_cover 归一到
    底图尺寸，故此处只影响 AI 生成分辨率。
  - `keep_debug_layers`（bool，默认 False）：把抠绿前 AI 原图、抠绿后透明前景及其 alpha
    mask 挂到产物 `.info` 上（`"greenscreen_raw"` / `"foreground_layer"` /
    `"foreground_mask"`），供落盘排查「模型到底画了什么 / 绿抠干净没有」。
    默认关闭——多留一张整幅 RGBA 是实打实的内存，只在显式要 debug 时才付代价。

产物：RGBA `Image`（底图 + 抠绿前景合成结果，尺寸 = 底图尺寸）。当
`keep_debug_layers=True` 时带 raw、透明前景和 alpha mask 三种中间态。
"""
from __future__ import annotations

import logging
from typing import Any

from PIL import Image

from ..renderer import compose_foreground

_logger = logging.getLogger("collage_poster.overlay_foreground")


def _split_base_prompt_refs(inputs: Any) -> tuple[Image.Image, str, list[Image.Image]]:
    """把 inputs 拆成 (base, prompt, refs)：唯一 str=prompt，第 1 张 Image=base，其余=refs。"""
    items = inputs if isinstance(inputs, list) else [inputs]
    prompt: str | None = None
    images: list[Image.Image] = []
    for it in items:
        if isinstance(it, str):
            if prompt is not None:
                raise ValueError("overlay_foreground 收到多个字符串输入，无法判定哪个是 prompt")
            prompt = it
        elif isinstance(it, Image.Image):
            images.append(it)
        else:
            raise ValueError(
                f"overlay_foreground 输入项须为 str(prompt) 或 Image，得到 {type(it).__name__}"
            )
    if not prompt or not prompt.strip():
        raise ValueError("overlay_foreground 缺少非空 prompt 输入")
    if not images:
        raise ValueError("overlay_foreground 缺少底图 base（至少一张 Image 输入作背景）")
    base, refs = images[0], images[1:]
    return base, prompt, refs


def handle_overlay_foreground(ctx, inputs: Any, params: dict) -> Image.Image:
    """AI 出绿幕前景 → 抠绿 → compose_foreground 叠到 base 上（背景像素级保留）。产出 RGBA。"""
    base, prompt, refs = _split_base_prompt_refs(inputs)
    size = params.get("size", "canvas")
    keep_debug = bool(params.get("keep_debug_layers", False))

    if size == "canvas":
        canvas = ctx.shared.canvas
        # 前景是整幅图层，按 full_w 取档（tiles 缺省 1 时 == w）。base 本身已是宽图、不进
        # AI，compose_foreground 按 base 尺寸归一贴合，故产物宽由 base 决定、无需再改。
        legal = ctx.ai.canvas_to_size(canvas.full_w, canvas.h)
    else:
        legal = size

    _logger.info(
        "[overlay_foreground] base=%s refs=%d size=%s temperature=%s\n----- prompt -----\n%s\n------------------",
        base.size, len(refs), legal, params.get("temperature"), prompt,
    )

    # AI 只出前景（绿幕底）；base 不进 AI，纯做 PIL 合成底图。refs 才是 AI 的参考图。
    # keep_raw 只在要 debug 时传，避免给 ctx.ai 替身（单测/其它注入实现）强加新参数。
    kw = {"keep_raw": True} if keep_debug else {}
    # backend / temperature 也走关键字：None 时门面回退默认，替身用 **kwargs 吸收即可
    # （见 plan 162）。temperature 只有 gemini 后端真吃，openai 分支忽略。
    fg = ctx.ai.foreground_on_greenscreen(
        refs or [base], prompt, size=legal, backend=params.get("backend"),
        temperature=params.get("temperature"), **kw)

    out = compose_foreground(
        base, fg,
        fit=str(params.get("fit", "cover")),
        anchor=str(params.get("foreground_anchor", "center")),
    )
    if keep_debug:
        # 中间态挂 .info 供 server 落盘：fg 是抠绿后的透明底前景层（回答「卡片被 AI 摆在
        # 哪、抠绿是否打洞」），greenscreen_raw 是抠绿前的 AI 原图（回答「模型画的绿够不够纯」）。
        out.info["foreground_layer"] = fg
        out.info["foreground_mask"] = fg.getchannel("A")
        raw = fg.info.get("greenscreen_raw")
        if raw is not None:
            out.info["greenscreen_raw"] = raw
    return out
