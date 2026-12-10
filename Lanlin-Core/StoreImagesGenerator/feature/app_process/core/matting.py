"""rembg（BiRefNet）真抠图后端：把 rembg / onnxruntime 隔离在此模块。

设计：
- 懒加载——只有真正调用 cutout() 时才 import rembg，未装 rembg 的环境（默认 bfs
  后端）import core 不受影响。
- 单例 session（lru_cache）——new_session 会加载模型权重，每张图重建会极慢；
  全进程复用一个 session。模型名由 config.MATTING_MODEL 决定。
- cutout() 进出都是 PIL.Image（RGBA），用模型 mask 去背景（硬边，与底色无关）；
  契约与 core.image_utils._remove_white_background 一致，可直接互换。
- 内存治理见 cutout()：推理前缩图（config.MATTING_MAX_SIDE）+ 关 alpha_matting，
  把 onnxruntime/pymatting 的大块内存从 10GB+ 量级压下来；再加 arena 收缩
  （config.MATTING_ARENA_SHRINK，默认开）——推理完用带
  memory.enable_memory_arena_shrinkage=cpu:0 的 RunOptions 收缩 onnxruntime 的 CPU
  内存 arena、把峰值那块（~650MB）归还系统（RSS 回落），三者并列、互补。
- CPU/线程治理见 _session()：onnxruntime 默认会吃满所有核（单次抠图 CPU 可达
  ~186%），与内存/换页抖动叠加是「生成抠图时整机卡顿」的主因之一。可用
  config.MATTING_NUM_THREADS 给推理线程数加上限，从源头削掉 CPU 尖峰；与
  MATTING_MAX_SIDE 的内存治理并列、互补。
- 并发治理见 cutout() 里的 _INFER_LOCK：批量走页级线程池（PROJECT_PAGE_CONCURRENCY
  默认 4），多个页面会同时调 cutout()。session 虽是进程级单例（复用，无重复加载），
  但每次 onnxruntime 推理都想吃满核——N 份推理并发 = CPU 被超额认购 N 倍 + N 份推理
  内存峰值同时存在，是批量卡顿的主因。故用进程级锁把推理段串行化：任何时刻只有一份
  推理在跑，CPU/内存峰值从「N 份叠加」降到「1 份」。缩图/alpha 放大是 CPU 轻量、且
  不碰 onnxruntime，留在锁外可与其他页面并行准备，只有真正的推理排队。与上面的线程数
  上限、缩图、arena 收缩并列、互补（它们降单份成本，锁降并发份数）。

首次调用 new_session 时 rembg 会联网把权重下载到 ~/.u2net/（birefnet-portrait
约 170MB），之后离线可用。下载失败 / 未装 rembg 会抛异常，由上游 model_gen
捕获后回退 BFS 去白底。
"""
from __future__ import annotations

import logging
import os
import threading
from functools import lru_cache
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from PIL import Image

logger = logging.getLogger(__name__)

# 推理段进程级锁：把真正吃满核的 onnxruntime 推理串行化。批量页级线程池并发调
# cutout() 时，session 虽复用，但 N 份推理并发会把 CPU 超额认购 N 倍、N 份内存峰值
# 叠加 → 整机卡顿。持此锁保证任何时刻只有一份推理在跑（缩图/alpha 放大不持锁，可并行）。
_INFER_LOCK = threading.Lock()


