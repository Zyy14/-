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
# 模特参考图目录（来自《八级图生成详细步骤》第一步：获取指定模特类型）
MODELS_DIR = ASSETS_DIR / "models"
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

# Gemini（Vertex GenAI）请求超时，单位秒。google-genai 默认不设超时，
# 某次调用卡住时会一直挂着；这里给一个整体超时兜底，与 ChatGPT 后端对齐。
# 内部按毫秒传给 HttpOptions.timeout。可用 .env 覆盖。
try:
    GEMINI_TIMEOUT = float(os.environ.get("GEMINI_TIMEOUT", "300"))
except ValueError:
    GEMINI_TIMEOUT = 300.0

# ---------- 生成随机性参数 ----------
# 图像生成的 temperature：越低越稳定收敛（构图/占比更一致，抽卡感更弱），
# 越高越多样。版式要稳定的场景建议 0.2~0.4。可用 .env 覆盖。
try:
    IMAGE_TEMPERATURE = float(os.environ.get("IMAGE_TEMPERATURE", "0.3"))
except ValueError:
    IMAGE_TEMPERATURE = 0.3

# ---------- 可选：ChatGPT Image 模特后端（OpenAI Images API，httpx 直连）----------
# 仅当模特后端选 chatgpt_image 时使用；不选则完全不触发，与 Gemini 路径无关。
# base_url 可填官方 https://api.openai.com/v1 或中转渠道（DMX / co.yes.vg 等）。
# size 走 OpenAI 支持的竖版/方版；透明背景要求 output_format=png 且 background=transparent。
OPENAI_IMAGE_API_KEY = os.environ.get("OPENAI_IMAGE_API_KEY", "").strip()
OPENAI_IMAGE_API_BASE = os.environ.get(
    "OPENAI_IMAGE_API_BASE", "https://api.openai.com/v1"
).strip().rstrip("/")
# 备用凭据（第 2、3 对）：当 chatgpt_image 后端在某对上「连续失败」（快重试耗尽的
# 网关/瞬时类错误）时，会自动切换到下一对 key + base_url 继续尝试，三对都失败才回退。
# 只配 KEY_N 不配 BASE_N → 该对沿用主 OPENAI_IMAGE_API_BASE（同渠道换 key 场景）。
# model / size / quality 三对共用（见下方全局项），无需按对配置。
OPENAI_IMAGE_API_KEY_2 = os.environ.get("OPENAI_IMAGE_API_KEY_2", "").strip()
OPENAI_IMAGE_API_BASE_2 = os.environ.get("OPENAI_IMAGE_API_BASE_2", "").strip().rstrip("/")
OPENAI_IMAGE_API_KEY_3 = os.environ.get("OPENAI_IMAGE_API_KEY_3", "").strip()
OPENAI_IMAGE_API_BASE_3 = os.environ.get("OPENAI_IMAGE_API_BASE_3", "").strip().rstrip("/")
OPENAI_IMAGE_MODEL = os.environ.get("OPENAI_IMAGE_MODEL", "gpt-image-1").strip()
OPENAI_IMAGE_SIZE = os.environ.get("OPENAI_IMAGE_SIZE", "1024x1024").strip()
OPENAI_IMAGE_QUALITY = os.environ.get("OPENAI_IMAGE_QUALITY", "high").strip()
# OpenAI-compatible relay 的临时比例兼容，人工判断后设为 on：文生图以空白首图转 edits，
# 图生图明确首图比例；设为 off 立即恢复原始 Images API 直传逻辑（默认）。
COLLAGE_OPENAI_RELAY_ASPECT_COMPAT = os.environ.get(
    "COLLAGE_OPENAI_RELAY_ASPECT_COMPAT", "off"
).strip().lower()
# 屏内换人（REPLACE 模式）专用尺寸：必须贴近 App 截图的细长比例，否则回贴时仍会拉伸。
# 1456x3152 比例 = 0.46193，与目标 546:1182(=0.46193) 误差 0.0%，且满足 gpt-image-2
# custom size 约束（宽高均 16 的倍数、总像素 655K~8.29M、单边≤3840、长宽比≤3:1）。
OPENAI_IMAGE_REPLACE_SIZE = os.environ.get("OPENAI_IMAGE_REPLACE_SIZE", "1456x3152").strip()
# 参考图上传前的最长边上限（像素）。gpt-image 的 /images/edits 按输入图分辨率计
# input tokens（高清原图被切成大量图块，token 翻倍），而输出分辨率只由 size 决定，
# 与参考图清晰度无关。上传前把最长边压到该值即可大幅降本，对生成质量几乎无影响。
# 默认 1024（与方版输出同量级）；设 0 关闭压缩，原样上传。可用 .env 覆盖。
try:
    OPENAI_IMAGE_REF_MAX_EDGE = int(os.environ.get("OPENAI_IMAGE_REF_MAX_EDGE", "1024"))
