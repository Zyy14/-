"""
Gemini 原生图像生成供应商（Vertex AI / google-genai）。

直连 Vertex AI 调用 Nano Banana 系列模型（gemini-3.1-flash-image /
gemini-2.5-flash-image / gemini-3-pro-image）生图，支持参考图（多模态）。

与 OpenAI 系供应商不同，Vertex 用 GCP 服务账号而非 API key 鉴权：
  - 必填 ``IMAGE_GEMINI_GCP_PROJECT_ID``
  - 凭证走 ``GOOGLE_APPLICATION_CREDENTIALS`` 环境变量或 ADC；
    也可用 ``IMAGE_GEMINI_GOOGLE_APPLICATION_CREDENTIALS`` 显式指定凭证文件

Gemini 单次只出 1 张，故按 ``ctx.n`` 逐张调用拼成 n 张，每张独立带 429 退避重试。
安全设置、拦截原因诊断、person_generation 策略均对齐参考项目 StoreImagesGenerator。

依赖 ``google-genai``（延迟导入：仅本供应商真正调用时才 import，
无 GCP 配置的环境启动/预创建不受影响）。
"""
from __future__ import annotations

import io
import os
import random
import time
from typing import Any, Optional

from config.settings import Settings
from core.providers.base import ImageGenerationProvider
from core.providers.contracts import GenerateContext
from utils.logger import logger

# 属确定性失败的 finish_reason：重试无意义，直接放弃该张
_BLOCKED_REASONS = {"SAFETY", "RECITATION", "IMAGE_SAFETY", "PROHIBITED_CONTENT",
                    "BLOCKLIST", "SPII"}

# 整段提示词被拦截 -> 中文
_BLOCK_REASON_MSGS = {
    "SAFETY": "内容安全策略拦截",
    "IMAGE_SAFETY": "输入/输出图像安全策略拦截",
    "PROHIBITED_CONTENT": "命中禁止内容策略",
    "BLOCKLIST": "命中敏感词黑名单",
    "OTHER": "被模型策略拦截（未指明原因）",
}

# 候选结果 finish_reason -> 中文
_FINISH_REASON_MSGS = {
    "SAFETY": "生成结果被安全过滤拦截",
    "IMAGE_SAFETY": "生成的图像被安全过滤拦截",
    "PROHIBITED_CONTENT": "命中禁止内容策略，未返回图像",
    "RECITATION": "因疑似复述受版权保护内容被拦截",
    "BLOCKLIST": "命中敏感词黑名单，未返回图像",
    "SPII": "疑似涉及敏感个人信息被拦截",
    "MAX_TOKENS": "达到输出上限，未能完成图像",
    "OTHER": "模型因未指明原因未返回图像",
}

# 安全类别 -> 中文
_SAFETY_CATEGORY_LABELS = {
    "HARM_CATEGORY_SEXUALLY_EXPLICIT": "性暗示/暴露",
    "HARM_CATEGORY_HATE_SPEECH": "仇恨言论",
    "HARM_CATEGORY_HARASSMENT": "骚扰",
    "HARM_CATEGORY_DANGEROUS_CONTENT": "危险内容",
}

# 尺寸字符串 → Vertex 支持的就近宽高比
_SIZE_TO_ASPECT_RATIO = {
    "1024x1024": "1:1",
    "1024x1536": "2:3",   # 竖图
    "1536x1024": "3:2",   # 横图
}

# 对输入参考图检测更严的模型，改用 ALLOW_ALL 放宽输入侧校验
_ALLOW_ALL_MODELS = {"gemini-3.1-flash-image", "gemini-3-pro-image"}


