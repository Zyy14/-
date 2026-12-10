"""内容安全拦截后，换一张库存模特再生成。

只处理落在 female_models / male_models 里的参考图。其它图（截图、风格参考）
被拦截时不换人，原样把失败交回去。同一张人最多记一次拦截，最多再换 2 次。
"""
from __future__ import annotations

import logging
from pathlib import Path

from PIL import Image

from core.ai_providers.errors import ModerationBlocked
from core.model_blacklist import record_moderation_hit
from core.prompt_builder import pick_model_refs

logger = logging.getLogger(__name__)

# 第一次被拦之后，最多再换 2 张模特。
_EXTRA_DRAWS = 2


def stock_model_gender(path: str) -> str | None:
    """库存模特目录才返回性别；其它路径返回 None。"""
    parent = Path(path).parent.name
    if parent == "male_models":
        return "male"
    if parent == "female_models":
        return "female"
    return None


def redraw_model_ref(blocked: str, exclude: set[str] | None = None) -> str | None:
    """避开刚被拦的图和黑名单，再抽一张同性别库存模特。没有则返回 None。"""
    gender = stock_model_gender(blocked)
    if gender is None:
        return None
    skip = set(exclude or ())
    skip.add(blocked)
    for path in pick_model_refs(gender, 1, exclude=skip):
        if path not in skip and Path(path).exists():
            return path
    return None


def load_model_image(path: str) -> Image.Image:
    """打开库存模特，并把路径记在 info 上，供后续换人识别。"""
    with Image.open(path) as im:
        image = im.convert("RGBA")
    image.info["picked_path"] = path
    return image


def model_path_of(image: Image.Image | None) -> str | None:
    info = getattr(image, "info", None) or {}
    picked = info.get("picked_path")
    if isinstance(picked, str) and picked.strip() and stock_model_gender(picked):
        return picked
    return None


def stock_model_index(refs: list) -> int | None:
    """多张参考图里，取最后一张带库存模特路径的。"""
    found = None
    for index, image in enumerate(refs):
        if model_path_of(image):
            found = index
    return found


def generate_image_redrawing_model(prompt: str, target_wh: tuple[int, int], refs: list, **kwargs) -> bytes:
    """带库存模特的生图。模特被安全拦截时换一张，再打同一次请求。"""
    from core.ai_providers.fallback import generate_image_with_fallback

    images = list(refs or [])
    exclude: set[str] = set()
    for attempt in range(_EXTRA_DRAWS + 1):
        try:
            return generate_image_with_fallback(
                prompt, target_wh, ref_images=images or None, **kwargs,
            )[0]
        except ModerationBlocked:
            index = stock_model_index(images)
            if index is None or attempt >= _EXTRA_DRAWS:
                raise
            path = model_path_of(images[index])
            if not path:
                raise
            record_moderation_hit(path)
            exclude.add(path)
            nxt = redraw_model_ref(path, exclude)
            if not nxt:
                raise
            logger.info(
                "内容安全拦截，换模特重新生成：%s -> %s",
                Path(path).name, Path(nxt).name,
            )
            images[index] = load_model_image(nxt)


def retry_stock_model(first_path: str | None, invoke):
    """调用 invoke(path)。库存模特被安全拦截时记一次、换人、再调用。

    first_path 不是库存模特时，拦截原样抛出，不计数。次数用尽或无图可换时，
    抛出最后一次 ModerationBlocked。
    """
    path = first_path
    exclude: set[str] = set()
    last: ModerationBlocked | None = None
    for attempt in range(_EXTRA_DRAWS + 1):
        try:
            return invoke(path)
        except ModerationBlocked as exc:
            last = exc
            if not path or stock_model_gender(path) is None or attempt >= _EXTRA_DRAWS:
                raise
            record_moderation_hit(path)
            exclude.add(path)
            nxt = redraw_model_ref(path, exclude)
            if not nxt:
                raise
            logger.info(
                "内容安全拦截，换模特重新生成：%s -> %s",
                Path(path).name, Path(nxt).name,
            )
            path = nxt
    if last is not None:
        raise last
    raise RuntimeError("换模特重试未执行")
