"""Gemini（`gemini-3-pro-image`）生图 provider：走中转站（`RelayPool`），不再直连官方
Vertex AI。对外暴露与 `openai_image` 同一组原语：
`generate(prompt, target_wh, *, ref_images=None, ref_bg=None, temperature=None) -> bytes`、
`generate_many(..., n=1) -> list[bytes]`。

规格差异（已核实 google-genai 2.5.0）：gemini 只吃「宽高比 + 分辨率档」而非任意像素
尺寸。
- `aspect_ratio` 合法值：1:1, 2:3, 3:2, 3:4, 4:3, 9:16, 16:9, 21:9。
- `image_size` 合法档：1K / 2K / 4K（缺省 1K），按 `config.GEMINI_IMAGE_MAX_TIER` 封顶。

内部把调用方给的**精确像素目标** `(W,H)` 折成「就近合法比 + 刚好覆盖的最小档」，出图
后统一 resize 回精确 `target_wh`（与 `openai_image` 保持一致的返回契约）。

参考图预处理（压缩降本 / 透明区铺纯绿）复用 `core.ai_providers.openai_image` 的
`_flatten_ref`/`_compress_ref`，避免重复实现。
"""
from __future__ import annotations

import io
from concurrent.futures import ThreadPoolExecutor

from PIL import Image
from google.genai import types

import config
from core.ai_providers import openai_image
from core.ai_providers.errors import AIClientError, AIGenerationError, ModerationBlocked
from core.ai_providers.relay_pool import (
    RelayCredential,
    RelayPool,
    load_credentials_from_env,
    normalize_gemini_base_url,
)

# 8 个合法宽高比及其数值（w/h）。用于按目标比取最接近的一档。
_ASPECT_RATIOS: dict[str, float] = {
    "1:1": 1.0,
    "2:3": 2 / 3,
    "3:2": 3 / 2,
    "3:4": 3 / 4,
    "4:3": 4 / 3,
    "9:16": 9 / 16,
    "16:9": 16 / 9,
    "21:9": 21 / 9,
}

# 分辨率档的「最长边覆盖上限」——按最长边取刚好覆盖的最小档。
_TIERS: list[tuple[str, int]] = [("1K", 1024), ("2K", 2048), ("4K", 4096)]
_TIER_NAMES = [t[0] for t in _TIERS]


def _client_for(cred: RelayCredential):
    """仿 `config.get_fallback_client()` 的中转构造方式：`api_key` + `base_url`，不走 Vertex。"""
    from google import genai

    return genai.Client(
        api_key=cred.api_key,
        http_options=types.HttpOptions(
            base_url=normalize_gemini_base_url(cred.api_base),
            timeout=int(config.GEMINI_TIMEOUT * 1000),
        ),
    )


def _pool() -> RelayPool:
    return RelayPool(load_credentials_from_env("GEMINI_IMAGE"), pool_label="Gemini 生图")


def _extract_image(resp) -> bytes | None:
    """从 Gemini 响应取第一段图像字节（`inline_data.data`），没有则 `None`。"""
    if not resp or not getattr(resp, "candidates", None):
        return None
    content = getattr(resp.candidates[0], "content", None)
    parts = getattr(content, "parts", None) or []
    for part in parts:
        inline = getattr(part, "inline_data", None)
        if inline and getattr(inline, "data", None):
            return inline.data
    return None


def _enum_name(v) -> str:
    if v is None:
        return ""
    return getattr(v, "name", None) or str(v)


def _diagnose_no_image(resp) -> dict:
    """没取到图像时分析响应，判定是否为内容安全拦截（确定性失败）。"""
    pf = getattr(resp, "prompt_feedback", None)
    if pf is not None:
        br = _enum_name(getattr(pf, "block_reason", None))
        if br:
            detail = getattr(pf, "block_reason_message", None) or ""
            return {"blocked": True, "error": f"提示词被拦截（{br}）{detail}".strip()}

    cands = getattr(resp, "candidates", None) or []
    if cands:
        fr = _enum_name(getattr(cands[0], "finish_reason", None))
        if fr and fr != "STOP":
            blocked = fr in ("SAFETY", "IMAGE_SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST")
            return {"blocked": blocked, "error": f"模型未返回图像（{fr}）"}

    return {"blocked": False, "error": "模型未返回图像数据（可重试）"}


