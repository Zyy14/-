# 供应商扩展指南

## 现有供应商对比

| 供应商 | 规范名 | API 端点 | 参考图支持 | 适用场景 |
|--------|--------|----------|-----------|----------|
| co.yes.vg Responses | `responses` | `POST /v1/responses`（流式） | 支持（`input_image`） | 默认，稳定性好 |
| OpenAI Images | `openai_images` | `POST /v1/images/generations` | 不支持 | 纯文字生图，速度快 |
| OpenAI Images Edits | `openai_images_edits` | `POST /v1/images/edits`（multipart） | 支持（form-data） | 参考图编辑，启动图生成 |
| OpenAI Official | `openai_official` | `POST /v1/images/generations`（直连） | 不支持 | 直连官方 API |
| Gemini（Vertex AI） | `gemini` | `google-genai` SDK（Vertex 原生 `generate_content`） | 支持（多模态） | Nano Banana 系列，需 GCP 服务账号 |

**别名（可在 `--provider` 或 `.env` 中使用）：**

```
responses        → response, openai_responses
openai_images    → images, dmx, dmx_images, gpt_image
openai_images_edits → images_edits, dmx_edits, dmx_image_edits, gpt_image_edits
openai_official  → official, openai
gemini           → nano_banana, vertex
```

---

## Gemini 供应商（Vertex AI 原生）

`core/providers/gemini_provider.py`。与其它供应商不同，走 **`google-genai` SDK 直连
Vertex AI**（而非 HTTP 代理），调用 Nano Banana 系列模型（`gemini-3.1-flash-image` /
`gemini-2.5-flash-image` / `gemini-3-pro-image`）。

要点：

- **鉴权**：用 GCP 服务账号而非 API key。必填 `IMAGE_GEMINI_GCP_PROJECT_ID`；凭证走
  `GOOGLE_APPLICATION_CREDENTIALS` 环境变量 / ADC，或用
  `IMAGE_GEMINI_GOOGLE_APPLICATION_CREDENTIALS` 显式指定凭证文件路径。
- **惰性化**：`__init__` 只存配置，不建客户端、不 import `google.genai`。客户端在首次
  `generate_images` 时创建并缓存，因此无 GCP 配置的环境启动/预创建不受影响；真正调用
  时若缺配置或缺依赖，抛清晰的 `RuntimeError`。
- **多张**：Vertex 单次只出 1 张，按 `ctx.n` 逐张调用拼成 n 张，每张独立带 429 退避重试。
- **尺寸**：`api_size_key` → `aspect_ratio`（`1024x1024`→`1:1`，`1024x1536`→`2:3`，
  `1536x1024`→`3:2`），最终由 `ImageGenerator` 缩放回目标尺寸。
- **安全 / 诊断**：内联 `_loosest_safety_settings`（放宽全部安全类别）+ `_diagnose_no_image`
  （中文拦截原因），拦截即放弃该张、瞬时错误才重试。
- **person_generation**：`gemini-3.1-flash-image` / `gemini-3-pro-image` 用 `ALLOW_ALL`，
  其余用 `ALLOW_ADULT`。

`.env` 配置示例：

```bash
IMAGE_GEMINI_GCP_PROJECT_ID=my-gcp-project
# IMAGE_GEMINI_GCP_LOCATION=global               # 可选，默认 global
# IMAGE_GEMINI_MODEL=gemini-3.1-flash-image      # 可选，默认最新 GA
# IMAGE_GEMINI_TIMEOUT=300                        # 可选，秒
# IMAGE_GEMINI_TEMPERATURE=0.85                   # 可选
# IMAGE_GEMINI_GOOGLE_APPLICATION_CREDENTIALS=./sa.json  # 可选，凭证文件路径
```

验证：`python tests/test_generate.py "a cute cat" --provider gemini`

---

## 核心接口

### ImageGenerationProvider（抽象基类）

文件：[core/providers/base.py](../core/providers/base.py)

```python
class ImageGenerationProvider(ABC):

    @property
    @abstractmethod
    def name(self) -> str:
        """供日志展示的稳定标识，如 'my_provider'。"""

    @abstractmethod
    def supports_reference_images(self) -> bool:
        """是否支持在请求中附带参考图。"""

    @abstractmethod
    def generate_images(self, ctx: GenerateContext) -> list[bytes]:
        """调用上游 API，返回解码后的图片字节列表（至少 1 张）。"""
```

