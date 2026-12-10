"""产品画像派生：App 描述 → 一次 LLM 调用 → 结构化画像，供各生成环节各取一片。

历史上「主题」只有 orchestrator._get_ai_theme 一处 LLM 提炼点，且喂的是产品名字
（intro 恒空），又把同一份 theme 字段同时当「App 描述（输入）」与「模特场景（产物）」
用，导致贴纸泛化、模特场景生硬。本模块把这一步正名为「产品画像」：

  App 描述(description, 用户输入长文)
        │ derive_profile() 一次 LLM 调用
        ▼
  product_profile {
     positioning:     一句话定位          (留给文案/未来, 暂不强用)
     key_motifs:      [{subject,label}…]  → 贴纸取这片(离散代表物名词, 数量放开 2~6)
     in_screen_scene: 完整生活场景片段    → 屏内换人取这片(环境+道具+实景)
     corner_motif:    带主题元素的人物点缀 → 右下角模特取这片(不铺场景, 正面呈现, 不含手机)
     mood_tone:       配色方向锚            (产品级色相+情绪, 透传 ai_theme 驱动每页标题配色)
  }

模特场景拆两片：屏内换人是「内嵌进手机屏的那张照片」，可以有完整生活实景；右下角
模特贴在画布角落、与背景叠放，只要一点主题道具点缀即可（铺满场景会显脏乱）。
向后兼容：旧画像只有 lifestyle_scene 时，两个新字段读取时都回落到它（见
corner_motif_of / in_screen_scene_of）。

每个环节「侧重点不同」在派生时一次性分流，下游不再各自硬凑。失败回落 None，
下游各有兜底（贴纸回退随机/关键词、模特回退关键词链），保证离线/测试可用。
"""
from __future__ import annotations

import hashlib
import json
import logging

from google.genai import types

logger = logging.getLogger(__name__)

# 描述内容 hash → 画像。描述变才重算（同一描述跨页/跨方案复用，省 LLM 调用）。
_PROFILE_CACHE: dict[str, dict] = {}

# 兜底主体（LLM 不可用或 key_motifs 为空时用）。
_FALLBACK_MOTIF = {"subject": "a glossy sparkle star", "label": "星星"}

# 贴纸主体数量上限：放开到 6，让 LLM 按产品代表性给 2~N 个。
_MAX_MOTIFS = 6


def _normalize_motifs(raw) -> list[dict]:
    """把 LLM 返回的 key_motifs 规范成 [{subject, label}, ...]（自由主体）。

    兼容老格式（字符串数组：预设 type id）——映射成 {subject:id, label:id}。
    去空、去重（按 subject），缺失时回退一个星星，最多保留 _MAX_MOTIFS 个。
    """
    from .sticker_gen import sanitize_subject

    out: list[dict] = []
    seen: set[str] = set()
    for item in (raw or []):
        if isinstance(item, dict):
            subject = sanitize_subject(str(item.get("subject") or ""))
            label = (str(item.get("label") or "").strip() or subject)[:24]
        else:
            subject = sanitize_subject(str(item))
            label = str(item).strip()[:24] or subject
        key = subject.lower()
        if subject and key not in seen:
            seen.add(key)
            out.append({"subject": subject, "label": label})
    if not out:
        out = [dict(_FALLBACK_MOTIF)]
    return out[:_MAX_MOTIFS]


def corner_motif_of(profile: dict | None) -> str:
    """右下角模特场景：优先 corner_motif，缺失回落旧 lifestyle_scene（向后兼容）。"""
    if not profile:
        return ""
    return (profile.get("corner_motif") or profile.get("lifestyle_scene") or "").strip()


def in_screen_scene_of(profile: dict | None) -> str:
    """屏内换人场景：优先 in_screen_scene，缺失回落旧 lifestyle_scene（向后兼容）。"""
    if not profile:
        return ""
    return (profile.get("in_screen_scene") or profile.get("lifestyle_scene") or "").strip()


def _cache_key(description: str, product_type: str) -> str:
    """以「描述 + 类型」内容 hash 作缓存键：描述/类型变才重算。"""
    blob = f"{product_type}\x00{description}".encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


def _resolve_description(product: dict) -> str:
    """解析喂给 LLM 的 App 描述（输入），仅取真实描述字段。

    优先级：description（新字段）→ theme（旧项目把整段 App 描述存这里，软迁移）
    → intro（历史兼容）。任何一项非空即用，保证旧数据不丢上下文。
    名字**不**算描述：只剩名字时返回空串，由 derive_profile 拒绝派生（见
    has_real_description），避免 LLM 仅凭名字编出泛化废话。
    """
    for key in ("description", "theme", "intro"):
        val = (product.get(key) or "").strip()
        if val:
            return val
    return ""