def _loosest_safety_settings() -> list:
    """组最宽松的安全档：对文本+图像各安全类别把 threshold 设成 OFF（无则 BLOCK_NONE）。"""
    cats = [
        "HARM_CATEGORY_HATE_SPEECH",
        "HARM_CATEGORY_DANGEROUS_CONTENT",
        "HARM_CATEGORY_HARASSMENT",
        "HARM_CATEGORY_SEXUALLY_EXPLICIT",
        # 不发 HARM_CATEGORY_IMAGE_*：官方 SDK 认识这些枚举，但 aaai 等中转站
        # protobuf 不认，请求会 400 Invalid value at 'safety_settings[4].category'。
    ]
    thresholds = {x for x in dir(types.HarmBlockThreshold) if x.isupper()}
    level = "OFF" if "OFF" in thresholds else "BLOCK_NONE"
    valid_cats = {x for x in dir(types.HarmCategory) if x.isupper()}
    settings = []
    for c in cats:
        if c in valid_cats:
            try:
                settings.append(
                    types.SafetySetting(
                        category=getattr(types.HarmCategory, c),
                        threshold=getattr(types.HarmBlockThreshold, level),
                    )
                )
            except Exception:  # noqa: BLE001 — 单项构造失败不阻断其余
                pass
    return settings


def _pick_aspect_ratio(w: int, h: int) -> str:
    """在 8 个合法宽高比里取比值 w/h 最接近的一档（w/h<=0 时回退 1:1）。"""
    if w <= 0 or h <= 0:
        return "1:1"
    target = w / h
    return min(_ASPECT_RATIOS, key=lambda name: abs(_ASPECT_RATIOS[name] - target))


def _cap_tier(tier: str) -> str:
    """把档位按 `config.GEMINI_IMAGE_MAX_TIER` 封顶。上限非法时不封顶，原样返回。"""
    cap = (getattr(config, "GEMINI_IMAGE_MAX_TIER", "") or "").strip()
    if cap not in _TIER_NAMES:
        return tier
    return _TIER_NAMES[min(_TIER_NAMES.index(tier), _TIER_NAMES.index(cap))]


def _pick_image_size(w: int, h: int) -> str:
    """按最长边取刚好覆盖的最小档（≤1024→1K、≤2048→2K、否则 4K），再按上限封顶。"""
    longest = max(int(w), int(h), 1)
    tier = "4K"
    for name, cover in _TIERS:
        if longest <= cover:
            tier = name
            break
    return _cap_tier(tier)


def _target_to_gemini(w: int, h: int) -> tuple[str, str]:
    """把精确像素目标 (w,h) 折成 gemini 的 (aspect_ratio, image_size) 两档。"""
    return _pick_aspect_ratio(w, h), _pick_image_size(w, h)


def _prepare_refs(
    ref_images: list[Image.Image] | None, ref_bg: tuple[int, int, int] | None
) -> list[Image.Image]:
    """参考图预处理，复用 `openai_image` 已有实现，不重复写一份。"""
    out: list[Image.Image] = []
    for im in ref_images or []:
        src = im if ref_bg is None else openai_image._flatten_ref(im, ref_bg)
        out.append(openai_image._compress_ref(src))
    return out


