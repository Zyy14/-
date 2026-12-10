"""
Vertex AI 原生文本生成（google-genai）。

供 `_call_llm_text` 在 ``LLM_TEXT_BACKEND=vertex`` 时调用，用文本模型
（默认 gemini-2.5-flash）走 ``generate_content`` 纯文本补全。

复用 gemini 图像供应商的同一套 GCP 凭证/项目/区域配置（settings.gemini_*），
但模型独立（``IMAGE_GEMINI_TEXT_MODEL``），且不带 IMAGE modality。

依赖 ``google-genai``（延迟导入：缺依赖/缺配置时返回 None，调用方自动降级）。
"""
from __future__ import annotations

import os
import time
from functools import lru_cache
from typing import Any, Optional

from config.settings import settings
from utils.logger import logger


@lru_cache(maxsize=1)
def _get_text_client() -> Any:
    """创建并缓存 Vertex GenAI 客户端（与图像供应商同项目，客户端实例独立）。"""
    project = settings.gemini_gcp_project_id
    if not project:
        raise RuntimeError("未配置 IMAGE_GEMINI_GCP_PROJECT_ID")

    if settings.gemini_credentials_path:
        cred = os.path.abspath(os.path.expanduser(settings.gemini_credentials_path))
        os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = cred

    # 清理 NO_PROXY 中的 IPv6 项，规避 httpx 把 "::1" 误解析成端口的坑
    for key in ("NO_PROXY", "no_proxy"):
        val = os.environ.get(key)
        if val and "::" in val:
            os.environ[key] = ",".join(
                p for p in (s.strip() for s in val.split(",")) if p and "::" not in p
            )

    from google import genai
    from google.genai import types

    return genai.Client(
        vertexai=True,
        project=project,
        location=settings.gemini_gcp_location,
        http_options=types.HttpOptions(timeout=int(settings.gemini_timeout * 1000)),
    )


def call_vertex_text(
    prompt: str, max_tokens: int = 2000, max_retries: int = 3
) -> Optional[str]:
    """用 Vertex 文本模型生成文本，成功返回正文，失败返回 None（供调用方降级）。

    可重试错误（429/配额/网络/空正文/MAX_TOKENS 截断）指数退避重试；
    缺依赖/缺配置立即返回 None。契约对齐 dmxapi 版 `_call_llm_text`。
    """
    if not settings.gemini_gcp_project_id:
        print("   [LLM] ⚠️  未配置 IMAGE_GEMINI_GCP_PROJECT_ID，跳过 Vertex 文本调用")
        return None
    try:
        from google.genai import types
    except ImportError:
        print("   [LLM] ⚠️  未安装 google-genai，跳过 Vertex 文本调用")
        return None

    try:
        client = _get_text_client()
    except Exception as e:  # noqa: BLE001
        print(f"   [LLM] ❌ Vertex 客户端创建失败: {e}")
        return None

    model = settings.gemini_text_model
    # gemini-2.5-flash 是 reasoning 模型，thinking token 与正文共用 max_output_tokens：
    # 不关思考时 thinking 会烧光预算，正文触顶 finish=MAX_TOKENS 被截断（三次重试全败）。
    # 这几个任务（提炼摘要 / 生成 prompt）不需要思考，thinking_budget=0 完全禁用，预算全给正文。
    # 注意：若改用 gemini-2.5-pro，其不支持 0（最小 128），需换成小正数。
    config = types.GenerateContentConfig(
        max_output_tokens=max_tokens,
        response_modalities=["TEXT"],
        thinking_config=types.ThinkingConfig(thinking_budget=0),
    )
    print(f"   [LLM] 调用 Vertex {model}（max_tokens={max_tokens}, thinking=off）...")

    for attempt in range(1, max_retries + 1):
        try:
            resp = client.models.generate_content(
                model=model, contents=prompt, config=config
            )
            text = _extract_text(resp)
            finish = _finish_reason(resp)
            if text and finish != "MAX_TOKENS":
                print(f"   [LLM] ✅ 生成成功（{len(text)} 字符, finish={finish}）")
                return text
            if text and finish == "MAX_TOKENS":
                # 触顶截断：正文被砍半，当作失败重试（reasoning 模型典型症状）
                print(f"   [LLM] ⚠️  输出被截断 finish=MAX_TOKENS（第 {attempt}/{max_retries} 次，{len(text)} 字符）")
            else:
                print(f"   [LLM] ⚠️  返回空正文（finish={finish}，第 {attempt}/{max_retries} 次）")
        except Exception as e:  # noqa: BLE001
            err = str(e)
            print(f"   [LLM] ⚠️  异常（第 {attempt}/{max_retries} 次）: {type(e).__name__}: {err[:200]}")
            retriable = ("429" in err or "RESOURCE_EXHAUSTED" in err.upper()
                         or "quota" in err.lower() or "timeout" in err.lower()
                         or "503" in err or "500" in err)
            if not retriable:
                # 鉴权/参数等确定性错误，重试无意义
                return None
        if attempt < max_retries:
            time.sleep(2 ** (attempt - 1))  # 1s, 2s, 4s ...

    print(f"   [LLM] ❌ Vertex 重试 {max_retries} 次后仍失败")
    return None


def _extract_text(resp: Any) -> str:
    """从响应中取出文本正文（拼接所有 text part）。"""
    if not resp or not getattr(resp, "candidates", None):
        return ""
    content = getattr(resp.candidates[0], "content", None)
    parts = getattr(content, "parts", None) or []
    chunks = []
    for part in parts:
        t = getattr(part, "text", None)
        if isinstance(t, str) and t.strip():
            chunks.append(t)
    return "".join(chunks).strip()


def _finish_reason(resp: Any) -> str:
    """取第一个候选的 finish_reason 名称，取不到返回空串。"""
    cands = getattr(resp, "candidates", None) or []
    if not cands:
        return ""
    fr = getattr(cands[0], "finish_reason", None)
    if fr is None:
        return ""
    return getattr(fr, "name", None) or str(fr).rsplit(".", 1)[-1]
