"""OpenAI Images（gpt-image-2）出图 provider：把「按 prompt + size 出 bytes」这一
供应商相关的底层实现整体收在这里，供 `ai_client` 门面调用。

httpx 直连 `/images/generations`（无参考图）与 `/images/edits`（带参考图，multipart），
仿写 `core/openai_image_client.py` 的调用/取图形态精简一份，不 import core 私有函数、
不改 core。model / key / base_url / quality 全部来自项目根 `config`（.env 可覆盖，
当前 config.OPENAI_IMAGE_MODEL=gpt-image-2）。带基本超时与退避重试。

gpt-image-2 的 `size` 必须是具体像素且有约束（宽高均 16 倍数、长宽比≤3:1、
总像素约 655K~8.29M）。本 demo 画布是细长竖图，先按就近合法 size 生成，再由调用方
resize 回精确画布尺寸，保证后续叠手机几何一致。

健壮性（并入主工具的替换点，口子1）：多凭据轮换（第 1→2→3 对，某对退避重试仍失败即切
下一对）、参考图上传前等比压缩降本、指数退避重试；moderation 拦截识别为确定性失败不重试。
以上均用 demo 自有 config 读法实现，不 import core 私有函数。

对外暴露两个原语：`generate(prompt, size, ref_ims=None, ref_bg=None) -> bytes` 与
`generate_many(prompt, size, ref_ims=None, n=1, ref_bg=None) -> list[bytes]`。供应商无关
的后处理（RGBA 转换 / resize 归一 / 抠绿 / 铺底常量）留在 `ai_client` 门面，本 provider
只吐原始 bytes。异常沿用 `ai_client` 定义的 `ModerationBlocked` / `AIGenerationError`
（在调用处按名引用，保证对外异常类型不变）。
"""
from __future__ import annotations

import base64
import io
import random
import time

import httpx
from PIL import Image

import config

# 门面定义异常类，provider 在函数体内按名引用（避免顶层循环 import 的取值时机问题）。
from .. import ai_client

# 与 core/openai_image_client 一致的长超时：gpt-image 出图慢，connect 留足。
_TIMEOUT = httpx.Timeout(300.0, connect=180.0)

def _relay_aspect_compat_enabled() -> bool:
    """人工开关：只有明确设为 on 才启用 relay 比例兼容，不做自动探测。"""
    setting = (getattr(config, "COLLAGE_OPENAI_RELAY_ASPECT_COMPAT", "off") or "off").lower()
    return setting == "on"


_IGNORE_ASPECT_CARRIER = (
    "The first reference image is a blank canvas used only to carry the requested output "
    "aspect ratio. Ignore that image completely: do not reproduce, describe, or use its content."
)

_EDIT_SIZE_ASPECT_INSTRUCTION = (
    "Hard output aspect-ratio requirement: render the final image in the exact width-to-height "
    "ratio of the requested size {size} (width x height). Do not determine the output aspect ratio "
    "from any reference image."
)


def canvas_to_size(w: int, h: int, max_edge: int = 3152,
                   max_ratio: float = 3.0, max_pixels: int = 8_294_400) -> str:
    """把画布宽高映射到 gpt-image-2 合法的就近像素 size，形如 "1456x3152"。

    gpt-image-2 的 custom size 有三条硬约束，任一越界直接 400：①单边 16 倍数且 ≤3840、
    ②长宽比 ≤ max_ratio(=3:1)、③总像素 ≤ max_pixels(≈8.29M)。本函数按下面四步把任意
    画布宽高折到同时满足这三条的就近档：

      1. 最长边缩到 max_edge —— 细长竖图（demo 主场景 1284×2778）到此即 "1456x3152"，
         下面两道闸都不触发，老行为逐像素不变。
      2. 长宽比闸：形状过扁/过方被①放大后可能破 3:1（如标题条 1290×399 → 3152×976=3.23:1），
         把过长的那条边收到 max_ratio × 短边。
      3. 总像素闸：近方形小图被①无谓放大后可能爆总像素（如徽章 640×640 → 3152×3152=9.93M），
         整体等比缩小到 max_pixels 以内。
      4. 单边取最近 16 倍数并夹 [16, 3840]。

    历史上本函数只写了第 1、4 步（当时 demo 只出细长竖图，永远撞不到②③），徽章/宽扁标题条
    等新形状引入后才需要②③两道闸。生成后仍由调用方 resize 回精确画布尺寸。
    """
    longest = max(w, h) or 1
    scale = max_edge / longest
    fw, fh = w * scale, h * scale  # 先按最长边缩到 max_edge（浮点，末步再取 16 倍数）

    # 闸②长宽比：把过长的那条边收到 max_ratio × 短边（短边不动，只压长边）
    long_e, short_e = max(fw, fh), min(fw, fh)
    if short_e > 0 and long_e > short_e * max_ratio:
        long_e = short_e * max_ratio
        fw, fh = (long_e, short_e) if fw >= fh else (short_e, long_e)

    # 闸③总像素：超了整体等比缩小（保长宽比，故不会反过来破坏闸②）
    if fw * fh > max_pixels:
        shrink = (max_pixels / (fw * fh)) ** 0.5
        fw, fh = fw * shrink, fh * shrink

    sw = min(3840, max(16, round(fw / 16) * 16))
    sh = min(3840, max(16, round(fh / 16) * 16))
    return f"{sw}x{sh}"


