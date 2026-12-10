import glob
from functools import lru_cache
from pathlib import Path
from google.genai import types
import config

# 背景色系（方案 1~3 轮换）：红 / 橙 / 粉 / 紫 / 蓝紫 / 粉黄 / 黑
BACKGROUND_PALETTES = [
    # 1 红色系
    "VIBRANT RED family: ultra-vibrant electric neon rose-red to bright coral-crimson gradient, "
    "rich, high-saturation color block with a fresh glowing energy, modern trendy social media lifestyle aesthetic",
    # 2 橙色系
    "VIBRANT ORANGE family: super-bright energetic sun-kissed orange to luminous golden amber gradient, "
    "full of summer sunshine vitality, high-saturation, fresh, youthful, and trendy",
    # 3 粉色系
    "VIBRANT PINK family: fresh electric hot pink to sweet candy-rose gradient, "
    "extremely vibrant and saturated, chic social media popup style, young, stylish, and highly engaging",
    # 4 紫色系
    "VIBRANT PURPLE family: glowing neon purple to vivid electric violet-magenta gradient, "
    "highly saturated, futuristic, trendy, and full of social-app lifestyle energy",
    # 5 蓝紫色系
    "VIBRANT BLUE-PURPLE family: luminous electric cyber-blue to rich neon-violet gradient, "
    "intense and refreshing cool gradient, extremely vibrant, eye-catching, and engaging",
    # 6 粉黄色系
    "VIBRANT PINK-YELLOW family: vibrant coral-pink to bright golden-yellow sunset gradient, "
    "highly saturated summer sunrise color fusion, warm, energetic, fresh, and visually stunning",
    # 7 黑色系
    "VIBRANT BLACK family: deep sleek obsidian black with highly vibrant neon-colored edge glow "
    "(electric purple or hot pink), high-contrast, modern premium dark-mode lifestyle aesthetic",
]

# 各色系对应标题首单词强调色（RGB）
PALETTE_ACCENTS = [
    (255, 230, 100),   # 红系底 -> 亮黄
    (255, 255, 240),   # 橙系底 -> 暖白
    (180, 255, 255),   # 粉系底 -> 薄荷青
    (255, 240, 120),   # 紫系底 -> 霓虹黄
    (255, 180, 240),   # 蓝紫底 -> 亮粉
    (120, 200, 255),   # 粉黄底 -> 电光蓝
    (255, 120, 200),   # 黑系底 -> 霓虹粉
]

BACKGROUND_COLOR_GUIDANCE = (
    "Background color rules: use ONLY these families — red, orange, pink, purple, "
    "blue-purple, pink-yellow, or black. You must render an extremely fresh, vibrant, "
    "and eye-catching color gradient with high-saturation and strong social-media visual impact "
    "(inspired by Instagram, TikTok, and Lemon8). Avoid any dull, muddy, or low-contrast colors."
)

# 前端/API 可选色系；auto=仅同一「方案行」内 4 图同色，多方案时每行一套色
COLOR_FAMILY_AUTO = "auto"
COLOR_FAMILY_IDS = ("red", "orange", "pink", "purple", "blue_purple", "pink_yellow", "black")
_COLOR_ID_TO_INDEX = {fid: i for i, fid in enumerate(COLOR_FAMILY_IDS)}

# 人物模式：replace = 原图有人物，只替换 UI 内人物；overlay = 原图无人物，右下角贴模特
PERSON_MODE_REPLACE = "replace"
PERSON_MODE_OVERLAY = "overlay"

_BLOCKED_REASONS = {"SAFETY", "RECITATION"}

THEME_ELEMENTS = {
    "default": (
        "1-2 glossy 3D-rendered app-themed stickers near upper corners "
        "(sparkle, sticker-badge, floating icon), with soft reflections and rim light"
    ),
}


