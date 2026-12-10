"""参考图 LLM 分析：读取可配置的 system prompt，调用统一文本理解入口返回结构化 JSON。"""
from __future__ import annotations

import json
import logging

from PIL import Image

import config
from core.ai_providers.errors import AIGenerationError, ModerationBlocked
from core.ai_providers.fallback import analyze_with_fallback

logger = logging.getLogger(__name__)

_CONFIG_PATH = config.BASE_DIR / "config" / "example_analysis_prompt.json"

# 197 迁移：analyze_with_fallback 强制走 response_mime_type=application/json +
# response_schema 的结构化输出，但本模块的 JSON 输出形状由管理员在
# example_analysis_prompt.json 的 system_prompt 里自由约定（无固定字段，可随时改）
# ——无法收窄成具体 schema，用最宽松的 {"type": "OBJECT"}（不设 properties/required）
# 放行任意 object 形状，交给下游 _apply_analysis_to_config 自行按约定字段读取。
_ANALYZER_SCHEMA = dict(type="OBJECT")

_EMPTY_ANALYSIS_MSG = "分析结果为空"


def analysis_has_content(analysis) -> bool:
    """空 {} / 只有 error 的结果不算成功，必须有可落地的字段。"""
    if not isinstance(analysis, dict):
        return False
    if analysis.get("error") or analysis.get("parse_error"):
        return False
    return _has_nonempty_value(analysis)


def _has_nonempty_value(value) -> bool:
    if isinstance(value, dict):
        return any(_has_nonempty_value(v) for v in value.values())
    if isinstance(value, (list, tuple)):
        return any(_has_nonempty_value(v) for v in value)
    if isinstance(value, str):
        return bool(value.strip())
    return value is not None


def load_analysis_config() -> dict:
    """读取分析配置 JSON；文件不存在时返回最小可用默认。"""
    if _CONFIG_PATH.exists():
        try:
            return json.loads(_CONFIG_PATH.read_text("utf-8"))
        except (json.JSONDecodeError, OSError) as e:
            logger.warning(f"分析配置读取失败，使用默认：{e}")
    return {
        "system_prompt": "分析这张 App Store 商店展示图，以 JSON 格式输出结构化描述。",
        "model": "gpt-5.6-sol",
        "temperature": 0.3,
    }


def save_analysis_config(data: dict) -> None:
    """保存分析配置到磁盘。"""
    _CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    _CONFIG_PATH.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def analyze_reference_image(
    image: Image.Image,
    config_override: dict | None = None,
) -> dict:
    """调用统一文本理解入口分析参考图，返回结构化字典。

    config_override 可覆盖 system_prompt / model。

    197 迁移：不再自己判断/持有 config.get_client()（原实现是全仓库唯一没接入任何
    降级重试、直连 client.models.generate_content 的分析点），改走
    core.ai_providers.fallback.analyze_with_fallback。模板设计台分析默认走
    OpenAI（gpt-5.6-sol），不退化到 Gemini。

    偏离点：
    - `system_instruction` 不再是独立字段（`gemini_text.analyze`/
      `openai_text.analyze` 只接 prompt 字符串 + 可选图），改为把 system_prompt +
      user_prompt 拼成一段 prompt 传入。
    - `temperature` 配置项：统一入口不支持覆盖 temperature，读取后不再传给 AI
      调用（`load_analysis_config`/`save_analysis_config` 仍可读写该字段，不影响
      管理页显示，只是不再影响实际生成）。
    - JSON 解析：原实现手工从自由文本里正则抠 JSON（含 ```json fence 剥离），失败
      时静默降级返回 `{"raw_response": text, "parse_error": True}`；现在
      `response_schema` 强制结构化输出，解析已在 provider 层完成，"返回非合法
      JSON" 变成显式抛 `AIGenerationError`（转 `RuntimeError`）而非静默降级——
      失败更早暴露，调用方（`web/designer.py`）本就用 `except Exception` 兜底
      转错误提示，行为对外一致。
    - 原有裸 `except Exception` 补上区分：`ModerationBlocked`（内容安全拦截）与
      `AIGenerationError`（全站调用失败）分别给出不同的用户提示前缀，取代原来
      "获取 Gemini 客户端失败"/"Gemini 分析调用失败"两句写死 Gemini 的日志。
    """
    cfg = load_analysis_config()
    if config_override:
        cfg.update(config_override)

    system_prompt = cfg.get("system_prompt", "")
    model_name = cfg.get("model", "gpt-5.6-sol")

    user_prompt = "请分析这张商店图并按指定格式输出 JSON。"
    prompt = f"{system_prompt}\n\n{user_prompt}" if system_prompt else user_prompt

    try:
        result = analyze_with_fallback(
            image, prompt, _response_schema(cfg), model=model_name, prefer="openai",
        )
    except ModerationBlocked as e:
        logger.warning(f"参考图分析被内容安全策略拦截：{e}")
        raise RuntimeError(f"AI 分析被内容安全策略拦截：{e}") from e
    except AIGenerationError as e:
        logger.error(f"参考图分析全站调用失败：{e}")
        raise RuntimeError(f"AI 分析暂不可用：{e}") from e

    if not analysis_has_content(result):
        logger.error("参考图分析返回空结果")
        raise RuntimeError(f"{_EMPTY_ANALYSIS_MSG}，请重试")
    return result