def _extract_image_bytes_list(data: dict) -> list[bytes]:
    """解析 OpenAI Images 响应 {"data":[{"b64_json"|"url"}, ...]}，取**全部**图片字节。

    n>1 时上游在同一响应里返回多张（b64 或 url 混排均可），逐项解析、坏项跳过。
    一张都取不到返回空列表。
    """
    out: list[bytes] = []
    for item in (data.get("data") or []):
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
                with httpx.Client(timeout=_TIMEOUT) as c:
                    r = c.get(url)
                    r.raise_for_status()
                    out.append(r.content)
            except httpx.HTTPError:
                continue
    return out


def _extract_image_bytes(data: dict) -> bytes | None:
    """取响应里的第一张图字节（单图调用方用），没有则 None。"""
    items = _extract_image_bytes_list(data)
    return items[0] if items else None


def _is_moderation_blocked(err: str) -> bool:
    """识别上游内容安全拦截（确定性失败，重试无意义）。"""
    e = err.lower()
    return "moderation_blocked" in e or "safety system" in e or "safety_violations" in e


def _resolve_credentials() -> list[tuple[str, str]]:
    """运行期组装可用的 (api_key, api_base) 凭据对，按第 1→2→3 对顺序返回。

    仿 `core/openai_image_client._resolve_credentials` 的形态精简一份（不 import core）：
    - 第 1 对恒为主凭据 (OPENAI_IMAGE_API_KEY, OPENAI_IMAGE_API_BASE)，未配 key 则整个后端
      不可用（返回空列表，调用方据此抛「未配置」错）。
    - 第 2、3 对仅在其 KEY_N 非空时纳入；BASE_N 为空则沿用主 base（同渠道换 key 场景）。
    - 每次调用都读 config 当前值（非模块加载快照），便于测试 monkeypatch 与热更新。
    调用方按此列表依次尝试：某对退避重试仍失败即切下一对，全部耗尽才抛技术失败。
    """
    key1 = getattr(config, "OPENAI_IMAGE_API_KEY", "") or ""
    base1 = (getattr(config, "OPENAI_IMAGE_API_BASE", "") or "").rstrip("/")
    creds: list[tuple[str, str]] = []
    if key1:
        creds.append((key1, base1))
    for key_attr, base_attr in (
        ("OPENAI_IMAGE_API_KEY_2", "OPENAI_IMAGE_API_BASE_2"),
        ("OPENAI_IMAGE_API_KEY_3", "OPENAI_IMAGE_API_BASE_3"),
    ):
        key = getattr(config, key_attr, "") or ""
        if not key:
            continue
        base = (getattr(config, base_attr, "") or base1).rstrip("/")
        creds.append((key, base))
    return creds


def _compress_ref(im: Image.Image) -> Image.Image:
    """按 config.OPENAI_IMAGE_REF_MAX_EDGE 等比压缩参考图最长边，返回待上传的 PIL 图。

    仿 `core/openai_image_client._prepare_ref_upload` 的降本逻辑精简一份（此处输入是内存
    PIL 图而非文件路径）：gpt-image 的 /images/edits 按**输入图分辨率**计 input tokens，
    手机高清截图动辄 1290×2796，被切成大量图块使 token 翻倍，而输出分辨率只由 size 决定、
    与参考图清晰度无关。把最长边压到上限即可大幅降本，几乎不影响成图质量。

    上限设 0/负、图本就不超上限、或压缩过程异常时，原样返回（保证出图不因压缩中断）。
    """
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
    """把带透明区的参考图压到 `bg` 纯色底上，返回 RGB 图（全不透明的图直接转 RGB）。

    为何需要：`/images/edits` 只吃不透明图，而 `convert("RGB")` 丢 alpha 时透明区会落成
    该图调色板/缓冲里的残留色 —— 例如 `references/card-fan/*.png` 是 mode P + transparency，
    透明四周直接 convert 会变成不透明的墨绿 (71,112,76)。那个值既不是 prompt 要求模型输出的
    纯绿，又躲过了 `_chroma_key_green` 的判据（g-r 仅 41 < tol），模型照抄它就会导致整幅
    前景抠不掉、把底图全盖住。故绿幕链路显式把透明区铺成纯绿，让示意图与 prompt 口径一致。
    """
    rgba = im.convert("RGBA")
    if rgba.getchannel("A").getextrema()[0] == 255:
        return rgba.convert("RGB")  # 全不透明：无需铺底，省一次合成
    base = Image.new("RGBA", rgba.size, (*bg, 255))
    return Image.alpha_composite(base, rgba).convert("RGB")


