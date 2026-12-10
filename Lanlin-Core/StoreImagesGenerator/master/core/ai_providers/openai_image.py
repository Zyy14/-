"""OpenAI 生图统一入口（`gpt-image-2`）：调用方只给 `prompt` + 目标像素 `target_wh`，
不用关心「1K 还是 HD」——内部按目标尺寸自动路由：

- 能被官方三档 `1024x1024`/`1024x1536`/`1536x1024` 之一「盖住」（两边都不超过该档）
  → 走 1K 池。
- 否则（如更大的画布、显式要 2K/4K）→ 走 HD 池，用 `canvas_to_size` 动态折算到
  `gpt-image-2` 允许的自定义像素档（16 倍数 / 长宽比 ≤3:1 / 总像素 ≤8.29M，这是协议
  本身的硬约束，写死在代码里，不做成配置）。

两个池各自是独立的 `RelayPool`（凭据来自 `config.OPENAI_IMAGE_1K_*` / `OPENAI_IMAGE_HD_*`，
可指向不同中转站/套餐）。HD 池全站失败直接向上抛，不再降级到 1K 池；1K 池失败也不升级到
HD 池。`ModerationBlocked` 任何时候都不换池、不重试，直接向上抛。

返回契约：`generate()`/`generate_many()` 内部用 PIL 把出图结果 resize 回精确
`target_wh` 后再编码为 PNG bytes 返回——调用方永远拿到目标尺寸，不用自己算 resize。
"""
from __future__ import annotations

import base64
import io
from typing import Callable
from urllib.parse import urlparse

import httpx
from PIL import Image

import config
from core.ai_providers.errors import ModerationBlocked
from core.ai_providers.relay_pool import RelayCredential, RelayPool, load_credentials_from_env

_CONNECT_TIMEOUT = 180.0


def _request_timeout() -> httpx.Timeout:
    """读超时跟 `config.OPENAI_TIMEOUT`；connect 封顶 180s。"""
    total = float(getattr(config, "OPENAI_TIMEOUT", 600.0) or 600.0)
    return httpx.Timeout(total, connect=min(_CONNECT_TIMEOUT, total))

_OFFICIAL_SIZES: dict[str, tuple[int, int]] = {
    "1024x1024": (1024, 1024),
    "1024x1536": (1024, 1536),
    "1536x1024": (1536, 1024),
}

# Portdan 控制台分组没有字面 `gpt-image-2`，发这个会 404 model_not_found。
# 套餐 id 以他们 /v1/models 列出的为准；已带【】的配置名不改写。
# 只改写打到 portdan 的请求，其它中转站仍发配置里的模型名。
_PORTDAN_MODEL_1K = "gpt-image-2.6【1k快速】"
_PORTDAN_MODEL_HD_HIGH = "gpt-image-2.6-sunburst【高质量】"
# 列表里没有 2.6 中质量套餐，medium/low 与 high 发同一个 id。
_PORTDAN_MODEL_HD_MEDIUM = _PORTDAN_MODEL_HD_HIGH


def _is_portdan_base(api_base: str) -> bool:
    raw = (api_base or "").strip()
    if not raw:
        return False
    if "://" not in raw:
        raw = "https://" + raw
    host = (urlparse(raw).hostname or "").lower()
    return host == "portdan.com" or host.endswith(".portdan.com")


def resolve_image_model(
    api_base: str,
    size: str,
    *,
    model: str | None = None,
    quality: str | None = None,
) -> str:
    """按中转站改写发出去的模型名。

    Portdan：官方三档 size → `gpt-image-2.6【1k快速】`；更大画布走
    `gpt-image-2.6-sunburst【高质量】`（无中质量档，medium/low 也发这一档）。
    其它中转站、非 `gpt-image-2`、或已经带【】的套餐名，一律原样返回。
    """
    name = (model if model is not None else config.OPENAI_IMAGE_MODEL).strip()
    if not _is_portdan_base(api_base) or "【" in name or name != "gpt-image-2":
        return name
    if size in _OFFICIAL_SIZES:
        return _PORTDAN_MODEL_1K
    q = (quality if quality is not None else config.OPENAI_IMAGE_QUALITY).strip().lower()
    if q in ("medium", "low"):
        return _PORTDAN_MODEL_HD_MEDIUM
    return _PORTDAN_MODEL_HD_HIGH


