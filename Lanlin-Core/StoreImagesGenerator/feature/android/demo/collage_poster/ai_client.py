"""AI 出图 / 多模态分析的**供应商无关门面**。

本模块做两件事，均不绑定具体出图供应商：
1. 出图门面：5 个对外函数（text_to_image / text_to_images / image_to_image /
   phone_screen_replace / foreground_on_greenscreen）按 backend（此阶段恒为 openai）选
   provider 调底层原语拿 bytes，再做**供应商无关的后处理**——`convert("RGBA")` /
   resize 归一 / `_chroma_key_green` 抠绿 / `_flatten_ref` 铺底常量。gpt-image 的 httpx
   实现、凭据轮换、退避重试、参考图压缩已整体搬进 `providers/openai_image.py`，本门面不再直连
   HTTP。对外 5 函数签名与返回类型逐字不变。
2. 多模态 LLM 分析：`analyze_images`（业务无关，喂图+prompt+schema 拿结构化 dict），
   后端复用 gemini 多模态 JSON 模式，与出图供应商无关。

gpt-image-2 的 `size` 约束、就近取合法档再 resize 回画布的口径见 `providers/openai_image`。
AI 输出非确定，本模块只保证「能调通 + 异常向上抛清楚」，视觉验收交画廊人眼。
"""
from __future__ import annotations

import io
import json
from contextlib import contextmanager
from contextvars import ContextVar, Token
from threading import Lock, Semaphore
from urllib.parse import urlsplit, urlunsplit

import numpy as np
from PIL import Image
from google.genai import types
from scipy import ndimage

import config

# 多模态 LLM 分析（口子1扩充）的缺省文本/推理模型档：仿 core/bg_prompt_infer 的
# gemini-3.5-flash（文本快、支持 JSON 模式）。调用方可传 model 覆盖，或用 demo 自有
# config 覆盖（getattr 兜底，不硬耦合具体常量名）。
_ANALYZE_MODEL = "gemini-3.5-flash"


class AIClientError(RuntimeError):
    """demo AI 适配层统一异常基类。

    继承 RuntimeError 保持向后兼容：上游（pipeline.run_and_persist）以
    `except Exception` 捕获后落 `.error.txt`，写入 `{type.__name__}: {msg}`，
    故不同子类型名即可让人眼在画廊红卡上区分失败性质。
    """


class ModerationBlocked(AIClientError):
    """上游内容安全策略拦截——确定性失败，重试/换凭据都无意义，直接抛。"""


class AIGenerationError(AIClientError):
    """技术性失败：重试耗尽或全部凭据均失败（网关/瞬时/网络类错误）。"""


# 异常类须先于 provider import 定义：provider 在函数体内按名引用本模块的
# ModerationBlocked / AIGenerationError（取值时机在调用期，故循环 import 安全）。
from .providers import openai_image  # noqa: E402
from .providers import gemini_image  # noqa: E402


# backend → provider 分派表。两 provider 暴露同一组原语（generate / generate_many），
# 差别只在「吃什么尺寸形态」：openai 吃像素档字符串 "WxH"，gemini 吃精确像素 (W,H) 元组。
# 该差异藏在门面的 `_dispatch_rgba` 分支里，对上层 5 函数与 handler 透明。
_PROVIDERS = {
    "chatgpt_image": openai_image,
    "gemini": gemini_image,
}

# 每次 engine.run 由 server 建立独立 trace；ContextVar 隔离并发跑批，避免不同套图的请求混写。
_GENERATION_TRACE: ContextVar[list[dict] | None] = ContextVar(
    "collage_poster_generation_trace", default=None,
)
_CURRENT_TRACE_ENTRY: ContextVar[dict | None] = ContextVar(
    "collage_poster_current_trace_entry", default=None,
)
_GENERATION_CONCURRENCY = 2
_ANALYSIS_CONCURRENCY = 3
_REVIEW_CONCURRENCY = 1
_GENERATION_SEMAPHORE = Semaphore(_GENERATION_CONCURRENCY)
_ANALYSIS_SEMAPHORE = Semaphore(_ANALYSIS_CONCURRENCY)
_REVIEW_SEMAPHORE = Semaphore(_REVIEW_CONCURRENCY)
_TRACE_LOCK = Lock()
_SCHEDULER_RESOURCE_LIMITS = {
    "generation": _GENERATION_CONCURRENCY,
    "analysis": _ANALYSIS_CONCURRENCY,
    "review": _REVIEW_CONCURRENCY,
}


