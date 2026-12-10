from __future__ import annotations

from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings


# ── 模型名 ↔ 尺寸映射（co.yes.vg 代理的模型名本身带尺寸）───────────────────
SIZE_TO_MODEL: dict[str, str] = {
    "1024x1024": "gpt-image-1024x1024",
    "1536x1024": "gpt-image-1536x1024",
    "1024x1536": "gpt-image-1024x1536",
}

# 反向查找：模型名 → 尺寸
MODEL_TO_SIZE: dict[str, str] = {v: k for k, v in SIZE_TO_MODEL.items()}

# 标准尺寸列表（按面积从小到大排序）
STANDARD_SIZES: list[tuple[int, int, str]] = sorted(
    [
        (1024, 1024, "1024x1024"),
        (1024, 1536, "1024x1536"),
        (1536, 1024, "1536x1024"),
    ],
    key=lambda x: x[0] * x[1],
)


class Settings(BaseSettings):
    """
    全局配置，从项目根目录的 .env 文件或环境变量中自动读取。

    凭证优先级（以 responses 为例）：
      IMAGE_RESPONSES_API_KEY > IMAGE_API_KEY（通用兜底）
      IMAGE_RESPONSES_API_BASE > IMAGE_API_BASE（通用兜底）
      IMAGE_RESPONSES_MODEL > IMAGE_MODEL（通用兜底）
    openai_images / openai_images_edits 同理。
    """

    # ── 通用凭证（兜底） ─────────────────────────────────────────────────────
    IMAGE_API_KEY: str = Field(default="", description="通用 API Key（各供应商兜底）")
    IMAGE_API_BASE: str = Field(
        default="https://co.yes.vg/v1",
        description="通用 API Base URL（不含路径；各供应商兜底）",
    )

    # ── 飞书应用凭证 ──────────────────────────────────────────────────────────
    FEISHU_APP_ID: str = Field(default="", description="飞书应用 App ID")
    FEISHU_APP_SECRET: str = Field(default="", description="飞书应用 App Secret")

    # ── Gemini 风格分析 ───────────────────────────────────────────────────────
    STYLE_ANALYZER_API_KEY: str = Field(default="", description="Gemini 风格分析 API Key（空则 fallback 到 IMAGE_API_KEY）")
    STYLE_ANALYZER_API_BASE: str = Field(default="https://www.dmxapi.cn", description="Gemini 风格分析 API Base URL")
    STYLE_ANALYZER_MODEL: str = Field(default="gemini-3.1-pro-preview", description="Gemini 风格分析使用的模型")

    # ── 文本 LLM 后端切换 ─────────────────────────────────────────────────────
    # dmxapi（默认）：走 STYLE_ANALYZER 的 /v1/chat/completions（OpenAI 兼容代理）
    # vertex：走 google-genai 原生 Vertex（复用 IMAGE_GEMINI_* 凭证 + IMAGE_GEMINI_TEXT_MODEL）
    LLM_TEXT_BACKEND: str = Field(default="dmxapi", description="文本 LLM 后端：dmxapi | vertex")

    # ── 截图视觉检测（聊天稀疏度判断等）───────────────────────────────────────
    # 复用 STYLE_ANALYZER 的 Key/Base，但模型独立：部分代理的 Gemini 模型对
    # vision 请求返回空内容，gpt-4o-mini 更稳定。空则 fallback 到 STYLE_ANALYZER。
    VISION_DETECT_API_KEY: str = Field(default="", description="截图视觉检测 API Key（空则 fallback 到 STYLE_ANALYZER）")
    VISION_DETECT_API_BASE: str = Field(default="", description="截图视觉检测 API Base URL（空则 fallback 到 STYLE_ANALYZER）")
    VISION_DETECT_MODEL: str = Field(default="gpt-4o-mini", description="截图视觉检测使用的模型（建议保留 gpt-4o-mini）")

    # ── 自动刷新登录 ──────────────────────────────────────────────────────────
    REFRESH_URL: str = Field(default="https://8.163.48.140/", description="自动刷新登录的目标 URL")
    REFRESH_USERNAME: str = Field(default="", description="登录用户名")
    REFRESH_PASSWORD: str = Field(default="", description="登录密码")
    REFRESH_NGINX_USERNAME: str = Field(default="", description="Nginx HTTP Basic Auth 用户名（第一重认证）")
    REFRESH_NGINX_PASSWORD: str = Field(default="", description="Nginx HTTP Basic Auth 密码（第一重认证）")

    # ── 图片生成 / 供应商 ─────────────────────────────────────────────────────
    IMAGE_PROVIDER: str = Field(
        default="responses",
        description=(
            "默认供应商：responses | openai_images（/images/generations）| "
            "openai_images_edits（/images/edits，需参考图）"
        ),
    )
    IMAGE_MODEL: str = Field(
        default="gpt-image-1024x1024",
        description=(
            "通用默认模型（各供应商兜底）；"
            "responses 下为 gpt-image-1024x1024 等；"
            "DMX openai_images / openai_images_edits 下推荐 gpt-image-2-ssvip"
        ),
    )

    # ── 主供应商失败自动切换 ──────────────────────────────────────────────────
    IMAGE_FALLBACK_PROVIDER: str = Field(
        default="",
        description="主供应商失败（超并发/上游错误）时自动切换的备用供应商名（空=禁用）",
    )

    # ── responses 供应商独立凭证（可选，不填则用通用）─────────────────────────
    IMAGE_RESPONSES_API_KEY: str = Field(default="", description="responses 供应商专用 API Key")
    IMAGE_RESPONSES_API_BASE: str = Field(default="", description="responses 供应商专用 API Base URL")
    IMAGE_RESPONSES_MODEL: str = Field(default="", description="responses 供应商专用模型名")

    # ── openai_images 供应商独立凭证（可选）──────────────────────────────────
    IMAGE_OPENAI_IMAGES_API_KEY: str = Field(default="", description="openai_images 供应商专用 API Key")
    IMAGE_OPENAI_IMAGES_API_BASE: str = Field(default="", description="openai_images 供应商专用 API Base URL")
    IMAGE_OPENAI_IMAGES_MODEL: str = Field(default="", description="openai_images 供应商专用模型名")

    # ── openai_images_edits 供应商独立凭证（可选）────────────────────────────
    IMAGE_OPENAI_IMAGES_EDITS_API_KEY: str = Field(default="", description="openai_images_edits 供应商专用 API Key")
    IMAGE_OPENAI_IMAGES_EDITS_API_BASE: str = Field(default="", description="openai_images_edits 供应商专用 API Base URL")
    IMAGE_OPENAI_IMAGES_EDITS_MODEL: str = Field(default="", description="openai_images_edits 供应商专用模型名")

    # ── openai_official 供应商独立凭证（可选，直连官方 api.openai.com）─────────
    IMAGE_OPENAI_OFFICIAL_API_KEY: str = Field(default="", description="OpenAI 官方供应商专用 API Key（sk-...）")
    IMAGE_OPENAI_OFFICIAL_API_BASE: str = Field(default="", description="OpenAI 官方供应商 API Base URL（默认 https://api.openai.com/v1）")
    IMAGE_OPENAI_OFFICIAL_MODEL: str = Field(default="", description="OpenAI 官方供应商专用模型名（如 gpt-image-2）")

    # ── gemini 供应商（Vertex AI 原生，Nano Banana 系列）─────────────────────
    # Vertex 用 GCP 服务账号而非 API key，故不复用 IMAGE_API_KEY fallback。
    # 凭证走 GOOGLE_APPLICATION_CREDENTIALS 环境变量 / ADC，或下方显式指定。
    IMAGE_GEMINI_GCP_PROJECT_ID: str = Field(default="", description="gemini 供应商 GCP 项目 ID（空则该供应商不可用）")
    IMAGE_GEMINI_GCP_LOCATION: str = Field(default="global", description="gemini 供应商 Vertex 区域（默认 global）")
    IMAGE_GEMINI_MODEL: str = Field(default="gemini-3.1-flash-image", description="gemini 供应商模型 ID（Nano Banana 系列）")
    IMAGE_GEMINI_TEXT_MODEL: str = Field(default="gemini-2.5-flash", description="gemini 文本 LLM 模型 ID（Vertex 后端；文本生成用，非图像）")
    IMAGE_GEMINI_TIMEOUT: float = Field(default=300.0, description="gemini 供应商请求超时（秒）")
    IMAGE_GEMINI_TEMPERATURE: float = Field(default=0.85, description="gemini 供应商生成 temperature")
    IMAGE_GEMINI_GOOGLE_APPLICATION_CREDENTIALS: str = Field(default="", description="gemini 供应商服务账号凭证文件路径（可选；空则用环境变量/ADC）")

    # ── OpenAI Images API 共用可选参数 ────────────────────────────────────────
    IMAGE_OPENAI_IMAGES_QUALITY: str = Field(
        default="high",
        description="openai_images / openai_images_edits：quality，如 auto/high/medium/low",
    )
    IMAGE_OPENAI_IMAGES_MODERATION: str = Field(
        default="low",
        description="openai_images：moderation，如 auto/low",
    )
    IMAGE_OPENAI_IMAGES_OUTPUT_FORMAT: str = Field(
        default="png",
        description="openai_images / openai_images_edits：output_format，png/jpeg/webp",
    )
    IMAGE_OPENAI_IMAGES_EDITS_BACKGROUND: str = Field(
        default="auto",
        description="openai_images_edits：background，auto 或 opaque",
    )
    IMAGE_OPENAI_IMAGES_EDITS_OUTPUT_COMPRESSION: int = Field(
        default=100,
        ge=0,
        le=100,
        description="openai_images_edits：output_compression，0~100",
    )

    # ── 辅助属性：各供应商实际凭证（含 fallback）─────────────────────────────

    @property
    def responses_api_key(self) -> str:
        return self.IMAGE_RESPONSES_API_KEY or self.IMAGE_API_KEY

    @property
    def responses_api_base(self) -> str:
        return self.IMAGE_RESPONSES_API_BASE or self.IMAGE_API_BASE

    @property
    def responses_model(self) -> str:
        return self.IMAGE_RESPONSES_MODEL or self.IMAGE_MODEL

    @property
    def openai_images_api_key(self) -> str:
        return self.IMAGE_OPENAI_IMAGES_API_KEY or self.IMAGE_API_KEY

    @property
    def openai_images_api_base(self) -> str:
        return self.IMAGE_OPENAI_IMAGES_API_BASE or self.IMAGE_API_BASE

    @property
    def openai_images_model(self) -> str:
        return self.IMAGE_OPENAI_IMAGES_MODEL or self.IMAGE_MODEL

    @property
    def openai_images_edits_api_key(self) -> str:
        return self.IMAGE_OPENAI_IMAGES_EDITS_API_KEY or self.IMAGE_API_KEY

    @property
    def openai_images_edits_api_base(self) -> str:
        return self.IMAGE_OPENAI_IMAGES_EDITS_API_BASE or self.IMAGE_API_BASE

    @property
    def openai_images_edits_model(self) -> str:
        return self.IMAGE_OPENAI_IMAGES_EDITS_MODEL or self.IMAGE_MODEL

    @property
    def openai_official_api_key(self) -> str:
        return self.IMAGE_OPENAI_OFFICIAL_API_KEY or self.IMAGE_API_KEY

    @property
    def openai_official_api_base(self) -> str:
        return self.IMAGE_OPENAI_OFFICIAL_API_BASE or "https://api.openai.com/v1"

    @property
    def openai_official_model(self) -> str:
        return self.IMAGE_OPENAI_OFFICIAL_MODEL or self.IMAGE_MODEL

    @property
    def gemini_gcp_project_id(self) -> str:
        return self.IMAGE_GEMINI_GCP_PROJECT_ID

    @property
    def gemini_gcp_location(self) -> str:
        return self.IMAGE_GEMINI_GCP_LOCATION or "global"

    @property
    def gemini_model(self) -> str:
        return self.IMAGE_GEMINI_MODEL or "gemini-3.1-flash-image"

    @property
    def gemini_text_model(self) -> str:
        return self.IMAGE_GEMINI_TEXT_MODEL or "gemini-2.5-flash"

    @property
    def use_vertex_text(self) -> bool:
        """文本 LLM 是否走 Vertex 原生后端。"""
        return (self.LLM_TEXT_BACKEND or "dmxapi").strip().lower() == "vertex"

    @property
    def gemini_timeout(self) -> float:
        return self.IMAGE_GEMINI_TIMEOUT

    @property
    def gemini_temperature(self) -> float:
        return self.IMAGE_GEMINI_TEMPERATURE

    @property
    def gemini_credentials_path(self) -> str:
        return self.IMAGE_GEMINI_GOOGLE_APPLICATION_CREDENTIALS

    # ── 其他辅助属性 ──────────────────────────────────────────────────────────

    @property
    def image_size(self) -> str:
        """从默认模型名中提取尺寸字符串（仅对 responses 供应商有意义）。"""
        return MODEL_TO_SIZE.get(self.IMAGE_MODEL, "1024x1024")

    @property
    def uses_openai_images_provider(self) -> bool:
        """是否为 ``POST /v1/images/generations`` 类供应商。"""
        k = (self.IMAGE_PROVIDER or "responses").strip().lower()
        return k in ("openai_images", "images", "dmx", "dmx_images", "gpt_image")

    @property
    def uses_openai_images_edits_provider(self) -> bool:
        """是否为 ``POST /v1/images/edits``（multipart 参考图）。"""
        k = (self.IMAGE_PROVIDER or "responses").strip().lower()
        return k in (
            "openai_images_edits",
            "images_edits",
            "dmx_edits",
            "dmx_image_edits",
            "gpt_image_edits",
        )

    @property
    def style_analyzer_api_key(self) -> str:
        return self.STYLE_ANALYZER_API_KEY or self.IMAGE_API_KEY

    @property
    def vision_detect_api_key(self) -> str:
        return self.VISION_DETECT_API_KEY or self.STYLE_ANALYZER_API_KEY or self.IMAGE_API_KEY

    @property
    def vision_detect_api_base(self) -> str:
        return self.VISION_DETECT_API_BASE or self.STYLE_ANALYZER_API_BASE

    @property
    def vision_detect_model(self) -> str:
        return self.VISION_DETECT_MODEL

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "case_sensitive": True,
        "extra": "ignore",
    }


# ── 全局单例 ─────────────────────────────────────────────────────────────────
settings = Settings()
