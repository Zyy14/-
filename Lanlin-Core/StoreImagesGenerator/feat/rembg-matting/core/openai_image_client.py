"""ChatGPT Image（OpenAI Images API）模特生成后端：httpx 直连，零新依赖。

与 core/vertex_client.py 的 _ai_generate_corner_model 契约一致：产出「一张人像的
本地临时 PNG 路径」，下游 _paste_corner_model 据 alpha 自动选 preserve / BFS。
本后端请求 background=transparent + output_format=png，产出带真 alpha 的透明 PNG，
下游 _has_meaningful_alpha 命中后直贴（跳过 BFS）。若上游不支持透明而返回白底，
alpha 全不透明，自动回退 BFS——两条路都安全。

复用 prompt_builder._build_corner_model_prompt（transparent 版），主体人像描述与
Gemini 路径完全一致，仅背景/边缘两段措辞不同。

base_url / key / model / size / quality 全部来自 config（.env 可覆盖）；官方
api.openai.com 与中转渠道（DMX / co.yes.vg 等）只是 base_url 差异。
"""
from __future__ import annotations

import base64
import io
import logging
import random
import tempfile
import time
from datetime import datetime
from pathlib import Path

import httpx
from PIL import Image

import config
from .prompt_builder import _build_corner_model_prompt, build_replace_prompt

logger = logging.getLogger(__name__)

_EXT_TO_MIME = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}


def _prepare_ref_upload(ref_path: str) -> tuple[bytes, str, str]:
    """读参考图并按 config.OPENAI_IMAGE_REF_MAX_EDGE 压缩最长边，返回 (字节, 文件名, mime)。

    gpt-image 的 /images/edits 按**输入图分辨率**计 input tokens——手机高清截图
    动辄 1290×2796，被切成大量图块，token 成本远高于生成本身。把最长边压到上限即可
    大幅降本，且输出分辨率只由 size 决定，与参考图清晰度无关，几乎不影响成图质量。

    带 alpha（透明 PNG）压缩后仍存 PNG 保边；不透明图转 JPEG q85 进一步省带宽。
    上限设 0、图本就小于上限、或任一步异常时，原样回退（保证出图不因压缩中断）。
    """
    ext = Path(ref_path).suffix.lower()
    raw = Path(ref_path).read_bytes()
    fallback = (raw, f"ref{ext or '.png'}", _EXT_TO_MIME.get(ext, "image/png"))

    max_edge = getattr(config, "OPENAI_IMAGE_REF_MAX_EDGE", 0)
    if not max_edge or max_edge <= 0:
        return fallback

    try:
        with Image.open(io.BytesIO(raw)) as im:
            im.load()
            w, h = im.size
            if max(w, h) <= max_edge:
                return fallback

            scale = max_edge / max(w, h)
            new_size = (max(1, round(w * scale)), max(1, round(h * scale)))
            resized = im.resize(new_size, Image.Resampling.LANCZOS)

            buf = io.BytesIO()
            has_alpha = "A" in resized.getbands()
            if has_alpha:
                resized.save(buf, format="PNG", optimize=True)
                out_name, out_mime = "ref.png", "image/png"
            else:
                resized.convert("RGB").save(buf, format="JPEG", quality=85)
                out_name, out_mime = "ref.jpg", "image/jpeg"
    except Exception as e:  # noqa: BLE001 — 坏图/解码异常一律回退原图，不阻断出图
        logger.warning(f"参考图压缩失败，原样上传：{type(e).__name__}: {e}")
        return fallback

    logger.info(
        f"参考图压缩：{w}x{h} → {new_size[0]}x{new_size[1]} "
        f"({len(raw)} → {buf.tell()} bytes)"
    )
    return buf.getvalue(), out_name, out_mime

# 上游生成通常较慢；连接 180s、整体 300s，与参考项目一致。
_TIMEOUT = httpx.Timeout(300.0, connect=180.0)

# 当前中转渠道的 gpt-image-2 不支持 background=transparent，统一请求 opaque（白底），
# 由下游 BFS 去白底产出抠图（core.model_gen._flatten_to_transparent）。


def _is_moderation_blocked(err: str) -> bool:
    """识别上游内容安全系统拦截（确定性失败，重试无意义）。"""
    e = err.lower()
    return "moderation_blocked" in e or "safety system" in e or "safety_violations" in e


