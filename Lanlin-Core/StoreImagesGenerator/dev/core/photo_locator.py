"""屏内换图新流程：定位 → 生成 → 回填（VLM 定位 + 图像模型生成 + 纯 PIL 回填）。

设计文档：docs/superpowers/specs/2026-06-22-屏内换图重构-定位生成回填-design.md

旧流程把整张截图喂给生成模型重画再 diff 回贴，生成模型做不到「局部原位编辑」，
必然毁版式（卡片消失 / 照片出血 / UI 文字漂移）。本模块把「定位」与「生成」彻底
分开：

  1. locate_largest_embedded_photo —— VLM 读截图，返回「最大内嵌实景照」的归一化
     bbox + label，映射回原图像素坐标 + 占屏比。
  2. replace_photo_in_box —— 图像模型只画「那张照片该有的内容」(贴主题真人，对齐模特
     参考，无任何 UI)，按框纵横比生成；再纯 PIL cover 进框 + 圆角裁切回贴原框，框外
     逐像素 = 原图。生成模型再也碰不到 UI，从根上杜绝版式漂移。

兜底铁律：定位失败 / 未找到 / 占比不足 / 生成失败 —— 一律返回 None，让上层回退
OVERLAY（右下角贴模特），绝不硬换毁版式。
"""
from __future__ import annotations

import io
import logging
import random
import tempfile
import time
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw

from .cache_manager import get_locate_cache, save_locate_cache
from core.ai_providers.fallback import analyze_with_fallback, generate_image_with_fallback
from core.ai_providers.errors import AIClientError, AIGenerationError, ModerationBlocked

logger = logging.getLogger(__name__)

LOCATE_PROMPT = """You are a UI layout analyzer. The image is a mobile app screenshot.

Find the SINGLE LARGEST embedded real-world PHOTOGRAPH shown inside the app UI
(a real photo placed inside a card or media area). It is NOT an icon, NOT a chart
or graph, NOT a text block, NOT the status bar, NOT a solid-color banner/card.

Return whether such a photograph exists; if it does, give its bounding box and a
short label describing what it shows.

box_2d uses integers 0-1000 normalized to image height (y) and width (x), in the
order [ymin, xmin, ymax, xmax]. If there is no such embedded photograph, only set
found=false (omit box_2d)."""

# 194 迁移：VLM 定位改走 core.ai_providers.fallback.analyze_with_fallback（响应已经
# 是 response_schema 约束过的 dict），不再需要自己从原始文本正则抠 JSON。box_2d 不
# 强制 required——found=false 时模型不必给它；found=true 但漏给 box_2d 时
# `_locate_once` 视作「未定位到」（确定性结论，见下方注释）。
_DETECT_SCHEMA = dict(
    type="OBJECT",
    properties=dict(
        found=dict(type="BOOLEAN"),
        box_2d=dict(type="ARRAY", items=dict(type="NUMBER")),
        label=dict(type="STRING"),
    ),
    required=["found"],
)

# 模型支持的纵横比档位（生成图比例对齐到最近档，避免被拉伸）。
_AR_CANDS = {
    "1:1": 1.0, "3:4": 0.75, "4:3": 1.333, "9:16": 0.5625,
    "16:9": 1.777, "2:3": 0.667, "3:2": 1.5,
}


class _TransientLocateError(Exception):
    """VLM 定位的**瞬时/不确定失败**（限流 429、网络异常、无响应、返回不可解析）。

    与「模型确定没有内嵌框」严格区分：后者是可信结论、可落缓存；本类是「这次没探成」，
    交给上层重试，且**绝不落缓存**——否则会把偶发 429 固化成「无框」，正是本次要修的根因。
    """


# 429 退避重试参数：与 vertex_client / model_gen 同源公式，但因定位按页多次调用、
# 且 planner 在并发前串行跑，故把重试次数收敛得更克制，避免整套图规划被拖太久。
_LOCATE_MAX_RETRIES = 3


def _is_rate_limit(err_str: str) -> bool:
    """判断异常文案是否为频率限制（429 / 配额耗尽）。"""
    return (
        "429" in err_str
        or "RESOURCE_EXHAUSTED" in err_str.upper()
        or "quota" in err_str.lower()
    )