except ValueError:
    OPENAI_IMAGE_REF_MAX_EDGE = 1024

# ---------- collage_poster gemini 出图供应商 ----------
# gemini-3-pro-image 只吃「宽高比 + 分辨率档（1K/2K/4K）」，不吃任意像素尺寸。
# 该项给分辨率档封顶：provider 按最长边选刚好覆盖的最小档后，再夹到此上限。
# 默认 2K（细长竖图 2796 已需 4K 才不缩边，但 4K 更慢更贵，先封 2K，出图后由门面 resize
# 回精确画布尺寸）；要放开 4K 时把环境变量 COLLAGE_GEMINI_MAX_TIER 设为 4K 即可。
COLLAGE_GEMINI_MAX_TIER = os.environ.get("COLLAGE_GEMINI_MAX_TIER", "2K").strip()

# ---------- Logo 子进程运行时（调用相邻 chatgpt-image 仓库）----------
# Logo / 启动图生成能力留在相邻的 chatgpt-image 仓库运行，本项目只负责调度与归档。
# 这里的三个路径 + 一个超时仅在「Logo 功能实际被调用」时才由 core/logo_runtime.py 校验，
# 导入本模块或跑其它功能都不触发校验，也不会创建 job 目录（惰性建目录）。
#
# LOGO_WORKFLOW_ROOT   —— chatgpt-image 仓库根目录的绝对路径；默认取本仓库的同级兄弟目录
#                         （<Lanlin_Project>/chatgpt-image）。部署到别处务必用 .env 配绝对路径。
# LOGO_WORKFLOW_PYTHON —— chatgpt-image 独立虚拟环境的 python 可执行文件；默认取该仓库下
#                         .venv/bin/python。两个仓库各自独立 venv、各自模型凭证，不共用。
# LOGO_JOB_DIR         —— 本项目侧存放 Logo 任务运行期文件（request/events/result/产物）的根目录；
#                         默认 <本仓库>/logo_jobs。每个 job_id 映射到其下受控子目录，禁止越权。
# LOGO_BRIDGE_TIMEOUT_SECONDS —— 调用 chatgpt-image 侧 bridge 子进程的整体超时（秒）；Logo+启动图
#                         生成较慢，默认 1800（30 分钟）。可用 .env 覆盖。
LOGO_WORKFLOW_ROOT = Path(
    os.environ.get("LOGO_WORKFLOW_ROOT", str(BASE_DIR.parent / "chatgpt-image"))
)
LOGO_WORKFLOW_PYTHON = Path(
    os.environ.get(
        "LOGO_WORKFLOW_PYTHON", str(LOGO_WORKFLOW_ROOT / ".venv" / "bin" / "python")
    )
)
LOGO_JOB_DIR = Path(os.environ.get("LOGO_JOB_DIR", str(BASE_DIR / "logo_jobs")))
try:
    LOGO_BRIDGE_TIMEOUT_SECONDS = float(
        os.environ.get("LOGO_BRIDGE_TIMEOUT_SECONDS", "1800")
    )
except ValueError:
    LOGO_BRIDGE_TIMEOUT_SECONDS = 1800.0

# ---------- 模特工坊 prompt 润色（Gemini 文本，Vertex）----------
# 模特工坊里「把中文主题润色成英文 prompt 片段」「优化整段默认基底模板」用的文本模型。
# 复用已配置的 GCP/Vertex 客户端（无需额外 key），仅当点「AI 润色」时才调用。
# 默认 gemini-2.5-flash（文本快且省），可用 .env 覆盖。未配 GCP_PROJECT_ID 时润色不可用。
PROMPT_POLISH_MODEL = os.environ.get("PROMPT_POLISH_MODEL", "gemini-2.5-flash").strip()