class GeminiImageProvider(ImageGenerationProvider):
    """
    Vertex AI 原生图像生成（Nano Banana 系列）。

    ``__init__`` 只存配置、不建客户端、不 import genai：ProviderRegistry 会预创建
    所有供应商，无 GCP 配置的环境也必须能正常启动。客户端在首次 generate 时惰性创建。
    """

    def __init__(self, settings: Settings) -> None:
        self._project = settings.gemini_gcp_project_id
        self._location = settings.gemini_gcp_location
        self._model = settings.gemini_model
        self._timeout = settings.gemini_timeout
        self._temperature = settings.gemini_temperature
        self._credentials_path = settings.gemini_credentials_path
        self._client: Any = None  # 惰性创建后缓存

    @property
    def name(self) -> str:
        return "gemini"

    def supports_reference_images(self) -> bool:
        return True

    # ── 惰性客户端 ────────────────────────────────────────────────────────────

    def _get_client(self) -> Any:
        """首次调用时创建并缓存 Vertex GenAI 客户端。"""
        if self._client is not None:
            return self._client
        if not self._project:
            raise RuntimeError(
                "gemini 供应商未配置 IMAGE_GEMINI_GCP_PROJECT_ID，无法调用 Vertex AI"
            )

        # 显式指定凭证文件时写入环境变量，供 Google Cloud SDK 读取（SDK 只认绝对路径）
        if self._credentials_path:
            cred = os.path.abspath(os.path.expanduser(self._credentials_path))
            os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = cred

        # httpx 会读 NO_PROXY，其中 IPv6 写法（"::1"）会被误解析成 "主机:1" 触发
        # InvalidURL: Invalid port ':1'。清理掉 IPv6 项，规避 httpx 的解析坑。
        for key in ("NO_PROXY", "no_proxy"):
            val = os.environ.get(key)
            if val and "::" in val:
                os.environ[key] = ",".join(
                    p for p in (s.strip() for s in val.split(",")) if p and "::" not in p
                )

        from google import genai
        from google.genai import types

        self._client = genai.Client(
            vertexai=True,
            project=self._project,
            location=self._location,
            # HttpOptions.timeout 单位是毫秒（与 httpx 的秒不同）
            http_options=types.HttpOptions(timeout=int(self._timeout * 1000)),
        )
        return self._client

    # ── 生图主流程 ────────────────────────────────────────────────────────────

    def generate_images(self, ctx: GenerateContext) -> list[bytes]:
        if not self._project:
            raise RuntimeError(
                "gemini 供应商未配置 IMAGE_GEMINI_GCP_PROJECT_ID，无法调用 Vertex AI"
            )
        try:
            from google.genai import types
        except ImportError as e:
            raise RuntimeError(
                "gemini 供应商需要 google-genai 依赖，请先 pip install google-genai"
            ) from e
        from PIL import Image as PILImage

        client = self._get_client()
        model_id = self._model
        n = max(ctx.n, 1)
        aspect_ratio = _SIZE_TO_ASPECT_RATIO.get(ctx.api_size_key, "1:1")
        person_gen = "ALLOW_ALL" if model_id in _ALLOW_ALL_MODELS else "ALLOW_ADULT"

        # 参考图 bytes → PIL.Image（RGB），随 prompt 一起作为 contents
        ref_imgs: list[Any] = []
        for img in ctx.reference_images or []:
            try:
                with PILImage.open(io.BytesIO(img.image_bytes)) as im:
                    ref_imgs.append(im.convert("RGB"))
            except Exception as e:  # noqa: BLE001 — 坏图跳过，不阻断生成
                logger.warning(f"[{self.name}] 参考图无法读取，已跳过：{type(e).__name__}: {e}")

        # person_generation 在不同 SDK 版本里位置不同：旧版接受于 ImageConfig，
        # 新版（1.47+）ImageConfig 仅有 aspect_ratio。仅在字段受支持时才传，避免
        # extra_forbidden 校验错误。
        image_config_kwargs: dict[str, Any] = {"aspect_ratio": aspect_ratio}
        supports_person_gen = "person_generation" in types.ImageConfig.model_fields
        if supports_person_gen:
            image_config_kwargs["person_generation"] = person_gen

        gen_config = types.GenerateContentConfig(
            response_modalities=["IMAGE"],
            temperature=self._temperature,
            image_config=types.ImageConfig(**image_config_kwargs),
            safety_settings=_loosest_safety_settings(types),
        )

        logger.info(
            f"[{self.name}] model={model_id}, aspect={aspect_ratio}, size={ctx.api_size_key}, "
            f"refs={len(ref_imgs)}, n={n}, "
            f"person_gen={person_gen if supports_person_gen else 'n/a(SDK)'}, "
            f"prompt={ctx.prompt[:120]}"
        )

        contents: list[Any] = [ctx.prompt, *ref_imgs]
        out: list[bytes] = []
        last_err: Optional[str] = None
        for v in range(n):
            data, err = self._gen_one(client, model_id, contents, gen_config, v)
            if data:
                out.append(data)
            elif err:
                last_err = err

        if not out:
            raise RuntimeError(f"gemini 未返回任何图像：{last_err or '未知原因'}")
        logger.info(f"[{self.name}] 成功: {len(out)}/{n} 张")
        return out

    def _gen_one(
        self, client: Any, model_id: str, contents: list, config: Any, v: int,
        max_retries: int = 2,
    ) -> tuple[Optional[bytes], Optional[str]]:
        """生成第 v 张：成功返回 (bytes, None)，失败返回 (None, 最后错误原因)。"""
        last_err: Optional[str] = None
        for attempt in range(max_retries + 1):
            try:
                resp = client.models.generate_content(
                    model=model_id, contents=contents, config=config
                )
                data = _extract_image(resp)
                if data:
                    return data, None
                diag = _diagnose_no_image(resp)
                logger.warning(
                    f"[gemini] 第 {v + 1} 张未返回图片 "
                    f"(attempt {attempt + 1}/{max_retries + 1}): {diag['error']}"
                )
                last_err = diag["error"]
                if diag["blocked"]:
                    break  # 安全拦截属确定性失败，重试无意义
            except Exception as e:  # noqa: BLE001
                err = str(e)
                logger.warning(
                    f"[gemini] 生成失败 "
                    f"(attempt {attempt + 1}/{max_retries + 1}): {type(e).__name__}: {e}"
                )
                last_err = err[:200]
                if "429" in err or "RESOURCE_EXHAUSTED" in err.upper() or "quota" in err.lower():
                    sleep_time = (2 ** attempt) * 3 + random.uniform(0.1, 1.0)
                    logger.info(f"频率限制，等待 {sleep_time:.1f}s 后重试...")
                    time.sleep(sleep_time)
        return None, last_err