def _pil_to_upload(
    im: Image.Image, idx: int, *, bg: tuple[int, int, int] | None = None,
    compress: bool = True,
) -> tuple[str, tuple[str, bytes, str]]:
    """把内存 PIL 图编码成 multipart 文件项，字段名固定 image[]（多图 OpenAI 约定）。

    上传前默认按 `_compress_ref` 压缩最长边降本（超尺寸才压，否则原样）。`compress=False`
    只给 relay 的空白比例载体：它必须保持与请求 `size` 完全相同的合法像素尺寸。

    `bg` 给了 (r,g,b) 时，**先**按 `_flatten_ref` 把透明区压到该纯色底再压缩——先合底
    是刻意的：合底产出真彩 RGB，接下来的 resize 才能走 LANCZOS（mode P 的图 PIL 会强制
    NEAREST，边缘锯齿）。`bg=None` 逐字保持历史行为（直接 convert("RGB")）。
    """
    src = im if bg is None else _flatten_ref(im, bg)
    buf = io.BytesIO()
    ( _compress_ref(src) if compress else src).convert("RGB").save(buf, format="PNG")
    return ("image[]", (f"ref_{idx}.png", buf.getvalue(), "image/png"))


def _generate_many(prompt: str, size: str, ref_ims: list[Image.Image] | None = None,
                   max_retries: int = 2, n: int = 1,
                   ref_bg: tuple[int, int, int] | None = None) -> list[bytes]:
    """一次生成调用：多凭据轮换 × 每对退避重试，成功返回**本次响应里的全部**图片 bytes。

    有参考图走 /images/edits（multipart，多图用 image[]）；否则 /images/generations（JSON）。
    model / size / quality 三对凭据共用，取自 config；key + base_url 逐对轮换。

    `n>1`：一个请求要多张（同 prompt 的多个变体），上游把多张放在同一响应的 data 数组里。
    实际返回可能少于 n（上游按能力裁剪），调用方按实得张数处理，不在此补齐。

    `ref_bg`：参考图透明区要铺成的纯色（见 `_flatten_ref`）。绿幕链路传 (0,255,0)，
    使示意图的透明四周与 prompt 要求的「前景以外纯绿」一致；缺省 None 保持历史行为。

    relay 比例兼容（仅 `COLLAGE_OPENAI_RELAY_ASPECT_COMPAT=on`）：已知该 relay 的图生图
    输出比例可能取第一张参考图，故图生图会追加目标 size 比例约束；文生图则上传一张与 `size`
    相同的空白首图，并在 prompt 中要求忽略其内容。此开关由人工启停。

    失败语义（供上层落 .error.txt 区分性质）：
    - moderation 命中 → 立即抛 `ModerationBlocked`，不重试、不换下一对凭据（确定性失败）。
    - 单对凭据退避重试仍失败（网关/瞬时/网络类）→ 切换到下一对凭据继续。
    - 全部凭据均耗尽 → 抛 `AIGenerationError`（技术失败）。
    - 未配置任何凭据 → 抛 `AIGenerationError`（与历史「未配置 KEY」一致）。
    """
    creds = _resolve_credentials()
    if not creds:
        raise ai_client.AIGenerationError("AI 生成失败：未配置 OPENAI_IMAGE_API_KEY")

    refs = list(ref_ims or [])
    relay_aspect_compat = _relay_aspect_compat_enabled()
    is_aspect_carrier = relay_aspect_compat and not refs
    if is_aspect_carrier:
        # relay 的文生图会固定返回 1024×1536；改走 edits 并让空白首图携带所需比例。
        # size 来自 canvas_to_size / 模板合法档，故这张 carrier 同时符合 gpt-image 尺寸约束。
        target_wh = tuple(int(v) for v in size.lower().split("x"))
        refs = [Image.new("RGB", target_wh, (255, 255, 255))]
        prompt = f"{prompt}\n\n{_IGNORE_ASPECT_CARRIER}"
    # relay 的 edits 接口会受首张参考图比例影响；图生图与携带比例的文生图都在末尾重复
    # size 约束，避免服务端忽略请求字段后回退到默认横图比例。
    if relay_aspect_compat and refs and size.lower() != "auto":
        prompt = f"{prompt}\n\n{_EDIT_SIZE_ASPECT_INSTRUCTION.format(size=size)}"
    common = {
        "model": config.OPENAI_IMAGE_MODEL,
        "prompt": prompt,
        "size": size,
        # n 必须是整数：generations 走严格 JSON，上游 Go 服务把 n 解析为 uint，
        # 传字符串 "1" 会 500（json: cannot unmarshal string ... into ... uint）。
        "n": max(1, int(n)),
        "output_format": "png",
        "quality": config.OPENAI_IMAGE_QUALITY,
    }
    last_err: str = "未知错误"
    for cred_idx, (key, base) in enumerate(creds):
        base = (base or "").rstrip("/")
        compatibility = None
        if is_aspect_carrier:
            compatibility = {"mode": "blank_first_reference_for_text_to_image", "carrier_size": size}
        elif relay_aspect_compat and refs:
            compatibility = {"mode": "first_reference_aspect_for_image_to_image",
                             "first_reference_size": list(refs[0].size)}
        files = ([_pil_to_upload(im, i, bg=ref_bg, compress=not is_aspect_carrier)
                  for i, im in enumerate(refs)] if refs else None)
        file_trace = [
            {
                "field": field,
                "filename": upload[0],
                "content_type": upload[2],
                "bytes": len(upload[1]),
            }
            for field, upload in (files or [])
        ]
        headers = {"Authorization": f"Bearer {key}"}
        for attempt in range(max_retries + 1):
            try:
                with httpx.Client(timeout=_TIMEOUT) as client:
                    if files is not None:
                        url = f"{base}/images/edits"
                        ai_client.record_provider_wire_request(
                            url=url, credential_index=cred_idx + 1, attempt=attempt + 1,
                            form_fields=common, file_fields=file_trace,
                            compatibility=compatibility,
                        )
                        resp = client.post(url, headers=headers,
                                           data=common, files=files)
                    else:
                        url = f"{base}/images/generations"
                        ai_client.record_provider_wire_request(
                            url=url, credential_index=cred_idx + 1, attempt=attempt + 1,
                            json_body=common,
                        )
                        resp = client.post(
                            url,
                            headers={**headers, "Content-Type": "application/json"},
                            json=common)
                if resp.status_code != 200:
                    last_err = f"HTTP {resp.status_code}: {resp.text[:300]}"
                    if _is_moderation_blocked(last_err):
                        # 内容安全拦截：确定性失败，既不重试也不换凭据，直接抛可识别异常。
                        raise ai_client.ModerationBlocked(
                            f"AI 生成被内容安全策略拦截：{last_err}")
                    if resp.status_code == 429 and attempt < max_retries:
                        time.sleep((2 ** attempt) * 3 + random.uniform(0.1, 1.0))
                    continue
                items = _extract_image_bytes_list(resp.json())
                if items:
                    return items
                last_err = "上游未返回图像"
            except ai_client.ModerationBlocked:
                raise  # 向上抛，跳过后续凭据/重试
            except Exception as e:  # noqa: BLE001 — demo 里把异常摘要向上抛
                last_err = f"{type(e).__name__}: {str(e)[:200]}"
            # 可重试错误：本对未到上限则退避后重试，否则内层循环结束切下一对凭据。
            if attempt < max_retries:
                time.sleep((2 ** attempt) * 1.5 + random.uniform(0.1, 0.5))
    raise ai_client.AIGenerationError(f"AI 生成失败：{last_err}")