def _response_schema(cfg: dict) -> dict:
    """优先用配置里的 output_schema，避免裸 OBJECT 让模型合法地返回 {}。"""
    spec = cfg.get("output_schema")
    if isinstance(spec, dict) and spec:
        return _schema_from_output_spec(spec)
    return _ANALYZER_SCHEMA


def _schema_from_output_spec(spec) -> dict:
    if isinstance(spec, dict) and spec and not _is_type_token(spec):
        props = {key: _schema_from_output_spec(val) for key, val in spec.items()}
        return {"type": "OBJECT", "properties": props, "required": list(props)}
    token = ""
    if isinstance(spec, str):
        token = spec.split("|", 1)[0].strip().lower()
    elif isinstance(spec, dict):
        token = str(spec.get("type") or "").split("|", 1)[0].strip().lower()
    if token == "array":
        return {"type": "ARRAY", "items": {"type": "STRING"}}
    if token == "boolean":
        return {"type": "BOOLEAN"}
    if token in ("number", "integer"):
        return {"type": token.upper()}
    return {"type": "STRING"}


def _is_type_token(spec: dict) -> bool:
    return set(spec) <= {"type", "items", "properties", "required"} and "type" in spec


_PANEL_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "analysis": {
            "type": "OBJECT",
            "properties": {
                "person_present": {"type": "BOOLEAN"},
                "phone_position": {"type": "STRING"},
            },
            "required": ["person_present", "phone_position"],
        },
        "initial_prompt": {"type": "STRING"},
        "bg_prompt": {"type": "STRING"},
        "decor_prompt": {"type": "STRING"},
        "ai_prompt": {"type": "STRING"},
    },
    "required": [
        "analysis", "initial_prompt", "bg_prompt", "decor_prompt", "ai_prompt",
    ],
}

_SPREAD_SCHEMA = {
    "type": "OBJECT",
    "properties": {"panels": {"type": "ARRAY", "items": _PANEL_SCHEMA}},
    "required": ["panels"],
}


def analyze_spread(image: Image.Image, count: int) -> list[dict]:
    """连页只看合并参考图一次，返回与页序对齐的 panels。"""
    if count < 2:
        raise RuntimeError("连页分析至少两页")
    cfg = load_analysis_config()
    system_prompt = str(cfg.get("spread_system_prompt") or "").strip()
    if not system_prompt:
        raise RuntimeError("缺少连页分析提示词")
    model_name = cfg.get("model", "gpt-5.6-sol")
    user_prompt = (
        f"This reference is {count} equal vertical panels, left to right. "
        f"Return exactly {count} panels in that order."
    )
    prompt = f"{system_prompt}\n\n{user_prompt}"
    try:
        result = analyze_with_fallback(
            image, prompt, _SPREAD_SCHEMA, model=model_name, prefer="openai",
        )
    except ModerationBlocked as e:
        raise RuntimeError(f"AI 分析被内容安全策略拦截：{e}") from e
    except AIGenerationError as e:
        raise RuntimeError(f"AI 分析暂不可用：{e}") from e
    panels = result.get("panels") if isinstance(result, dict) else None
    if not isinstance(panels, list) or len(panels) != count:
        raise RuntimeError("连页分析结果的幅数不对")
    if any(not analysis_has_content(panel) for panel in panels):
        raise RuntimeError(f"{_EMPTY_ANALYSIS_MSG}，请重试")
    return panels