@lru_cache(maxsize=1)
def _session():
    """按 config.MATTING_MODEL 建并缓存 rembg session（进程级单例）。

    首次调用触发模型权重下载（联网一次）。rembg 未安装会在此抛 ImportError。

    CPU/线程治理：onnxruntime 默认会吃满所有核（单次抠图 CPU 可达 ~186%、24 线程），
    在内存吃紧的机器上叠加换页抖动会让整机卡顿。config.MATTING_NUM_THREADS>0 时，
    在构造 session（InferenceSession）之前 setdefault OMP_NUM_THREADS——rembg 的
    new_session 会据此把 inter/intra op 线程数一并设成该值，从源头削掉 CPU 尖峰，
    代价是单张抠图略慢。线程数必须在建 session 前定下（建好不可改），故只在此读取。
    用 setdefault 不覆盖用户已显式设的 OMP_NUM_THREADS。0 = 不限制（沿用默认占满核）。
    """
    import config
    from rembg import new_session

    n = getattr(config, "MATTING_NUM_THREADS", 0) or 0
    if n > 0:
        os.environ.setdefault("OMP_NUM_THREADS", str(n))
        logger.info(
            f"[matting] 限制推理线程 OMP_NUM_THREADS={os.environ.get('OMP_NUM_THREADS')}"
            f"（config.MATTING_NUM_THREADS={n}，削 CPU 尖峰；setdefault 不覆盖已设值）"
        )

    model = config.MATTING_MODEL or "birefnet-portrait"
    logger.info(f"[matting] 初始化 rembg session：model={model}（首次会下载权重到 ~/.u2net/）")
    return new_session(model)


def _is_birefnet(session) -> bool:
    """判断 session 是否为 BiRefNet 系（其 predict 的归一化/sigmoid/resize 后处理可被复刻）。

    arena 收缩路径靠自己复刻 predict 来注入带收缩配置的 RunOptions，故只能用于
    后处理已知的 BiRefNet 系；其余模型（u2net/isnet 等）后处理不同，不在收缩路径内，
    回落原 remove() 默认推理。判据：类名含 BiRefNet 且具备 sigmoid/normalize 方法。
    """
    return (
        "birefnet" in type(session).__name__.lower()
        and hasattr(session, "sigmoid")
        and hasattr(session, "normalize")
    )


def _cutout_shrink(small: "Image.Image", session) -> "Image.Image":
    """复刻 BiRefNetSessionGeneral.predict + rembg.naive_cutout，但注入收缩 RunOptions。

    rembg 的 remove()→session.predict()→inner_session.run(None, ...) 把 RunOptions 写死成
    None，无法透传收缩指令。这里自己持有 session 的 inner_session，用带
    memory.enable_memory_arena_shrinkage=cpu:0 的 RunOptions 跑推理——推理完即收缩 CPU
    内存 arena 把那块内存还给系统（RSS 回落）。后处理（normalize 参数 / sigmoid /
    min-max 归一 / LANCZOS resize 回原尺寸 / 透明底 composite）逐行复刻 rembg，保证
    输出与 remove(..., alpha_matting=False) 路径一致，仅多了 arena 归还这一副作用。
    """
    import numpy as np
    import onnxruntime as ort
    from PIL import Image as _Image

    run_options = ort.RunOptions()
    run_options.add_run_config_entry("memory.enable_memory_arena_shrinkage", "cpu:0")

    # 与 BiRefNetSessionGeneral.predict 完全相同的归一化（mean/std/1024×1024）与输入喂法。
    feed = session.normalize(
        small, (0.485, 0.456, 0.406), (0.229, 0.224, 0.225), (1024, 1024)
    )
    ort_outs = session.inner_session.run(None, feed, run_options)

    pred = session.sigmoid(ort_outs[0][:, 0, :, :])
    ma, mi = float(np.max(pred)), float(np.min(pred))
    pred = (pred - mi) / (ma - mi)
    pred = np.squeeze(pred)
    mask = _Image.fromarray((pred * 255).astype("uint8"), mode="L")
    mask = mask.resize(small.size, _Image.Resampling.LANCZOS)

    # rembg.naive_cutout：把 small 按 mask 合成到全透明底，得到 RGBA 去背景图。
    empty = _Image.new("RGBA", small.size, 0)
    return _Image.composite(small, empty, mask)