def has_real_description(product: dict) -> bool:
    """是否有可派生画像的真实 App 描述（description/theme/intro 任一非空）。

    供调用点在派生前预检：为空则不调 LLM，提示用户先填描述。
    """
    return bool(_resolve_description(product))


def derive_profile(product: dict, client) -> dict | None:
    """把 App 描述派生成结构化产品画像。失败/无 client 返回 None。

    **描述为空时直接返回 None，不调 LLM**：只凭项目名字派生必然得到泛化废话
    （"专为高效专业人士打造的智能信息整合…"），不如不派生，由前端提示用户先填
    App 描述。下游各有兜底（贴纸回退随机/关键词、模特回退关键词链）。

    返回 dict 形如：
        {
          "positioning": "string",
          "key_motifs": [{"subject": "string", "label": "string"}, ...],
          "in_screen_scene": "string",
          "corner_motif": "string",
          "mood_tone": "string",
        }
    """
    product_name = (product.get("name") or product.get("id") or "").split("--")[0].strip()
    product_type = product.get("type") or "App"
    description = _resolve_description(product)
    if not description:
        logger.info("App 描述为空，跳过画像派生（避免仅凭名字生成泛化文案）。")
        return None

    cache_key = _cache_key(description, product_type)
    if cache_key in _PROFILE_CACHE:
        return _PROFILE_CACHE[cache_key]

    pages = product.get("pages") or []
    pages_list = []
    for pg in pages:
        p_idx = pg.get("index")
        p_name = pg.get("page") or ""
        p_title = pg.get("title") or ""
        pages_list.append(f"- Page {p_idx} ({p_name}): title is '{p_title}'")
    pages_info = "\n".join(pages_list)

    logger.info(
        f"正在调用 LLM (gemini-3.5-flash, low thinking) 派生产品画像: "
        f"{product_name} ({product_type})..."
    )

    # 动态拼贴纸风格清单（库里加了风格 LLM 就能选，不脱节）：id (中文label), ...
    from .sticker_gen import (
        load_style_library,
        resolve_sticker_style,
        valid_style_ids,
    )
    _lib = load_style_library()
    style_list_text = ", ".join(
        f"{sid} ({_lib[sid].get('label_cn', sid)})" for sid in valid_style_ids()
    )

    # 动态拼字体清单（与贴纸风格同构）：把每个字体的 label_cn + description 喂给 LLM，
    # 让它按产品气质挑一个 font_id。空字体库 → 整段跳过、不向 LLM 要 font_id，解析时
    # 也写不进任何 font_id（下游 resolve_font 回落库 default/随机 → 零漂移）。
    from .fonts import load_font_library
    _font_lib = load_font_library()
    _font_ids = list(_font_lib.keys())
    if _font_ids:
        font_list_text = ", ".join(
            f"{fid} ({_font_lib[fid].get('label_cn', fid)}: "
            f"{_font_lib[fid].get('description', '')})"
            for fid in _font_ids
        )
        font_instruction = f"""

7. "font_id": the ONE headline font whose temperament best fits THIS product
   (this controls the title typeface). You MUST pick EXACTLY ONE id from this
   list (do NOT invent your own):
   {font_list_text}
   Return just the id (e.g. "{_font_ids[0]}"), not the Chinese label."""
        font_example_line = ',\n  "font_id": "string"'
    else:
        font_instruction = ""
        font_example_line = ""

    prompt = f"""
We have a product:
Name: "{product_name}"
Type: "{product_type}"
Description & Capabilities: "{description}"
Screenshots & Page Titles:
{pages_info}

Read the Description & Capabilities CAREFULLY — it tells you what this product
actually does. Derive a product profile as a JSON object with these fields:

1. "positioning": ONE short sentence (Chinese) summarizing what this product is
   for and who uses it. A crisp value proposition, not a feature list.

2. "key_motifs": 2 to 6 icon ideas, each MOST representative of THIS specific
   product (for placement OUTSIDE the phone screen as decorative stickers).
   A motif can be EITHER a concrete real-world object OR an abstract /
   emotional idea (a mood, a feeling, an expression) — whatever best captures
   the product's essence. Do NOT force everything to be a physical object; if
   the product is really about a feeling or a vibe (calm, focus, joy, relief),
   lean into that. Mix freely. Give as many as are genuinely representative
   (at least 2, up to 6) — do NOT pad with generic filler. Each item is an
   object with:
   - "subject": a short ENGLISH noun phrase naming ONE single DRAWABLE motif.
     It can be a concrete object ("a lizard", "a coffee cup", "a lipstick
     bullet") OR an abstract / emotional motif expressed as a single drawable
     symbol ("a joyful smiling face", "a calm sighing-relief face", "a burst
     of celebratory confetti", "a cozy warm glow"). Be SPECIFIC to the
     product's actual essence — a reptile / crawler app -> a lizard; a
     meditation app -> a serene calm face or a soft breathing glow; a party
     app -> a burst of confetti joy. Whatever you pick, it MUST be a SINGLE
     motif that can be drawn as ONE isolated sticker: no full scene, no text.
     The subject MUST be a PURE SUBJECT NOUN PHRASE — do NOT add any style /
     render words ("3D", "glossy", "flat", "pixel", "hand-drawn", "rendered"
     etc.); the overall visual style is chosen separately in "sticker_style"
     below.
   - "label": a SHORT Chinese label for that motif (e.g. "蜥蜴", "贴纸", "咖啡",
     "喜悦", "放松").
   Examples: reptile/crawler app -> [{{"subject":"a lizard","label":"蜥蜴"}},{{"subject":"a sparkle star","label":"星星"}}]; beauty/lip color app -> [{{"subject":"a lipstick bullet","label":"口红"}},{{"subject":"a plump heart","label":"爱心"}}]; meditation app -> [{{"subject":"a serene calm smiling face","label":"平静"}},{{"subject":"a soft glowing breathing orb","label":"呼吸感"}}]; party / social app -> [{{"subject":"a burst of celebratory confetti","label":"欢庆"}},{{"subject":"a joyful laughing face","label":"喜悦"}}]. Prefer DIFFERENT subjects.

3. "in_screen_scene": ONE concise ENGLISH fragment (one to two sentences)
   describing a COMPLETE real-life lifestyle scene that evokes this product —
   this becomes the content of a PHOTO embedded INSIDE the phone screen, so a
   full environment is welcome: the setting / location, the themed PROPS, and a
   candid on-location feel (e.g. a fitness app -> a woman jogging on a sunlit
   park trail with a sports bottle; a recipe app -> someone plating fresh food
   on a bright kitchen counter). Do NOT mention any smartphone, phone, tablet,
   screen, or app interface. Keep it commercial and tasteful.

4. "corner_motif": ONE short ENGLISH fragment describing what a lifestyle MODEL
   is DOING with just a touch of themed PROPS / elements she naturally holds or
   interacts with — this person is a small CORNER decoration overlaid on a
   background, so do NOT build a full scene/environment (a busy scene looks
   cluttered there). Just the action + one or two themed props she naturally
   holds, presented facing the viewer (e.g. a fitness app -> holding a dumbbell;
   a recipe app -> holding fresh ingredients; a photo-sticker app -> holding a
   playful sticker sheet). Do NOT mention any smartphone, phone, tablet, screen,
   or app interface. Do NOT describe the woman's body, face, smile, background,
   or lighting (those are fixed elsewhere). Keep it concise and tasteful.

5. "mood_tone": a short ENGLISH phrase naming the COLOR DIRECTION ANCHOR for the
   WHOLE product — it must combine a HUE leaning + an emotional mood, because it
   drives the title-text COLOR across every page of this product (e.g. "playful
   candy pink", "calm professional blue", "warm earthy beige", "energetic vibrant
   orange"). Keep it a concise English phrase; every page will combine this anchor
   with its real background color to derive concrete title colors.

6. "sticker_style": the ONE unified visual style for the WHOLE sticker set
   (this controls how every key_motif object is rendered). You MUST pick EXACTLY
   ONE id from this list (do NOT invent your own):
   {style_list_text}
   Return just the id (e.g. "glossy_3d"), not the Chinese label.
{font_instruction}

Ensure the output is valid JSON matching this schema:
{{
  "positioning": "string",
  "key_motifs": [{{"subject": "string", "label": "string"}}, {{"subject": "string", "label": "string"}}],
  "in_screen_scene": "string",
  "corner_motif": "string",
  "mood_tone": "string",
  "sticker_style": "string"{font_example_line}
}}
Do not include any other markdown formatting outside the json block, return raw JSON.
"""
    # 动态 schema：字体库非空时才把 font_id 列进 properties / required（enum 限定在
    # 库内 id），空库则整字段不出现，LLM 不会被要求返回 font_id。
    _schema_props = dict(
        positioning=dict(type="STRING"),
        key_motifs=dict(
            type="ARRAY",
            items=dict(
                type="OBJECT",
                properties=dict(
                    subject=dict(type="STRING"),
                    label=dict(type="STRING"),
                ),
                required=["subject", "label"],
            ),
        ),
        in_screen_scene=dict(type="STRING"),
        corner_motif=dict(type="STRING"),
        mood_tone=dict(type="STRING"),
        sticker_style=dict(type="STRING", enum=valid_style_ids()),
    )
    _schema_required = [
        "positioning",
        "key_motifs",
        "in_screen_scene",
        "corner_motif",
        "mood_tone",
        "sticker_style",
    ]
    if _font_ids:
        _schema_props["font_id"] = dict(type="STRING", enum=_font_ids)
        _schema_required.append("font_id")

    try:
        resp = client.models.generate_content(
            model="gemini-3.5-flash",
            contents=prompt,
            config=types.GenerateContentConfig(
                thinking_config=types.ThinkingConfig(thinking_level="low"),
                response_mime_type="application/json",
                response_schema=dict(
                    type="OBJECT",
                    properties=_schema_props,
                    required=_schema_required,
                ),
            ),
        )
        data = json.loads(resp.text)
        data["key_motifs"] = _normalize_motifs(data.get("key_motifs"))
        data["positioning"] = (data.get("positioning") or "").strip()
        # 两个模特场景字段：缺省互相回落，再回落旧 lifestyle_scene（向后兼容）。
        legacy = (data.get("lifestyle_scene") or "").strip()
        in_screen = (data.get("in_screen_scene") or "").strip() or legacy
        corner = (data.get("corner_motif") or "").strip() or legacy or in_screen
        data["in_screen_scene"] = in_screen
        data["corner_motif"] = corner
        data["mood_tone"] = (data.get("mood_tone") or "").strip()
        # 贴纸统一风格：经 resolve_sticker_style 归一（非法/缺失回落库 default）。
        data["sticker_style"] = resolve_sticker_style(override=data.get("sticker_style"))
        # AI 字体抉择：LLM 返回值必须在 valid_font_ids() 内才写入 font_id；非法/为空
        # 则不写（留空 → 下游 resolve_font 回落库 default/随机，不破坏随机底座）。
        from .fonts import valid_font_ids
        _fcand = (data.get("font_id") or "").strip()
        if _fcand and _fcand in set(valid_font_ids()):
            data["font_id"] = _fcand
        else:
            data.pop("font_id", None)
        logger.info(
            f"产品画像派生成功: positioning={data['positioning'][:40]}... "
            f"motifs={data['key_motifs']} corner={corner[:40]}... "
            f"sticker_style={data['sticker_style']} font_id={data.get('font_id')}"
        )
        _PROFILE_CACHE[cache_key] = data
        return data
    except Exception as e:  # noqa: BLE001 — 任何失败都回落 None，下游各有兜底。
        logger.warning(f"派生产品画像失败，将回退本地预设规则: {e}")
        return None