@contextmanager
def _ai_slot(semaphore: Semaphore):
    """限制指定类别的外部 AI 请求，避免 DAG 并发触发供应商限流。"""
    semaphore.acquire()
    try:
        yield
    finally:
        semaphore.release()


def scheduler_resource_limits() -> dict[str, int]:
    """返回 DAG 调度器可用于提交前限流的 AI 资源上限。"""
    return _SCHEDULER_RESOURCE_LIMITS.copy()


def begin_generation_trace() -> Token:
    """开始记录当前 run 的出图请求，供 server 落 generation_requests.json。"""
    _CURRENT_TRACE_ENTRY.set(None)
    return _GENERATION_TRACE.set([])


def end_generation_trace(token: Token) -> list[dict]:
    """取出当前 run 的请求记录并恢复上层 ContextVar 状态。"""
    entries = _GENERATION_TRACE.get() or []
    _GENERATION_TRACE.reset(token)
    _CURRENT_TRACE_ENTRY.set(None)
    return entries


def record_provider_wire_request(
    *, url: str, credential_index: int, attempt: int,
    json_body: dict | None = None, form_fields: dict | None = None,
    file_fields: list[dict] | None = None,
    compatibility: dict | None = None,
) -> None:
    """把 provider 即将发送的非敏感 wire payload 原样附到当前 trace。

    这里故意不记录 Authorization；URL 也去掉用户名、密码和 query。其余请求字段名和值
    （JSON body 或 multipart form fields）不做别名转换，便于排查上游是否真的收到了
    ``size``、``output_format`` 等 OpenAI Images 参数。
    """
    trace = _GENERATION_TRACE.get()
    if not trace:
        return
    parsed = urlsplit(url)
    safe_url = urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "", ""))
    wire: dict = {
        "url": safe_url,
        "credential_index": credential_index,
        "attempt": attempt,
    }
    if json_body is not None:
        wire["content_type"] = "application/json"
        wire["json"] = json_body.copy()
    else:
        # provider 可能为兼容 relay 把无参考图的文生请求改写为带空白首图的 edits；
        # 摘要字段也必须反映真正发出的 endpoint。
        trace[-1]["operation"] = "edits"
        wire["content_type"] = "multipart/form-data"
        wire["form_fields"] = (form_fields or {}).copy()
        wire["files"] = list(file_fields or [])
    if compatibility:
        wire["compatibility"] = compatibility.copy()
    entry = _CURRENT_TRACE_ENTRY.get()
    if entry is not None:
        entry.setdefault("wire_requests", []).append(wire)


def _trace_entry(
    *, prompt: str, size: str, ref_ims: list[Image.Image] | None,
    ref_bg: tuple[int, int, int] | None, backend: str | None,
    temperature: float | None,
) -> dict | None:
    trace = _GENERATION_TRACE.get()
    if trace is None:
        return None
    provider = _resolve_backend(backend)
    entry = {
        "sequence": len(trace) + 1,
        "backend": "gemini" if provider is gemini_image else "chatgpt_image",
        "model": getattr(gemini_image, "_MODEL", None) if provider is gemini_image
                 else getattr(config, "OPENAI_IMAGE_MODEL", None),
        "operation": "edits" if ref_ims else "generations",
        "request_size": size,
        "reference_count": len(ref_ims or []),
        "greenscreen": ref_bg == GREENSCREEN_RGB,
        "requested_temperature": temperature,
        "effective_temperature": temperature if provider is gemini_image else None,
        "prompt": prompt,
        "prompt_chars": len(prompt),
    }
    if provider is gemini_image:
        w, h = _parse_size(size)
        aspect, tier = gemini_image._target_to_gemini(w, h)
        entry["gemini_image_config"] = {"aspect_ratio": aspect, "image_size": tier}
    with _TRACE_LOCK:
        entry["sequence"] = len(trace) + 1
        trace.append(entry)
    _CURRENT_TRACE_ENTRY.set(entry)
    return entry


