"""模板设计台图片生成：多图 + Prompt → AI 出图 → AI 标题 → 合成。"""
from __future__ import annotations

import base64
import io
import logging
import random
import re

from PIL import Image

from core.ai_providers.errors import AIClientError
from core.ai_providers.fallback import analyze_with_fallback, generate_image_with_fallback

from .gen_mark import mark_image_gen

logger = logging.getLogger(__name__)

# 出图文案的最后两条。产品文档和参考图常带中文和原人物，写在前面会被模型画进图里。
# 人物规则把主要人物和小图分开：模特脸、衣服动作和全身比例只给主要人物。
NO_CHINESE_IMAGE_RULE = (
    "Do not generate any Chinese characters. Do not copy Chinese text from the "
    "reference image or the product document. Any text you paint must be English."
)
NO_REFERENCE_FACE_COPY_RULE = (
    "Do not copy the faces, bodies, or clothing of the people in the reference image."
)
# 小图各自画新脸。纯背景不能附后两段，否则「不要画人」会和「画一张新脸」打架。
SMALL_PORTRAIT_RULE = (
    "The attached model face applies only to the page's main person. "
    "Restyle that main person's outfit, props, and activity to the product theme. "
    "Full-body proportion rules apply only to this main person.\n"
    "Small portraits, circular headshots, thumbnails, and photo cards each get a newly drawn face. "
    "Do not reuse a reference face, and do not repeat the attached model face across those small images. "
    "Keep each small image's frame and crop from the reference. "
    "A face-filling crop stays a face: the face occupies most of the frame, with only a narrow sliver of shoulders. "
    "Do not place a torso, a full outfit, or a held object inside it."
)
NO_REFERENCE_PERSON_RULE = f"{NO_REFERENCE_FACE_COPY_RULE}\n{SMALL_PORTRAIT_RULE}"
IMAGE_CLOSING_RULES = f"{NO_CHINESE_IMAGE_RULE}\n{NO_REFERENCE_PERSON_RULE}"
SMALL_IMAGE_OUTFIT_EXCLUSION = (
    "This outfit, these props, and this activity do not enter small portraits, "
    "circular headshots, thumbnails, or photo cards."
)

# 全身比例只约束页面上的主要人物。圆头像、缩略图、小照片卡不走这条，避免脸部特写被画成小头加大身。
BODY_PROPORTION_RULE = (
    "Full-body proportion rules apply only to the page's main person. "
    "If that main person is shown full-body, keep natural adult body proportions. "
    "Do not squash, shorten, or compress the height to fit a frame, oval, circle, or card. "
    "The head, torso, and legs keep a realistic length ratio, and the figure is scaled uniformly. "
    "This overrides any instruction to squeeze the main person into a shape. "
    "A half-body or head-to-waist crop of the main person stays that crop; do not stretch it into a full body. "
    "Do not apply this proportion rule to small portraits, circular headshots, thumbnails, or photo cards."
)


def male_presentation_rule(genders: list[str]) -> str:
    """男模特不要照女模特的衣服和姿势来画。名单里没有男性时返回空串。"""
    males = [gender for gender in genders if gender == "male"]
    if not males:
        return ""
    override = (
        "Do not feminize a man. Do not give him makeup, long styled feminine hair, a dress, "
        "a skirt, a cropped feminine top, or a woman's body shape. "
        "Keep the action and placement the layout asks for, but the body, face, and clothes must read as a man. "
        "If the outfit sentence is styled for a woman, wear a masculine equivalent of those clothes. "
        "Masculine presentation overrides a feminine outfit description."
    )
    if len(genders) == 1:
        return "The attached model is a man. Keep a male body shape and masculine clothing. " + override
    if len(males) == len(genders):
        lead = "Every attached model is a man. Keep a male body shape and masculine clothing. "
    else:
        lead = (
            "Each man among the attached models keeps a male body shape and masculine clothing. "
            "Women among the models are not affected by this rule. "
        )
    return lead + override


def person_system_rules(genders: list[str] | None = None) -> str:
    """整图和中间图共用。身材比例只约束主要人物；男性气质只在有男模特时附上。"""
    lines = [BODY_PROPORTION_RULE]
    male = male_presentation_rule(list(genders or []))
    if male:
        lines.append(male)
    return "\n".join(lines)


# App Store 竖版截图标准尺寸；build_generation_prompt 的 prompt 文案里也这么告诉模型。
_TARGET_WH = (1290, 2796)


# ────────────────────────────────────────────────────────
# 背景具体化：抽象背景骨架 + 产品信息（+ 品牌色）→ 具体化的背景+装饰 Prompt
#
# 这次改造去掉了「整段版式骨架都过 LLM 重写」的旧路（原 materialize_template，
# main_prompt 字段）——模特/截图现在是 build_generation_prompt 里的「直接换素材」
# 定向编辑，不需要 AI 先把整段骨架文字重新构思一遍。只有背景+装饰这一小段仍需要
# 按产品信息具体化（把「decorative icons」这类占位词换成与本产品域相关的具体内容）。
# ────────────────────────────────────────────────────────

_BACKGROUND_MATERIALIZE_INSTRUCTION = """\
You are a creative director writing a concrete background + decoration description for an \
App Store screenshot, based on an abstract background skeleton and this app's product info.

## Background skeleton (abstract, structural only)
{skeleton}

## Product information
{product_doc}

## Your task
Rewrite the background skeleton above into a **concrete, vivid background + decoration \
description** for THIS specific product. Follow these rules strictly:

1. **Keep only abstract structure**: full-bleed versus a framed opening, gradient direction, \
   and where the open areas are. Do NOT keep the skeleton's literal setting, objects, or \
   palette. The visible scene must belong to THIS product, not the original picture.
2. **Replace every abstract/generic decorative element with product-specific content** \
   (e.g. "decorative icons" → name 5–8 specific icons relevant to THIS app's domain).
3. **Adapt the color mood** to fit the product's domain, unless brand colors are given below \
   (health→green/blue, finance→dark blue/gold, etc.).
4. **Output ONLY a JSON object** with a key "bg_prompt" holding the rewritten background \
   description in English (no explanation, no markdown headers).
5. **Never mention the reference app** or any content from the original reference image.

If the product information is vague, make reasonable creative choices that fit the app's domain.
"""

