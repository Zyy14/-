"""rembg（BiRefNet）真抠图后端：把 rembg / onnxruntime 隔离在此模块。

设计：
- 懒加载——只有真正调用 cutout() 时才 import rembg，未装 rembg 的环境（默认 bfs
  后端）import core 不受影响。
- 单例 session（lru_cache）——new_session 会加载模型权重，每张图重建会极慢；
  全进程复用一个 session。模型名由 config.MATTING_MODEL 决定。
- cutout() 进出都是 PIL.Image（RGBA），alpha_matting=True 产出软发丝边，与底色
  无关；契约与 core.image_utils._remove_white_background 一致，可直接互换。

首次调用 new_session 时 rembg 会联网把权重下载到 ~/.u2net/（birefnet-portrait
约 170MB），之后离线可用。下载失败 / 未装 rembg 会抛异常，由上游 model_gen
捕获后回退 BFS 去白底。
"""
from __future__ import annotations

import logging
from functools import lru_cache
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from PIL import Image

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _session():
    """按 config.MATTING_MODEL 建并缓存 rembg session（进程级单例）。

    首次调用触发模型权重下载（联网一次）。rembg 未安装会在此抛 ImportError。
    """
    import config
    from rembg import new_session

    model = config.MATTING_MODEL or "birefnet-portrait"
    logger.info(f"[matting] 初始化 rembg session：model={model}（首次会下载权重到 ~/.u2net/）")
    return new_session(model)


def cutout(img: "Image.Image") -> "Image.Image":
    """PIL RGBA -> PIL RGBA：用 rembg + BiRefNet 去背景，保留软 alpha（发丝）。

    alpha_matting 参数：foreground/background 阈值划定确定前/背景，erode_size 控制
    过渡带宽度；这套是 rembg 对人像较稳的默认区间。抛异常交由上游回退 BFS。
    """
    from rembg import remove

    out = remove(
        img,
        session=_session(),
        alpha_matting=True,
        alpha_matting_foreground_threshold=240,
        alpha_matting_background_threshold=10,
        alpha_matting_erode_size=10,
    )
    return out.convert("RGBA")