def _resolve_backend(backend: str | None = None):
    """按名取 provider 模块。缺省读 config.COLLAGE_DEFAULT_IMAGE_BACKEND，未配则 chatgpt_image。

    未知 backend 名回退 openai（保守：宁可走已验证的默认后端，也不因脏配置炸出图）。
    此 plan 门面 5 函数对外签名不加 backend 形参，backend 恒解析为默认（打通到 handler 留 162）。
    """
    name = backend or getattr(config, "COLLAGE_DEFAULT_IMAGE_BACKEND", None) or "chatgpt_image"
    return _PROVIDERS.get(name, openai_image)


def canvas_to_size(w: int, h: int, max_edge: int = 3152) -> str:
    """门面 re-export：把画布宽高映射到 gpt-image 合法就近像素 size。

    多个 handler 以 `ctx.ai.canvas_to_size(w, h)` 调用，实现随 OpenAI 私有实现搬进
    `providers/openai_image`，此处保留同名同签名的薄壳（运行期转调，避免 import 期取值）。
    """
    return openai_image.canvas_to_size(w, h, max_edge)


def _parse_size(size: str) -> tuple[int, int]:
    """把 "WxH" 档字符串解析回精确像素 (W,H)，供 gemini 分支拿到精确目标做 resize。"""
    w, h = size.lower().split("x")
    return int(w), int(h)


def _dispatch_rgba(prompt: str, size: str, *,
                   ref_ims: list[Image.Image] | None = None,
                   ref_bg: tuple[int, int, int] | None = None,
                   backend: str | None = None,
                   temperature: float | None = None) -> Image.Image:
    """供应商无关的单图取图 + RGBA 归一：按 backend 选 provider，喂对应尺寸形态。

    - openai：传像素档字符串 `size`，返回模型原样 RGBA；调用方按自己的图层语义缩放。
    - gemini：传精确像素 (W,H)=parse(size)，provider 返回固定档尺寸 bytes，门面 resize 回
      该精确请求档；这是 Gemini 只支持离散比例/档位所需的适配。
    """
    entry = _trace_entry(
        prompt=prompt, size=size, ref_ims=ref_ims, ref_bg=ref_bg,
        backend=backend, temperature=temperature,
    )
    prov = _resolve_backend(backend)
    if prov is gemini_image:
        w, h = _parse_size(size)
        # temperature 只有 gemini 吃：透传进 provider（None=模型默认）。
        with _ai_slot(_GENERATION_SEMAPHORE):
            data = prov.generate(prompt, (w, h), ref_ims=ref_ims, ref_bg=ref_bg,
                                  temperature=temperature)
        with Image.open(io.BytesIO(data)) as im:
            rgba = im.convert("RGBA")
        if entry is not None:
            entry["raw_size"] = list(rgba.size)
        return rgba if rgba.size == (w, h) else rgba.resize((w, h), Image.Resampling.LANCZOS)
    # openai(gpt-image) 无 temperature 参数：忽略该入参，签名统一由 gemini 分支消化。
    with _ai_slot(_GENERATION_SEMAPHORE):
        data = prov.generate(prompt, size, ref_ims=ref_ims, ref_bg=ref_bg)
    with Image.open(io.BytesIO(data)) as im:
        rgba = im.convert("RGBA")
    if entry is not None:
        entry["raw_size"] = list(rgba.size)
    return rgba