def _locate_once(client, raw: bytes, shot_path: str, W: int, H: int) -> dict | None:
    """调一次 VLM 并解析，产出**确定性结论**。

    返回 dict（找到框）或 None（模型确定无框 / 框退化）——两者都是可信结论，可缓存。
    抛 `_TransientLocateError`（供应商调用失败）——不确定，交上层重试、不缓存。
    box_2d 的格式/数值异常同样视作瞬时（模型偶发抽风），重试大概率能拿到正常框。

    194 迁移：改走 core.ai_providers.fallback.analyze_with_fallback（`response_schema`
    约束下模型只能返回合法 JSON，不再需要自己从原始文本正则抠 JSON / 手工
    json.loads）。`client` 形参保留但已弃用——上层 `locate_largest_embedded_photo`/
    调用方（orchestrator/grade_planner）仍在传 Vertex client，传入值被忽略。
    """
    try:
        img = Image.open(io.BytesIO(raw)).convert("RGB")
        obj = analyze_with_fallback(img, LOCATE_PROMPT, _DETECT_SCHEMA, prefer="gemini")
    except AIClientError as e:
        raise _TransientLocateError(f"{type(e).__name__}: {e}") from e

    if not obj.get("found") or "box_2d" not in obj:
        # 模型明确说「没有内嵌实景照」——确定性结论。
        logger.info("VLM 未定位到内嵌实景照")
        return None

    box = obj.get("box_2d")
    if not (isinstance(box, (list, tuple)) and len(box) == 4):
        raise _TransientLocateError(f"box_2d 格式异常: {box!r}")
    try:
        ymin, xmin, ymax, xmax = (float(v) for v in box)
    except (TypeError, ValueError) as e:
        raise _TransientLocateError(f"box_2d 含非数值: {box!r}") from e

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
        # 框退化（近零面积）：模型确实框了但小到无意义——确定性结论，当无框。
        logger.info("VLM 框退化（近零面积），视作未找到")
        return None

    area_frac = ((x1 - x0) * (y1 - y0)) / float(W * H)
    label = str(obj.get("label") or "").strip()
    logger.info(f"VLM 定位: box=({x0},{y0},{x1},{y1}) 占屏={area_frac:.4f} label={label!r}")
    return {"box_px": (x0, y0, x1, y1), "area_frac": area_frac, "label": label}


def locate_largest_embedded_photo(
    client, shot_path: str, use_cache: bool = True
) -> dict | None:
    """VLM 定位截图里「最大内嵌实景照」，带内容级缓存与 429 退避重试。

    返回 {"box_px": (x0, y0, x1, y1), "area_frac": float, "label": str}（box_px 为原图
    像素坐标，area_frac 为框面积 / 整屏面积），或 None。

    None 有两种来历，对调用方语义一致（都当「无框」回退），但对缓存处理不同：
    - **确定无框**（模型说 found=false / 框退化）：可信结论，落缓存。
    - **瞬时失败**（429 / 网络 / 无可解析返回，且重试仍未成）：不落缓存，下次会再探。
      这保证一次偶发限流不会把整套图长期钉死成「无框」而静默降级成角落美女。

    缓存键是截图**内容哈希**：同一张上架图内容不变即命中、跳过 VLM；图一改哈希即变、
    旧缓存自动失效重探。use_cache=False 可强制绕过缓存（测试 / 排障用）。
    """
    if not shot_path or not Path(shot_path).exists():
        return None

    # 先查缓存：命中即返回确定性结论（有框 dict / 无框 None），省掉整趟 VLM 调用。
    if use_cache:
        hit, cached = get_locate_cache(shot_path)
        if hit:
            return cached

    try:
        raw = Path(shot_path).read_bytes()
    except OSError:
        return None
    try:
        with Image.open(shot_path) as im:
            W, H = im.size
    except OSError:
        return None
    if W < 1 or H < 1:
        return None

    # 退避重试：只有 _locate_once 抛 _TransientLocateError 才重试；拿到确定性结论
    # （dict / None）立刻落缓存并返回。重试耗尽仍瞬时失败 → 返回 None 但**不落缓存**。
    for attempt in range(_LOCATE_MAX_RETRIES + 1):
        try:
            loc = _locate_once(client, raw, shot_path, W, H)
        except _TransientLocateError as e:
            err_str = str(e)
            logger.warning(
                f"VLM 定位瞬时失败 (attempt {attempt + 1}/{_LOCATE_MAX_RETRIES + 1}): {err_str}"
            )
            if attempt < _LOCATE_MAX_RETRIES and _is_rate_limit(err_str):
                sleep_time = (2 ** attempt) * 3 + random.uniform(0.1, 1.0)
                logger.info(f"频率限制，等待 {sleep_time:.1f}s 后重试定位...")
                time.sleep(sleep_time)
            continue
        if use_cache:
            save_locate_cache(shot_path, loc)
        return loc

    logger.warning("VLM 定位重试耗尽仍失败，本次视作无框但不落缓存（下次会重探）")
    return None


