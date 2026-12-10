"""屏内换图新流程：定位 → 生成 → 回填（VLM 定位 + 图像模型生成 + 纯 PIL 回填）。

设计文档：docs/superpowers/specs/2026-06-22-屏内换图重构-定位生成回填-design.md

旧流程把整张截图喂给生成模型重画再 diff 回贴，生成模型做不到「局部原位编辑」，
必然毁版式（卡片消失 / 照片出血 / UI 文字漂移）。本模块把「定位」与「生成」彻底
分开：

  1. locate_largest_embedded_photo —— VLM(gemini-3.5-flash) 读截图，返回「最大内嵌
     实景照」的归一化 bbox + label，映射回原图像素坐标 + 占屏比。
  2. replace_photo_in_box —— 图像模型只画「那张照片该有的内容」(贴主题真人，对齐模特
     参考，无任何 UI)，按框纵横比生成；再纯 PIL cover 进框 + 圆角裁切回贴原框，框外
     逐像素 = 原图。生成模型再也碰不到 UI，从根上杜绝版式漂移。

兜底铁律：定位失败 / 未找到 / 占比不足 / 生成失败 —— 一律返回 None，让上层回退
OVERLAY（右下角贴模特），绝不硬换毁版式。
"""
from __future__ import annotations

import json
import logging
import re
import tempfile
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw
from google.genai import types

import config

logger = logging.getLogger(__name__)

# 定位用文本多模态模型（与 orchestrator._get_ai_theme 同款，项目已验证可用）。
DETECT_MODEL = "gemini-3.5-flash"

LOCATE_PROMPT = """You are a UI layout analyzer. The image is a mobile app screenshot.

Find the SINGLE LARGEST embedded real-world PHOTOGRAPH shown inside the app UI
(a real photo placed inside a card or media area). It is NOT an icon, NOT a chart
or graph, NOT a text block, NOT the status bar, NOT a solid-color banner/card.

Return ONLY a JSON object, no prose:
{"found": true/false, "box_2d": [ymin, xmin, ymax, xmax], "label": "<what it shows>"}

box_2d uses integers 0-1000 normalized to image height (y) and width (x).
If there is no such embedded photograph, return {"found": false}."""

# 模型支持的纵横比档位（生成图比例对齐到最近档，避免被拉伸）。
_AR_CANDS = {
    "1:1": 1.0, "3:4": 0.75, "4:3": 1.333, "9:16": 0.5625,
    "16:9": 1.777, "2:3": 0.667, "3:2": 1.5,
}


def _parse_locate_json(text: str) -> dict | None:
    """从 VLM 文本里抠出第一个 {...} 并 json.loads；失败返回 None。"""
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
    except (json.JSONDecodeError, ValueError):
        return None
    return obj if isinstance(obj, dict) else None


def locate_largest_embedded_photo(client, shot_path: str) -> dict | None:
    """VLM 定位截图里「最大内嵌实景照」。

    返回 {"box_px": (x0, y0, x1, y1), "area_frac": float, "label": str}（box_px 为原图
    像素坐标，area_frac 为框面积 / 整屏面积），或 None（未找到 / 解析失败 / 调用异常）。
    """
    if not shot_path or not Path(shot_path).exists():
        return None
    try:
        raw = Path(shot_path).read_bytes()
    except OSError:
        return None

    try:
        resp = client.models.generate_content(
            model=DETECT_MODEL,
            contents=[
                types.Part.from_bytes(data=raw, mime_type="image/png"),
                LOCATE_PROMPT,
            ],
        )
    except Exception as e:  # noqa: BLE001
        logger.warning(f"VLM 定位调用失败: {type(e).__name__}: {e}")
        return None

    obj = _parse_locate_json(getattr(resp, "text", "") or "")
    if not obj or not obj.get("found") or "box_2d" not in obj:
        logger.info("VLM 未定位到内嵌实景照")
        return None

    box = obj.get("box_2d")
    if not (isinstance(box, (list, tuple)) and len(box) == 4):
        logger.warning(f"VLM 返回的 box_2d 格式异常: {box!r}")
        return None
    try:
        ymin, xmin, ymax, xmax = (float(v) for v in box)
    except (TypeError, ValueError):
        logger.warning(f"VLM 返回的 box_2d 含非数值: {box!r}")
        return None

    try:
        with Image.open(shot_path) as im:
            W, H = im.size
    except OSError:
        return None
    if W < 1 or H < 1:
        return None

    # box_2d 0-1000 归一化 → 原图像素；y 对应高、x 对应宽。夹紧到画面内并保证有序。
    x0 = max(0, min(W, int(xmin / 1000 * W)))
    y0 = max(0, min(H, int(ymin / 1000 * H)))
    x1 = max(0, min(W, int(xmax / 1000 * W)))
    y1 = max(0, min(H, int(ymax / 1000 * H)))
    if x1 < x0:
        x0, x1 = x1, x0
    if y1 < y0:
        y0, y1 = y1, y0
    if x1 - x0 < 2 or y1 - y0 < 2:
        logger.info("VLM 框退化（近零面积），视作未找到")
        return None

    area_frac = ((x1 - x0) * (y1 - y0)) / float(W * H)
    label = str(obj.get("label") or "").strip()
    logger.info(f"VLM 定位: box=({x0},{y0},{x1},{y1}) 占屏={area_frac:.4f} label={label!r}")
    return {"box_px": (x0, y0, x1, y1), "area_frac": area_frac, "label": label}