def canvas_to_size(
    w: int, h: int, max_edge: int = 3152, max_ratio: float = 3.0, max_pixels: int = 8_294_400
) -> str:
    """把画布宽高映射到 `gpt-image-2` 合法的就近像素 size，形如 `"1456x3152"`。

    `gpt-image-2` 的 custom size 有三条硬约束，任一越界直接 400：①单边 16 倍数且
    ≤3840、②长宽比 ≤ max_ratio(=3:1)、③总像素 ≤ max_pixels(≈8.29M)。本函数按下面
    四步把任意画布宽高折到同时满足这三条的就近档：

      1. 最长边缩到 max_edge。
      2. 长宽比闸：形状过扁/过方被①放大后可能破 3:1，把过长的那条边收到
         max_ratio × 短边。
      3. 总像素闸：近方形小图被①无谓放大后可能爆总像素，整体等比缩小到
         max_pixels 以内。
      4. 单边取最近 16 倍数并夹 [16, 3840]。

    生成后仍由调用方（本模块的 `generate_many`）resize 回精确画布尺寸。
    """
    longest = max(w, h) or 1
    scale = max_edge / longest
    fw, fh = w * scale, h * scale

    long_e, short_e = max(fw, fh), min(fw, fh)
    if short_e > 0 and long_e > short_e * max_ratio:
        long_e = short_e * max_ratio
        fw, fh = (long_e, short_e) if fw >= fh else (short_e, long_e)

    if fw * fh > max_pixels:
        shrink = (max_pixels / (fw * fh)) ** 0.5
        fw, fh = fw * shrink, fh * shrink

    sw = min(3840, max(16, round(fw / 16) * 16))
    sh = min(3840, max(16, round(fh / 16) * 16))
    return f"{sw}x{sh}"


def _nearest_official_size(w: int, h: int) -> str:
    """按 `w/h` 与三档比值的绝对差最小取最接近档（tie-break 用 dict 插入序）。"""
    target_ratio = w / h if h else 1.0
    best = min(
        _OFFICIAL_SIZES,
        key=lambda k: abs((_OFFICIAL_SIZES[k][0] / _OFFICIAL_SIZES[k][1]) - target_ratio),
    )
    return best


def _route(w: int, h: int) -> tuple[str, str]:
    """返回 `(pool_name, size)`；`pool_name ∈ {"1k", "hd"}`。"""
    nearest = _nearest_official_size(w, h)
    bw, bh = _OFFICIAL_SIZES[nearest]
    if w <= bw and h <= bh:
        return "1k", nearest
    return "hd", canvas_to_size(w, h)


_POOL_LABELS = {"1k": "OpenAI 生图 1K", "hd": "OpenAI 生图 HD"}


def _pool(name: str) -> RelayPool:
    """每次调用都重新读取环境变量，避免缓存陈旧配置（也便于测试 monkeypatch 生效）。"""
    return RelayPool(
        load_credentials_from_env(f"OPENAI_IMAGE_{name.upper()}"),
        pool_label=_POOL_LABELS.get(name, name),
    )


def _extract_image_bytes_list(data: dict) -> list[bytes]:
    """解析 OpenAI Images 响应 `{"data":[{"b64_json"|"url"}, ...]}`，取全部图片字节。"""
    out: list[bytes] = []
    for item in data.get("data") or []:
        if not isinstance(item, dict):
            continue
        b64 = item.get("b64_json")
        if b64:
            try:
                out.append(base64.b64decode(b64))
            except (ValueError, TypeError):
                pass
            continue
        url = item.get("url")
        if url:
            try:
                with httpx.Client(timeout=_request_timeout()) as c:
                    r = c.get(url)
                    r.raise_for_status()
                    out.append(r.content)
            except httpx.HTTPError:
                continue
    return out


def _is_moderation_blocked(err: str) -> bool:
    e = err.lower()
    return "moderation_blocked" in e or "safety system" in e or "safety_violations" in e


def _compress_ref(im: Image.Image) -> Image.Image:
    """按 `config.OPENAI_IMAGE_REF_MAX_EDGE` 等比压缩参考图最长边，降低 input tokens。"""
    max_edge = getattr(config, "OPENAI_IMAGE_REF_MAX_EDGE", 0) or 0
    if max_edge <= 0:
        return im
    w, h = im.size
    if max(w, h) <= max_edge:
        return im
    try:
        scale = max_edge / max(w, h)
        new_size = (max(1, round(w * scale)), max(1, round(h * scale)))
        return im.resize(new_size, Image.Resampling.LANCZOS)
    except Exception:  # noqa: BLE001 — 坏图/缩放异常一律回退原图，不阻断出图
        return im


def _flatten_ref(im: Image.Image, bg: tuple[int, int, int]) -> Image.Image:
    """把带透明区的参考图压到 `bg` 纯色底上，返回 RGB 图（全不透明的图直接转 RGB）。"""
    rgba = im.convert("RGBA")
    if rgba.getchannel("A").getextrema()[0] == 255:
        return rgba.convert("RGB")
    base = Image.new("RGBA", rgba.size, (*bg, 255))
    return Image.alpha_composite(base, rgba).convert("RGB")