### GenerateContext（请求上下文）

文件：[core/providers/contracts.py](../core/providers/contracts.py)

```python
@dataclass
class GenerateContext:
    prompt: str                              # 图片描述文字
    n: int                                   # 请求生成张数
    model_name: str                          # 写入上游请求的模型字段
    api_size_key: str                        # 尺寸字符串，如 "1024x1024"
    reference_images: list[ImageInput] | None  # 参考图列表（可选）

@dataclass
class ImageInput:
    image_bytes: bytes       # 图片原始字节
    media_type: str          # MIME 类型，如 "image/png"
```

---

## 新增供应商步骤

以新增一个假设的 `StabilityProvider` 为例。

### 第一步：创建供应商文件

在 `core/providers/` 下新建 `stability_provider.py`：

```python
"""Stability AI 图片生成供应商。"""
from __future__ import annotations

import httpx

from core.providers.base import ImageGenerationProvider
from core.providers.contracts import GenerateContext


class StabilityProvider(ImageGenerationProvider):

    def __init__(self, api_key: str, api_base: str = "https://api.stability.ai") -> None:
        self._api_key = api_key
        self._api_base = api_base

    @property
    def name(self) -> str:
        return "stability"

    def supports_reference_images(self) -> bool:
        return False

    def generate_images(self, ctx: GenerateContext) -> list[bytes]:
        url = f"{self._api_base}/v2beta/stable-image/generate/core"
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Accept": "image/*",
        }
        data = {
            "prompt": ctx.prompt,
            "output_format": "png",
        }
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(url, headers=headers, data=data)
        resp.raise_for_status()
        return [resp.content]
```

### 第二步：在 Settings 中添加凭证字段

在 `config/settings.py` 的 `Settings` 类中添加：

```python
IMAGE_STABILITY_API_KEY: str = Field(default="", description="Stability AI API Key")
IMAGE_STABILITY_API_BASE: str = Field(default="https://api.stability.ai", description="Stability AI Base URL")
```

同时添加对应的属性方法（参考现有的 `responses_api_key` 等）：

```python
@property
def stability_api_key(self) -> str:
    return self.IMAGE_STABILITY_API_KEY or self.IMAGE_API_KEY

@property
def stability_api_base(self) -> str:
    return self.IMAGE_STABILITY_API_BASE
```

### 第三步：在 factory.py 中注册

文件：[core/providers/factory.py](../core/providers/factory.py)

**添加别名：**

```python
_ALIASES: dict[str, str] = {
    # ... 现有别名 ...
    "stability": "stability",
    "stability_ai": "stability",
}
```

**在 `_ALL_CANONICAL` 中添加：**

```python
_ALL_CANONICAL = ("responses", "openai_images", "openai_images_edits", "openai_official", "stability")
```

**在 `_build_provider` 中添加分支：**

```python
from core.providers.stability_provider import StabilityProvider

def _build_provider(canonical: str, settings: Settings) -> ImageGenerationProvider:
    # ... 现有分支 ...
    if canonical == "stability":
        return StabilityProvider(settings.stability_api_key, settings.stability_api_base)
    raise ValueError(canonical)
```

**在 `_provider_base` 和 `_provider_key` 中添加对应分支**（用于日志）。

### 第四步：配置 .env

```bash
IMAGE_STABILITY_API_KEY=sk-xxx
# IMAGE_STABILITY_API_BASE=https://api.stability.ai  # 可选，有默认值
```

### 第五步：验证

```bash
python tests/test_generate.py "a cute cat" --provider stability
```

---

## 注意事项

- `generate_images` 必须返回 `list[bytes]`，每个元素是一张图片的原始字节（PNG/JPEG 均可）
- 如果上游只返回 1 张图，返回长度为 1 的列表即可；`ImageGenerator` 会处理 `n > 1` 的情况
- 如果供应商支持参考图，在 `supports_reference_images()` 返回 `True`，并在 `generate_images` 中处理 `ctx.reference_images`
- 网络超时建议设置为 60~120 秒，图片生成通常耗时较长
- 不要在供应商内部做重试，重试逻辑由调用方（`logo_workflow.py`）统一处理