def _dispatch_rgba_many(prompt: str, size: str, n: int, *,
                        backend: str | None = None) -> list[Image.Image]:
    """`_dispatch_rgba` 的多图版：一次要 n 张同 prompt 变体，返回 RGBA 列表。

    openai 单次响应返回多张；gemini 单次只出 1 张、provider 内部并发凑 n 张。Gemini 产物
    resize 回精确请求档；OpenAI 保留原图，实得可少于 n，如实返回。
    """
    prov = _resolve_backend(backend)
    if prov is gemini_image:
        w, h = _parse_size(size)
        # Gemini provider further limits each individual request in generate().
        with _ai_slot(_GENERATION_SEMAPHORE):
            items = prov.generate_many(prompt, (w, h), n=n)
    else:
        with _ai_slot(_GENERATION_SEMAPHORE):
            items = prov.generate_many(prompt, size, n=n)
    out: list[Image.Image] = []
    for data in items:
        with Image.open(io.BytesIO(data)) as im:
            rgba = im.convert("RGBA")
        if prov is gemini_image and rgba.size != (w, h):
            rgba = rgba.resize((w, h), Image.Resampling.LANCZOS)
        out.append(rgba)
    return out


# 手机贴屏的硬约束串：把第 2 张参考图（App 截图）贴进第 1 张（手机 mockup）的屏幕区，
# 严格保住机身/边框/透视/反光/景深，屏幕内容照抄不重绘。并强制**纯绿幕背景**——
# gpt-image 的 /images/edits 输出不保留透明通道，故让机身以外全是纯绿，下游 BFS 抠绿转透明。
_KEEP_PHONE_MOCKUP = (
    "把第 2 张参考图的界面内容贴合到第 1 张手机的屏幕显示区。"
    "第 1 张手机是倾斜/平躺的透视视角，屏幕是一个带透视的四边形斜面（并非正对镜头的矩形）；"
    "必须把界面内容做相应的透视变形，让它的四个角精确对齐屏幕四角、四条边与屏幕边框严丝合缝，"
    "界面随屏幕一起倾斜，不得当作正面矩形平贴，不得出现错位、歪斜、露出屏幕底色或超出边框。"
    "严格保持手机机身、边框、透视角度、反光与景深不变，"
    "屏幕内容照抄不要重绘或改写文字，不生成任何多余元素。"
    "手机以外的整个背景必须是纯正的绿色（RGB 约 0,255,0）的纯色背景，"
    "不要有任何阴影、渐变、花纹或其它物体，只保留手机本身。"
)


def text_to_image(prompt: str, canvas_wh: tuple[int, int],
                  backend: str | None = None,
                  temperature: float | None = None) -> Image.Image:
    """步骤1（无参考图）：文生图出背景。size 按画布就近取合法档，返回 RGBA PIL 图。

    gpt-image 出的图未必等于画布尺寸，交由调用方 resize 回画布（保证叠手机几何一致）。
    `backend` 缺省 None → `_resolve_backend` 回退 config 默认（chatgpt_image），行为不变；
    传 "gemini" 则改走 gemini provider。由 handler 从 step params 透传。
    `temperature` 只有 gemini 后端真吃（openai 忽略），None=模型默认。
    """
    w, h = canvas_wh
    return _dispatch_rgba(prompt, canvas_to_size(w, h), backend=backend,
                          temperature=temperature)


def text_to_images(prompt: str, canvas_wh: tuple[int, int], n: int,
                   backend: str | None = None) -> list[Image.Image]:
    """文生图批量版：**一个请求**要 n 张同 prompt 的变体，返回 RGBA PIL 图列表。

    与循环调 n 次 text_to_image 的差别：只发一次 HTTP、按 n 张计费，用于拼贴底图这类
    「要一小批风格一致素材」的场景。上游实际返回可能少于 n，此处如实返回实得张数，
    补齐/复用交调用方决定（photo_collage 会循环复用补满网格）。
    """
    w, h = canvas_wh
    return _dispatch_rgba_many(prompt, canvas_to_size(w, h), n, backend=backend)