# ---------- 模特工坊生成并发 ----------
# 单批生成时所有「单张图像生成」任务共享的全局并发上限。Gemini 后端单张一调用，
# 该值决定同一参考图的 3 张变体能并行几张；ChatGPT 后端一次出 3 张，单请求占一个槽。
# 默认 3（≈ 一张参考图的 3 张变体齐发）。调高提速但更易撞配额（429）；设 1 退回串行。
try:
    MODEL_GEN_CONCURRENCY = max(1, int(os.environ.get("MODEL_GEN_CONCURRENCY", "3")))
except ValueError:
    MODEL_GEN_CONCURRENCY = 3

# ---------- 项目内页级生成并发 ----------
# 单个项目内「同时生成几张图（方案×页）」的上限。这是上层并发：多张图同时进到
# 「单张图像生成」步骤时，仍被全局 MODEL_GEN_CONCURRENCY 统一卡住，故总 API 并发
# 不会被放大。默认 4（≈ 一个项目 4 页齐发）；设 1 退回逐张串行。
try:
    PROJECT_PAGE_CONCURRENCY = max(1, int(os.environ.get("PROJECT_PAGE_CONCURRENCY", "4")))
except ValueError:
    PROJECT_PAGE_CONCURRENCY = 4

# ---------- 抠图后端（模特图去背景）----------
# "rembg"（默认）= BiRefNet 真抠图模型，软发丝边、与底色无关，需 pip install rembg[cpu]
#           且首次调用联网下载权重（~170MB，落 ~/.u2net/），之后离线。rembg 未装或
#           抠图异常时自动回退 bfs，不影响出图。可用 MATTING_MODEL 换模型。
# "bfs" = 纯 PIL 洪水填充去白底，零依赖、确定性，但发丝/抗锯齿边缘较硬（rembg 不可用时回退）。
MATTING_BACKEND = os.environ.get("MATTING_BACKEND", "rembg").strip().lower()
# rembg 模型名：birefnet-portrait（专训人像，发丝最优，首选）/ birefnet-general-lite
# （通用更快）/ isnet-general-use（更轻，质量一般）。仅 MATTING_BACKEND=rembg 时生效。
MATTING_MODEL = os.environ.get("MATTING_MODEL", "birefnet-portrait").strip()
# 抠图推理前把图缩到「长边 ≤ 此像素」再喂给 rembg，alpha 拿到后放大回原尺寸贴回。
# 直接决定 onnxruntime/pymatting 大块内存的规模——3.6MP 全图推理会吃 10GB+ 且不释放；
# 缩到 1024 长边量级可把峰值砍掉一个量级。设 0 关闭缩放，原图推理。仅 rembg 后端生效。
MATTING_MAX_SIDE = int(os.environ.get("MATTING_MAX_SIDE", "1024") or 0)
# 抠图推理（rembg/onnxruntime）的 inter/intra op 线程数上限。
# 0 = 不限制（沿用 onnxruntime 默认占满全部核，实测单次抠图 CPU 可达 ~186%）；
# >0 = 把 rembg 推理线程数限到此值，从源头削掉 CPU 尖峰、缓解整机卡顿，代价是
#      单张抠图略慢一两秒。仅 MATTING_BACKEND=rembg 时生效。默认 0 保持现状，
#      由用户按机器调（建议设为物理核数的一半）。
MATTING_NUM_THREADS = int(os.environ.get("MATTING_NUM_THREADS", "0") or 0)
# 抠图推理完成后是否收缩 onnxruntime 的 CPU 内存 arena、把那块内存归还系统。
# onnxruntime 的内存 arena 默认「抓住不还」——单次抠图推理吃下的 ~650MB 大块会锁在
# 高位不回落，在 16GB 这类内存吃紧的机器上会持续顶高 RSS、加剧 swap 抖动。
# 1（默认开）= 每次推理用带 memory.enable_memory_arena_shrinkage=cpu:0 的 RunOptions，
#   推理完即收缩 arena 归还内存（RSS 回落，内存紧张的机器更友好），代价是下次推理要
#   重新向系统要内存、略慢。
# 0 = 维持 onnxruntime 默认（arena 抓住复用，RSS 稳在峰值不回落、抠图略快）。
# 仅 MATTING_BACKEND=rembg 时生效，且当前仅对 BiRefNet 系模型注入收缩（默认模型即 BiRefNet）。
MATTING_ARENA_SHRINK = os.environ.get("MATTING_ARENA_SHRINK", "1").strip().lower() in (
    "1", "true", "yes", "on",
)
# 半图抠图比例：只对「上半（整图高度的这一比例）」去背景，下半原样保留（不透明、原背景在）。
# rembg 是全图语义分割、没有「只抠一块」的开关，故实现为「照常全图抠图，再把下半贴回原始像素」。
# 取值 (0,1)，如 0.5 = 上半抠图、下半保留。0（默认）= 关闭，整张抠图，行为与原来完全一致。
# 仅 MATTING_BACKEND=rembg 时生效（bfs 回退路径不受影响）。
MATTING_TOP_FRAC = float(os.environ.get("MATTING_TOP_FRAC", "0") or 0)