def _summarize_json_shape(obj, _depth: int = 0, _max_depth: int = 4):
    """把任意 JSON 摘要成「形状」描述，便于 debug 中转站返回结构。

    - 长字符串（如 base64）截断为 <str len=N '前40字符…'>，不刷屏。
    - dict 递归展开 key；list 标注长度并展开首元素形状。
    """
    if _depth > _max_depth:
        return "<…>"
    if isinstance(obj, dict):
        return {k: _summarize_json_shape(v, _depth + 1, _max_depth) for k, v in obj.items()}
    if isinstance(obj, list):
        head = _summarize_json_shape(obj[0], _depth + 1, _max_depth) if obj else None
        return f"<list len={len(obj)} first={head!r}>"
    if isinstance(obj, str):
        if len(obj) > 80:
            return f"<str len={len(obj)} '{obj[:40]}…'>"
        return obj
    return obj


def _parse_images_response(data: dict) -> bytes | None:
    """解析 {"data":[{"b64_json"|"url"}, ...]}，取第一张图字节。"""
    for item in data.get("data") or []:
        if not isinstance(item, dict):
            continue
        b64 = item.get("b64_json")
        if b64:
            try:
                return base64.b64decode(b64)
            except (ValueError, TypeError):
                continue
        url = item.get("url")
        if url:
            try:
                with httpx.Client(timeout=_TIMEOUT) as c:
                    r = c.get(url)
                    r.raise_for_status()
                    return r.content
            except httpx.HTTPError as e:  # noqa: BLE001
                logger.warning(f"下载 OpenAI 返回图 URL 失败: {type(e).__name__}: {e}")
                continue
    return None


def _request_once(
    prompt: str,
    model_refs: list[str],
    size: str | None = None,
    background: str = "opaque",
) -> bytes | None:
    """发一次请求：有参考图走 /images/edits（multipart），否则 /images/generations。

    size 缺省回退 config.OPENAI_IMAGE_SIZE（角落模特默认方版）；屏内换人传细长版。
    当前渠道不支持 transparent，统一用 opaque（白底）；角落模特抠图由下游 BFS 去白底。
    """
    base = config.OPENAI_IMAGE_API_BASE
    headers = {"Authorization": f"Bearer {config.OPENAI_IMAGE_API_KEY}"}

    valid_refs = [p for p in (model_refs or []) if p and Path(p).exists()]

    def _post(bg: str) -> httpx.Response:
        common = {
            "model": config.OPENAI_IMAGE_MODEL,
            "prompt": prompt,
            "size": size or config.OPENAI_IMAGE_SIZE,
            "n": "1",
            "output_format": "png",
            "quality": config.OPENAI_IMAGE_QUALITY,
            "background": bg,
        }
        if valid_refs:
            url = f"{base}/images/edits"
            files: list[tuple[str, tuple[str, bytes, str]]] = []
            for i, ref in enumerate(valid_refs[:2]):
                content, name, mime = _prepare_ref_upload(ref)
                root, _, suffix = name.rpartition(".")
                files.append(("image", (f"ref_{i}.{suffix}" if suffix else f"ref_{i}", content, mime)))
            logger.info(
                f"[chatgpt_image] POST {url} (edits, multipart) model={common['model']} "
                f"size={common['size']} bg={bg} refs={len(files)}"
            )
            with httpx.Client(timeout=_TIMEOUT) as client:
                return client.post(url, headers=headers, data=common, files=files)
        url = f"{base}/images/generations"
        logger.info(
            f"[chatgpt_image] POST {url} (generations) model={common['model']} "
            f"size={common['size']} bg={bg} refs=0"
        )
        with httpx.Client(timeout=_TIMEOUT) as client:
            return client.post(url, headers={**headers, "Content-Type": "application/json"}, json=common)

    resp = _post(background)

    if resp.status_code != 200:
        raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:500]}")
    return _parse_images_response(resp.json())