def resolve_palette_index(variant: int, color_family: str | int | None = None) -> int:
    """解析背景色索引。"""
    n = len(BACKGROUND_PALETTES)
    if color_family is None or str(color_family).strip().lower() in ("", COLOR_FAMILY_AUTO):
        return int(variant) % n
    if isinstance(color_family, int):
        return int(color_family) % n
    raw = str(color_family).strip().lower()
    if raw.isdigit():
        return int(raw) % n
    key = raw.replace("-", "_")
    if key in _COLOR_ID_TO_INDEX:
        return _COLOR_ID_TO_INDEX[key]
    return int(variant) % n


def palette_label(index: int) -> str:
    labels = ("红色系", "橙色系", "粉色系", "紫色系", "蓝紫色系", "粉黄色系", "黑色系")
    return labels[index % len(labels)]


def _theme_elements_for_page(product: dict, page: dict) -> str:
    intro = product.get("intro") or ""
    text = f"{product.get('name', '')} {product.get('type', '')} {page.get('page', '')} {page.get('title', '')} {intro}".lower()
    if any(k in text for k in ("book", "reader", "read", "书", "阅读")):
        return "1-2 glossy 3D book-themed stickers (open book, bookmark ribbon, sparkle star)"
    if any(k in text for k in ("beauty", "makeup", "lip", "cosmetic", "美妆", "口红", "化妆", "唇膏", "彩妆")):
        return "1-2 glossy 3D beauty-themed stickers (lipstick, compact, sparkle star)"
    if any(k in text for k in ("photo", "camera", "shot", "video", "拍摄", "相机")):
        return "1-2 glossy 3D camera-themed stickers (camera badge, photo frame, sparkle)"
    return THEME_ELEMENTS["default"]


@lru_cache(maxsize=4)
def _model_refs(gender: str = "female") -> list[str]:
    """获取指定性别的模特参考图列表（assets/female_models/ 或 assets/male_models/）。"""
    model_dir = config.ASSETS_DIR / f"{gender}_models"
    if not model_dir.exists():
        return []
    return sorted(glob.glob(str(model_dir / "*.png")))


@lru_cache(maxsize=1)
def _style_panels() -> list[str]:
    """最终产物参考图裁出的单面板（构图风格参考）。"""
    panel_dir = config.REFERENCES_DIR / "panels"
    if not panel_dir.exists():
        return []
    return sorted(glob.glob(str(panel_dir / "*.png")))


def _pick_style_panel(index: int) -> str | None:
    """按图序选取一张构图风格参考面板。"""
    panels = _style_panels()
    if not panels:
        return None
    return panels[(index - 1) % len(panels)]


def _pick_model_ref(index: int, variant: int) -> str | None:
    """按图序与方案号轮换选取一张模特参考图，作为人物风格视觉参考。"""
    gender = _gender_for_index(index)
    refs = _model_refs(gender)
    if not refs:
        return None
    return refs[(index - 1 + variant) % len(refs)]


def _gender_for_index(index: int) -> str:
    """第三步要求：前三张女性，第四张男性。"""
    return "male" if index == 4 else "female"


def _gender_casting_line(index: int) -> str:
    """八级图第三步：图1~3 必须女性，图4 必须男性。"""
    if index == 4:
        return (
            "GENDER CASTING (mandatory): This is page 4 of 4 — the accent presenter MUST be "
            "an adult MAN (clearly male, masculine styling). Do NOT use a woman or androgynous model."
        )
    return (
        "GENDER CASTING (mandatory): This is page "
        f"{index} of 4 — the accent presenter MUST be an adult WOMAN (clearly female, feminine styling). "
        "Do NOT use a man or androgynous model."
    )