# 是否启用「每页 LLM 智能配色」：采样该页背景真实主色 + mood_tone 配色方向锚，调一次
# 轻量 LLM 产出整套文字配色（标题填充/描边、副标题填充/描边），再经 WCAG 对比度兜底。
# 1（默认开）= 走 resolve_page_palette 智能配色链路（LLM 负责审美、代码守可读性底线）。
# 0（关闭）= resolve_page_palette 直接返回 None，下游回落旧 PALETTE_ACCENTS[pi] + 白描边
#   的查表配色（baseline 行为，零网络、完全确定）。
ENABLE_LLM_TEXT_PALETTE = os.environ.get("ENABLE_LLM_TEXT_PALETTE", "1").strip().lower() in (
    "1", "true", "yes", "on",
)


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, str(default)))
    except ValueError:
        return default


# ---------- 合成模板参数（固定 App 图层 + 右下角模特）----------
HEADLINE_BAND_FRAC = _env_float("HEADLINE_BAND_FRAC", 0.22)
# 手机模板化坐标（统一四张图）
# PHONE_TOP_FRAC = _env_float("PHONE_TOP_FRAC", 0.145)
PHONE_TOP_FRAC = _env_float("PHONE_TOP_FRAC", 0.18)
# PHONE_HEIGHT_FRAC = _env_float("PHONE_HEIGHT_FRAC", 0.835)  # 屏高占比；与边距联动，约 83.5% 时四边更贴边且仍等比
PHONE_HEIGHT_FRAC = _env_float("PHONE_HEIGHT_FRAC", 0.80)  # 屏高占比；与边距联动，约 83.5% 时四边更贴边且仍等比
APP_HEIGHT_FRAC = _env_float("APP_HEIGHT_FRAC", PHONE_HEIGHT_FRAC)  # 兼容旧变量
APP_WIDTH_FRAC = _env_float("APP_WIDTH_FRAC", 0.985)
SCREEN_BOTTOM_MARGIN_FRAC = _env_float("SCREEN_BOTTOM_MARGIN_FRAC", 0.008)
# 初始标题块与画布上/下边缘的最小留白（相对画布高度）。段②贴边对齐时用：
# 标题尽量贴向所选空位带外侧的画布边缘，但保留这段边距，不贴死边。
HEADLINE_EDGE_MARGIN_FRAC = _env_float("HEADLINE_EDGE_MARGIN_FRAC", 0.04)
# 手机壳边框厚度（相对截图宽度；与 core.image_utils 合成一致）
BEZEL_WIDTH_FRAC = _env_float("BEZEL_WIDTH_FRAC", 0.016)
METAL_WIDTH_FRAC = _env_float("METAL_WIDTH_FRAC", 0.018)
MODEL_OVERLAY_HEIGHT_FRAC = _env_float("MODEL_OVERLAY_HEIGHT_FRAC", 0.52)
MODEL_OVERLAY_SCALE = _env_float("MODEL_OVERLAY_SCALE", 1.42)  # 人物更大
# 右下角模特「看参考图现画一张新脸」的生成 temperature。只作用于角落模特生成，
# 不影响主背景/屏内换图的 IMAGE_TEMPERATURE。默认 0.9（比旧写死的 0.75 更高），
# 让不同 App/页/套的模特脸更有差异；调低更收敛、调高更抽卡。仅 Gemini 后端读取
# （ChatGPT Image 的 /images/edits 不支持 temperature，见 openai_image_client）。
CORNER_MODEL_TEMPERATURE = _env_float("CORNER_MODEL_TEMPERATURE", 0.9)
# 右下角模特生成时喂给图像模型的锚点参考图张数：以本页 model_ref 为首，再从同性别池
# 随机补至该张数、互不重复，让 AI 每次看到的脸组合更多样。默认 2（与改造前等价，零漂移）。
CORNER_MODEL_REF_COUNT = int(_env_float("CORNER_MODEL_REF_COUNT", 2))
# 角落模特 ChatGPT 后端的「慢重试」参数。moderation_blocked 是确定性内容失败（重试无意义，
# 立即返回不重试）；网关类错误（HTTP 524 / HTTP 503 auth_unavailable / RemoteProtocolError /
# SSL EOF / 超时 / 连接失败）是瞬时/上游问题，值得隔较长间隔重试。
# CORNER_MODEL_SLOW_RETRY = 慢重试最多轮数（默认 3）；每轮内部仍走秒级快重试。
# CORNER_MODEL_SLOW_RETRY_WAIT = 每轮之间的等待秒数（默认 180）。仅 chatgpt_image 后端生效。
CORNER_MODEL_SLOW_RETRY = int(_env_float("CORNER_MODEL_SLOW_RETRY", 3))
CORNER_MODEL_SLOW_RETRY_WAIT = _env_float("CORNER_MODEL_SLOW_RETRY_WAIT", 180.0)
UI_PERSON_SKIN_THRESHOLD = _env_float("UI_PERSON_SKIN_THRESHOLD", 0.018)
# 原图内人物「占比足够大（约>=1/3 视觉权重）」阈值；低于该值则强制右下角贴模特。
UI_PERSON_DOMINANT_THRESHOLD = _env_float("UI_PERSON_DOMINANT_THRESHOLD", 0.20)
# 屏内换图触发阈值：截图里「最大一张内嵌实景照」占整屏面积比 >= 该值才进 REPLACE 模式。
# 低于该值（无大图，或只有零碎小图/图标）则走右下角贴模特（OVERLAY）。
UI_PHOTO_AREA_THRESHOLD = _env_float("UI_PHOTO_AREA_THRESHOLD", 0.02)
# 屏内换图「计入美女数（配额）」阈值：内嵌照占比达到该值的页做 replace 才消耗 grade.max_personages；
# 落在 [UI_PHOTO_AREA_THRESHOLD, UI_PHOTO_QUOTA_THRESHOLD) 的小图页照样换人，但不占配额（免费换人）。
UI_PHOTO_QUOTA_THRESHOLD = _env_float("UI_PHOTO_QUOTA_THRESHOLD", 0.04)
CANVAS_WIDTH = int(_env_float("CANVAS_WIDTH", 1290))
CANVAS_HEIGHT = int(_env_float("CANVAS_HEIGHT", 2796))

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

    background_only — 纯文字生成背景板（唯一启用的模式）

    background_style（额外传入构图参考图、仅取配色/光感）已停用：背景生成不再读取
    assets/references/panels/ 的参考图，统一走纯文字 prompt。相关分支代码（prompt 的
    style_note、_build_background_contents 附图、orchestrator 的 ref_mode 重试兜底）
    仍保留为惰性骨架，但因这里不再产出 background_style 而永不触发。
    """
    _ = resolve_model(model_id)
    return ["background_only"]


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

    from google.genai import types

    return genai.Client(
        vertexai=True,
        project=GCP_PROJECT_ID,
        location=GCP_LOCATION,
        # HttpOptions.timeout 单位是毫秒（与 httpx 的秒不同）。
        http_options=types.HttpOptions(timeout=int(GEMINI_TIMEOUT * 1000)),
    )