def _openai_generate_corner_model(
    model_refs: list[str],
    product: dict,
    page: dict,
    max_retries: int = 2,
) -> str | None:
    """用 OpenAI Images API 生成透明背景主题模特图，返回本地临时 PNG 路径。

    失败 / 限流重试；最终拿不到图返回 None，上游回退 model_ref + BFS（沿用现有兜底）。
    """
    if not config.OPENAI_IMAGE_API_KEY:
        logger.warning("未配置 OPENAI_IMAGE_API_KEY，chatgpt_image 后端不可用，回退 model_ref")
        return None

    prompt = _build_corner_model_prompt(product, page, background="white")
    logger.info(f"正在调用 ChatGPT Image 生成白底主题模特图（page {page.get('index', 1)}）...")

    for attempt in range(max_retries + 1):
        try:
            data = _request_once(prompt, model_refs, background="opaque")
            if not data:
                logger.warning(f"ChatGPT Image 未返回图片 (attempt {attempt + 1}/{max_retries + 1})")
                continue
            tmp = Path(tempfile.gettempdir()) / (
                f"bsi_openai_corner_{datetime.now().strftime('%Y%m%d_%H%M%S%f')}.png"
            )
            tmp.write_bytes(data)
            logger.info(f"ChatGPT Image 模特生成成功: {tmp.name}")
            return str(tmp)
        except httpx.TimeoutException:
            logger.warning(f"ChatGPT Image 请求超时 (attempt {attempt + 1}/{max_retries + 1})")
        except httpx.ConnectError as e:
            logger.warning(f"ChatGPT Image 连接失败: {e}（base={config.OPENAI_IMAGE_API_BASE}）")
        except Exception as e:  # noqa: BLE001
            err = str(e)
            logger.warning(f"ChatGPT Image 生成失败 attempt {attempt + 1}/{max_retries + 1}: {type(e).__name__}: {e}")
            # 内容审核拦截：确定性失败，停止重试，上游回退 model_ref + BFS
            if _is_moderation_blocked(err):
                logger.warning("命中内容安全审核，停止重试，回退 model_ref")
                return None
            if "429" in err or "rate" in err.lower() or "quota" in err.lower():
                sleep_time = (2 ** attempt) * 3 + random.uniform(0.1, 1.0)
                logger.info(f"频率限制，等待 {sleep_time:.1f}s 后重试...")
                time.sleep(sleep_time)
    return None


def _parse_images_response_all(data: dict) -> list[bytes]:
    """解析 {"data":[{"b64_json"|"url"}, ...]} 的全部图，跳过解析失败项。"""
    items = data.get("data")
    if not isinstance(items, list):
        logger.warning(
            "[model_studio] 上游返回缺少 list 类型的 data 字段；top-level keys="
            f"{list(data.keys()) if isinstance(data, dict) else type(data).__name__}；"
            f"shape={_summarize_json_shape(data)}"
        )
        return []

    out: list[bytes] = []
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            logger.warning(f"[model_studio] data[{idx}] 不是 dict，是 {type(item).__name__}，跳过")
            continue
        b64 = item.get("b64_json")
        if b64:
            try:
                out.append(base64.b64decode(b64, validate=True))
                continue
            except (ValueError, TypeError) as e:
                logger.warning(
                    f"[model_studio] data[{idx}].b64_json 解码失败: {type(e).__name__}: {e}"
                    f"（len={len(b64) if isinstance(b64, str) else 'N/A'}）"
                )
        url = item.get("url")
        if url:
            try:
                with httpx.Client(timeout=_TIMEOUT) as c:
                    r = c.get(url)
                    r.raise_for_status()
                    out.append(r.content)
                    continue
            except httpx.HTTPError as e:  # noqa: BLE001
                logger.warning(f"下载 model variant URL 失败: {type(e).__name__}: {e}")
                continue
        # 既没有 b64_json 也没有 url：中转站很可能换了字段名，打出该项全部 key 帮助定位
        logger.warning(
            f"[model_studio] data[{idx}] 既无 b64_json 也无 url，keys={list(item.keys())}；"
            f"shape={_summarize_json_shape(item)}"
        )
    if not out:
        logger.warning(
            f"[model_studio] data 含 {len(items)} 项但无一可解析为图片；"
            f"完整 shape={_summarize_json_shape(data)}"
        )
    return out