_BACKGROUND_MATERIALIZE_SCHEMA = dict(
    type="OBJECT",
    properties=dict(bg_prompt=dict(type="STRING")),
    required=["bg_prompt"],
)


def materialize_background_prompt(
    bg_prompt_skeleton: str,
    product_doc: str,
    theme_colors: dict | None = None,
) -> str:
    """把背景骨架 + 产品信息（+ 可选品牌色）改写成具体的背景+装饰 Prompt。

    只处理背景这一段——版式骨架（模特/截图分别在哪）不再整体过 LLM 重写，因为
    模特/截图现在是「直接换素材」，不需要 AI 重新构思这部分文字（见
    build_generation_prompt 的「定向编辑」框架）。

    theme_colors：extract_theme_colors() 的产物（任务级只算一次），非空时优先于
    产品文档/参考图暗示的颜色，作为背景配色的强约束。

    product_doc 为空/空白直接短路返回原始骨架，不调 AI；AI 调用失败/返回空 →
    降级返回原始骨架，不阻塞生成。
    """
    skeleton = (bg_prompt_skeleton or "").strip()
    doc = (product_doc or "").strip()
    if not doc:
        return skeleton

    instruction = _BACKGROUND_MATERIALIZE_INSTRUCTION.format(
        skeleton=skeleton or "(no background skeleton provided; invent one that fits a "
                              "generic App Store background)",
        product_doc=doc,
    )

    color_bits = []
    if theme_colors:
        if theme_colors.get("primary_color"):
            color_bits.append(f"primary brand color {theme_colors['primary_color']}")
        if theme_colors.get("accent_color"):
            color_bits.append(f"accent color {theme_colors['accent_color']}")
    if color_bits:
        instruction += (
            "\n\nUse this app's real brand colors instead of any color mentioned in the "
            f"background skeleton above: {', '.join(color_bits)}."
        )

    try:
        data = analyze_with_fallback(
            None, instruction, _BACKGROUND_MATERIALIZE_SCHEMA, prefer="gemini",
        )
    except AIClientError as exc:
        logger.warning(f"背景具体化失败（降级使用原始骨架）：{type(exc).__name__}: {exc}")
        return skeleton

    text = str((data or {}).get("bg_prompt") or "").strip()
    if not text:
        logger.warning("背景具体化返回空文本，降级使用原始骨架")
        return skeleton
    return text


_MODEL_THEME_SCHEMA = dict(
    type="OBJECT",
    properties=dict(theme=dict(type="STRING")),
    required=["theme"],
)

_MODEL_THEME_INSTRUCTION = """\
Describe only the clothes on a young woman modeling for this app, in ONE short English sentence.
Name the outfit and a simple pose. Do not mention a room, wardrobe, closet, furniture, shop, or any place she is standing in.
At most one small thing already in her hands. No smartphones, no screens, no Chinese characters.

Product information:
{product_doc}
"""


def resolve_model_theme(product_doc: str) -> str:
    """从产品文档得到女模特的主题造型（英文），整套任务只算一次。

    有产品文档就问一次模型，由它写穿着、动作和道具。
    失败、返回中文或文档为空时返回空串，调用方用通用生活化造型兜底。
    """
    doc = (product_doc or "").strip()
    if not doc:
        return ""
    try:
        data = analyze_with_fallback(
            None,
            _MODEL_THEME_INSTRUCTION.format(product_doc=doc),
            _MODEL_THEME_SCHEMA,
            prefer="gemini",
        )
    except AIClientError as exc:
        logger.warning(f"模特主题解析失败（降级通用造型）：{type(exc).__name__}: {exc}")
        return ""
    text = str((data or {}).get("theme") or "").strip()
    if _slogan_has_cjk(text):
        return ""
    return text


_THEME_COLOR_SCHEMA = dict(
    type="OBJECT",
    properties=dict(
        primary_color=dict(type="STRING"),
        accent_color=dict(type="STRING"),
    ),
    required=["primary_color", "accent_color"],
)

_THEME_COLOR_INSTRUCTION = (
    "Look at this App screenshot and identify this app's brand color palette. "
    "Output two hex colors:\n"
    "  primary_color: the dominant brand color that best represents this app's visual "
    "identity (not the screen's plain white/gray background unless that IS the brand color)\n"
    "  accent_color: a secondary/accent color used for buttons, highlights or key UI elements\n"
    "Output only these two hex color fields, each formatted like \"#RRGGBB\"."
)


def extract_theme_colors(screenshot: Image.Image) -> dict:
    """任务级只调一次：从真实 App 截图判断品牌主色/强调色，替代「背景继承参考图色系」。

    返回 {"primary_color": "#RRGGBB", "accent_color": "#RRGGBB"}（缺字段则省略）。
    失败（AI 挂 / 返回空）→ 返回空 dict，调用方据此不覆盖背景配色，走
    materialize_background_prompt 的原有兜底行为，不阻塞生成。
    """
    try:
        data = analyze_with_fallback(
            screenshot, _THEME_COLOR_INSTRUCTION, _THEME_COLOR_SCHEMA, prefer="gemini",
        )
    except AIClientError as exc:
        logger.warning(f"主题色提取失败（降级不覆盖背景配色）：{type(exc).__name__}: {exc}")
        return {}
    if not isinstance(data, dict):
        return {}
    result = {}
    primary = str(data.get("primary_color") or "").strip()
    accent = str(data.get("accent_color") or "").strip()
    if primary:
        result["primary_color"] = primary
    if accent:
        result["accent_color"] = accent
    return result


_SLOGAN_INSTRUCTION = """\
You are a marketing copywriter writing ONE punchy headline for an App Store screenshot, \
based on this page's visual layout skeleton and the app's product info.

## Page visual layout (structural skeleton — what this page's composition emphasizes)
{skeleton}

## Product information
{product_doc}

## Your task
Write ONE short, punchy headline (a few words to a short phrase — like a real App Store \
screenshot headline, NOT a full sentence) that fits what this page's layout is showcasing \
and matches the product's positioning.
If a shorter second line would help, put that second line in "subtitle". If the headline \
stands alone, set "subtitle" to an empty string. Never write the words "no subtitle".

The headline and subtitle MUST be in English only. If the product information is in Chinese or any \
other language, translate the idea into natural English. Do not output Chinese characters, \
even for the product name — describe or translate it instead.

Output ONLY a JSON object with keys "slogan" and "subtitle".
"""