def image_to_image(
    ref_ims: Image.Image | list[Image.Image],
    prompt: str,
    size: str | None = None,
    backend: str | None = None,
    temperature: float | None = None,
) -> Image.Image:
    """图生图（/images/edits）：在参考图基础上按 prompt 生成，返回 RGBA PIL 图。

    - ref_ims 单张或多张（背景生成传 [人像, App截图]，步骤3 传单张底图），multipart 上传。
    - size 缺省时按第一张参考图的宽高就近取合法档（步骤3 的底图已是画布尺寸，正好对齐）；
      背景生成因参考图比例与画布不同，由调用方显式传画布对应 size。
    - gpt-image 出图未必等于画布尺寸，交由调用方 resize 回画布。
    - 若人工启用 `COLLAGE_OPENAI_RELAY_ASPECT_COMPAT=on`，当前 relay 以**第一张参考图**
      的比例决定图生图输出；此约定在 provider 内实现和日志中记录，不追加到模型 prompt。
    - `temperature` 只有 gemini 后端真吃（openai 忽略），None=模型默认。
    """
    ims = [ref_ims] if isinstance(ref_ims, Image.Image) else list(ref_ims)
    if size is None:
        w0, h0 = ims[0].size
        size = canvas_to_size(w0, h0)
    return _dispatch_rgba(prompt, size, ref_ims=ims, backend=backend,
                          temperature=temperature)


# 绿幕链路的纯绿基准色：prompt 里写给模型的「RGB 约 0,255,0」、`_chroma_key_green` 要抠掉
# 的目标色、以及参考图透明区要铺的底色，三者共用这一个值（单一真源，免得三处各说一套）。
GREENSCREEN_RGB = (0, 255, 0)


def _chroma_key_green(im: Image.Image, tol: int = 130) -> Image.Image:
    """把绿幕背景抠成透明，返回 RGBA。全图删绿（不判断是否与边缘相连）。

    算法：
      1. green_mask = 绿显著大于红/蓝 且 红蓝都不高（纯绿幕特征），逐像素布尔。
      2. 对绿色区域轻微膨胀 2px，吃掉抗锯齿留下的绿色描边。
      3. 该区域 alpha 置 0，其余保持不透明。
    tol 越大越激进（更多偏绿像素算作绿幕）。纯 numpy/scipy，确定性。
    """
    rgba = im.convert("RGBA")
    arr = np.asarray(rgba).astype(np.int16)
    r, g, b = arr[..., 0], arr[..., 1], arr[..., 2]

    # 纯绿幕特征：绿比红、绿比蓝都明显高，且不是发白的浅色（红蓝不同时很高）。
    green_mask = (g - r > tol) & (g - b > tol) & (g > 90)

    if not green_mask.any():
        return rgba  # 没有绿幕，原样返回

    # 轻微膨胀绿色掩膜 2px，吃掉抗锯齿留下的绿色描边。
    bg = ndimage.binary_dilation(green_mask, iterations=2)

    out = arr.astype(np.uint8).copy()
    out[..., 3] = np.where(bg, 0, 255).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


def phone_screen_replace(
    mockup_im: Image.Image,
    screenshot_im: Image.Image,
    prompt_extra: str = "",
    backend: str | None = None,
    temperature: float | None = None,
    *,
    keep_raw: bool = False,
    generation_size: str | None = None,
) -> Image.Image:
    """AI 手机贴屏 + 抠绿：出「绿幕背景的手机图」再 BFS 抠绿，返回**透明底** RGBA。

    参考图顺序契约（不可调换）：第 1 张必须是手机 mockup、第 2 张是 App 截图——
    _KEEP_PHONE_MOCKUP 的措辞按此顺序引用「第 1 张手机 / 第 2 张界面」，换序会让约束失效。
    因 gpt-image 的 /images/edits 输出不保留透明通道，改让 AI 画**纯绿幕背景**，
    出图后用 `_chroma_key_green`（连通域泛洪，只删与边缘相连的绿）抠成透明底，
    交给下游 PIL 精确合成。`generation_size` 未给时，size 按 mockup 宽高就近取合法档（复用
    `canvas_to_size`）；给了则以该 provider 合法档生成，供模板把中间 AI 出图尺寸作为显式事实。
    `temperature` 只有 gemini 后端真吃（openai 忽略），None=模型默认——仰视手机贴屏
    走 gemini 时可传低温（如 0.2）稳住透视与 UI 保真。
    """
    prompt = f"{prompt_extra.strip()}\n{_KEEP_PHONE_MOCKUP}".strip() \
        if prompt_extra.strip() else _KEEP_PHONE_MOCKUP
    w0, h0 = mockup_im.size
    size = str(generation_size) if generation_size else canvas_to_size(w0, h0)
    # mockup 是 RGBA（机身外围透明）：透明区铺纯绿再上传，与本函数要抠的绿同色。
    raw = _dispatch_rgba(prompt, size, ref_ims=[mockup_im, screenshot_im],
                         ref_bg=GREENSCREEN_RGB, backend=backend,
                         temperature=temperature)
    keyed = _chroma_key_green(raw)
    if keep_raw:
        keyed.info["greenscreen_raw"] = raw
    return keyed