def _openai_generate_model_variants(
    ref_path: str,
    prompt: str,
    size: str,
    n: int = 3,
    max_retries: int = 2,
    errors_out: list[str] | None = None,
) -> list[bytes]:
    """用 OpenAI /images/edits 生成 n 张透明背景主题模特图，返回图字节列表。

    一次请求拿 n 张（edits 支持 n）；失败/限流指数退避重试；
    key 未配置或全失败返回 []（上游记为该参考图失败）。
    errors_out 非空时，把最后一次失败原因写入其中，供上游透传给用户。
    """
    def _note_err(msg: str) -> None:
        if errors_out is not None:
            errors_out.clear()
            errors_out.append(msg)

    if not config.OPENAI_IMAGE_API_KEY:
        logger.warning("未配置 OPENAI_IMAGE_API_KEY，模特工坊不可用")
        _note_err("未配置 OPENAI_IMAGE_API_KEY")
        return []
    if not (ref_path and Path(ref_path).exists()):
        logger.warning("模特工坊缺少参考图，跳过")
        _note_err("缺少参考图")
        return []

    base = config.OPENAI_IMAGE_API_BASE
    headers = {"Authorization": f"Bearer {config.OPENAI_IMAGE_API_KEY}"}
    ref_content, ref_name, ref_mime = _prepare_ref_upload(ref_path)

    for attempt in range(max_retries + 1):
        try:
            payload = {
                "model": config.OPENAI_IMAGE_MODEL,
                "prompt": prompt,
                "size": size,
                "n": str(n),
                "output_format": "png",
                "quality": config.OPENAI_IMAGE_QUALITY,
                "background": "opaque",
            }
            files = [("image", (ref_name, ref_content, ref_mime))]
            url = f"{base}/images/edits"
            logger.info(
                f"[model_studio] POST {url} model={payload['model']} size={size} bg=opaque n={n}"
            )
            with httpx.Client(timeout=_TIMEOUT) as client:
                resp = client.post(url, headers=headers, data=payload, files=files)
            if resp.status_code != 200:
                raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:500]}")
            _ctype = getattr(resp, "headers", {}).get("content-type") if hasattr(resp, "headers") else None
            _blen = len(getattr(resp, "content", b"") or b"")
            logger.info(
                f"[model_studio] ← HTTP {resp.status_code} content-type={_ctype} "
                f"bytes={_blen} (attempt {attempt + 1}/{max_retries + 1})"
            )

            # 解析 JSON 前先确认上游确实返回了 JSON；中转站偶尔返回 HTML 错误页 / 纯文本
            try:
                body = resp.json()
            except ValueError as e:
                logger.warning(
                    f"[model_studio] 上游响应非 JSON: {type(e).__name__}: {e}；"
                    f"body[:500]={resp.text[:500]!r}"
                )
                _note_err(f"上游返回非 JSON（{_ctype}）")
                continue
            logger.info(f"[model_studio] 响应结构 shape={_summarize_json_shape(body)}")

            imgs = _parse_images_response_all(body)
            if imgs:
                logger.info(f"[model_studio] 成功解析 {len(imgs)} 张图")
                return imgs
            logger.warning(f"模特工坊未返回图片 (attempt {attempt + 1}/{max_retries + 1})")
            _note_err("上游未返回图片")
        except httpx.TimeoutException:
            logger.warning(f"模特工坊请求超时 (attempt {attempt + 1}/{max_retries + 1})")
            _note_err("请求超时")
        except httpx.ConnectError as e:
            logger.warning(f"模特工坊连接失败: {e}（base={config.OPENAI_IMAGE_API_BASE}）")
            _note_err(f"连接失败：{config.OPENAI_IMAGE_API_BASE}")
        except Exception as e:  # noqa: BLE001
            err = str(e)
            logger.warning(f"模特工坊生成失败 attempt {attempt + 1}/{max_retries + 1}: {type(e).__name__}: {e}")
            # 内容审核拦截：确定性失败，重试也是同样结果，直接停止并给明确提示
            if _is_moderation_blocked(err):
                logger.warning("命中内容安全审核，停止重试")
                _note_err("内容被安全系统拦截（疑似涉敏），请更换参考图或调整主题后重试")
                return []
            _note_err(err[:200])
            if "429" in err or "rate" in err.lower() or "quota" in err.lower():
                sleep_time = (2 ** attempt) * 3 + random.uniform(0.1, 1.0)
                logger.info(f"频率限制，等待 {sleep_time:.1f}s 后重试...")
                time.sleep(sleep_time)
    return []

