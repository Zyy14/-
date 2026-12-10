"""
OpenAI Responses API 流式生图（如 co.yes.vg ``/v1/responses``）。

支持：文生图、参考图（input_image）、多图解析、SSE 进度日志。
"""
from __future__ import annotations

import base64
import copy
import json
from typing import Optional

import httpx

from core.providers.base import ImageGenerationProvider
from core.providers.contracts import GenerateContext
from core.providers.http_utils import mask_bearer_token
from utils.logger import logger


class ResponsesImageProvider(ImageGenerationProvider):
    def __init__(self, base_url: str, api_key: str) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key

    @property
    def name(self) -> str:
        return "responses"

    def supports_reference_images(self) -> bool:
        return True

    def generate_images(self, ctx: GenerateContext) -> list[bytes]:
        url = f"{self._base_url}/responses"
        n_ref = len(ctx.reference_images) if ctx.reference_images else 0
        logger.info(
            f"[{self.name}] model={ctx.model_name}, size={ctx.api_size_key}, "
            f"refs={n_ref}, n={ctx.n}, prompt={ctx.prompt[:120]}"
        )

        message_content: list[dict] = [{"type": "input_text", "text": ctx.prompt}]
        for img in ctx.reference_images or []:
            b64_image = base64.b64encode(img.image_bytes).decode("utf-8")
            message_content.append({
                "type": "input_image",
                "image_url": f"data:{img.media_type};base64,{b64_image}",
            })

        payload: dict = {
            "model": ctx.model_name,
            "input": [
                {
                    "type": "message",
                    "role": "user",
                    "content": message_content,
                }
            ],
            "stream": True,
            "store": False,
        }
        if ctx.n > 1:
            payload["tools"] = [
                {
                    "type": "image_generation",
                    "n": ctx.n,
                    "output_format": "png",
                }
            ]

        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        _log_request(url, headers, _sanitize_payload_for_log(payload))

        try:
            with httpx.Client(timeout=httpx.Timeout(300.0, connect=180.0)) as client:
                with client.stream("POST", url, headers=headers, json=payload) as resp:
                    if resp.status_code != 200:
                        detail = resp.read().decode("utf-8", errors="replace")[:500]
                        raise RuntimeError(
                            f"API 返回错误 (HTTP {resp.status_code}): {detail}"
                        )
                    sse_lines = list(resp.iter_lines())
        except httpx.TimeoutException:
            raise RuntimeError("API 请求超时，请稍后重试") from None
        except httpx.ConnectError:
            raise RuntimeError(
                f"无法连接到 {self._base_url}，请检查网络或 API 地址"
            ) from None

        data = _parse_sse_to_response(sse_lines)
        logger.info(
            f"─── API 响应详情 [{self.name}] ───────────────────────────\n"
            f"Body:\n{json.dumps(_sanitize_response_for_log(data), ensure_ascii=False, indent=2)}\n"
            f"────────────────────────────────────────────────────────────"
        )
        raw_list = _extract_images_from_response(data)
        total = sum(len(b) for b in raw_list)
        logger.info(f"[{self.name}] 成功: {len(raw_list)} 张, 共 {total} bytes")
        return raw_list


def _log_request(url: str, headers: dict, body_for_log: dict) -> None:
    header_lines = []
    for hk, hv in headers.items():
        if hk.lower() == "authorization":
            inner = hv.replace("Bearer ", "", 1)
            display = f"Bearer {mask_bearer_token(inner)}"
        else:
            display = hv
        header_lines.append(f"  {hk:<17} : {display}")
    body_json = json.dumps(body_for_log, ensure_ascii=False, indent=2)
    logger.info(
        f"─── API 请求详情 [responses] ───────────────────────────────\n"
        f"POST {url}\n\nHeaders:\n{chr(10).join(header_lines)}\n\nBody:\n{body_json}\n"
        f"────────────────────────────────────────────────────────────"
    )


def _sanitize_payload_for_log(payload: dict) -> dict:
    sanitized = copy.deepcopy(payload)
    for item in sanitized.get("input", []):
        if not isinstance(item, dict):
            continue
        content = item.get("content")
        if not isinstance(content, list):
            continue
        for block in content:
            if not isinstance(block, dict):
                continue
            if block.get("type") != "input_image":
                continue
            raw = block.get("image_url")
            if isinstance(raw, str) and len(raw) > 100:
                block["image_url"] = f"<data URL ... {len(raw)} chars>"
    return sanitized


def _parse_sse_to_response(sse_lines: list[str]) -> dict:
    data: dict = {}
    last_json: dict = {}
    for line in sse_lines:
        if not line.startswith("data:"):
            continue
        raw = line[len("data:") :].strip()
        if raw == "[DONE]":
            break
        try:
            event = json.loads(raw)
        except json.JSONDecodeError:
            continue
        last_json = event
        event_type = event.get("type", "")
        if event_type == "response.created":
            logger.info("⏳ 任务已创建，等待生成...")
        elif event_type == "response.in_progress":
            logger.info("🎨 图片生成中...")
        elif event_type == "response.output_item.added":
            item = event.get("item", {})
            if item.get("type") == "image_generation_call":
                logger.info(
                    f"🖼️  开始生成图片 (action={item.get('action', 'generate')})"
                )
        elif event_type == "response.image_generation_call.generating":
            logger.info("🖼️  图片生成中（像素渲染）...")
        elif event_type == "response.image_generation_call.partial_image":
            pct = event.get("partial_image_index", "?")
            logger.info(f"🖼️  图片部分完成 [{pct}]")
        elif event_type == "response.completed":
            logger.info("✅ 生成完成")
            data = event.get("response", event)
            break
    return data if data else last_json


def _sanitize_response_for_log(data: dict) -> dict:
    sanitized = copy.deepcopy(data)
    for item in sanitized.get("output", []):
        if not isinstance(item, dict):
            continue
        for field in ("result", "b64_json", "image", "data"):
            val = item.get(field)
            if isinstance(val, str) and len(val) > 100:
                item[field] = f"<base64 {len(val)} bytes>"
        content = item.get("content", [])
        if isinstance(content, list):
            for part in content:
                if not isinstance(part, dict):
                    continue
                for field in ("result", "b64_json"):
                    val = part.get(field)
                    if isinstance(val, str) and len(val) > 100:
                        part[field] = f"<base64 {len(val)} bytes>"
    return sanitized


def _decode_image_block(block: dict) -> Optional[bytes]:
    for field in ("result", "b64_json", "image", "data"):
        val = block.get(field)
        if val:
            return base64.b64decode(val)
    return None


def _extract_images_from_response(data: dict) -> list[bytes]:
    results: list[bytes] = []
    output = data.get("output", [])
    for item in output:
        if not isinstance(item, dict):
            continue
        if item.get("type") == "image_generation_call":
            decoded = _decode_image_block(item)
            if decoded:
                results.append(decoded)
        for part in item.get("content", []) or []:
            if not isinstance(part, dict):
                continue
            if part.get("type") == "image_generation_call":
                decoded = _decode_image_block(part)
                if decoded:
                    results.append(decoded)
    if not results:
        for key in ("b64_json", "image_data", "image"):
            val = data.get(key)
            if val:
                results.append(base64.b64decode(val))
                break
    if not results:
        snippet = str(data)[:500]
        raise RuntimeError(f"无法从 API 响应中提取图片数据。响应片段: {snippet}")
    return results
