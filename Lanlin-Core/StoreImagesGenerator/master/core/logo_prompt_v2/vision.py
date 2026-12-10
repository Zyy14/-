"""Logo 示例视觉分析适配器。

196 迁移：不再自己持有 config.get_client() / Vertex 官方客户端，改走
core.ai_providers.fallback.analyze_with_fallback（先 Gemini 中转站，全站失败
退化到 OpenAI 文本模型）。产出的字典形状必须匹配
core/logo_prompt_v2/analysis.py::AnalysisService.analyze() 的消费方式：
{"dimensions": [{"id","name_zh","observation_zh","prompt_fragment",
"visible_evidence","confidence"}, ...]}。
"""

from __future__ import annotations

import logging
from io import BytesIO

from PIL import Image

from core.ai_providers.errors import AIClientError
from core.ai_providers.fallback import analyze_with_fallback

logger = logging.getLogger(__name__)

_RESPONSE_SCHEMA = dict(
    type="OBJECT",
    properties=dict(
        dimensions=dict(
            type="ARRAY",
            items=dict(
                type="OBJECT",
                properties=dict(
                    id=dict(type="STRING"),
                    name_zh=dict(type="STRING"),
                    observation_zh=dict(type="STRING"),
                    prompt_fragment=dict(type="STRING"),
                    visible_evidence=dict(type="STRING"),
                    confidence=dict(type="NUMBER"),
                ),
                required=[
                    "id", "name_zh", "observation_zh",
                    "prompt_fragment", "visible_evidence", "confidence",
                ],
            ),
        ),
    ),
    required=["dimensions"],
)


class GeminiLogoVisionAnalyzer:
    """core.logo_prompt_v2.analysis.AnalysisService 需要的 vision 适配器。

    196 迁移：构造函数原支持依赖注入 `client`（供测试传假客户端）——
    `analyze_with_fallback` 不接受外部 client，这个注入点已失效；`client` 形参
    保留但已弃用（`web/logo_prompt_v2.py` 仍可能传入，值被忽略，不扩大改动面）。
    """

    def __init__(self, client=None) -> None:
        self._client = client

    def analyze(self, image_bytes: bytes, instruction: str, max_retries: int = 2) -> dict:
        """喂一张 Logo 示例图 + instruction，反推出结构化设计维度。

        196 迁移：底层改走 `analyze_with_fallback`；凭据轮换 + 重试（含原先专门兜的
        SSL EOF 一类一次性网络瞬断）已下沉到 provider/RelayPool 层，`max_retries`
        形参保留但已弃用。
        """
        with Image.open(BytesIO(image_bytes)) as im:
            image = im.convert("RGB")
        try:
            data = analyze_with_fallback(image, instruction, _RESPONSE_SCHEMA, prefer="gemini")
        except AIClientError as exc:
            raise RuntimeError(f"Logo 示例分析调用失败: {type(exc).__name__}: {exc}") from exc

        if not isinstance(data.get("dimensions"), list):
            raise RuntimeError("Logo 示例分析返回结构异常")

        logger.info(f"Logo 示例分析成功: {len(data['dimensions'])} 个维度")
        return data
