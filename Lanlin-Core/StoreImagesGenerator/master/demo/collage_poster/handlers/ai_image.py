"""ai_image handler：唯一碰 AI 出图的地方。refs 空→文生图、非空→图生图。

输入契约（inputs 来自 step.inputs 解析后的黑板真值，按序）：
  - 恰好一个 **str** 元素是 prompt（完全由上游 build_prompt 提供；本 handler 不拼词、
    不追加任何约束——保命约束是 build_prompt 的职责）。
  - 其余 **Image** 元素依序作参考图（refs）。refs 空 → 文生图，非空 → 图生图。
单 id 输入（inputs 非 list）也支持：单个 str 即纯文生图 prompt。

尺寸（params.size）：
  - `"canvas"`（默认）：按 `ctx.shared.canvas` 取 gpt-image 合法档生成，再 `_fit_cover`
    归一到精确的**整幅**尺寸 `full_w × h`（保证后续叠手机几何一致）。产物是整幅图，故
    按宽画布判据读 `full_w`；`tiles` 缺省 1 时与单格宽相同。
  - `"1k"`：按整幅比例缩进 1024×1536，走 OpenAI 1K 档，再 `_fit_cover` 铺回整幅。
  - 具体档字符串（如 `"1456x3152"`）：直接透传给 AI，不做 _fit_cover 归一。

AI 输出非确定，本 handler 只保证分派正确 + 尺寸归一；视觉验收交画廊人眼。
"""
from __future__ import annotations

import logging
from typing import Any

from PIL import Image

from ._common import _fit_cover

# 出图 prompt 日志：唯一出图口，这里记录真正喂给出图模型的最终 prompt（含 refs 数量与
# 文生/图生模式），供排查「四张 title 字体/字号/粗细不一致」等视觉问题时对齐 prompt。
_logger = logging.getLogger("collage_poster.ai_image")
_ONE_K_PORTRAIT = (1024, 1536)
_ONE_K_LANDSCAPE = (1536, 1024)


def _fit_inside_1k(target: tuple[int, int]) -> tuple[int, int]:
    """按比例缩进同方向的 1K 官方档：竖图 1024×1536，横图 1536×1024。"""
    tw, th = target
    bw, bh = _ONE_K_LANDSCAPE if tw >= th else _ONE_K_PORTRAIT
    scale = min(bw / tw, bh / th)
    return max(1, min(bw, round(tw * scale))), max(1, min(bh, round(th * scale)))


def _split_prompt_refs(inputs: Any) -> tuple[str, list[Image.Image]]:
    """把 inputs 拆成 (prompt, refs)：唯一 str 是 prompt，其余 Image 依序为 refs。"""
    items = inputs if isinstance(inputs, list) else [inputs]
    prompt: str | None = None
    refs: list[Image.Image] = []
    for it in items:
        if isinstance(it, str):
            if prompt is not None:
                raise ValueError("ai_image 收到多个字符串输入，无法判定哪个是 prompt")
            prompt = it
        elif isinstance(it, Image.Image):
            refs.append(it)
        else:
            raise ValueError(
                f"ai_image 输入项须为 str(prompt) 或 Image(ref)，得到 {type(it).__name__}"
            )
    if not prompt or not prompt.strip():
        raise ValueError("ai_image 缺少非空 prompt 输入")
    return prompt, refs


def handle_ai_image(ctx, inputs: Any, params: dict) -> Image.Image:
    """按 refs 空/非空分派文生图/图生图；size=="canvas" 时按画布档生成并归一。"""
    prompt, refs = _split_prompt_refs(inputs)
    size = params.get("size", "canvas")
    backend = params.get("backend")
    temperature = params.get("temperature")  # 仅 gemini 吃，openai 忽略；None=模型默认

    mode = "img2img" if refs else "txt2img"
    _logger.info(
        "[ai_image] mode=%s refs=%d size=%s temperature=%s\n----- prompt -----\n%s\n------------------",
        mode, len(refs), size, temperature, prompt,
    )

    if size == "canvas":
        canvas = ctx.shared.canvas
        # 出的是整幅图（背景/前景铺满全部分格），故按 full_w 取档并归一；tiles 缺省 1 时
        # full_w == w，不分格的模板逐像素零漂移。宽画布下 AI 仍出合法档，_fit_cover 放大
        # 到整幅宽 —— 背景过 AI、放大不伤（design 决策 B）。
        canvas_wh = (canvas.full_w, canvas.h)
        if refs:
            legal = ctx.ai.canvas_to_size(canvas.full_w, canvas.h)
            im = ctx.ai.image_to_image(refs, prompt, size=legal, backend=backend,
                                       temperature=temperature)
        else:
            im = ctx.ai.text_to_image(prompt, canvas_wh, backend=backend,
                                      temperature=temperature)
        return _fit_cover(im, canvas_wh)

    if size == "1k":
        canvas = ctx.shared.canvas
        canvas_wh = (canvas.full_w, canvas.h)
        request = _fit_inside_1k(canvas_wh)
        legal = f"{request[0]}x{request[1]}"
        if refs:
            im = ctx.ai.image_to_image(refs, prompt, size=legal, backend=backend,
                                       temperature=temperature)
        else:
            im = ctx.ai.text_to_image(prompt, request, backend=backend,
                                      temperature=temperature, size=legal)
        return _fit_cover(im, canvas_wh)

    # 具体档：直接透传，不做 _fit_cover 归一。
    if refs:
        return ctx.ai.image_to_image(refs, prompt, size=size, backend=backend,
                                     temperature=temperature)
    # 文生图按具体档：canvas_to_size 只吃宽高，这里已是合法档字符串，直接解析回宽高传入。
    w, h = (int(x) for x in str(size).lower().split("x"))
    return ctx.ai.text_to_image(prompt, (w, h), backend=backend,
                                temperature=temperature)
