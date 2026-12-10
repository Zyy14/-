"""Gemini（gemini-3-pro-image）出图 provider：把「按 prompt 出 bytes」这一供应商相关的
底层实现收在这里，供 `ai_client` 门面调用，与 `openai_image` 暴露同一组原语。

规格差异（已核实 google-genai 2.5.0）：gemini 只吃「宽高比 + 分辨率档」而非任意像素尺寸。
- `aspect_ratio` 合法值：1:1, 2:3, 3:2, 3:4, 4:3, 9:16, 16:9, 21:9。
- `image_size` 合法档：1K / 2K / 4K（缺省 1K）。
本 provider 内部把门面给的**精确像素目标** (W,H) 折成「就近合法比 + 刚好覆盖的最小档
（按 config.COLLAGE_GEMINI_MAX_TIER 封顶）」，出图后返回 gemini 固定档尺寸的原始 bytes，
**resize 回精确尺寸由门面做**（provider 不 resize，供应商无关后处理全留门面）。

模型硬编码 `gemini-3-pro-image`（不读 config.IMAGE_MODEL、不做 config 项）。复用
`config.get_client()`（Vertex）与 `config.resolve_person_generation`。仿 core 各写一份薄的
私有辅助（取图 / 判拦截 / 安全档），不 import core 私有函数、不改 core。异常沿用
`ai_client` 定义的 `ModerationBlocked` / `AIGenerationError`（在调用处按名引用，保证对外
异常类型不变）。参考图预处理（压缩降本 / 透明区铺纯绿）复用 `openai_image` 的
`_compress_ref` / `_flatten_ref`，避免重复实现。

对外暴露两个原语：`generate(prompt, target_wh, ref_ims=None, ref_bg=None) -> bytes` 与
`generate_many(prompt, target_wh, ref_ims=None, n=1, ref_bg=None) -> list[bytes]`。
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from PIL import Image
from google.genai import types

import config

# 门面定义异常类，provider 在函数体内按名引用（避免顶层循环 import 的取值时机问题）。
from .. import ai_client
# 参考图预处理复用 openai provider 已有实现（压缩降本 / 透明区铺纯绿），不重复写一份。
from . import openai_image

_MODEL = "gemini-3-pro-image"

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
# 顺序即优先级（从小到大），封顶时也据此排序取 min。
_TIERS: list[tuple[str, int]] = [("1K", 1024), ("2K", 2048), ("4K", 4096)]
_TIER_NAMES = [t[0] for t in _TIERS]


def _extract_image(resp) -> bytes | None:
    """从 Gemini 响应取第一段图像字节（inline_data.data），没有则 None。

    仿 core/title_gen._extract_image_bytes 的取图形态精简一份（不 import core 私有）。
    """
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
    """把枚举/字符串统一成大写名字符串（None → ""）。仿 core/vertex_client._enum_name。"""
    if v is None:
        return ""
    return getattr(v, "name", None) or str(v)


def _diagnose_no_image(resp) -> dict:
    """没取到图像时分析响应，判定是否为内容安全拦截（确定性失败）。

    仿 core/vertex_client._diagnose_no_image 精简：先看 prompt_feedback.block_reason
    （提示词被拦），再看首个候选的 finish_reason（非 STOP 且属安全类即拦截）。
    返回 {"blocked": bool, "error": str}。
    """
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
    """组最宽松的安全档（仿 core/prompt_builder._loosest_safety_settings）。

    对文本+图像各安全类别把 threshold 设成 OFF（无则 BLOCK_NONE），不合法的类别/档跳过，
    容错组装（某项构造异常不阻断其余）。
    """
    cats = [
        "HARM_CATEGORY_HATE_SPEECH",
        "HARM_CATEGORY_DANGEROUS_CONTENT",
        "HARM_CATEGORY_HARASSMENT",
        "HARM_CATEGORY_SEXUALLY_EXPLICIT",
        "HARM_CATEGORY_IMAGE_HATE",
        "HARM_CATEGORY_IMAGE_DANGEROUS_CONTENT",
        "HARM_CATEGORY_IMAGE_HARASSMENT",
        "HARM_CATEGORY_IMAGE_SEXUALLY_EXPLICIT",
    ]
    thresholds = {x for x in dir(types.HarmBlockThreshold) if x.isupper()}
    level = "OFF" if "OFF" in thresholds else "BLOCK_NONE"
    valid_cats = {x for x in dir(types.HarmCategory) if x.isupper()}
    settings = []
    for c in cats:
        if c in valid_cats:
            try:
                settings.append(types.SafetySetting(
                    category=getattr(types.HarmCategory, c),
                    threshold=getattr(types.HarmBlockThreshold, level),
                ))
            except Exception:  # noqa: BLE001 — 单项构造失败不阻断其余
                pass
    return settings


def _pick_aspect_ratio(w: int, h: int) -> str:
    """在 8 个合法宽高比里取比值 w/h 最接近的一档（w/h<=0 时回退 1:1）。

    1290×2796（0.461）→ 9:16（0.5625，最近）；方图 → 1:1。取 min 时以名字次序作 tie-break
    保证确定性（dict 有序，插入序即 _ASPECT_RATIOS 声明序）。
    """
    if w <= 0 or h <= 0:
        return "1:1"
    target = w / h
    return min(_ASPECT_RATIOS, key=lambda name: abs(_ASPECT_RATIOS[name] - target))


def _cap_tier(tier: str) -> str:
    """把档位按 config.COLLAGE_GEMINI_MAX_TIER 封顶（取 min(选中档, 上限)）。

    上限非法（不在 1K/2K/4K）时不封顶，原样返回选中档。运行期读 config（非模块加载快照），
    便于测试 monkeypatch。
    """
    cap = (getattr(config, "COLLAGE_GEMINI_MAX_TIER", "") or "").strip()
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


def _prepare_refs(ref_ims: list[Image.Image] | None,
                  ref_bg: tuple[int, int, int] | None) -> list[Image.Image]:
    """参考图上传前预处理，复用 openai provider 实现：ref_bg 给了先按 _flatten_ref 把透明区
    铺成该纯色（绿幕链路语义必需），再按 _compress_ref 压缩最长边降本；否则仅压缩。
    """
    out: list[Image.Image] = []
    for im in (ref_ims or []):
        src = im if ref_bg is None else openai_image._flatten_ref(im, ref_bg)
        out.append(openai_image._compress_ref(src))
    return out


def generate(prompt: str, target_wh: tuple[int, int],
             ref_ims: list[Image.Image] | None = None,
             ref_bg: tuple[int, int, int] | None = None,
             temperature: float | None = None) -> bytes:
    """对外原语（单图）：按 prompt 出**一张**原始 bytes（gemini 固定档尺寸，不 resize）。

    `target_wh` 是精确像素目标，内部折成就近合法比 + 覆盖档；`ref_ims` 非空则
    contents=[prompt, *refs]（gemini 不分文生/图生端点），否则 [prompt]；`ref_bg` 给了则
    参考图透明区上传前铺该纯色（绿幕链路用）。`temperature` 给了则透传进生成配置
    （None=沿用模型默认，保持历史行为）。失败映射：判为拦截 → ModerationBlocked，
    其余无图 / 客户端异常 → AIGenerationError。
    """
    w, h = target_wh
    aspect, tier = _target_to_gemini(w, h)
    refs = _prepare_refs(ref_ims, ref_bg)
    contents = [prompt, *refs] if refs else [prompt]
    cfg = types.GenerateContentConfig(
        response_modalities=["IMAGE"],
        image_config=types.ImageConfig(
            aspect_ratio=aspect,
            image_size=tier,
            person_generation=config.resolve_person_generation(_MODEL),
        ),
        safety_settings=_loosest_safety_settings(),
        **({} if temperature is None else {"temperature": float(temperature)}),
    )
    try:
        client = config.get_client()
        resp = client.models.generate_content(model=_MODEL, contents=contents, config=cfg)
    except ai_client.ModerationBlocked:
        raise
    except Exception as e:  # noqa: BLE001 — demo 里把异常摘要向上抛
        raise ai_client.AIGenerationError(
            f"AI 生成失败：{type(e).__name__}: {str(e)[:200]}") from e

    data = _extract_image(resp)
    if data:
        return data
    diag = _diagnose_no_image(resp)
    if diag["blocked"]:
        raise ai_client.ModerationBlocked(f"AI 生成被内容安全策略拦截：{diag['error']}")
    raise ai_client.AIGenerationError(f"AI 生成失败：{diag['error']}")


def generate_many(prompt: str, target_wh: tuple[int, int],
                  ref_ims: list[Image.Image] | None = None, n: int = 1,
                  ref_bg: tuple[int, int, int] | None = None,
                  temperature: float | None = None) -> list[bytes]:
    """对外原语（多图）：gemini 单次只出 1 张，故并发逐张调 `generate` n 次，聚合成列表。

    仿 core `_gen_one` 并发形态：每张独立、不共享状态，可安全并发。实得可少于 n
    （坏项跳过），保留提交顺序使产出稳定；一张都没有才抛 AIGenerationError。
    ModerationBlocked 属确定性失败，逐张遇到即记下、最终若全空则抛技术失败。
    `temperature` 透传给 `generate`（None=沿用模型默认）。
    """
    count = max(1, int(n))

    def _one(_i: int) -> bytes | None:
        try:
            return generate(prompt, target_wh, ref_ims=ref_ims, ref_bg=ref_bg,
                            temperature=temperature)
        except ai_client.AIClientError:
            return None

    out: list[bytes] = []
    with ThreadPoolExecutor(max_workers=count) as pool:
        for data in pool.map(_one, range(count)):
            if data:
                out.append(data)
    if not out:
        raise ai_client.AIGenerationError("AI 生成失败：gemini 未返回任何图像")
    return out