def _output_frame(w: int, h: int, max_edge: int = 1536) -> tuple[int, int]:
    """把调用方要的宽高放大到 1K 长边，比例不变。"""
    longest = max(w, h) or 1
    if longest >= max_edge:
        return w, h
    scale = max_edge / longest
    return max(1, round(w * scale)), max(1, round(h * scale))


def _align_ref_to_frame(im: Image.Image, frame: tuple[int, int]) -> Image.Image:
    """把参考图 cover 到目标画布上。1K 图生图按上传图的像素尺寸出图，所以画布必须等于要的 size。"""
    tw, th = frame
    sw, sh = im.size
    if tw <= 0 or th <= 0 or sw <= 0 or sh <= 0 or abs(sw / sh - tw / th) <= 0.02:
        return im
    return fit_image(im.convert("RGBA"), (tw, th), "cover")


def _prepare_1k_refs(
    ref_images: list[Image.Image] | None, target_wh: tuple[int, int]
) -> list[Image.Image] | None:
    """1K 图生图按上传图的像素比例出图，所以参考图一律铺成目标比例，包含 1:1。

    方图目标若原样上传竖图参考，接口会按竖图出图，再拉成 1024×1024 就会把人压扁。
    """
    refs = list(ref_images or [])
    if not refs:
        return None
    w, h = target_wh
    if w <= 0 or h <= 0:
        return refs
    frame = _output_frame(w, h)
    return [_align_ref_to_frame(im, frame) for im in refs]


# 1K 文生图没有参考图，模型不看 size。塞一张同比例空白图走图生图，用这段说明它只负责定尺寸。
_BLANK_SIZE_NOTE = (
    "IMAGE 1 is a blank canvas used only to set the output size and aspect ratio. "
    "Do not copy its empty color, and do not leave any blank margin or border. "
    "Paint the picture described below across the entire frame, edge to edge, "
    "keeping exactly the same aspect ratio as IMAGE 1.\n\n"
)


def _prepare_1k_call(
    prompt: str, ref_images: list[Image.Image] | None, target_wh: tuple[int, int]
) -> tuple[str, list[Image.Image] | None]:
    """1K 池一律走图生图。有参考图就改比例；没有就补一张同比例空白图。"""
    refs = list(ref_images or [])
    if refs:
        return prompt, _prepare_1k_refs(refs, target_wh)
    w, h = target_wh
    frame = _output_frame(max(w, 1), max(h, 1))
    blank = Image.new("RGB", frame, (255, 255, 255))
    return _BLANK_SIZE_NOTE + (prompt or ""), [blank]


def _pil_to_upload(
    im: Image.Image, idx: int, *, bg: tuple[int, int, int] | None = None, compress: bool = True
) -> tuple[str, tuple[str, bytes, str]]:
    """把内存 PIL 图编码成 multipart 文件项，字段名固定 `image[]`（多图 OpenAI 约定）。"""
    src = im if bg is None else _flatten_ref(im, bg)
    buf = io.BytesIO()
    (_compress_ref(src) if compress else src).convert("RGB").save(buf, format="PNG")
    return ("image[]", (f"ref_{idx}.png", buf.getvalue(), "image/png"))


def _cred_index(cred: RelayCredential) -> int:
    """从 `RelayCredential.label`（形如 `"凭据i/总数"`）解析出 1-based 序号，解析失败回退 1。"""
    try:
        return int(cred.label.split("凭据", 1)[1].split("/", 1)[0])
    except (IndexError, ValueError):
        return 1