def _loosest_safety_settings() -> list:
    cats = [
        "HARM_CATEGORY_HATE_SPEECH",
        "HARM_CATEGORY_DANGEROUS_CONTENT",
        "HARM_CATEGORY_HARASSMENT",
        "HARM_CATEGORY_SEXUALLY_EXPLICIT",
        # 图像专用类别
        "HARM_CATEGORY_IMAGE_HATE",
        "HARM_CATEGORY_IMAGE_DANGEROUS_CONTENT",
        "HARM_CATEGORY_IMAGE_HARASSMENT",
        "HARM_CATEGORY_IMAGE_SEXUALLY_EXPLICIT",
    ]
    thresholds = {x for x in dir(types.HarmBlockThreshold) if x.isupper()}
    level = "OFF" if "OFF" in thresholds else "BLOCK_NONE"

    settings = []
    valid_cats = {x for x in dir(types.HarmCategory) if x.isupper()}
    for c in cats:
        if c in valid_cats:
            try:
                settings.append(types.SafetySetting(
                    category=getattr(types.HarmCategory, c),
                    threshold=getattr(types.HarmBlockThreshold, level),
                ))
            except Exception:  # noqa: BLE001
                pass
    return settings


def _build_corner_model_prompt(product: dict, page: dict) -> str:
    """构建右下角白底主题模特的 AI 提示词。

    身材曲线（hourglass、紧身 tops 等）仅用于此处；勿写入 build_replace_prompt（内嵌替换）。
    """
    idx = page.get("index", 1)
    is_male = (idx == 4)
    product_name = product.get("name", "").split("--")[0].strip()
    product_type = (product.get("type") or "").lower()
    product_id = (product.get("id") or "").lower()

    if is_male:
        gender_word = "young adult man"
        style_details = (
            "- Healthy, fit, well-proportioned physique with broad shoulders, neat hairstyle, clean and approachable appearance.\n"
            "- Dressed in a fitted T-shirt, lightweight summer shirt, modest sleeveless top, or a casual tank top.\n"
            "- Overall look is stylish, summer-fresh, decent, natural, and not revealing (clean social-media lifestyle photo style)."
        )
    else:
        gender_word = "young adult woman (clearly adult, approximately 25–35 years old)"
        style_details = (
            "- Fit-and-curvy voluptuous hourglass figure: full prominent bust, very slim defined waist, "
            "lean toned arms and shoulders; strong bust-to-waist contrast — slender, athletic-curvy, "
            "NOT overweight, NOT chubby, NOT plus-size (clearly adult, high-fashion editorial).\n"
            "- Tailored fit, close-cut summer top: slim-fit short-sleeve tee, fitted camisole, or "
            "spaghetti-strap top; form-fitting fabric on a lean torso that sculpts a crisp "
            "three-dimensional upper-body silhouette and accentuates the chest without adding bulk.\n"
            "- Strikingly beautiful, photogenic face with a refined jawline: bright eyes, soft glam makeup, "
            "warm confident smile; radiant skin, luminous cheekbone highlights, clean catchlights.\n"
            "- Upright, graceful posture; fit healthy model physique; photorealistic premium beauty campaign look."
        )
        lighting_details = (
            "- Professional beauty photography lighting: large soft key from front-left, gentle fill, "
            "subtle rim light on cheekbones and lean upper-body contours; flattering dimension without "
            "widening the torso; natural catchlights (fully clothed, brand-safe)."
        )

    if is_male:
        lighting_details = (
            "- Warm natural daylight, bright sunlit atmosphere, clean approachable look."
        )

    if is_male:
        negative_prompt = (
            "stiff posing, formal corporate suits, jackets, heavy coats, winter clothing, "
            "revealing clothing, vulgar poses, double images, blurry borders, background gradients, textures"
        )
    else:
        negative_prompt = (
            "stiff posing, formal corporate suits, jackets, heavy coats, winter clothing, "
            "vulgar poses, double images, blurry borders, background gradients, textures, "
            "underage appearance, child, teen, minor, nudity, topless, nipples visible, nsfw, pornographic, "
            "voyeuristic low angle, plastic doll face, uncanny skin, wardrobe malfunction, "
            "overweight, obese, chubby, plump body, thick waist, belly bulge, round puffy face, double chin, "
            "plus-size, heavy build, wide torso"
        )

    product_intro = (product.get("intro") or "").lower()
    text = f"{product_name} {product_type} {product_id} {product_intro}".lower()

    if product_id == "livia":
        theme_desc = (
            "She is elegantly holding a sleek luxury lipstick near her face, "
            "wearing flawless glossy lip makeup and chic eye makeup, "
            "beauty editorial / high-fashion cosmetics advertisement style. "
            "Surround her with subtle beauty props: a compact, a brush."
        )
    elif product_id == "climo":
        theme_desc = (
            "They are posing elegantly in a stylish outfit, showing off a fresh summer wardrobe look, "
            "high-fashion digital closet lifestyle editorial style, warm confident smile."
        )
    elif product_id == "raina":
        theme_desc = (
            "They are holding an elegant notebook/diary or writing with a premium pen, "
            "cozy personal journal lifestyle style, peaceful friendly smile."
        )
    elif product_id == "pavi":
        theme_desc = (
            "They are holding a warm ceramic coffee cup or enjoying a warm brew, "
            "cozy cafe ritual lifestyle style, relaxed happy smile."
        )
    elif product_id == "charo":
        theme_desc = (
            "They are sitting comfortably at a clean desk, neat ergonomic workspace setup, "
            "comfortable desk lifestyle style, clean approachable smile."
        )
    elif any(k in text for k in ("beauty", "makeup", "lip", "cosmetic", "唇膏", "彩妆", "美妆", "口红", "化妆")):
        theme_desc = (
            "She is elegantly holding a sleek luxury lipstick near her face, "
            "wearing flawless glossy lip makeup and chic eye makeup, "
            "beauty editorial / high-fashion cosmetics advertisement style. "
            "Surround her with subtle beauty props: a compact, a brush."
        )
    elif any(k in text for k in ("closet", "wardrobe", "fashion", "styling", "clothing", "wear", "衣橱", "穿搭", "穿衣", "服装", "衣服")):
        theme_desc = (
            "They are posing elegantly in a stylish outfit, showing off a fresh summer wardrobe look, "
            "high-fashion digital closet lifestyle editorial style, warm confident smile."
        )
    elif any(k in text for k in ("journal", "diary", "notes", "productivity", "mood", "rain", "日记", "便签", "效率", "心情", "雨天")):
        theme_desc = (
            "They are holding an elegant notebook/diary or writing with a premium pen, "
            "cozy personal journal lifestyle style, peaceful friendly smile."
        )
    elif any(k in text for k in ("coffee", "food", "cafe", "drink", "咖啡", "美食", "饮品", "饮料")):
        theme_desc = (
            "They are holding a warm ceramic coffee cup or enjoying a warm brew, "
            "cozy cafe ritual lifestyle style, relaxed happy smile."
        )
    elif any(k in text for k in ("desk", "comfort", "workspace", "ergonomics", "桌面", "办公", "习惯")):
        theme_desc = (
            "They are sitting comfortably at a clean desk, neat ergonomic workspace setup, "
            "comfortable desk lifestyle style, clean approachable smile."
        )
    elif any(k in text for k in ("photo", "camera", "video", "拍摄", "相机")):
        theme_desc = (
            "They are holding a smartphone up to take a photo, "
            "casual-cool creative lifestyle style. "
            "The phone screen subtly glows."
        )
    else:
        theme_desc = (
            f"They are using a smartphone showing the '{product_name}' app, "
            "modern tech-lifestyle editorial style, confident smile."
        )

    return f"""Generate a realistic upper-body lifestyle portrait of a {gender_word} in a fresh summer style.

SUBJECT STYLE & WARDROBE (Summer Theme):
{style_details}

SCENE & POSE:
- {theme_desc}
- Relaxed, natural, and casual posture, not stiff, not rigid, not standing straight or in a formal corporate pose. Use a dynamic and lively pose, with head slightly tilted, holding a themed item (like a lipstick, a book, or a coffee cup) or gesturing naturally to make it look premium and active.
{lighting_details}
- Waist-up composition, half-body shot (strictly cropped at the waist, showing only head, shoulders, chest, and arms), lean torso with no belly bulge; do NOT show hips, thighs, legs, or feet.
- The subject is positioned slightly left-of-center in the frame

BACKGROUND — ABSOLUTELY CRITICAL:
- Pure solid WHITE background (RGB 255,255,255), completely flat and uniform
- Absolutely NO gradients, NO shadows cast behind the subject, NO textures
- The subject boundary must be RAZOR SHARP against the white background
- NO soft glow, NO halo, NO anti-aliasing gray fringe around the subject edges
- NO props or objects outside the person’s body
- The white must be 100% solid to all four edges — no vignette, no fade

EDGE QUALITY — CRITICAL FOR COMPOSITING:
- The transition between subject and white background must be HARD and CLEAN
- Absolutely NO semi-transparent gray pixels at the silhouette boundary
- Hair edges should be defined and clean, not feathered or blurred into the background
- Treat this like a product photo shot on a professional seamless white sweep

QUALITY:
- Photorealistic commercial photography, high resolution, sharp focus, realistic skin texture with refined natural detail
- Magazine-quality portrait finish: attractive, trustworthy, brand-safe lifestyle model aesthetic
- NO illustration, NO anime, NO cartoon style
- NO text, NO logos, NO watermarks anywhere

NEGATIVE PROMPTS (Strictly avoid):
- {negative_prompt}

OUTPUT: Single portrait on 100% pure white background with RAZOR-SHARP subject edges, optimized for compositing.""".strip()


