"""gen_cards handler：AI 出「绿幕上的 N 张卡片」→ 抠绿 → 切成独立 sprite → 拼成一张透明底卡片层。

与 `overlay_foreground` 的分工（这是本 handler 存在的理由）：
  - `overlay_foreground` 一步做完「AI 出图 + 抠绿 + 叠到底图」，返回的已是**合成图**，
    卡片摆在哪完全由 AI 画出来的位置决定 —— 位置不可调，中间态也拿不到纯卡片层。
  - 本 handler 只做「出素材 + 摆位」：AI 只负责画卡片长什么样（画在哪无所谓），
    摆位交给 `renderer.compose_cards` 用 PIL 按模板给的几何数字精确执行。
    产物是**透明底的卡片层**（画布尺寸），不含底图 —— 故它能作为独立产物落盘查看，
    再由后续步骤（overlay_cards / compose）叠到 bg+手机上。

链路：ctx.ai.foreground_on_greenscreen（出图+抠绿）→ renderer.split_sprites（连通域切卡）
→ renderer.compose_cards（逐张缩放/旋转/对位，叠到透明画布）。

inputs 契约（按类型自动分，顺序无所谓）：
  - 唯一 **str**：prompt（由上游 build_prompt 的 foreground 模板给全，含绿幕硬约束）。
  - 所有 **Image**：参考图 refs（版式示意图、App 截图等），依序喂 AI。

params：
  - `count`（int，默认 3）：期望卡片张数；切分时多于此数按面积取最大的前 N 个。
  - `card_w_frac`（float，默认 0.34）：每张卡统一宽度占画布宽的比例（三张同宽 → 同尺寸）。
  - `card_w_fracs`（list[float]，可选）：逐卡宽度比例，须给满 count 项；给出后覆盖
    `card_w_frac`，用于递增、递减等尺寸节奏。
  - `centers`（list[[x_frac, y_frac]]）：每张卡中心的归一化坐标，**从左到右**给。
    卡片行的 Y 就在这里调（如对齐手机机身垂直中点）。
  - `angles`（list[float]）：每张卡倾斜角，CSS 顺时针为正，与 centers 一一对应。
  - `z_order`（list[int]，可选）：绘制顺序（索引列表，后画的压在前面）。
    缺省按 centers 顺序绘制；给 `[0,2,1]` 即「左→右→中」，中间那张压在左右上面。
  - `shadow`（dict，可选）：给每张卡加投影，缺省不加。字段 `blur` / `opacity` /
    `offset: [dx, dy]` / `grow` / `color:[r,g,b]`，含义见 `renderer.compose_cards`。投影按卡自身 alpha
    形状生成，故倾斜的卡投影也跟着斜；逐张先投影后卡体，层次自然。
  - `size`：AI 出图尺寸档，`"canvas"`（默认）按 shared.canvas 的**整幅**宽高取合法档。
  - `keep_debug_layers`（bool，默认 False）：把抠绿前的 AI 原图挂到产物
    `.info["greenscreen_raw"]`，供落盘排查「模型画的绿够不够纯、卡片有没有相连」。
    默认关闭（多留一张整幅 RGBA 是实打实的内存）。摆位后的卡片层本就是产物，无需另挂。

产物：RGBA `Image`（**整幅**尺寸 `canvas.full_w × canvas.h` 的**透明底卡片层**，不含底图）。
它是整幅图层而非单格产物，故按宽画布判据读 `full_w`；`tiles` 缺省 1 时 `full_w == w`。
"""
from __future__ import annotations

import logging
from typing import Any

from PIL import Image

from ..renderer import compose_cards, split_sprites

_logger = logging.getLogger("collage_poster.gen_cards")


def _split_prompt_refs(inputs: Any) -> tuple[str, list[Image.Image]]:
    """把 inputs 拆成 (prompt, refs)：唯一 str=prompt，其余 Image=参考图。"""
    items = inputs if isinstance(inputs, list) else [inputs]
    prompt: str | None = None
    refs: list[Image.Image] = []
    for it in items:
        if isinstance(it, str):
            if prompt is not None:
                raise ValueError("gen_cards 收到多个字符串输入，无法判定哪个是 prompt")
            prompt = it
        elif isinstance(it, Image.Image):
            refs.append(it)
        else:
            raise ValueError(
                f"gen_cards 输入项须为 str(prompt) 或 Image，得到 {type(it).__name__}"
            )
    if not prompt or not prompt.strip():
        raise ValueError("gen_cards 缺少非空 prompt 输入")
    if not refs:
        raise ValueError("gen_cards 缺少参考图（至少一张 Image 输入）")
    return prompt, refs


