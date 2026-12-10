"""图片导出压缩（上包 Tab 批量下载用）。

提包团队下载的每张图需 < 1M（商店上传体积约束），而 outputs/ 下的原图
必须无损保留。故本模块只在「导出打包」这一步对图片字节做一次性压缩，
不触碰磁盘原图。

策略：先质量降级（转 JPEG 逐级降 quality），仍超限再等比缩小尺寸，
循环逼近直到 < max_bytes；已 < max_bytes 的原图原样返回。

只依赖 PIL + stdlib，无任何磁盘/网络 IO（除调用方传入 Path 时读一次）。
"""
import io
from pathlib import Path

from PIL import Image


def _read_bytes(img_or_path) -> bytes:
    """把入参归一为原始字节：bytes 直用，Path/str 读盘。"""
    if isinstance(img_or_path, (bytes, bytearray)):
        return bytes(img_or_path)
    return Path(img_or_path).read_bytes()


def _encode_jpeg(im: Image.Image, quality: int) -> bytes:
    """按指定质量编码为 JPEG 字节（RGBA/P 先铺白底转 RGB）。"""
    if im.mode in ("RGBA", "LA", "P"):
        rgba = im.convert("RGBA")
        bg = Image.new("RGB", rgba.size, (255, 255, 255))
        bg.paste(rgba, mask=rgba.split()[-1])
        im = bg
    elif im.mode != "RGB":
        im = im.convert("RGB")
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=quality, optimize=True)
    return buf.getvalue()


def compress_under(img_or_path, max_bytes: int = 1024 * 1024) -> bytes:
    """把图片压到 < max_bytes 并返回压缩后字节；已达标则原样返回原字节。

    参数
      img_or_path  bytes / Path / str（磁盘图路径）
      max_bytes    上限字节数，默认 1M（1024*1024）

    先按质量逐级降 JPEG（95→30），仍超限再等比缩尺寸（每轮 *0.85）后再降质量，
    多轮逼近直到达标或尺寸缩到极小。任何异常兜底返回原字节（不抛）。
    """
    raw = _read_bytes(img_or_path)
    if len(raw) <= max_bytes:
        return raw

    try:
        im = Image.open(io.BytesIO(raw))
        im.load()
    except Exception:
        return raw

    best = raw
    work = im
    # 每轮：先在当前尺寸下逐级降质量找达标；不行就缩尺寸重来。
    for _ in range(12):
        for q in (95, 85, 75, 65, 55, 45, 35):
            enc = _encode_jpeg(work, q)
            if len(enc) < len(best):
                best = enc
            if len(enc) <= max_bytes:
                return enc
        # 尺寸缩到极小仍不达标就停，返回目前最小的
        w, h = work.size
        nw, nh = int(w * 0.85), int(h * 0.85)
        if nw < 16 or nh < 16:
            break
        work = work.resize((nw, nh), Image.LANCZOS)

    return best