def build_background_prompt(
    product: dict,
    page: dict,
    variant: int = 0,
    ref_mode: str = "background_only",
    palette_index: int = 0,
    force_corner_overlay: bool = False,
    ai_theme: dict | None = None,
    background_hint: str | None = None,
) -> str:
    """主生成：仅背景板 + 装饰；完全连续和无缝。

    background_hint 由布局提供，替换默认的「TOP 标题带」那条规则正文，使 AI 背景
    与 PIL 图层的摆位保持一致。为 None 时回退历史默认（TOP {top_pct}% 标题带）。
    """
    page_name = page.get("page", "")
    pi = palette_index % len(BACKGROUND_PALETTES)
    palette = BACKGROUND_PALETTES[pi]
    elements = _theme_elements_for_page(product, page)
    top_pct = int(config.HEADLINE_BAND_FRAC * 100)
    rule_1_band = background_hint or (
        f"TOP {top_pct}%: clean but vibrant title band with soft "
        "studio-quality glow (no text, no faces, no UI)."
    )

    style_note = ""
    style_panels = _style_panels()
    style_panel = _pick_style_panel(page.get("index", 1)) if style_panels else None
    if ref_mode == "background_style" and style_panel and Path(style_panel).exists():
        style_note = (
            "\nA STYLE reference image may be provided — use ONLY its color glow and energy. "
            "Ignore any device shape, app UI, faces, or layout from that image."
        )

    product_name = product.get("name", "").split("--")[0].strip()
    product_type = (product.get("type") or "").lower()

    if ai_theme:
        theme_palette = (
            f"Vibrant and clean modern gradient matching the {palette}. "
            f"Aesthetic vibe: {ai_theme.get('theme_palette')}. "
            "Complemented by soft ambient studio lighting, subtle starglow glints, and high-fashion brand aesthetics."
        )
        theme_backflow = (
            f"Use an ultra-premium, smooth color gradient matching the {palette} and {ai_theme.get('theme_backflow')}. "
            "Keep the center area beautifully simple and clean."
        )
        theme_decorations = ai_theme.get("theme_decorations")
    else:
        # Fallback local rules
        product_id = product.get("id", "").lower()
        product_intro = (product.get("intro") or "").lower()
        text = f"{product_id} {product_type} {product_intro}".lower()

        if product_id == "livia":
            theme_decorations = (
                "Cute, glossy 3D cosmetics-themed elements (such as a 3D lipstick emoji, a cute 3D compact mirror, a delicate 3D blush brush, and floating 3D golden stars) "
                "must be arranged in varied, non-fixed positions around the central phone mockup (for example, floating near the upper-left, upper-right, or left/right middle) "
                "to create a dynamic, random, and lively layout rather than a fixed boundary."
            )
        elif product_id == "climo":
            theme_decorations = (
                "Cute, glossy 3D fashion-themed elements (such as a 3D sunglasses emoji, a glossy 3D clothes hanger, a 3D wardrobe icon, and floating 3D star badges) "
                "must be arranged in varied, non-fixed positions around the central phone mockup (for example, floating near the upper-left, upper-right, or left/right middle) "
                "to create a dynamic, random, and lively layout rather than a fixed boundary."
            )
        elif product_id == "raina":
            theme_decorations = (
                "Cute, glossy 3D journal-themed elements (such as a 3D calendar icon with orange-yellow pages, a 3D open diary book emoji, and floating 3D golden star badges) "
                "must be arranged in varied, non-fixed positions around the central phone mockup (for example, floating near the upper-left, upper-right, or left/right middle) "
                "to create a dynamic, random, and lively layout rather than a fixed boundary."
            )
        elif product_id == "pavi":
            theme_decorations = (
                "Cute, glossy 3D coffee-themed elements (such as a 3D hot coffee mug emoji with steam, a glossy 3D coffee bean icon, and floating 3D golden stars) "
                "must be arranged in varied, non-fixed positions around the central phone mockup (for example, floating near the upper-left, upper-right, or left/right middle) "
                "to create a dynamic, random, and lively layout rather than a fixed boundary."
            )
        elif product_id == "charo":
            theme_decorations = (
                "Cute, glossy 3D workspace-themed elements (such as a 3D desk lamp emoji, a 3D pencil holder icon, a 3D green leaf, and floating 3D star badges) "
                "must be arranged in varied, non-fixed positions around the central phone mockup (for example, floating near the upper-left, upper-right, or left/right middle) "
                "to create a dynamic, random, and lively layout rather than a fixed boundary."
            )
        elif any(k in text for k in ("beauty", "makeup", "lip", "cosmetic", "美妆", "口红", "化妆", "唇膏", "彩妆")):
            theme_decorations = (
                "Cute, glossy 3D cosmetics-themed elements (such as a 3D lipstick emoji, a cute 3D compact mirror, a delicate 3D blush brush, and floating 3D golden stars) "
                "must be arranged in varied, non-fixed positions around the central phone mockup (for example, floating near the upper-left, upper-right, or left/right middle) "
                "to create a dynamic, random, and lively layout rather than a fixed boundary."
            )
        elif any(k in text for k in ("closet", "wardrobe", "fashion", "styling", "clothing", "wear", "衣橱", "穿搭", "穿衣", "服装", "衣服")):
            theme_decorations = (
                "Cute, glossy 3D fashion-themed elements (such as a 3D sunglasses emoji, a glossy 3D clothes hanger, a 3D wardrobe icon, and floating 3D star badges) "
                "must be arranged in varied, non-fixed positions around the central phone mockup (for example, floating near the upper-left, upper-right, or left/right middle) "
                "to create a dynamic, random, and lively layout rather than a fixed boundary."
            )
        elif any(k in text for k in ("journal", "diary", "notes", "productivity", "mood", "rain", "日记", "便签", "效率", "心情", "雨天")):
            theme_decorations = (
                "Cute, glossy 3D journal-themed elements (such as a 3D calendar icon with orange-yellow pages, a 3D open diary book emoji, and floating 3D golden star badges) "
                "must be arranged in varied, non-fixed positions around the central phone mockup (for example, floating near the upper-left, upper-right, or left/right middle) "
                "to create a dynamic, random, and lively layout rather than a fixed boundary."
            )
        elif any(k in text for k in ("coffee", "food", "cafe", "drink", "咖啡", "美食", "饮品", "饮料", "beverage")):
            theme_decorations = (
                "Cute, glossy 3D coffee-themed elements (such as a 3D hot coffee mug emoji with steam, a glossy 3D coffee bean icon, and floating 3D golden stars) "
                "must be arranged in varied, non-fixed positions around the central phone mockup (for example, floating near the upper-left, upper-right, or left/right middle) "
                "to create a dynamic, random, and lively layout rather than a fixed boundary."
            )
        elif any(k in text for k in ("desk", "comfort", "workspace", "ergonomics", "桌面", "办公", "习惯", "ergonomic")):
            theme_decorations = (
                "Cute, glossy 3D workspace-themed elements (such as a 3D desk lamp emoji, a 3D pencil holder icon, a 3D green leaf, and floating 3D star badges) "
                "must be arranged in varied, non-fixed positions around the central phone mockup (for example, floating near the upper-left, upper-right, or left/right middle) "
                "to create a dynamic, random, and lively layout rather than a fixed boundary."
            )
        elif any(k in text for k in ("finance", "wealth", "invest", "money", "金融", "理财", "记账", "财富")):
            theme_decorations = (
                "Cute, glossy 3D finance-themed elements (such as a 3D stack of gold coins, a 3D piggy bank, a 3D wallet emoji, and floating 3D golden stars) "
                "must be arranged in varied, non-fixed positions around the central phone mockup (for example, floating near the upper-left, upper-right, or left/right middle) "
                "to create a dynamic, random, and lively layout rather than a fixed boundary."
            )
        else:
            theme_decorations = (
                "Cute, glossy 3D-rendered emoji elements (such as a 3D yellow smiling face emoji with blushing cheeks, a glossy 3D planet star with a ring, and floating 3D star badges) "
                "colored in matching accents, arranged in varied, non-fixed positions around the central phone mockup (for example, floating near the upper-left, upper-right, or left/right middle) "
                "to create a dynamic, random, and lively layout rather than a fixed boundary."
            )


        theme_palette = (
            f"Vibrant and clean modern gradient: {palette}, customized to fit the aesthetic of '{product_name}' (which is a '{product_type}'), "
            "complemented by soft ambient studio lighting, subtle starglow glints, and high-fashion brand aesthetics. "
            "Absolutely NO cheap circular bokeh lens flares or scattered low-quality light spots."
        )
        theme_backflow = (
            f"Use an ultra-premium, smooth color gradient matching the {palette} with elegant, professional lighting custom-tailored to the theme of '{product_name}'. "
            "Add delicate, subtle starglow glints and soft glittering highlights to create a premium, high-luxury vibe. "
            "Keep the center area beautifully simple and clean."
        )

    background_color_block = (
        f"{BACKGROUND_COLOR_GUIDANCE} For this image use exactly: {theme_palette}. "
        "BATCH CONSISTENCY: This image is one of four pages in the same product set — "
        "use the IDENTICAL color family, hue range, and gradient style as the other "
        "pages in this set (no hue drift)."
    )
    rule_2_backflow = f"2. BACKFLOW: {theme_backflow}"
    rule_3_decorations = f"3. SYSTEMATIC DECORATIONS: {theme_decorations}"

    if force_corner_overlay:
        rule_5_mist = "5. Bottom-right portion: Add a subtle warm mist or ambient fog glow in a matching accent color to support outer model blending."
    else:
        rule_5_mist = "5. Bottom portion: Keep the background extremely clean and uncluttered with a smooth, continuous gradient. No mist or fog."

    return f"""Create a vertical 9:16 App Store marketing BACKGROUND PLATE ONLY for "{product['name'].split('--')[0].strip()}" ({product['type']}), page: {page_name}. Match high-quality "八级图" references: social, glossy, lively, premium, with strong visual hierarchy.{style_note}

{background_color_block}

CRITICAL — BACKGROUND MUST BE CONTINUOUS AND SEAMLESS:
- Do NOT draw any empty slots, placeholders, borders, frames, hollow rectangles, or white box placeholders. 
- The background MUST be a continuous, seamless, and smooth gradient/solid field spanning the entire canvas.
- A real smartphone mockup will be superimposed on top later via code, so your output should be a complete, unbroken abstract backdrop.
- Do NOT draw any app UI, screenshots, status bars, phone bezels, device shells, buttons, or interface layouts.

RULES (match 八级图步骤):
1. {rule_1_band}
{rule_2_backflow}
{rule_3_decorations}
4. NO typography, text, or letters anywhere.
{rule_5_mist}

Output: beautiful continuous background plate with glowing top band and elegant edge accents, 9:16, high resolution, absolutely NO placeholder boxes or hollow slots.""".strip()