_SLOGAN_SCHEMA = dict(
    type="OBJECT",
    properties=dict(
        slogan=dict(type="STRING"),
        subtitle=dict(type="STRING"),
    ),
    required=["slogan"],
)


_CJK_RE = re.compile(r"[\u4e00-\u9fff]")


def _slogan_has_cjk(text: str) -> bool:
    return bool(_CJK_RE.search(text or ""))


def _ask_slogan(instruction: str, *, single_line: bool = False) -> str:
    try:
        data = analyze_with_fallback(None, instruction, _SLOGAN_SCHEMA, prefer="gemini")
    except AIClientError as exc:
        logger.warning(f"AI 生成 slogan 失败：{type(exc).__name__}: {exc}")
        return ""
    slogan = str((data or {}).get("slogan") or "").strip()
    subtitle = str((data or {}).get("subtitle") or "").strip()
    if not slogan:
        return ""
    if subtitle and not single_line:
        return f"{slogan}\n{subtitle}"
    return slogan


def generate_slogan(
    page_prompt: str,
    product_doc: str,
    *,
    avoid: list | None = None,
    single_line: bool = False,
) -> str:
    """依据这页的版式骨架 + 产品文档，AI 现场写一句英文标题文案（slogan_mode="ai"）。

    标题必须是英文：产品文档是中文时也要翻成英文。模型若仍返回中文，会再要一次；
    第二次还含中文则返回空串，交给调用方按「本页不合成标题」处理，不把中文标题发出去。

    product_doc 为空/空白直接返回空串——没有产品信息，AI 编不出贴合的文案。
    AI 调用失败/返回空同样返回空串，不阻塞整页生成。

    single_line 为真时不要副标题。avoid 里的句子不能再写一遍。
    不传这两个参数时，返回与原来相同，副标题仍会接在换行后面。
    """
    doc = (product_doc or "").strip()
    if not doc:
        return ""

    instruction = _SLOGAN_INSTRUCTION.format(
        skeleton=(page_prompt or "").strip() or "(no layout skeleton provided)",
        product_doc=doc,
    )
    if single_line:
        instruction += (
            "\n\nWrite only one headline. Set \"subtitle\" to an empty string."
        )
    used = [str(item).strip() for item in (avoid or []) if str(item).strip()]
    if used:
        listed = "\n".join(f"- {item}" for item in used)
        instruction += (
            "\n\nDo not repeat these headlines already used on this page:\n"
            f"{listed}"
        )
    text = _ask_slogan(instruction, single_line=single_line)
    if text and _slogan_has_cjk(text):
        logger.warning("AI 生成 slogan 含中文，要求重写成英文")
        text = _ask_slogan(
            instruction + "\n\nYour previous headline contained Chinese. "
            "Rewrite it in English only. Do not use any Chinese characters.",
            single_line=single_line,
        )
    if not text:
        logger.warning("AI 生成 slogan 返回空文本")
        return ""
    if _slogan_has_cjk(text):
        logger.warning("AI 生成 slogan 重写后仍含中文，本页不使用该标题")
        return ""
    return text


_TITLE_COPY_INSTRUCTION = """\
You are writing the on-image title copy for an App Store screenshot of MY app.
Look at the reference image's readable text hierarchy, then write replacement copy
from the product information. The picture will be regenerated for MY app; you are
only deciding the words.

## Product information
{product_doc}

## Your task
List the reference image's promotional text blocks. Ignore tiny text inside a phone UI.
For each block, write new English copy for MY app.

Roles:
- "eyebrow": a small line above the main headline. Include only if the reference has one.
- "name": a short brand or product name lockup (icon + name). Use MY app's product name
  in Latin letters. Omit this block if the product information has no Latin product name,
  or if the reference has no name lockup.
- "headline": the largest headline. If it is stacked in several short lines, put those
  lines in "text" separated by newline characters, with a similar word count per line.
  If there is a second headline of similar visual size, add a second "headline" block.
  Do not add a third.

Do not copy the reference image's original words.
Every "text" value must be English only. Do not output Chinese characters.

Output ONLY a JSON object with a key "blocks": a list of objects with "role" and "text".
"""

_TITLE_COPY_SCHEMA = dict(
    type="OBJECT",
    properties=dict(
        blocks=dict(
            type="ARRAY",
            items=dict(
                type="OBJECT",
                properties=dict(
                    role=dict(type="STRING"),
                    text=dict(type="STRING"),
                ),
                required=["role", "text"],
            ),
        ),
    ),
    required=["blocks"],
)

_TITLE_ROLE_LIMITS = {"eyebrow": 1, "name": 1, "headline": 2}
_TITLE_ROLE_LABELS = {"eyebrow": "眉题", "name": "名称"}


def _normalize_title_blocks(raw) -> list[dict]:
    """只留眉题、名称、主标题，并限制块数。没有主标题则整组作废。"""
    if not isinstance(raw, list):
        return []
    counts = {role: 0 for role in _TITLE_ROLE_LIMITS}
    out: list[dict] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        role = str(item.get("role") or "").strip().lower()
        text = str(item.get("text") or "").strip()
        if role not in _TITLE_ROLE_LIMITS or not text:
            continue
        if counts[role] >= _TITLE_ROLE_LIMITS[role]:
            continue
        counts[role] += 1
        out.append({"role": role, "text": text})
    if not any(block["role"] == "headline" for block in out):
        return []
    return out


def _blocks_have_cjk(blocks: list[dict]) -> bool:
    return any(_slogan_has_cjk(block.get("text") or "") for block in blocks)


def _drop_cjk_blocks(blocks: list[dict]) -> list[dict]:
    kept = [block for block in blocks if not _slogan_has_cjk(block.get("text") or "")]
    if not any(block["role"] == "headline" for block in kept):
        return []
    return kept


def _ask_title_copy(reference_image: Image.Image, instruction: str) -> list[dict]:
    try:
        data = analyze_with_fallback(
            reference_image, instruction, _TITLE_COPY_SCHEMA, prefer="gemini",
        )
    except AIClientError as exc:
        logger.warning(f"AI 生成标题组失败：{type(exc).__name__}: {exc}")
        return []
    return _normalize_title_blocks((data or {}).get("blocks"))