def handle_gen_cards(ctx, inputs: Any, params: dict) -> Image.Image:
    """AI 出绿幕卡片 → 抠绿 → 切分 → PIL 按几何摆位，产出透明底卡片层（画布尺寸）。"""
    prompt, refs = _split_prompt_refs(inputs)

    count = int(params.get("count", 3))
    card_w_frac = float(params.get("card_w_frac", 0.34))
    raw_card_w_fracs = params.get("card_w_fracs")
    card_w_fracs = (
        [float(value) for value in raw_card_w_fracs]
        if raw_card_w_fracs is not None else None
    )
    centers = params.get("centers") or []
    angles = params.get("angles") or []
    z_order = params.get("z_order")

    if len(centers) != count:
        raise ValueError(f"gen_cards 需 centers 给 {count} 项，实得 {len(centers)}")
    if len(angles) != count:
        raise ValueError(f"gen_cards 需 angles 给 {count} 项，实得 {len(angles)}")
    if card_w_fracs is not None and len(card_w_fracs) != count:
        raise ValueError(
            f"gen_cards 需 card_w_fracs 给 {count} 项，实得 {len(card_w_fracs)}"
        )
    if card_w_fracs is not None and any(value <= 0 for value in card_w_fracs):
        raise ValueError("gen_cards 的 card_w_fracs 必须全部大于 0")

    canvas = ctx.shared.canvas
    size = params.get("size", "canvas")
    # 卡片层是整幅图层（跨全部分格），故按 full_w 取档；tiles 缺省 1 时 == w，零漂移。
    legal = ctx.ai.canvas_to_size(canvas.full_w, canvas.h) if size == "canvas" else size

    _logger.info(
        "[gen_cards] refs=%d count=%d size=%s card_w_frac=%.3f card_w_fracs=%s\n----- prompt -----\n%s\n------------------",
        len(refs), count, legal, card_w_frac, card_w_fracs, prompt,
    )

    # keep_raw 只在要 debug 时传，避免给 ctx.ai 替身（单测/其它注入实现）强加新参数。
    keep_debug = bool(params.get("keep_debug_layers", False))
    kw = {"keep_raw": True} if keep_debug else {}
    # backend 也走关键字：None 时门面回退默认，替身用 **kwargs 吸收即可（见 plan 162）。
    fg = ctx.ai.foreground_on_greenscreen(
        refs, prompt, size=legal, backend=params.get("backend"), **kw)
    sprites = split_sprites(fg, expect=count)
    _logger.info("[gen_cards] 抠绿后切出 %d 块（期望 %d）", len(sprites), count)
    if not sprites:
        raise ValueError("gen_cards 抠绿后未切出任何卡片（AI 可能画满整幅或未留绿幕）")

    # 切出的块数可能少于期望（AI 把两张卡画到一起而相连）：按实得张数循环取用，
    # 保证 centers 全部摆满，不因少切一块就丢位置。
    picked = [sprites[i % len(sprites)] for i in range(count)]

    # 摆位顺序：z_order 决定谁压在最前（后画的在上）。
    order = list(z_order) if z_order else list(range(count))
    if sorted(order) != list(range(count)):
        raise ValueError(f"gen_cards z_order 须为 0..{count - 1} 的排列，实得 {z_order}")

    # 整幅尺寸的透明卡片层：centers/card_w_frac 是相对整幅宽的归一坐标。
    blank = Image.new("RGBA", (canvas.full_w, canvas.h), (0, 0, 0, 0))
    out = compose_cards(
        blank,
        [picked[i] for i in order],
        [tuple(centers[i]) for i in order],
        [float(angles[i]) for i in order],
        card_w_frac,
        card_w_fracs=[card_w_fracs[i] for i in order] if card_w_fracs else None,
        shadow=params.get("shadow"),
    )
    if keep_debug:
        raw = fg.info.get("greenscreen_raw")
        if raw is not None:
            out.info["greenscreen_raw"] = raw
    return out