def profile_to_ai_theme(profile: dict | None) -> dict | None:
    """把产品画像投影成下游仍认识的 ai_theme dict（贴纸链路零改动）。

    image_utils / 贴纸链路继续读 ai_theme["theme_stickers"]；这里把 key_motifs
    映射过去即可。背景三段（palette/backflow/decorations）早已与主题解耦、不再
    被消费，保留空键仅为结构兼容。
    """
    if not profile:
        return None
    from .sticker_gen import style_default
    theme = {
        "theme_palette": "",
        "theme_backflow": "",
        "theme_decorations": "",
        "theme_stickers": profile.get("key_motifs") or [dict(_FALLBACK_MOTIF)],
        "sticker_style": (profile or {}).get("sticker_style") or style_default(),
    }
    # AI 选出的字体仅在 profile 真有 font_id 时投影；缺省不带键。下游
    # resolve_font(ai_theme, override) 取它，非法值自动忽略、回落库 default/随机，
    # 不破坏 plan 28 的随机底座（缺省字体维度时 ai_theme 不掺 font_id）。
    fid = (profile.get("font_id") or "").strip()
    if fid:
        theme["font_id"] = fid
    # 产品级配色方向锚：与 font_id 同样「有才带、空则给空串」。本 plan 仅透传，
    # 真正消费（每页结合背景真实主色派生具体标题色）在 plan 57。
    theme["mood_tone"] = (profile.get("mood_tone") or "").strip()
    return theme