def _nearest_ar(w: int, h: int) -> str:
    """把框比例对齐到模型支持的最近纵横比档位，避免生成图被拉伸。"""
    if h <= 0:
        return "1:1"
    r = w / h
    return min(_AR_CANDS, key=lambda k: abs(_AR_CANDS[k] - r))


def _cover_into(photo: Image.Image, box_w: int, box_h: int) -> Image.Image:
    """cover：等比放大盖满框、居中裁切，绝不拉伸。"""
    pw, ph = photo.size
    if pw <= 0 or ph <= 0:
        return photo.resize((box_w, box_h), Image.Resampling.LANCZOS)
    scale = max(box_w / pw, box_h / ph)
    nw, nh = max(box_w, round(pw * scale)), max(box_h, round(ph * scale))
    resized = photo.resize((nw, nh), Image.Resampling.LANCZOS)
    left, top = (nw - box_w) // 2, (nh - box_h) // 2
    return resized.crop((left, top, left + box_w, top + box_h))


def _gen_photo_bytes(client, model_id: str, model_ref: str, page: dict,
                     scene: str, ar: str, max_retries: int = 2) -> bytes | None:
    """图像模型按框纵横比生成「纯真人照」(贴主题、对齐 IMAGE 1、无任何 UI)。

    成功返回 PNG 字节；未返回图 / 被拦截 / 异常重试后仍失败 → None。
    """
    import random
    import time

    from .prompt_builder import build_replace_prompt, _loosest_safety_settings
    from .vertex_client import _extract_image, _diagnose_no_image

    if not (model_ref and Path(model_ref).exists()):
        logger.warning("框内生成缺少模特参考图，跳过")
        return None

    prompt = build_replace_prompt(page, scene=scene or None)
    cfg = types.GenerateContentConfig(
        response_modalities=["IMAGE"],
        temperature=config.IMAGE_TEMPERATURE,
        image_config=types.ImageConfig(
            aspect_ratio=ar,
            person_generation=config.resolve_person_generation(model_id),
        ),
        safety_settings=_loosest_safety_settings(),
    )
    try:
        ref = types.Part.from_bytes(
            data=Path(model_ref).read_bytes(), mime_type="image/png",
        )
    except OSError:
        return None

    for attempt in range(max_retries + 1):
        try:
            resp = client.models.generate_content(
                model=model_id, contents=[ref, prompt], config=cfg,
            )
            data = _extract_image(resp)
            if data:
                return data
            diag = _diagnose_no_image(resp)
            logger.warning(f"框内生成未返回图片 (attempt {attempt + 1}/{max_retries + 1}): {diag['error']}")
            if diag["blocked"]:
                return None
        except Exception as e:  # noqa: BLE001
            err = str(e)
            logger.warning(f"框内生成失败 attempt {attempt + 1}/{max_retries + 1}: {type(e).__name__}: {e}")
            if "429" in err or "RESOURCE_EXHAUSTED" in err.upper() or "quota" in err.lower():
                if attempt < max_retries:
                    sleep_time = (2 ** attempt) * 2 + random.uniform(0.1, 1.0)
                    logger.info(f"频率限制，等待 {sleep_time:.1f}s 后重试...")
                    time.sleep(sleep_time)
                    continue
            return None
    return None


def replace_photo_in_box(client, model_id: str, shot_path: str,
                         box_px: tuple[int, int, int, int], model_ref: str,
                         page: dict, scene: str = "") -> str | None:
    """框内生成纯真人照 + 纯 PIL cover/圆角回填，框外逐像素 = 原图。

    1) 按 box 纵横比生成「贴主题真人照」(对齐 model_ref，无 UI)。
    2) cover 进框尺寸 → 按框圆角裁切 → paste 回原框；框外保持原图。
    返回回填后的截图本地临时路径，或 None（生成失败 / 读图失败 → 让上层回退 OVERLAY）。
    """
    if not (shot_path and Path(shot_path).exists()):
        return None
    x0, y0, x1, y1 = box_px
    box_w, box_h = x1 - x0, y1 - y0
    if box_w < 2 or box_h < 2:
        return None

    ar = _nearest_ar(box_w, box_h)
    logger.info(f"框内换图: box={box_px} 尺寸={box_w}x{box_h} AR≈{ar}")

    data = _gen_photo_bytes(client, model_id, model_ref, page, scene, ar)
    if not data:
        logger.warning("框内生成失败，回退 OVERLAY")
        return None

    try:
        base = Image.open(shot_path).convert("RGBA")
        from io import BytesIO
        photo = Image.open(BytesIO(data)).convert("RGBA")
    except OSError as e:
        logger.warning(f"回填读图失败: {type(e).__name__}: {e}")
        return None

    patch = _cover_into(photo, box_w, box_h)
    # 圆角半径估值：贴近卡内照片的圆角观感（src_2 验证 0.06 已够用，后续可做边缘吸附）。
    radius = max(8, int(min(box_w, box_h) * 0.06))
    mask = Image.new("L", (box_w, box_h), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, box_w - 1, box_h - 1), radius=radius, fill=255,
    )
    base.paste(patch, (x0, y0), mask)

    out = Path(tempfile.gettempdir()) / (
        f"bsi_photofill_{datetime.now().strftime('%Y%m%d_%H%M%S%f')}.png"
    )
    try:
        base.convert("RGB").save(out)
    except OSError as e:
        logger.warning(f"回填落盘失败: {type(e).__name__}: {e}")
        return None
    logger.info(f"框内换图回填完成: {out.name}")
    return str(out)
