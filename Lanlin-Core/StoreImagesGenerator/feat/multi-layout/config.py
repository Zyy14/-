"""
配置与 GCP GenAI 客户端初始化。

读取项目根目录下的 .env（模板见 .env.example）：
    GCP_PROJECT_ID                  # 必填
    GCP_LOCATION                    # 可选，默认 global
    GOOGLE_APPLICATION_CREDENTIALS  # 必填，ADC JSON 绝对路径
    IMAGE_MODEL                     # 可选，默认 gemini-3.1-flash-image
    IMAGE_TEMPERATURE               # 可选，默认 0.3
"""
import os
from pathlib import Path
from functools import lru_cache

from dotenv import load_dotenv

# 项目根目录
BASE_DIR = Path(__file__).resolve().parent

# 加载 .env（GCP 密钥已在此配置好，设置 override=True 确保总是优先使用 .env 中的配置）
load_dotenv(BASE_DIR / ".env", override=True)

# ---------- 路径配置 ----------
# 归类后的素材根目录
ASSETS_DIR = BASE_DIR / "assets"
# 已整理好的 APP A 面页面截图素材目录（assets/screenshots/<产品>/01.png ...）
SCREENSHOTS_DIR = ASSETS_DIR / "screenshots"
# 模特参考图目录（来自《八级图生成详细步骤》第一步：获取指定模特类型）
MODELS_DIR = ASSETS_DIR / "models"
# 产品文案 / 基本资料表
EXCEL_PATH = ASSETS_DIR / "A面商店图基本资料.xlsx"
# 最终产物参考图目录
REFERENCES_DIR = ASSETS_DIR / "references"
# 生成结果输出目录
OUTPUT_DIR = Path(os.environ.get("OUTPUT_DIR", str(BASE_DIR / "outputs")))
OUTPUT_DIR.mkdir(exist_ok=True)
# 用户上传的原始截图目录
UPLOADS_DIR = Path(os.environ.get("UPLOADS_DIR", str(BASE_DIR / "uploads")))
UPLOADS_DIR.mkdir(exist_ok=True)
# 生成过程日志（失败/成功每次调用各一行 JSON，便于排查 IMAGE_SAFETY 等）
LOG_DIR = Path(os.environ.get("LOG_DIR", str(BASE_DIR / "logs")))
LOG_DIR.mkdir(exist_ok=True)

# ---------- 日志配置 ----------
import logging
from logging.handlers import RotatingFileHandler

_log_format = "[%(asctime)s] [%(levelname)s] [%(name)s:%(lineno)d] - %(message)s"
logging.basicConfig(
    level=logging.INFO,
    format=_log_format,
    handlers=[
        logging.StreamHandler(),
        RotatingFileHandler(
            LOG_DIR / "app.log",
            maxBytes=5 * 1024 * 1024,  # 5MB
            backupCount=5,
            encoding="utf-8"
        )
    ]
)

# ---------- GCP 配置 ----------
GCP_PROJECT_ID = os.environ.get("GCP_PROJECT_ID", "")
GCP_LOCATION = os.environ.get("GCP_LOCATION", "global")

# GOOGLE_APPLICATION_CREDENTIALS 支持相对路径：相对于项目根目录解析为绝对路径，
# 再写回环境变量，供 Google Cloud SDK 读取（SDK 只认绝对路径）。
_gac = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", "").strip()
if _gac and not os.path.isabs(_gac):
    os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = str((BASE_DIR / _gac).resolve())

# Gemini 原生图像生成模型（Vertex AI）
IMAGE_MODEL = os.environ.get("IMAGE_MODEL", "gemini-3.1-flash-image")

# ---------- 生成随机性参数 ----------
# 图像生成的 temperature：越低越稳定收敛（构图/占比更一致，抽卡感更弱），
# 越高越多样。版式要稳定的场景建议 0.2~0.4。可用 .env 覆盖。
try:
    IMAGE_TEMPERATURE = float(os.environ.get("IMAGE_TEMPERATURE", "0.3"))
except ValueError:
    IMAGE_TEMPERATURE = 0.3


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, str(default)))
    except ValueError:
        return default