def foreground_on_greenscreen(
    ref_ims: Image.Image | list[Image.Image],
    prompt: str,
    size: str | None = None,
    *,
    keep_raw: bool = False,
    backend: str | None = None,
    temperature: float | None = None,
) -> Image.Image:
    """AI 出「纯绿幕背景的前景」再抠绿：泛化版 `phone_screen_replace`，返回**透明底** RGBA。

    与 `phone_screen_replace` 的区别：不绑定「手机 mockup 贴屏」这一具体语义，也**不拼任何
    措辞**——前景该画什么（扇形卡片 / 手捏卡片…）、如何保住截图，全由调用方在 `prompt`
    里给全（约束由 build_prompt 的 foreground 命名模板负责，含「前景以外纯绿」硬约束）。
    本函数只负责：/images/edits 出图 → `_chroma_key_green` 连通域抠绿 → 透明底前景，
    交下游 PIL 合成到真底图（背景像素级保留）。

    参考图（版式示意图等）透明区上传前铺成 `GREENSCREEN_RGB`：示意图与 prompt 要求的
    「前景以外纯绿」口径一致，模型照抄它的底色也仍是可抠的纯绿（详见 `_flatten_ref`）。

    size 缺省时按第一张参考图宽高就近取合法档（复用 canvas_to_size）；调用方通常显式传
    画布对应档以对齐尺寸。人工启用 relay 比例兼容时，输出比例以该第一张参考图为准；不向
    prompt 添加这条实现约定。

    `keep_raw=True`：把**抠绿前**的 AI 原图挂到返回图的 `.info["greenscreen_raw"]` 上，供
    上层落盘排查「模型到底画了什么 / 绿抠干净没有」。缺省 False——多留一张整幅 RGBA 是
    实打实的内存，只在显式要 debug 时才付这份代价。
    """
    ims = [ref_ims] if isinstance(ref_ims, Image.Image) else list(ref_ims)
    # 无参考图：走纯文生图（/images/generations），prompt 自带「前景以外纯绿」硬约束，
    # 出图仍是绿幕底、照样抠绿。用于「让模型自由发挥、不照版式」的层（如主题贴纸散布）。
    # 此路 size 不能靠参考图推断，必须由调用方显式给（gen_layer 按 out_size 折算合法档）。
    if not ims:
        if size is None:
            raise ValueError("foreground_on_greenscreen 无参考图时须显式给 size")
        raw = _dispatch_rgba(prompt, size, ref_ims=None, ref_bg=GREENSCREEN_RGB,
                             backend=backend, temperature=temperature)
        keyed = _chroma_key_green(raw)
        if keep_raw:
            keyed.info["greenscreen_raw"] = raw
        return keyed
    if size is None:
        w0, h0 = ims[0].size
        size = canvas_to_size(w0, h0)
    raw = _dispatch_rgba(prompt, size, ref_ims=ims, ref_bg=GREENSCREEN_RGB,
                         backend=backend, temperature=temperature)
    keyed = _chroma_key_green(raw)
    if keep_raw:
        keyed.info["greenscreen_raw"] = raw
    return keyed


