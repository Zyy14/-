import json
import logging
import random
import tempfile
import time
from datetime import datetime
from pathlib import Path
from google.genai import types
import config
from .prompt_builder import (
    build_replace_prompt,
    _build_corner_model_prompt,
    _loosest_safety_settings,
    _BLOCKED_REASONS,
)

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


def _ai_replace_in_screenshot(
    client,
    model_id: str,
    cfg: types.GenerateContentConfig,
    shot: str,
    model_ref: str,
    page: dict,
    load_img,
    max_retries: int = 3,
) -> str | None:
    prompt = build_replace_prompt(page)
    for attempt in range(max_retries + 1):
        try:
            resp = client.models.generate_content(
                model=model_id,
                contents=[prompt, load_img(shot), load_img(model_ref)],
                config=cfg,
            )
            data = _extract_image(resp)
            if not data:
                diag = _diagnose_no_image(resp)
                logger.warning(f"replace 模式生成未返回图片: {diag['error']}")
                if diag["blocked"]:
                    return None
                raise RuntimeError(f"No image returned: {diag['error']}")
            tmp = Path(tempfile.gettempdir()) / (
                f"bsi_replace_{datetime.now().strftime('%Y%m%d_%H%M%S%f')}.png"
            )
            tmp.write_bytes(data)
            return str(tmp)
        except Exception as e:
            err_str = str(e)
            logger.warning(f"_ai_replace_in_screenshot 尝试 {attempt + 1}/{max_retries + 1} 失败: {type(e).__name__}: {e}")
            if "429" in err_str or "RESOURCE_EXHAUSTED" in err_str.upper() or "quota" in err_str.lower():
                if attempt < max_retries:
                    sleep_time = (2 ** attempt) * 2 + random.uniform(0.1, 1.0)
                    logger.info(f"命中频率限制/配额不足，等待 {sleep_time:.2f} 秒后重试...")
                    time.sleep(sleep_time)
                    continue
            return None
    return None


def _ai_generate_corner_model(
    client,
    model_id: str,
    cfg: types.GenerateContentConfig,
    model_refs: list[str],
    product: dict,
    page: dict,
    load_img,
    max_retries: int = 2,
) -> str | None:
    """用 AI 生成主题性白底模特图，直接贴入右下角（无需 BFS 抠图）。"""
    prompt = _build_corner_model_prompt(product, page)
    logger.info(f"正在调用 AI 生成主题模特图（page {page.get('index', 1)}）...")

    contents: list = [prompt]
    for ref_path in model_refs[:2]:
        if ref_path and Path(ref_path).exists():
            try:
                contents.append(load_img(ref_path))
            except Exception:
                pass

    portrait_cfg = types.GenerateContentConfig(
        response_modalities=["IMAGE"],
        temperature=0.75,
        image_config=types.ImageConfig(
            aspect_ratio="1:1",
            person_generation=(
                cfg.image_config.person_generation
                if cfg.image_config else "ALLOW_ADULT"
            ),
        ),
        safety_settings=_loosest_safety_settings(),
    )

    for attempt in range(max_retries + 1):
        try:
            resp = client.models.generate_content(
                model=model_id,
                contents=contents,
                config=portrait_cfg,
            )
            data = _extract_image(resp)
            if not data:
                diag = _diagnose_no_image(resp)
                logger.warning(f"AI 模特生成未返回图片 (attempt {attempt + 1}): {diag['error']}")
                if diag["blocked"]:
                    return None
                continue

            tmp = Path(tempfile.gettempdir()) / (
                f"bsi_corner_model_{datetime.now().strftime('%Y%m%d_%H%M%S%f')}.png"
            )
            tmp.write_bytes(data)
            logger.info(f"AI 主题模特生成成功: {tmp.name}")
            return str(tmp)

        except Exception as e:
            err_str = str(e)
            logger.warning(f"AI 模特生成失败 attempt {attempt + 1}/{max_retries + 1}: {type(e).__name__}: {e}")
            if "429" in err_str or "RESOURCE_EXHAUSTED" in err_str.upper() or "quota" in err_str.lower():
                sleep_time = (2 ** attempt) * 3 + random.uniform(0.1, 1.0)
                logger.info(f"频率限制，等待 {sleep_time:.1f}s 后重试...")
                time.sleep(sleep_time)
    return None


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