# ---------- 合成模板参数（固定 App 图层 + 右下角模特）----------
HEADLINE_BAND_FRAC = _env_float("HEADLINE_BAND_FRAC", 0.22)
# 手机模板化坐标（统一四张图）
PHONE_TOP_FRAC = _env_float("PHONE_TOP_FRAC", 0.145)
PHONE_HEIGHT_FRAC = _env_float("PHONE_HEIGHT_FRAC", 0.835)  # 屏高占比；与边距联动，约 83.5% 时四边更贴边且仍等比
APP_HEIGHT_FRAC = _env_float("APP_HEIGHT_FRAC", PHONE_HEIGHT_FRAC)  # 兼容旧变量
APP_WIDTH_FRAC = _env_float("APP_WIDTH_FRAC", 0.985)
SCREEN_BOTTOM_MARGIN_FRAC = _env_float("SCREEN_BOTTOM_MARGIN_FRAC", 0.008)
# 手机壳边框厚度（相对截图宽度；与 core.image_utils 合成一致）
BEZEL_WIDTH_FRAC = _env_float("BEZEL_WIDTH_FRAC", 0.016)
METAL_WIDTH_FRAC = _env_float("METAL_WIDTH_FRAC", 0.018)
MODEL_OVERLAY_HEIGHT_FRAC = _env_float("MODEL_OVERLAY_HEIGHT_FRAC", 0.52)
MODEL_OVERLAY_SCALE = _env_float("MODEL_OVERLAY_SCALE", 1.42)  # 人物更大
UI_PERSON_SKIN_THRESHOLD = _env_float("UI_PERSON_SKIN_THRESHOLD", 0.018)
# 原图内人物「占比足够大（约>=1/3 视觉权重）」阈值；低于该值则强制右下角贴模特。
UI_PERSON_DOMINANT_THRESHOLD = _env_float("UI_PERSON_DOMINANT_THRESHOLD", 0.20)
CANVAS_WIDTH = int(_env_float("CANVAS_WIDTH", 1080))
CANVAS_HEIGHT = int(_env_float("CANVAS_HEIGHT", 1920))

# 可选图像模型列表（均已在 wula-poc 项目中验证成功）
# 排序规则：默认最新 GA -> 稳定基础版 -> 旗舰 Pro
AVAILABLE_IMAGE_MODELS = [
    {
        "id": "gemini-3.1-flash-image",
        "label": "Gemini 3.1 Flash Image (Nano Banana 2 · 默认最新 GA)",
    },
    {
        "id": "gemini-2.5-flash-image",
        "label": "Gemini 2.5 Flash Image (Nano Banana · 稳定基础版)",
    },
    {
        "id": "gemini-3-pro-image",
        "label": "Gemini 3 Pro Image (Nano Banana Pro · 旗舰版)",
    },
]


_VALID_MODEL_IDS = {m["id"] for m in AVAILABLE_IMAGE_MODELS}


def resolve_model(model_id: str | None) -> str:
    """校验并返回合法的图像模型 ID，非法时回退到默认模型。"""
    if model_id and model_id in _VALID_MODEL_IDS:
        return model_id
    return IMAGE_MODEL


def resolve_person_generation(model_id: str | None) -> str:
    """按模型选择 person_generation。

    3.1 / 3 Pro 对「输入参考图里的人物」检测更严，ALLOW_ADULT 下易报
    PROMPT_IMAGE_SAFETY + PersonGeneration；改用 ALLOW_ALL 放宽输入侧校验。
    """
    mid = resolve_model(model_id)
    if mid in ("gemini-3.1-flash-image", "gemini-3-pro-image"):
        return "ALLOW_ALL"
    return "ALLOW_ADULT"


def ref_modes_for_model(model_id: str | None) -> list[str]:
    """主生成阶段：只生成背景/装饰（App 截图由本地固定图层合成）。

    background_only — 纯文字生成背景板
    background_style — 额外传入构图参考图，仅取配色/光感（禁止抄设备外形）
    """
    _ = resolve_model(model_id)
    return ["background_only", "background_style"]


@lru_cache(maxsize=1)
def get_client():
    """返回一个全局复用的 Vertex AI GenAI 客户端。"""
    from google import genai

    if not GCP_PROJECT_ID:
        raise RuntimeError("缺少 GCP_PROJECT_ID，请检查 .env 配置。")

    # httpx 会读取 NO_PROXY/HTTP_PROXY 等环境变量；其中带有 IPv6 写法（如 "::1"）
    # 会被解析成 "主机:1" 触发 InvalidURL: Invalid port ':1'。
    # 这里清理 NO_PROXY 中的 IPv6 项，规避 httpx 的解析坑。
    for key in ("NO_PROXY", "no_proxy"):
        val = os.environ.get(key)
        if val and "::" in val:
            cleaned = ",".join(
                p for p in (s.strip() for s in val.split(","))
                if p and "::" not in p
            )
            os.environ[key] = cleaned

    return genai.Client(
        vertexai=True,
        project=GCP_PROJECT_ID,
        location=GCP_LOCATION,
    )