def _request_once(
    cred: RelayCredential,
    prompt: str,
    target_wh: tuple[int, int],
    ref_images: list[Image.Image] | None,
    ref_bg: tuple[int, int, int] | None,
    temperature: float | None,
    model: str | None,
) -> bytes:
    w, h = target_wh
    aspect, tier = _target_to_gemini(w, h)
    refs = _prepare_refs(ref_images, ref_bg)
    contents = [prompt, *refs] if refs else [prompt]
    use_model = model or config.GEMINI_IMAGE_MODEL
    # 不传 person_generation：该字段只在 Vertex AI Enterprise 模式下合法，中转站走的
    # 是 Gemini Developer API 协议（api_key + base_url），SDK 会直接报 ValueError 拒绝。
    cfg = types.GenerateContentConfig(
        response_modalities=["IMAGE"],
        image_config=types.ImageConfig(
            aspect_ratio=aspect,
            image_size=tier,
        ),
        safety_settings=_loosest_safety_settings(),
        **({} if temperature is None else {"temperature": float(temperature)}),
    )
    client = _client_for(cred)
    resp = client.models.generate_content(
        model=use_model, contents=contents, config=cfg
    )
    data = _extract_image(resp)
    if data:
        return data
    diag = _diagnose_no_image(resp)
    if diag["blocked"]:
        raise ModerationBlocked(f"AI 生成被内容安全策略拦截：{diag['error']}")
    raise RuntimeError(diag["error"])


def _resize(data: bytes, target_wh: tuple[int, int], *, fit: str = "stretch") -> bytes:
    im = openai_image.fit_image(Image.open(io.BytesIO(data)).convert("RGBA"), target_wh, fit)
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def generate_raw(contents: list, cfg, *, model: str | None = None):
    """给需要**自己控制** `ImageConfig`（如只用 `aspect_ratio`、不分 1K/2K/4K 档）、且需要
    访问原始 google-genai response 对象自行诊断（如
    `core.vertex_client._diagnose_no_image`/`_extract_image`）的调用方用。

    只做「按 `GEMINI_IMAGE_*` 中转站凭据轮换 + 重试」这一层传输替换（官方 Vertex →
    中转站），不解析图像字节、不 resize、不重新构造 `cfg`——`contents`/`cfg` 由调用方
    自己组好、原样透传给 `client.models.generate_content`。这是
    `core/orchestrator.py` 里那些历史上只用 `aspect_ratio`（不分辨率分档、支持任意
    模型选择）的调用点接入统一入口的方式，与 `generate`/`generate_many`（面向
    `demo/collage_poster` 的「精确像素 + 分辨率分档」协议）并列、不互相依赖。

    `AIGenerationError`（全部凭据耗尽）向上抛；正常/被安全策略拦截的响应都原样返回，
    调用方自己用现有诊断函数判定。
    """
    use_model = model or config.GEMINI_IMAGE_MODEL

    def _attempt(cred: RelayCredential):
        client = _client_for(cred)
        return client.models.generate_content(model=use_model, contents=contents, config=cfg)

    return _pool().run(_attempt)


def generate(
    prompt: str,
    target_wh: tuple[int, int],
    *,
    ref_images: list[Image.Image] | None = None,
    ref_bg: tuple[int, int, int] | None = None,
    temperature: float | None = None,
    model: str | None = None,
    fit: str = "stretch",
) -> bytes:
    """对外原语（单图）：按目标像素出一张图，贴回精确 `target_wh` 后返回 PNG bytes。"""
    data = _pool().run(
        lambda cred: _request_once(
            cred, prompt, target_wh, ref_images, ref_bg, temperature, model,
        )
    )
    return _resize(data, target_wh, fit=fit)


def generate_many(
    prompt: str,
    target_wh: tuple[int, int],
    *,
    ref_images: list[Image.Image] | None = None,
    ref_bg: tuple[int, int, int] | None = None,
    n: int = 1,
    temperature: float | None = None,
    model: str | None = None,
    fit: str = "stretch",
) -> list[bytes]:
    """对外原语（多图）：gemini 单次只出 1 张，故并发逐张调 `generate` n 次，聚合成列表。

    实得可少于 n（坏项跳过），一张都没有才抛 `AIGenerationError`。
    """
    count = max(1, int(n))

    def _one(_i: int) -> bytes | None:
        try:
            return generate(
                prompt, target_wh, ref_images=ref_images, ref_bg=ref_bg,
                temperature=temperature, model=model, fit=fit,
            )
        except AIClientError:
            return None

    out: list[bytes] = []
    with ThreadPoolExecutor(max_workers=count) as pool:
        for data in pool.map(_one, range(count)):
            if data:
                out.append(data)
    if not out:
        raise AIGenerationError("AI 生成失败：gemini 未返回任何图像")
    return out