def generate_title_copy(reference_image: Image.Image, product_doc: str) -> list[dict]:
    """AI 直出用：看参考图的文字层级，按产品文档写成一组英文文案。

    返回 [{"role": "eyebrow"|"name"|"headline", "text": "..."}, ...]。
    没有产品文档、没有主标题、调用失败，或主标题仍含中文时返回空列表。
    名称等非主标题块若重写后仍含中文，只丢掉那一块。
    """
    doc = (product_doc or "").strip()
    if not doc or reference_image is None:
        return []

    instruction = _TITLE_COPY_INSTRUCTION.format(product_doc=doc)
    blocks = _ask_title_copy(reference_image, instruction)
    if blocks and _blocks_have_cjk(blocks):
        logger.warning("AI 生成标题组含中文，要求重写成英文")
        blocks = _ask_title_copy(
            reference_image,
            instruction + "\n\nYour previous copy contained Chinese. "
            "Rewrite every block in English only. Do not use any Chinese characters.",
        )
        blocks = _drop_cjk_blocks(blocks)
    if not blocks:
        logger.warning("AI 生成标题组为空或没有可用主标题")
    return blocks


def format_title_copy(blocks: list[dict] | None) -> str:
    """把标题组收成结果说明用的一句中文，多行主标题用「 / 」隔开。"""
    headlines = 0
    parts: list[str] = []
    for block in blocks or []:
        role = block.get("role")
        text = str(block.get("text") or "").strip()
        if not text:
            continue
        if role == "headline":
            headlines += 1
            label = "主标题" if headlines == 1 else "次标题"
        else:
            label = _TITLE_ROLE_LABELS.get(role or "")
            if not label:
                continue
        shown = " / ".join(line.strip() for line in text.splitlines() if line.strip())
        parts.append(f"{label}「{shown}」")
    return "；".join(parts)


def _render_title_blocks(blocks: list[dict]) -> str:
    lines: list[str] = []
    for block in blocks:
        role = block.get("role")
        text = str(block.get("text") or "").strip()
        if not text:
            continue
        if role == "eyebrow":
            lines.append(f"Eyebrow: {text}")
        elif role == "name":
            lines.append(f"Name: {text}")
        elif role == "headline":
            if "\n" in text:
                lines.append("Headline:\n" + text)
            else:
                lines.append(f"Headline: {text}")
    return "\n".join(lines)


def pick_random_title_style() -> str | None:
    """从艺术字风格库随机挑一个 id。

    供 task_worker 在任务级只调一次，避免「多页各自 random」导致同一套内标题
    风格不统一；风格库不可用时返回 None（由调用方保持原 "random" 值不变）。
    """
    try:
        from core import title_gen
        ids = title_gen.valid_style_ids()
        return random.choice(ids) if ids else None
    except Exception as exc:
        logger.warning(f"任务级随机标题风格选取失败：{type(exc).__name__}: {exc}")
        return None


