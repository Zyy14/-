import json
import logging
import tempfile
from datetime import datetime
from pathlib import Path
from google.genai import types
import config
from .prompt_builder import (
    _build_corner_model_prompt,
    _loosest_safety_settings,
    _BLOCKED_REASONS,
)
from core.ai_providers.fallback import generate_image_with_fallback
from core.ai_providers.errors import AIGenerationError, ModerationBlocked

logger = logging.getLogger(__name__)

# 整段提示词被拦截时的原因码 -> 中文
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

# 角落模特一直是方图（aspect_ratio="1:1"），边长沿用历史默认档位：Gemini 侧
# image_size 缺省 1K（约 1024）、OpenAI 侧 config.OPENAI_IMAGE_SIZE 默认
# "1024x1024"（见 core/openai_image_client.py 同一场景）。这里复用同一约定，
# 不引入新的尺寸计算；下游 _paste_corner_model 会按版式再裁剪/缩放，边长本身
# 不敏感。
_CORNER_MODEL_EDGE = 1024


def _ai_generate_corner_model(
    client,
    model_id: str,
    cfg: types.GenerateContentConfig,
    model_refs: list[str],
    product: dict,
    page: dict,
    load_img,
    max_retries: int = 2,
    prompt_override: str | None = None,
    grade_hint: str = "",
) -> str | None:
    """用 AI 生成主题性白底模特图，直接贴入右下角（无需 BFS 抠图）。

    prompt_override 非空时用它替代角落模特 prompt（供突破式半身人像等复用双后端管线）；
    缺省 None 时行为与历史逐字一致（零漂移）。grade_hint 仅在走内建角落 prompt
    （prompt_override 为空）时注入分级尺度约束段，空串（默认）时零漂移。

    187 迁移：底层生成改走 core.ai_providers.fallback.generate_image_with_fallback
    （首选 gemini_image，中转站凭据轮换 + 重试都在 provider 层完成；gemini 全站失败
    再退化到 openai_image）。`client`/`model_id`/`cfg`/`max_retries` 因此变为死参数
    （历史调用方还在传，保留签名不做形参瘦身，以控制本次改动面，下次清理时可删）。
    """
    prompt = prompt_override or _build_corner_model_prompt(product, page, grade_hint=grade_hint)
    logger.info(f"正在调用 AI 生成主题模特图（page {page.get('index', 1)}）...")

    ref_images = []
    for ref_path in model_refs[: max(1, int(config.CORNER_MODEL_REF_COUNT))]:
        if ref_path and Path(ref_path).exists():
            try:
                ref_images.append(load_img(ref_path))
            except Exception:
                pass

    from core.model_redraw import redraw_model_ref

    paths = [p for p in model_refs[: max(1, int(config.CORNER_MODEL_REF_COUNT))] if p]
    data = None
    try:
        for attempt in range(3):
            try:
                data = generate_image_with_fallback(
                    prompt,
                    target_wh=(_CORNER_MODEL_EDGE, _CORNER_MODEL_EDGE),
                    ref_images=ref_images or None,
                    temperature=config.CORNER_MODEL_TEMPERATURE,
                    prefer="openai",
                    fit="cover",
                )[0]
                break
            except ModerationBlocked as e:
                anchor = paths[0] if paths else ""
                if anchor:
                    from core.model_blacklist import record_moderation_hit
                    record_moderation_hit(anchor)
                nxt = redraw_model_ref(anchor, set(paths)) if anchor else None
                if not nxt or attempt >= 2:
                    logger.warning(f"AI 模特生成被内容安全策略拦截: {e}")
                    return None
                logger.info(
                    "内容安全拦截，换模特重新生成：%s -> %s",
                    Path(anchor).name, Path(nxt).name,
                )
                paths = [nxt]
                try:
                    ref_images = [load_img(nxt)]
                except Exception:
                    return None
    except AIGenerationError as e:
        logger.warning(f"AI 模特生成失败（全部供应商/凭据耗尽）: {type(e).__name__}: {e}")
        return None
    if data is None:
        return None

    tmp = Path(tempfile.gettempdir()) / (
        f"bsi_corner_model_{datetime.now().strftime('%Y%m%d_%H%M%S%f')}.png"
    )
    tmp.write_bytes(data)
    logger.info(f"AI 主题模特生成成功: {tmp.name}")
    return str(tmp)


def _extract_image(resp) -> bytes | None:
    """从响应中取出第一段图像字节。"""
    if not resp or not resp.candidates:
        return None
    content = getattr(resp.candidates[0], "content", None)
    parts = getattr(content, "parts", None) or []
    for part in parts:
        inline = getattr(part, "inline_data", None)
        if inline and inline.data:
            return inline.data
    return None


def _enum_name(v) -> str:
    """把枚举/字符串安全地转成名称。"""
    if v is None:
        return ""
    return getattr(v, "name", None) or str(v).rsplit(".", 1)[-1]


def _is_input_image_person_block(diag: dict) -> bool:
    """是否为「输入参考图 + PersonGeneration」类拦截。"""
    reason = (diag.get("reason") or "").upper()
    detail = (diag.get("detail") or "").lower()
    err = (diag.get("error") or "").lower()
    if reason.startswith("PROMPT_") and "IMAGE" in reason:
        return True
    if "persongeneration" in detail or "persongeneration" in err:
        return True
    if "input image" in detail and "blocked" in detail:
        return True
    return False


def _append_generation_log(record: dict) -> None:
    """追加一行 JSON 到 logs/generation.log。"""
    try:
        record = dict(record)
        record.setdefault("ts", datetime.now().isoformat(timespec="seconds"))
        path = config.LOG_DIR / "generation.log"
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError:
        pass


def _diagnose_no_image(resp) -> dict:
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
            return {
                "error": err_text,
                "blocked": True,
                "reason": f"PROMPT_{br}",
                "detail": detail,
            }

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
                base += f"（触发类别：{', '.join(c for c in cats if c)}）"
            fm = getattr(c, "finish_message", None) or ""
            err_text = base
            if fm and fr not in _FINISH_REASON_MSGS:
                err_text += f"：{fm}"
            return {
                "error": err_text,
                "blocked": fr in _BLOCKED_REASONS,
                "reason": fr,
                "detail": fm,
            }

    return {
        "error": "模型未返回图像数据（可能被安全过滤静默拦截，或本次无输出，可重试）",
        "blocked": False,
        "reason": "EMPTY",
        "detail": "",
    }