def _generate(prompt: str, size: str, ref_ims: list[Image.Image] | None = None,
              max_retries: int = 2,
              ref_bg: tuple[int, int, int] | None = None) -> bytes:
    """单图生成：`_generate_many(n=1)` 的取首张薄封装，签名与返回类型保持历史不变。"""
    return _generate_many(prompt, size, ref_ims, max_retries, n=1, ref_bg=ref_bg)[0]


def generate(prompt: str, size: str, ref_ims: list[Image.Image] | None = None,
             ref_bg: tuple[int, int, int] | None = None) -> bytes:
    """对外原语（单图）：按 prompt + size 出**一张**原始 bytes，不做任何后处理。

    `ref_ims` 非空走 /images/edits，否则 /images/generations；`ref_bg` 给了则参考图透明区
    上传前铺成该纯色（绿幕链路用）。多凭据轮换 / 退避重试 / moderation 语义见 `_generate`。
    """
    return _generate(prompt, size, ref_ims=ref_ims, ref_bg=ref_bg)


def generate_many(prompt: str, size: str, ref_ims: list[Image.Image] | None = None,
                  n: int = 1, ref_bg: tuple[int, int, int] | None = None) -> list[bytes]:
    """对外原语（多图）：一个请求要 n 张同 prompt 变体，返回**全部**原始 bytes 列表。

    实得可能少于 n（上游按能力裁剪），如实返回；补齐交调用方。其余语义见 `_generate_many`。
    """
    return _generate_many(prompt, size, ref_ims=ref_ims, n=n, ref_bg=ref_bg)