def _image_to_base64(image: Image.Image, fmt: str = "PNG") -> str:
    """将 PIL Image 编码为 base64 字符串。"""
    buf = io.BytesIO()
    image.save(buf, format=fmt)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def build_generation_prompt(
    page_prompt: str,
    bg_prompt: str = "",
    has_model: bool = False,
    has_screenshot: bool = True,
    screenshot_provided: bool = True,
    product_doc: str = "",
    slogan: str = "",
    title_mode: str = "separate",
    title_blocks: list[dict] | None = None,
    model_theme: str = "",
    model_gender: str = "female",
    layout_lock: str = "",
    ai_prompt: str = "",
    model_genders: list[str] | None = None,
    screenshot_count: int = 1,
) -> str:
    """组装最终发送给 AI 的完整 Prompt：参考图只提供摆位，背景必须重画。

    核心设计：reference.png 用来对齐设备、人物和标题区的位置与大致比例。
    背景、场景、配色和装饰不沿用参考图像素，改按已经具体化过的 bg_prompt 重画。
      - **模特**（has_model）：只替换页面上的主要人物。衣服和动作按产品造型，
        不要求这个主要人物的姿势、裁切、尺寸严格复刻参考图。小图各自画新脸，
        不贴这张模特脸，也不套这套造型。
      - **App 截图**（has_screenshot）：必须换成 screenshot.png（硬要求）。
      - **背景+装饰**：换成 bg_prompt 描述的内容（通常已经是
        materialize_background_prompt 按产品主题具体化过的文案）。

    page_prompt 是从参考图提取的版式骨架。参考图本身已经附在输入里，默认不再把这段
    骨架原文贴进出图 Prompt——分析稿里常带着参考图的原色、原标题和「请创作一张图」，
    会和定向编辑打架。背景方向用已经具体化过的 bg_prompt。

    layout_lock 非空时，把这段前景结构原样写进出图 Prompt：纸张、贴纸、夹子这类
    物件和摆位必须留下，只按背景方向改配色和质感。手机数量也以这段为准：参考图里
    多出来、这段没有要求的手机框不要再画。调用方应传入已经去掉参考图原色、
    原标题的短结构，而不是整段分析稿。

    has_screenshot: 参考图布局中是否包含手机/截图展示。
      - True → 截图必须替换进设备框
      - False → 截图仅作为 App 内容参考，AI 自行创作主视觉
    screenshot_provided: 本次调用是否实际附带了 screenshot 图片。
      当 has_screenshot=False 且设计师未上传截图时，允许该值为 False，
      此时不再在输入图片列表中提及 screenshot.png。
    product_doc 是系统步骤：非空时原样附在出图文案末尾，整图 Prompt 有字时也附。
    空文档不附。背景具体化、模特造型和标题文案仍各自使用文档，不代替这一段。
    title_mode: 标题模式。
      - "separate" → 图片不含标题文字，后续由 AI 艺术字单独生成并合成
      - "ai_integrated" → 把标题画进图里。有文案就按文案替换参考图标题；
        没有文案时，让模型按产品文档在原标题位置写新标题，不要保留参考图原文。
        直出不会事后贴字，所以这种模式不写「稍后合成」。
    title_blocks: AI 直出且文案来源是 AI 时的一组标题（眉题 / 名称 / 主标题）。
      非空时忽略 slogan。单独合成模式不使用这组文案。
    model_theme: 模特的主题造型（英文）。整套任务只解析一次，有模特的页共用。
    model_gender: 画面外模特的性别，"female" 或 "male"。屏内换人不看这个参数。
    model_genders: 多名画面外模特的性别，按附件顺序。None 时仍由 has_model 和
    model_gender 决定。空名单不写模特段；只有一名时仍称 model.png；两名及以上按
    model-1.png 起编号，并按性别对应参考图里已有的主要人物。
    ai_prompt: 整图专用。非空时，出图只按这段确认哪些保持不变、哪些必须变化，
    不再把 bg_prompt 或 layout_lock 送进整图。
    """
    if model_genders is None:
        genders = [model_gender if model_gender in ("female", "male") else "female"] if has_model else []
    else:
        genders = [item if item in ("female", "male") else "female" for item in model_genders]
    try:
        shot_count = int(screenshot_count)
    except (TypeError, ValueError):
        shot_count = 1
    if shot_count < 1:
        shot_count = 1
    multi_shots = bool(screenshot_provided and has_screenshot and shot_count >= 2)
    parts: list[str] = []
    locked = (layout_lock or "").strip()
    edit_brief = (ai_prompt or "").strip()
    if edit_brief:
        locked = ""

    if edit_brief:
        reference_role = (
            "1. **reference.png** — The image to edit. Follow \"What stays and what changes\" "
            "below for which geometry stays and which surfaces change. "
            "Do not invent a new layout.\n"
        )
    elif locked:
        reference_role = (
            "1. **reference.png** — Layout reference only. Use it for where the person "
            "and title areas sit, and their rough scale. Device count and placement follow "
            "\"Foreground structure to keep\" below, not every phone visible in this image. "
            "Do NOT copy reference.png's background. "
            "Paint a new background, scenery, palette, and decorations from the direction below.\n"
        )
    else:
        reference_role = (
            "1. **reference.png** — Layout reference only. Use it for where the device, person, "
            "and title areas sit, and their rough scale. Do NOT copy reference.png's background. "
            "Paint a new background, scenery, palette, and decorations from the direction below.\n"
        )
    parts.append(
        "You are editing reference.png into MY app's App Store screenshot (1290×2796).\n\n"
        "## Input images (in order)\n"
        f"{reference_role}"
    )

    img_idx = 2
    if screenshot_provided and multi_shots:
        for offset in range(1, shot_count + 1):
            parts.append(
                f"{img_idx}. **screenshot-{offset}.png** — A screenshot of MY app. "
                f"Fill device number {offset} from the left in reference.png with this image. "
                "Keep that device's frame, tilt, position and size. "
                "Do NOT creatively redraw, stretch, or restyle the app UI.\n"
            )
            img_idx += 1
    elif screenshot_provided:
        if has_screenshot:
            if locked:
                parts.append(
                    f"{img_idx}. **screenshot.png** — The actual screenshot of MY app. "
                    "Fill only the device screens required by \"Foreground structure to keep\" "
                    "with screenshot.png. Keep the tilt, position and size of those devices. "
                    "If reference.png shows extra phones or cropped secondary devices that "
                    "this structure omits, do not draw them. "
                    "Do NOT creatively redraw, stretch, or restyle the app UI.\n"
                )
            else:
                parts.append(
                    f"{img_idx}. **screenshot.png** — The actual screenshot of MY app. "
                    "Place a device frame where reference.png has one, and fill its screen with "
                    "screenshot.png. Keep the device frame, tilt, position and size as in "
                    "reference.png. Do NOT creatively redraw, stretch, or restyle the app UI.\n"
                )
        else:
            parts.append(
                f"{img_idx}. **screenshot.png** — A screenshot of MY app, provided only for "
                "understanding MY app's visual identity, color scheme and content theme. "
                "reference.png has no phone/device frame in this layout, so do NOT add one — "
                "keep the illustrative, visual-driven composition.\n"
            )
        img_idx += 1

    if genders:
        theme_line = (model_theme or "").strip() or (
            "a brand-safe casual lifestyle look that fits this app"
        )
    if len(genders) == 1:
        noun, possessive, other = _outer_model_words(genders[0])
        parts.append(
            f"{img_idx}. **model.png** — A {noun} to use as the identity reference (face) "
            "for the page's main person only. "
            f"REPLACE the main person in reference.png with this {noun}. Keep {possessive} face, but restyle "
            f"only that main person's outfit, props and activity to this product theme: {theme_line}. "
            f"{SMALL_IMAGE_OUTFIT_EXCLUSION} "
            "Do NOT keep unrelated clothing, scenery or props from model.png, and do NOT "
            f"copy a {other} from reference.png. Fit the main person naturally into roughly the same region "
            "of the frame (e.g. left/right side, rough size), but do NOT force an exact "
            "match of the main person's pose, crop or size.\n"
        )
        img_idx += 1
    elif len(genders) >= 2:
        # 按附件顺序写 model-1.png、model-2.png，每张标明 woman 或 man。
        for offset, gender in enumerate(genders, start=1):
            noun, _possessive, _other = _outer_model_words(gender)
            parts.append(
                f"{img_idx}. **model-{offset}.png** — A {noun} to use as the identity reference (face) "
                "for a main person only. "
                f"Match this {noun} only to a main person of the same gender already in reference.png. "
                "Restyle only that main person's outfit, props and activity to this product theme: "
                f"{theme_line}. {SMALL_IMAGE_OUTFIT_EXCLUSION} "
                "Do NOT keep unrelated clothing, scenery or props from this image.\n"
            )
            img_idx += 1

    parts.append("\n## Targeted edits to make\n")
    if len(genders) == 1:
        noun, _possessive, _other = _outer_model_words(genders[0])
        parts.append(
            f"- **Person**: replace the page's main person with the {noun} in model.png "
            "(face only as identity). "
            "Restyle only that main person's outfit, props and activity to the product theme above. "
            f"{SMALL_IMAGE_OUTFIT_EXCLUSION} "
            "Natural pose, roughly the same region as reference.png's main person — not a strict "
            "pose, crop, or size match for that main person.\n"
        )
    elif len(genders) >= 2:
        # 按性别对上参考图里已有的主要人物：不多加人，参考多了不用，主要人物多了保持原样。
        parts.append(
            "- **Person**: match each attached model to a main person of the same gender already in "
            "reference.png, in attachment order (model-1.png, model-2.png, and so on). "
            "Do not add people who are not already in reference.png. "
            "Do not paste an attached model face into small portraits, circular headshots, "
            "thumbnails, or photo cards. "
            "If one gender has more model references than main people of that gender, do not use the extra references. "
            "If one gender has more main people than references of the same gender, "
            "the extra main people keep the look from reference.png. "
            "Restyle only those main people's outfit, props and activity to the product theme above. "
            f"{SMALL_IMAGE_OUTFIT_EXCLUSION} "
            "Natural pose, roughly the same region as each main person in reference.png — not a strict "
            "pose, crop, or size match for those main people.\n"
        )
    if screenshot_provided and has_screenshot and multi_shots:
        names = ", ".join(f"screenshot-{offset}.png" for offset in range(1, shot_count + 1))
        parts.append(
            "- **Device screen content**: fill devices from left to right with "
            f"{names}. Do not use extra screenshots. If reference.png has more devices "
            "than screenshots, keep the remaining devices' screens as they appear in "
            "reference.png. Do not redraw the app UI.\n"
        )
    elif screenshot_provided and has_screenshot:
        parts.append(
            "- **Device screen content**: replace with screenshot.png (see above). This is a "
            "hard requirement — do not skip it or leave the reference app's UI in place.\n"
        )
    if edit_brief:
        parts.append(
            "- **Keep and change**: follow \"What stays and what changes\" below. "
            "Keep the listed geometry. Change only the listed surfaces.\n"
        )
    elif locked:
        parts.append(
            "- **Background + decorations**: repaint the entire background layer from this page's "
            "direction below. Do NOT copy reference.png's background. Keep people in the same "
            "regions as reference.png. Device frames follow \"Foreground structure to keep\", "
            "not every frame visible in reference.png.\n"
        )
    else:
        parts.append(
            "- **Background + decorations**: repaint the entire background layer from this page's "
            "direction below. Do NOT copy reference.png's background. Keep device frames and "
            "people in the same regions as reference.png.\n"
        )

    if edit_brief:
        parts.append("\n## What stays and what changes\n" + edit_brief)
    else:
        parts.append(
            "\n## Background + decoration direction (replaces reference.png's background)\n"
            f"{bg_prompt or page_prompt}"
        )
    if locked:
        parts.append(
            "\n\n## Foreground structure to keep\n"
            f"{locked}\n\n"
            "These objects and this placement are required. They are foreground structure, "
            "not background decorations to replace. Recolor and restyle their surfaces to "
            "match the background direction above. Do not swap them for different objects. "
            "Do not copy reference.png's palette, scenery, or original wording. "
            "Where this placement differs from reference.png, follow this section.\n"
        )

    integrated_blocks = list(title_blocks or []) if title_mode == "ai_integrated" else []
    if integrated_blocks:
        parts.append(
            "\n\n## Title copy for MY app\n"
            + _render_title_blocks(integrated_blocks)
        )
    elif title_mode == "ai_integrated" and slogan:
        parts.append(f"\n\n## Title copy for MY app\nMain headline: \"{slogan}\"")

    parts.append("\n\n## CRITICAL rules\n")
    if has_screenshot and screenshot_provided and multi_shots:
        parts.append(
            "- Fill devices from left to right with the numbered screenshots above. "
            "Do not use extra screenshots. If reference.png has more devices than "
            "screenshots, keep the remaining devices' screens as they appear in "
            "reference.png.\n"
        )
    elif has_screenshot and screenshot_provided:
        parts.append(
            "- The device screen content MUST be screenshot.png. Do NOT keep or redraw the "
            "reference app's original screen UI from reference.png's device screens.\n"
        )
    elif edit_brief:
        parts.append(
            "- Follow \"What stays and what changes\" for the main visual. "
            "Do not insert a phone frame when that section says this page has none.\n"
        )
    else:
        parts.append(
            "- Create original visual elements that represent MY app's theme and features.\n"
            "- Do NOT insert a phone frame — the reference style is illustration-driven.\n"
        )
    if edit_brief:
        parts.append(
            "- Follow \"What stays and what changes\". Do not copy a surface that section "
            "says must change. Do not move a region that section says must stay.\n"
        )
    elif locked:
        parts.append(
            "- Do NOT copy reference.png's background. The background layer must follow the "
            "direction above, not the scenery visible in reference.png.\n"
            "- Keep person placement from reference.png.\n"
            "- Device count and placement follow \"Foreground structure to keep\". "
            "That section overrides reference.png. Do not copy extra phones or cropped "
            "secondary devices from reference.png when that section omits them.\n"
        )
    else:
        parts.append(
            "- Do NOT copy reference.png's background. The background layer must follow the "
            "direction above, not the scenery visible in reference.png.\n"
            "- Keep device and person placement from reference.png.\n"
        )
    if locked:
        parts.append(
            "- Keep the foreground objects and placement in \"Foreground structure to keep\". "
            "That section overrides reference.png where they differ. If it says the screenshot "
            "fills a card or note with no phone frame, do not add a phone bezel.\n"
        )
    if integrated_blocks:
        parts.append(
            "- Replace every readable eyebrow, name, and headline from reference.png "
            "with the title copy above. Match the reference's typographic hierarchy: "
            "which block is large, which is small, and how many lines. "
            "Do not keep any original words from reference.png. "
            "The wording must be exactly the copy above.\n"
        )
    elif title_mode == "ai_integrated" and slogan:
        parts.append(
            f"- Replace every readable eyebrow, brand name, and headline in reference.png "
            f"with the main headline \"{slogan}\". Do not keep any original words from "
            f"reference.png. The text content MUST be exactly \"{slogan}\".\n"
        )
    elif title_mode == "ai_integrated":
        parts.append(
            "- Write a new title for MY app where the title sits in reference.png. "
            "Use the product document for the wording. "
            "Do not keep any original words from reference.png.\n"
        )
    else:
        parts.append(
            "- Do NOT include any text/title — title will be composited later.\n"
        )
    parts.append(
        "- Output a portrait image at roughly 1:2.17 aspect ratio (like 1290×2796).\n"
    )
    prompt = with_product_document("\n".join(parts), product_doc)
    return (
        f"{prompt.rstrip()}\n\n{person_system_rules(genders)}\n\n{IMAGE_CLOSING_RULES}\n"
    )