def _generation_target(box_w: int, box_h: int) -> tuple[int, int]:
    """把照片框放大成保持原比例的合法出图尺寸。

    小框若直接交给生图，能塞进 1024 方图的会被收成 1:1，再拉回原框就会把人压扁。
    放大到自定义像素档后，请求比例跟框一致。
    """
    from core.ai_providers.openai_image import canvas_to_size

    raw = canvas_to_size(max(int(box_w), 1), max(int(box_h), 1))
    width, height = raw.lower().split("x")
    return int(width), int(height)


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
                     scene: str, target_wh: tuple[int, int], max_retries: int = 2) -> bytes | None:
    """图像模型按照片框的比例生成「纯真人照」(贴主题、对齐 IMAGE 1、无任何 UI)。

    成功返回 PNG 字节；未返回图 / 被拦截 / 全部供应商耗尽 → None。

    187 迁移：底层生成改走 core.ai_providers.fallback.generate_image_with_fallback
    （首选 gemini_image，中转站凭据轮换 + 重试都在 provider 层完成；gemini 全站
    失败再退化到 openai_image）。原 `ar`（纵横比字符串）参数改为 `target_wh`
    （调用方已按框像素算好的精确目标尺寸，见 replace_photo_in_box 的
    box_w/box_h）。`client`/`model_id`/`max_retries` 因此变为死参数（保留签名不做
    瘦身，控制改动面）。
    """
    from .prompt_builder import build_replace_prompt

    if not (model_ref and Path(model_ref).exists()):
        logger.warning("框内生成缺少模特参考图，跳过")
        return None

    prompt = build_replace_prompt(page, scene=scene or None)
    try:
        ref_img = Image.open(model_ref).convert("RGB")
    except OSError:
        return None

    request_wh = _generation_target(*target_wh)
    logger.info(f"框内换图生图尺寸: {request_wh[0]}x{request_wh[1]}（框 {target_wh[0]}x{target_wh[1]}）")

    def _once(path: str | None) -> bytes:
        image = ref_img if path == model_ref else Image.open(path).convert("RGB")
        return generate_image_with_fallback(
            prompt, request_wh, ref_images=[image], prefer="openai", fit="cover",
        )[0]

    from core.model_redraw import retry_stock_model

    try:
        return retry_stock_model(model_ref, _once)
    except ModerationBlocked as e:
        logger.warning(f"框内生成被内容安全策略拦截: {e}")
        return None
    except AIGenerationError as e:
        logger.warning(f"框内生成失败（全部供应商/凭据耗尽）: {type(e).__name__}: {e}")
        return None


# ---------------------------------------------------------------------------
# 突破式内嵌人像 · 组件 1：框内「无人纯场景背景」生成 + 回填。
#
# 与 replace_photo_in_box 并列（绝不修改后者），差异只在「生成什么」：
# 这里画的是去人纯场景（人物另画后叠加冲出框顶），回填链路完全复用。
# ---------------------------------------------------------------------------

# scene 为空 / 主题抽象时的通用氛围背景文案（柔和渐变 / 居家暖光 / 绿植氛围）。
GENERIC_SCENE_PROMPT = (
    "a soft, aesthetically pleasing ambient background scene — gentle color gradient, "
    "warm cozy home lighting, tasteful greenery and soft bokeh, clean and modern, "
    "calm and inviting mood"
)


def build_scene_fill_prompt(page: dict, scene: str = "", product: dict | None = None) -> str:
    """构建「框内无人纯场景背景」生成提示词（突破式内嵌人像 · 组件 1）。

    突破模式下框内放的是**无人纯场景**（人物由半身像另画后从框顶冲出），因此这里必须
    强制去人：prompt 明确 "no people / no person / empty scene"。

    - scene：主题实景内容描述（来自 ai_theme + in_screen_scene_of(profile)）；作场景锚点。
    - scene 为空 → 回退固定的通用氛围背景文案 `GENERIC_SCENE_PROMPT`。
    - product 仅为签名对齐/未来扩展保留，当前不参与拼接。

    与 build_replace_prompt 不同：不画人、不对齐模特参考、无性别铁律。
    """
    scene_text = (scene or "").strip() or GENERIC_SCENE_PROMPT
    return f"""Generate ONE realistic ambient background PHOTOGRAPH — NOT a UI, NOT a phone, no app chrome, no status bar, no border, no text, no letters anywhere.

SCENE:
- {scene_text}.
- Absolutely EMPTY of humans: no people, no person, no human figure, no hands, no body parts anywhere in the frame.

LOOK:
- Warm ambient light, real depth of field, true-to-life colors — a clean, tasteful on-location environment shot.

FRAMING:
- Fill the ENTIRE frame edge-to-edge with the photograph. No frame, no margin, no rounded corners, no vignette border.
- Output ONLY the photograph.""".strip()


