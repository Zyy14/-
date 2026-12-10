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


def _build_corner_model_prompt(product: dict, page: dict, background: str = "white") -> str:
    """构建右下角主题模特的 AI 提示词。

    身材曲线（hourglass、紧身 tops 等）仅用于此处；勿写入 build_replace_prompt（内嵌替换）。

    background 控制背景与边缘两段：
    - "white"（默认）：纯白底 + razor-sharp 边缘，供下游 BFS 去白底（Gemini 路径，零漂移）。
    - "transparent"：要求透明背景 + 干净抠像边缘，供下游 preserve alpha 直贴
      （gpt-image 返回真 alpha PNG）。主体人像描述（身材/姿态/主题）两版完全一致。
    """
    # prompt 文本全部解耦到 core/model_prompt_config.json，本函数仅薄转发。
    # 解析优先级、性别铁律、background 切换逻辑与历史逐字一致（零漂移），改 prompt
    # 改 JSON 即可，不用动代码。
    from .model_prompt import build_corner_model_prompt
    return build_corner_model_prompt(product, page, background=background)


def build_background_prompt(
    product: dict,
    page: dict,
    variant: int = 0,
    ref_mode: str = "background_only",
    palette_index: int = 0,
    force_corner_overlay: bool = False,
    ai_theme: dict | None = None,
    background_hint: str | None = None,
    bg_fragment: str | None = None,
) -> str:
    """主生成：仅背景板 + 装饰；完全连续和无缝。

    background_hint 由布局提供，替换默认的第 1 条规则正文，使 AI 背景与 PIL 图层
    的摆位保持一致。为 None 时回退默认（整张均匀干净、不预留任何顶部标题带）。

    bg_fragment 是背景 prompt 池里选中的「可变描述」片段，驱动配色/渐变/光效/装饰
    氛围（背景已与主题解耦）。为 None/空时回退池子默认片段（_BUILTIN[0]）。ai_theme
    入参保留仅为调用点兼容，其三段背景字段不再被消费（贴纸仍走 ai_theme，在
    orchestrator 侧）。
    """
    page_name = page.get("page", "")
    pi = palette_index % len(BACKGROUND_PALETTES)
    palette = BACKGROUND_PALETTES[pi]
    elements = _theme_elements_for_page(product, page)
    rule_1_band = background_hint or (
        "Keep the WHOLE plate evenly clean and premium with a smooth, continuous "
        "gradient — do NOT reserve, lighten, carve out, or treat any band/zone at "
        "the top (or anywhere) differently (no text, no faces, no UI)."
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

    # 背景描述与主题脱钩：可变描述三段（配色 / 光效 / 装饰）统一由池子里选中的
    # fragment 驱动；ai_theme 入参保留以兼容调用点，但其背景三段不再被消费
    # （它继续供 orchestrator 的 theme_stickers 贴纸链路）。bg_fragment 为空时
    # 回退内置默认片段，保证本函数独立可用。
    from .bg_prompt import get_bg_fragment
    fragment = bg_fragment or get_bg_fragment(None)

    background_color_block = (
        f"{BACKGROUND_COLOR_GUIDANCE} For this image use exactly this background style: {fragment} "
        "BATCH CONSISTENCY: This image is one of four pages in the same product set — "
        "use the IDENTICAL color family, hue range, and gradient style as the other "
        "pages in this set (no hue drift)."
    )
    rule_2_backflow = (
        "2. BACKFLOW: Use an ultra-premium, smooth, seamless color gradient consistent "
        f"with the background style above ({fragment}) Keep the center area beautifully "
        "simple and clean."
    )
    rule_3_decorations = (
        "3. SYSTEMATIC DECORATIONS: Any decorative glow or floating elements must follow "
        f"the described background style ({fragment}) — keep them subtle, glossy, and "
        "arranged in varied, non-fixed positions, never forming a fixed boundary. Do NOT "
        "add busy clutter; favor a clean, premium composition."
    )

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

Output: beautiful continuous background plate with an even, uniform field and elegant edge accents, 9:16, high resolution, absolutely NO placeholder boxes or hollow slots.""".strip()


def build_replace_prompt(page: dict, scene: str | None = None) -> str:
    """构建「框内纯真人照」生成提示词（定位→生成→回填 新流程）。

    新流程下，定位由 VLM 完成、回填由纯 PIL 完成，图像模型再也碰不到 UI——它只负责
    画「那张内嵌照片该有的内容」：一张贴主题的生活实景人像，对齐 IMAGE 1 参考人物，
    铺满画面、不含任何手机 / UI / 边框 / 文字。生成图随后被 cover 进原框 + 圆角裁切
    回贴，框外 UI 由 PIL 逐像素保留，因此这里无需再叮嘱「保留 UI / 逐像素不变」。

    - scene：VLM 返回的原照内容标签（如 "reptile enclosure"），作场景锚点融入 prompt；
      缺省时回退页面无关的通用生活场景描述。
    - 性别铁律按页码保留（图1~3 女、图4 男）。

    与历史「整屏重画 + diff 回贴」版的本质区别：不再把整张截图喂给生成模型，从根上
    杜绝版式漂移。参考图只有一张（IMAGE 1 = 品牌模特），不再传截图。
    """
    idx = page.get("index", 1)
    gender = "man" if _gender_for_index(idx) == "male" else "woman"
    gender_line = _gender_casting_line(idx)
    scene_line = (
        f"Scene theme: the person is naturally placed in {scene} — keep matching props, "
        f"setting, and a candid on-location feel for that topic."
        if scene else
        "Scene theme: a warm, natural real-life lifestyle setting that fits a friendly "
        "consumer app — candid, on-location, never a plain studio backdrop."
    )

    return f"""Generate ONE realistic lifestyle PHOTOGRAPH — NOT a UI, NOT a phone, no app chrome, no status bar, no border, no text, no letters anywhere.

SUBJECT:
- A single {gender} whose face, skin tone, hair, and styling closely match IMAGE 1 (the approved brand model reference).
- Render the person natively and convincingly (do NOT copy-paste or sticker IMAGE 1 in); a relaxed, natural pose. Half / upper body is fine.
- {gender_line}

SCENE & LOOK:
- {scene_line}
- Warm ambient light, real depth of field, true-to-life colors — like a candid photo actually taken on location for this topic.

FRAMING:
- Fill the ENTIRE frame edge-to-edge with the photograph. No frame, no margin, no rounded corners, no vignette border.
- Output ONLY the photograph.""".strip()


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