def _analyze_images_impl(
    images: Image.Image | list[Image.Image],
    prompt: str,
    response_schema: dict,
    *,
    model: str | None = None,
) -> dict:
    """执行一次多模态分析；调用方负责取得对应类别的并发槽。"""
    imgs = [images] if isinstance(images, Image.Image) else list(images)
    rgb_imgs = [im.convert("RGB") for im in imgs]
    use_model = model or getattr(config, "COLLAGE_ANALYZE_MODEL", None) or _ANALYZE_MODEL

    try:
        client = config.get_client()
        resp = client.models.generate_content(
            model=use_model,
            contents=[prompt, *rgb_imgs],
            config=types.GenerateContentConfig(
                thinking_config=types.ThinkingConfig(thinking_level="low"),
                response_mime_type="application/json",
                response_schema=response_schema,
            ),
        )
    except ModerationBlocked:
        raise
    except Exception as e:  # noqa: BLE001 — demo 里把异常摘要向上抛
        msg = str(e)
        if openai_image._is_moderation_blocked(msg):
            raise ModerationBlocked(f"AI 分析被内容安全策略拦截：{msg[:300]}") from e
        raise AIGenerationError(
            f"AI 分析调用失败：{type(e).__name__}: {msg[:200]}") from e

    text = getattr(resp, "text", None)
    if not text:
        raise AIGenerationError("AI 分析无有效返回（可能被安全策略拦截）")

    try:
        data = json.loads(text)
    except (ValueError, TypeError) as e:
        raise AIGenerationError(f"AI 分析返回非合法 JSON：{e}") from e

    if not isinstance(data, dict):
        raise AIGenerationError("AI 分析返回结构异常（非 JSON 对象）")
    return data


def analyze_images(
    images: Image.Image | list[Image.Image],
    prompt: str,
    response_schema: dict,
    *,
    model: str | None = None,
) -> dict:
    """通用多模态 LLM 分析：喂若干图 + 一段 prompt + 一个 JSON schema，拿回结构化 dict。

    这是口子1（AI 能力）的扩充，**业务无关**——具体分析什么（主题色/字体/母题）、
    字段含义与 prompt 措辞都不在这里，由上层 handler 通过 prompt / response_schema 注入。

    - `images`：单张或多张 PIL 图，内部统一成 list 并逐张 `convert("RGB")`。
    - `prompt`：调用方给全的分析指令（本函数不拼词，不追加任何约束）。
    - `response_schema`：gemini 风格 schema dict（如
      `{"type":"OBJECT","properties":{...},"required":[...]}`），由调用方给。
    - `model`：缺省取 demo 自有配置的文本/推理模型（`config.COLLAGE_ANALYZE_MODEL`，
      未配则回退 `_ANALYZE_MODEL`=gemini-3.5-flash），调用方可显式传入覆盖。

    后端复用主工具已验证的 gemini 多模态 JSON 模式（见 core/bg_prompt_infer）：
    `config.get_client()` → `client.models.generate_content(model, contents=[prompt, *imgs],
    config=GenerateContentConfig(response_mime_type="application/json",
    response_schema=..., thinking_config=ThinkingConfig(thinking_level="low")))`，
    取 `resp.text` → `json.loads`。

    失败语义与既有出图函数对齐（均继承 AIClientError(RuntimeError)，上层可区分）：
    - moderation 命中 → `ModerationBlocked`；
    - 无返回 / JSON 解析失败 / 非 dict 结构 / 客户端异常 → `AIGenerationError`。
    本函数只保证「调通 + 返回 dict 或抛可识别异常」，是否降级由上层 handler 决定。

    隔离：只 import config / google.genai.types / PIL / json，不 import core 私有函数。
    """
    with _ai_slot(_ANALYSIS_SEMAPHORE):
        return _analyze_images_impl(images, prompt, response_schema, model=model)


def review_images(
    images: Image.Image | list[Image.Image],
    prompt: str,
    response_schema: dict,
    *,
    model: str | None = None,
) -> dict:
    """质量门专用分析入口，独立限流，不与普通截图/主题分析互相阻塞。"""
    with _ai_slot(_REVIEW_SEMAPHORE):
        return _analyze_images_impl(images, prompt, response_schema, model=model)