def _gen_scene_bytes(client, model_id: str, page: dict, scene: str, target_wh: tuple[int, int],
                     product: dict | None = None, max_retries: int = 2) -> bytes | None:
    """图像模型按框目标像素生成「无人纯场景照」(去人、无 UI)。

    与 _gen_photo_bytes 同构（同样改走统一入口），差异仅在 prompt 用
    build_scene_fill_prompt，且**不依赖 model_ref**（无人场景不需要人物参考图）。

    成功返回 PNG 字节；未返回图 / 被拦截 / 全部供应商耗尽 → None。

    187 迁移：底层生成改走 core.ai_providers.fallback.generate_image_with_fallback
    （首选 gemini_image，全站失败退化 openai_image）。原 `ar`（纵横比字符串）参数
    改为 `target_wh`（调用方已按框像素算好的精确目标尺寸）。`client`/`model_id`/
    `max_retries` 因此变为死参数（保留签名不做瘦身，控制改动面）。
    """
    prompt = build_scene_fill_prompt(page, scene=scene, product=product)
    request_wh = _generation_target(*target_wh)
    try:
        return generate_image_with_fallback(
            prompt, request_wh, prefer="openai", fit="cover",
        )[0]
    except ModerationBlocked as e:
        logger.warning(f"框内场景生成被内容安全策略拦截: {e}")
        return None
    except AIGenerationError as e:
        logger.warning(f"框内场景生成失败（全部供应商/凭据耗尽）: {type(e).__name__}: {e}")
        return None


def fill_scene_in_box(client, model_id: str, shot_path: str,
                      box_px: tuple[int, int, int, int], page: dict,
                      scene: str = "", product: dict | None = None) -> str | None:
    """框内生成无人纯场景照 + 纯 PIL cover/圆角回填，框外逐像素 = 原图。

    与 replace_photo_in_box 同构的回填（**不修改后者**），差异只在框内内容为去人场景：
    1) 按 box 纵横比生成「无人纯场景照」(无 UI)。
    2) cover 进框尺寸 → 按框圆角裁切 → paste 回原框；框外保持原图。
    返回回填后的截图本地临时路径，或 None（生成失败 / 读图失败 → 让上层回退）。
    """
    if not (shot_path and Path(shot_path).exists()):
        return None
    x0, y0, x1, y1 = box_px
    box_w, box_h = x1 - x0, y1 - y0
    if box_w < 2 or box_h < 2:
        return None

    ar = _nearest_ar(box_w, box_h)
    logger.info(f"框内场景回填: box={box_px} 尺寸={box_w}x{box_h} AR≈{ar}")

    data = _gen_scene_bytes(client, model_id, page, scene, (box_w, box_h), product=product)
    if not data:
        logger.warning("框内场景生成失败，回退")
        return None

    try:
        base = Image.open(shot_path).convert("RGBA")
        from io import BytesIO
        photo = Image.open(BytesIO(data)).convert("RGBA")
    except OSError as e:
        logger.warning(f"场景回填读图失败: {type(e).__name__}: {e}")
        return None

    patch = _cover_into(photo, box_w, box_h)
    # 圆角半径估值：与 replace_photo_in_box 一致，贴近卡内照片圆角观感。
    radius = max(8, int(min(box_w, box_h) * 0.06))
    mask = Image.new("L", (box_w, box_h), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, box_w - 1, box_h - 1), radius=radius, fill=255,
    )
    base.paste(patch, (x0, y0), mask)

    out = Path(tempfile.gettempdir()) / (
        f"bsi_scenefill_{datetime.now().strftime('%Y%m%d_%H%M%S%f')}.png"
    )
    try:
        base.convert("RGB").save(out)
    except OSError as e:
        logger.warning(f"场景回填落盘失败: {type(e).__name__}: {e}")
        return None
    logger.info(f"框内场景回填完成: {out.name}")
    return str(out)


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

    data = _gen_photo_bytes(client, model_id, model_ref, page, scene, (box_w, box_h))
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