def with_product_document(prompt: str, product_doc: str) -> str:
    """出图文案末尾附上产品文档。这是系统步骤，各模式共用。文档为空则不附。"""
    doc = (product_doc or "").strip()
    if not doc:
        return prompt
    return (
        f"{prompt.rstrip()}\n\n"
        "## Product document\n"
        "System context for this app. Use it for the subject, features, and wording. "
        "It does not change the layout instructions above.\n"
        f"{doc}"
    )


def generate_store_image(
    reference_image: Image.Image,
    prompt: str,
    screenshot: Image.Image | None = None,
    model_image: Image.Image | None = None,
    bg_image: Image.Image | None = None,
    model_images: list | None = None,
    screenshots: list | None = None,
    target_wh: tuple[int, int] | None = None,
) -> Image.Image:
    """多图输入 + Prompt → AI 一次出图。

    192 迁移：底层生成改走 core.ai_providers.fallback.generate_image_with_fallback
    （`prefer="openai"`——该场景历史上就是纯 OpenAI/gpt-image，不改变默认供应商）。
    凭据轮换、指数退避重试、moderation 短路都已在 provider 层（180/182）实现，本函数
    不再自己维护 `httpx.Client` 直连、`OPENAI_IMAGE_API_KEY`/`_BASE`/`_MODEL` 的
    `os.environ`/`config` 混读，以及针对超时/连接失败/网关 5xx 的手工重试循环。

    `target_wh` 直接传最终期望的画布尺寸 `_TARGET_WH`=(1290, 2796)（App Store 竖版
    截图标准尺寸，`build_generation_prompt` 的 prompt 文案里也这么告诉模型）——
    provider 内部会自动路由到能覆盖该尺寸的池并 resize 回精确该尺寸，比历史「size=auto
    出任意图再强行拉伸到 1290×2796」的两步走法更直接，最终像素尺寸不变。

    screenshot 为可选：当页面不需要展示截图（has_screenshot=False）且设计师
    未上传任何截图时，允许省略，此时 AI 仅依据参考图风格 + Prompt 创作。

    model_images 非空时按列表顺序追加多名模特；未传或为空时仍追加单个 model_image。
    screenshots 非空时按列表顺序代替单个 screenshot。

    失败：`AIClientError`（含 moderation 拦截 / 全部凭据耗尽）统一映射为 `RuntimeError`
    向上抛——本函数对外契约一直是抛 `RuntimeError`，这里不扩大改动面去改调用方的异常
    处理。
    """
    if model_images:
        chosen_models = list(model_images)
    elif model_image is not None:
        chosen_models = [model_image]
    else:
        chosen_models = []
    if screenshots:
        chosen_shots = [shot for shot in screenshots if shot is not None]
    elif screenshot is not None:
        chosen_shots = [screenshot]
    else:
        chosen_shots = []
    refs = (
        [reference_image]
        + chosen_shots
        + chosen_models
        + ([bg_image] if bg_image is not None else [])
    )
    logger.info(f"[designer] 生成商店图：refs={len(refs)} 张")

    from core.model_redraw import generate_image_redrawing_model

    try:
        size = target_wh or _TARGET_WH
        with mark_image_gen("整图", size):
            data = generate_image_redrawing_model(
                prompt, size, refs, prefer="openai",
            )
    except AIClientError as e:
        raise RuntimeError(str(e)) from e

    return Image.open(io.BytesIO(data)).convert("RGBA")