def _request_once(
    cred: RelayCredential,
    prompt: str,
    size: str,
    ref_images: list[Image.Image] | None,
    ref_bg: tuple[int, int, int] | None,
    n: int,
    *,
    on_wire_request: Callable[..., None] | None = None,
    attempt_counter: dict[str, int] | None = None,
) -> list[bytes]:
    """单次 HTTP 请求：有 ref 走 `/images/edits`（multipart），否则 `/images/generations`。

    HTTP 非 200 且命中 moderation 关键词抛 `ModerationBlocked`；否则抛普通 `Exception`
    交给 `RelayPool` 判重试。解析用 `_extract_image_bytes_list`，空列表也视为失败。

    `on_wire_request`（191 追加）：非 None 时，发请求**前**按调用方约定的关键字调一次
    （`url`/`credential_index`/`attempt`/`json_body` 或 `form_fields`+`file_fields`），
    供 `demo/collage_poster` 的调试追踪（落 `generation_requests.json`）复用；`attempt_counter`
    是调用方在一次 `generate_many` 内共享的可变字典（key=`cred.label`），用来给同一凭据的
    多次重试编号，不影响本函数以外任何状态。
    """
    base = (cred.api_base or "").rstrip("/")
    common = {
        "model": resolve_image_model(base, size),
        "prompt": prompt,
        "size": size,
        "n": max(1, int(n)),
        "output_format": "png",
        "quality": config.OPENAI_IMAGE_QUALITY,
    }
    headers = {"Authorization": f"Bearer {cred.api_key}"}
    refs = list(ref_images or [])
    files = [_pil_to_upload(im, i, bg=ref_bg) for i, im in enumerate(refs)] if refs else None
    if on_wire_request is not None:
        counter = attempt_counter if attempt_counter is not None else {}
        attempt = counter.get(cred.label, 0) + 1
        counter[cred.label] = attempt
        idx = _cred_index(cred)
        if files:
            url = f"{base}/images/edits"
            file_fields = [
                {"field": field, "filename": upload[0], "content_type": upload[2],
                 "bytes": len(upload[1])}
                for field, upload in files
            ]
            on_wire_request(url=url, credential_index=idx, attempt=attempt,
                             form_fields=common, file_fields=file_fields)
        else:
            url = f"{base}/images/generations"
            on_wire_request(url=url, credential_index=idx, attempt=attempt, json_body=common)
    with httpx.Client(timeout=_request_timeout()) as client:
        if files:
            resp = client.post(f"{base}/images/edits", headers=headers, data=common, files=files)
        else:
            resp = client.post(
                f"{base}/images/generations",
                headers={**headers, "Content-Type": "application/json"},
                json=common,
            )
    if resp.status_code != 200:
        err = f"HTTP {resp.status_code}: {resp.text[:300]}"
        if _is_moderation_blocked(err):
            raise ModerationBlocked(f"AI 生成被内容安全策略拦截：{err}")
        raise RuntimeError(err)
    items = _extract_image_bytes_list(resp.json())
    if not items:
        raise RuntimeError("上游未返回图像")
    return items


def fit_image(im: Image.Image, target_wh: tuple[int, int], fit: str = "stretch") -> Image.Image:
    """把出图贴进目标像素。

    stretch 是历史行为：直接拉到目标宽高，比例不一致时会压扁。
    cover 等比放大后居中裁切，人物比例保持不变。
    """
    w, h = target_wh
    if w <= 0 or h <= 0 or im.size == (w, h):
        return im
    if fit == "cover":
        pw, ph = im.size
        if pw <= 0 or ph <= 0:
            return im.resize((w, h), Image.Resampling.LANCZOS)
        scale = max(w / pw, h / ph)
        nw, nh = max(w, round(pw * scale)), max(h, round(ph * scale))
        resized = im.resize((nw, nh), Image.Resampling.LANCZOS)
        left, top = (resized.width - w) // 2, (resized.height - h) // 2
        return resized.crop((left, top, left + w, top + h))
    return im.resize((w, h), Image.Resampling.LANCZOS)


def _resize_all(items: list[bytes], target_wh: tuple[int, int], *, fit: str = "stretch") -> list[bytes]:
    out: list[bytes] = []
    for b in items:
        im = fit_image(Image.open(io.BytesIO(b)).convert("RGBA"), target_wh, fit)
        buf = io.BytesIO()
        im.save(buf, format="PNG")
        out.append(buf.getvalue())
    return out


def generate_many(
    prompt: str,
    target_wh: tuple[int, int],
    *,
    ref_images: list[Image.Image] | None = None,
    ref_bg: tuple[int, int, int] | None = None,
    n: int = 1,
    on_wire_request: Callable[..., None] | None = None,
    fit: str = "stretch",
) -> list[bytes]:
    """按目标像素自动路由到 1K/HD 池出图，返回 resize 回 `target_wh` 的 PNG bytes 列表。

    `on_wire_request`（191 追加，可选）：非 None 时在每次真实 HTTP 请求前调一次，见
    `_request_once` 的说明；缺省 `None` 不改变任何行为，历史调用方零感知。
    """
    w, h = target_wh
    pool_name, size = _route(w, h)
    pool = _pool(pool_name)
    send_prompt, send_refs = (
        _prepare_1k_call(prompt, ref_images, target_wh) if pool_name == "1k" else (prompt, ref_images)
    )
    counter: dict[str, int] = {}
    items = pool.run(
        lambda cred: _request_once(
            cred, send_prompt, size, send_refs, ref_bg, n,
            on_wire_request=on_wire_request, attempt_counter=counter,
        )
    )
    return _resize_all(items, target_wh, fit=fit)


def generate(
    prompt: str,
    target_wh: tuple[int, int],
    *,
    ref_images: list[Image.Image] | None = None,
    ref_bg: tuple[int, int, int] | None = None,
    on_wire_request: Callable[..., None] | None = None,
) -> bytes:
    """`generate_many(..., n=1)[0]` 的薄封装。"""
    return generate_many(
        prompt, target_wh, ref_images=ref_images, ref_bg=ref_bg, n=1,
        on_wire_request=on_wire_request,
    )[0]