def build_replace_prompt(page: dict) -> str:
    """构建屏幕内人物替换提示词。"""
    idx = page.get("index", 1)
    gender_line = _gender_casting_line(idx)

    if idx == 1:
        scene_hint = (
            "The person is likely in a beauty/selfie context — "
            "she should look confident, chic, and engaged with the camera or product. "
            "Allow a natural, slightly editorial beauty pose."
        )
    elif idx == 2:
        scene_hint = (
            "The person is in a trend/discovery context — "
            "she should look curious and stylish, browsing with interest. "
            "Allow a relaxed editorial feel."
        )
    elif idx == 3:
        scene_hint = (
            "The person is in a daily wear / try-on context — "
            "she should look elegant and confident, as if presenting her look. "
            "Allow a graceful, fashion-editorial expression."
        )
    else:
        scene_hint = (
            "The person is in a collection/saved context — "
            "they should look accomplished and stylish. "
            "Allow a composed, editorial pose."
        )

    return f"""Edit IMAGE 1 (APP UI screenshot) using IMAGE 2 (approved brand model) as the person reference.

TASK — CREATIVE REPLACE MODE (SEAMLESS REDRAW):
- Identify every visible real-human portrait or hero model photo INSIDE the app UI.
- Replace each with a person whose face, skin tone, and style closely match IMAGE 2.
- CRITICAL: Do NOT simply copy-paste or sticker IMAGE 2 onto IMAGE 1. You must REDRAW the person natively within the UI's scene, preserving the original background, perspective, and lighting of the photo inside the app. It must look like a seamless, thematic embedded photo where only the character has been swapped.
- The overall style must be summer-fresh, clean, and natural, matching the warm day aesthetic of IMAGE 2. The wardrobe styling should align with IMAGE 2's summer vibe.
- {gender_line}
- {scene_hint}

CREATIVE FREEDOM (within the UI frame only):
- You MAY naturally adjust the model's expression, slight head tilt, or gaze direction to better fit the UI context.
- You MAY subtly refine lighting and skin rendering to match the app's ambient light — making the person look like they were genuinely photographed for this app.
- The pose framing, crop, and scale MUST remain consistent with the original person in IMAGE 1.
- The replacement should feel like a premium editorial shoot natively embedded in the app, absolutely NOT a cut-and-paste.

STRICT PRESERVATION (non-negotiable):
- Preserve ALL UI text, labels, buttons, icons, navigation bars, status bar, borders, and device chrome EXACTLY — pixel-accurate.
- Do NOT alter any layout element, color scheme, or UI component outside the person photo area.
- Do NOT add any human figure OUTSIDE the app UI frame. No corner presenters, no floating cutouts.
- Output ONLY the edited screenshot, same aspect ratio and framing as IMAGE 1.""".strip()


def _build_background_contents(prompt: str, ref_mode: str, style_panel: str | None, load_img_fn) -> list:
    """构建背景生成 contents 结构（是否附加风格参考图）。"""
    if ref_mode == "background_style" and style_panel and Path(style_panel).exists():
        try:
            return [load_img_fn(style_panel), prompt]
        except Exception as e:
            # 兜底：若读取 style 失败，回退纯文字生成
            import logging
            logger = logging.getLogger(__name__)
            logger.warning(f"读取风格参考图 {style_panel} 失败，回退纯文字模式: {e}")
    return [prompt]