def split_headline_and_subtitle(text: str, style_id: str | None = None) -> tuple[str, str]:
    """把一句标题拆成主标题和副标题。

    显式换行或「 | 」优先。否则用艺术字风格的 main_words（主标题取前几个词）。
    风格没声明时：4 个词及以上取前 2 个做主标题，其余做副标题；更短的整句都是主标题。
    """
    raw = " ".join((text or "").replace(" | ", "\n").splitlines()).strip()
    # 上面把换行压平了。显式分段要在压平前切开。
    pieces = [part.strip() for part in (text or "").replace(" | ", "\n").splitlines() if part.strip()]
    if len(pieces) >= 2:
        return pieces[0], " ".join(pieces[1:])
    words = raw.split()
    if not words:
        return "", ""
    n = None
    if style_id and style_id != "random":
        try:
            from core import title_gen
            n = title_gen.style_main_words(style_id)
        except Exception:
            n = None
    if n is None:
        n = 2 if len(words) >= 4 else len(words)
    n = max(0, min(int(n), len(words)))
    if n <= 0 or n >= len(words):
        return " ".join(words), ""
    return " ".join(words[:n]), " ".join(words[n:])


def generate_title_image(
    text: str,
    style_id: str | None = None,
    reference_image: Image.Image | None = None,
    out_size: tuple[int, int] | None = None,
) -> Image.Image | None:
    """生成 AI 艺术字标题图层。

    reference_image 非空时（title_style_source="ai_mimic_reference"）：不查本地
    风格库，直接让 AI 照这一页的参考图的标题视觉风格现场生成艺术字，只替换文案；
    style_id 此时被忽略——每页参考图各不相同，天然不需要「整任务只算一次」。

    reference_image 为空时行为不变：style_id 为 None/"random" 时从
    core/title_styles.json 随机选一个（一般由 pick_random_title_style 在任务级
    先解析好传入，保证整任务风格一致）。

    out_size 为 None 时不把尺寸传给 generate_title_bytes，沿用其默认画布。
    """
    try:
        from core import title_gen
    except ImportError:
        logger.warning("title_gen 模块不可用，跳过标题生成")
        return None

    if not text or not text.strip():
        return None

    # None 时不传 out_size，避免盖掉 generate_title_bytes 的默认尺寸。
    size_kwargs = {"out_size": out_size} if out_size is not None else {}

    if reference_image is not None:
        headline, subtitle = split_headline_and_subtitle(text, style_id)
        try:
            with mark_image_gen("标题"):
                title_bytes = title_gen.generate_title_bytes(
                    title=headline, sub=subtitle, ref_image_override=reference_image,
                    **size_kwargs,
                )
            if title_bytes:
                return Image.open(io.BytesIO(title_bytes)).convert("RGBA")
        except Exception as e:
            logger.warning(f"仿参考图标题生成失败：{type(e).__name__}: {e}")
        return None

    final_style = style_id
    if not final_style or final_style == "random":
        try:
            ids = title_gen.valid_style_ids()
            final_style = random.choice(ids) if ids else None
        except Exception:
            final_style = None

    headline, subtitle = split_headline_and_subtitle(text, final_style)

    try:
        with mark_image_gen("标题"):
            title_bytes = title_gen.generate_title_bytes(
                title=headline,
                sub=subtitle,
                style_id=final_style,
                **size_kwargs,
            )
        if title_bytes:
            return Image.open(io.BytesIO(title_bytes)).convert("RGBA")
    except Exception as e:
        logger.warning(f"标题生成失败：{type(e).__name__}: {e}")

    return None