# ── 模块级辅助（照搬参考项目 vertex_client / prompt_builder，内联以免跨项目依赖）──

def _loosest_safety_settings(types: Any) -> list:
    """把所有安全类别阈值放到最宽（OFF / BLOCK_NONE，按 SDK 支持项自适应）。"""
    cats = [
        "HARM_CATEGORY_HATE_SPEECH",
        "HARM_CATEGORY_DANGEROUS_CONTENT",
        "HARM_CATEGORY_HARASSMENT",
        "HARM_CATEGORY_SEXUALLY_EXPLICIT",
        # 图像专用类别
        "HARM_CATEGORY_IMAGE_HATE",
        "HARM_CATEGORY_IMAGE_DANGEROUS_CONTENT",
        "HARM_CATEGORY_IMAGE_HARASSMENT",
        "HARM_CATEGORY_IMAGE_SEXUALLY_EXPLICIT",
    ]
    thresholds = {x for x in dir(types.HarmBlockThreshold) if x.isupper()}
    level = "OFF" if "OFF" in thresholds else "BLOCK_NONE"

    result = []
    valid_cats = {x for x in dir(types.HarmCategory) if x.isupper()}
    for c in cats:
        if c in valid_cats:
            try:
                result.append(types.SafetySetting(
                    category=getattr(types.HarmCategory, c),
                    threshold=getattr(types.HarmBlockThreshold, level),
                ))
            except Exception:  # noqa: BLE001
                pass
    return result


def _extract_image(resp: Any) -> Optional[bytes]:
    """从响应中取出第一段图像字节。"""
    if not resp or not getattr(resp, "candidates", None):
        return None
    content = getattr(resp.candidates[0], "content", None)
    parts = getattr(content, "parts", None) or []
    for part in parts:
        inline = getattr(part, "inline_data", None)
        if inline and inline.data:
            return inline.data
    return None


def _enum_name(v: Any) -> str:
    """把枚举/字符串安全地转成名称。"""
    if v is None:
        return ""
    return getattr(v, "name", None) or str(v).rsplit(".", 1)[-1]


def _diagnose_no_image(resp: Any) -> dict:
    """没取到图像时分析响应，返回可读的拦截原因。"""
    pf = getattr(resp, "prompt_feedback", None)
    if pf is not None:
        br = _enum_name(getattr(pf, "block_reason", None))
        if br:
            msg = _BLOCK_REASON_MSGS.get(br, f"提示词被拦截（{br}）")
            detail = getattr(pf, "block_reason_message", None) or ""
            err_text = f"提示词未通过安全审核：{msg}"
            if detail:
                err_text += f"（{detail}）"
            return {"error": err_text, "blocked": True,
                    "reason": f"PROMPT_{br}", "detail": detail}

    cands = getattr(resp, "candidates", None) or []
    if cands:
        c = cands[0]
        fr = _enum_name(getattr(c, "finish_reason", None))
        if fr and fr != "STOP":
            base = _FINISH_REASON_MSGS.get(fr, f"模型未返回图像（{fr}）")
            cats = []
            for sr in (getattr(c, "safety_ratings", None) or []):
                if getattr(sr, "blocked", False):
                    cat = _enum_name(getattr(sr, "category", None))
                    cats.append(_SAFETY_CATEGORY_LABELS.get(cat, cat))
            if cats:
                base += f"（触发类别：{', '.join(x for x in cats if x)}）"
            fm = getattr(c, "finish_message", None) or ""
            err_text = base
            if fm and fr not in _FINISH_REASON_MSGS:
                err_text += f"：{fm}"
            return {"error": err_text, "blocked": fr in _BLOCKED_REASONS,
                    "reason": fr, "detail": fm}

    return {
        "error": "模型未返回图像数据（可能被安全过滤静默拦截，或本次无输出，可重试）",
        "blocked": False, "reason": "EMPTY", "detail": "",
    }