def cutout(img: "Image.Image", top_frac: float | None = None) -> "Image.Image":
    """PIL RGBA -> PIL RGBA：用 rembg + BiRefNet 去背景。抛异常交由上游回退 BFS。

    半图抠图（top_frac）：
    - rembg/BiRefNet 是全图语义分割，本身没有「只抠某块区域」的开关；喂多大就整张分前景。
      故「只扣上半」= 照常全图推理拿到透明 RGBA 后，只让上半部分用抠出的 alpha，下半部分
      贴回原始像素（不透明、原背景保留）。
    - top_frac ∈ (0,1)：上半（整图高度的这一比例）用抠图结果，下半原样保留。None 或不在
      (0,1) 内 = 关闭，行为与原来完全一致（整张抠图）。分界按「整图高度」而非前景包围盒。

    内存治理（关键）：
    - 推理前把图缩到「长边 ≤ config.MATTING_MAX_SIDE」再喂模型，alpha 拿到后用
      LANCZOS 放大回原尺寸贴回原图——onnxruntime/pymatting 的大块内存与像素数同阶，
      3.6MP 全图推理会吃 10GB+ 且 macOS 大块 malloc 用完不还系统、锁在高位；缩到
      1024 长边量级可把峰值砍掉约一个数量级。设 MATTING_MAX_SIDE=0 关闭缩放。
    - 关闭 alpha_matting：pymatting 解全图 alpha 方程是那 10GB+ 大块的主来源，关掉后
      只用模型 mask（硬边），内存再降一档。发丝软边需求可单独按需再开。
    - arena 收缩（config.MATTING_ARENA_SHRINK，默认开）：onnxruntime 的 CPU 内存 arena
      默认抓住推理峰值那块（~650MB）不还系统。开启时走 _cutout_shrink——自己注入带
      memory.enable_memory_arena_shrinkage=cpu:0 的 RunOptions，推理完即收缩归还（RSS
      回落），与上面缩图/关 alpha_matting 并列、互补。关闭或非 BiRefNet 模型则回落原
      remove() 默认推理路径，行为不变。
    """
    from PIL import Image as _Image

    import config

    src = img.convert("RGBA")
    ow, oh = src.size
    max_side = getattr(config, "MATTING_MAX_SIDE", 0) or 0

    # 推理前缩图：长边超阈值才缩，等比，至少 1px。
    small = src
    scaled = False
    if max_side and max(ow, oh) > max_side:
        scale = max_side / max(ow, oh)
        nw, nh = max(1, round(ow * scale)), max(1, round(oh * scale))
        small = src.resize((nw, nh), _Image.LANCZOS)
        scaled = True
        logger.info(f"[matting] 推理前缩图 {ow}x{oh} -> {nw}x{nh}（MATTING_MAX_SIDE={max_side}）")

    # 推理段串行：_session() 与推理都持锁，保证任何时刻只有一份 onnxruntime 推理在跑，
    # 把并发时的 CPU/内存峰值从「N 份叠加」压到「1 份」。缩图已在锁外完成、贴回在锁外进行。
    with _INFER_LOCK:
        session = _session()
        shrink = getattr(config, "MATTING_ARENA_SHRINK", False)
        if shrink and _is_birefnet(session):
            out = _cutout_shrink(small, session).convert("RGBA")
        else:
            from rembg import remove

            if shrink:
                logger.info(
                    "[matting] MATTING_ARENA_SHRINK 开启，但当前模型非 BiRefNet 系，"
                    "无法复刻其后处理注入收缩，回落 remove() 默认推理路径"
                )
            out = remove(small, session=session, alpha_matting=False).convert("RGBA")

    # 缩过图：只取 alpha 放大回原尺寸，贴回「原分辨率 RGB」——保住原图清晰度，
    # 仅边缘按模型 mask 抠形，不让缩图损失原图细节。
    if scaled:
        alpha = out.getchannel("A").resize((ow, oh), _Image.LANCZOS)
        result = src.copy()
        result.putalpha(alpha)
    else:
        result = out

    # 半图抠图：只让上半（整图高度 top_frac）用抠出的透明结果，下半贴回原始像素。
    if top_frac is not None and 0.0 < top_frac < 1.0:
        cut_y = max(1, min(oh - 1, round(oh * top_frac)))
        composed = src.copy()  # 下半保留原图（不透明、原背景）
        composed.paste(result.crop((0, 0, ow, cut_y)), (0, 0))  # 上半换成抠图结果
        logger.info(f"[matting] 半图抠图：上半 0..{cut_y}px 去背景，下半 {cut_y}..{oh}px 原样保留（top_frac={top_frac}）")
        return composed
    return result