def compose_final(
    store_image: Image.Image,
    title_image: Image.Image | None,
    x: int = 0,
    y: int = 0,
) -> Image.Image:
    """将 title_image 贴到 store_image 的 (x, y) 位置。"""
    result = store_image.convert("RGBA").copy()
    if title_image is not None:
        title_rgba = title_image.convert("RGBA")
        result.paste(title_rgba, (x, y), title_rgba)
    return result


def replace_screenshot_model(
    screenshot: Image.Image,
    model_image: Image.Image | None,
    app_desc: str = "",
    model_theme: str = "",
) -> Image.Image:
    """每张截图先按旧模板判断能否屏内换女模特，能换才替换。

    判断和回填复用 demo/collage_poster 的 replace_screen_photo：截图里要有一块
    够大的真实照片（不是图标、图表、顶栏），才用这张女模特生成生活照贴回照片框。
    model_theme 非空时，照片里的穿着、道具和动作按产品主题来，不沿用原照片场景。
    框外 UI 像素保持不动。没有合格照片、没有女模特、或生图失败时原样返回截图。
    """
    if model_image is None:
        logger.info("屏内换模特跳过：女模特池为空")
        return screenshot
    try:
        from demo.collage_poster.ai_client import canvas_to_size
        from demo.collage_poster.engine.context import Context
        from demo.collage_poster.engine.project_input import Canvas, ProjectInput
        from demo.collage_poster.handlers.replace_screen_photo import handle_replace_screen_photo
    except Exception as exc:
        logger.warning(f"屏内换模特不可用（保留原截图）：{type(exc).__name__}: {exc}")
        return screenshot

    class _AI:
        def analyze_images(self, images, prompt, schema, **_kwargs):
            return analyze_with_fallback(images, prompt, schema, prefer="gemini")

        def canvas_to_size(self, w, h):
            return canvas_to_size(w, h)

        def image_to_image(self, refs, prompt, size=None, backend=None, temperature=None, model=None, fit=None):
            target = _parse_wh(size) or (
                refs.size if isinstance(refs, Image.Image) else refs[0].size
            )
            ref_images = [refs] if isinstance(refs, Image.Image) else list(refs)
            from core.model_redraw import generate_image_redrawing_model
            with mark_image_gen("屏内换人", target):
                data = generate_image_redrawing_model(
                    prompt, target, ref_images, prefer="gemini",
                    temperature=temperature,
                    model=model or "gemini-3.1-flash-image",
                    fit=fit or "cover",
                )
            return Image.open(io.BytesIO(data)).convert("RGBA")

    desc = (app_desc or "").strip() or "a mobile app"
    ctx = Context(
        shared=ProjectInput("app", desc, "title", ("shot.png",), Canvas(8, 8)),
        ai=_AI(),
        resolve_asset=lambda value: value,
        seed=1,
    )
    # 与旧模板常用参数一致：顶部一截保护 UI，照片至少占截图 5%。
    # theme 只在设计台传入，让屏内人物跟产品主题走。
    params = {
        "min_area_frac": 0.05,
        "safe_top_frac": 0.08,
        "corner_radius_frac": 0.04,
        "theme": (model_theme or "").strip(),
    }
    try:
        return handle_replace_screen_photo(ctx, [screenshot, model_image], params)
    except Exception as exc:
        logger.warning(f"屏内换模特失败（保留原截图）：{type(exc).__name__}: {exc}")
        return screenshot


def _parse_wh(size: str | None) -> tuple[int, int] | None:
    if not size or "x" not in str(size).lower():
        return None
    w, h = str(size).lower().split("x", 1)
    try:
        return int(w), int(h)
    except ValueError:
        return None


def maybe_replace_screenshot_model(
    screenshot: Image.Image,
    used_model_paths: list[str],
    app_desc: str = "",
    model_theme: str = "",
) -> Image.Image:
    """抽一张尚未用过的女模特，判断这张截图能否屏内换人；换成功才记入已用名单。

    model_theme 是整套共用的产品主题造型，屏内照片的穿着和动作按它来。
    """
    path = pick_model_image(used_model_paths)
    model_image = Image.open(path).convert("RGBA") if path else None
    out = replace_screenshot_model(screenshot, model_image, app_desc, model_theme)
    status = (out.info.get("screen_photo_debug") or {}).get("status")
    if status == "replaced" and path:
        used_model_paths.append(path)
        logger.info(f"截图已屏内换女模特：{path}")
    else:
        logger.info(f"截图未屏内换模特：{status or 'skipped'}")
    return out


def _outer_model_words(gender: str) -> tuple[str, str, str]:
    """画面外模特的称谓：(名词, 物主代词, 不要照抄的另一性别)。"""
    if gender == "male":
        return "man", "his", "woman"
    return "woman", "her", "man"


def pick_model_image(exclude: list[str] | None = None, gender: str = "female") -> str | None:
    """从指定性别的模特池随机抽一张。

    屏内换人固定传 female。画面外的人由页面配置的 model_gender 决定，可以是 male。
    exclude 是本套已经用过的路径，同一性别里尽量不重复；池子不够时才允许再用。
    """
    gender = gender if gender in ("female", "male") else "female"
    try:
        from core import model_pool as mp
        pool = mp.list_pool(gender)
        images: list[str] = []
        for item in pool.get(gender, []):
            path = mp.gender_dir(gender) / item["filename"]
            if path.exists():
                images.append(str(path))
        if not images:
            return None
        from core.model_blacklist import blacklisted_refs
        blocked = blacklisted_refs()
        eligible = [path for path in images if path not in blocked] or images
        used = set(exclude or [])
        fresh = [path for path in eligible if path not in used]
        return random.choice(fresh or eligible)
    except Exception as e:
        logger.warning(f"模特池读取失败：{type(e).__name__}: {e}")
    return None
