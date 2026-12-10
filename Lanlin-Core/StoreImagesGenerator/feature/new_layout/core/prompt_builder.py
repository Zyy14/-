import glob
import logging
import random
from functools import lru_cache
from pathlib import Path
from google.genai import types
import config

logger = logging.getLogger(__name__)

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
    "Background color rules: render a bold TWO-TONE clashing-color gradient (撞色) with "
    "strong social-media energy (inspired by Lemon8, Xiaohongshu, Instagram, TikTok). "
    "Choose ONE of these vibrant duo combinations: pink↔blue (complementary 互补色), "
    "orange↔pink (analogous 同类色), orange↔purple (intermediate 中差色), or "
    "orange↔red (analogous 同类色). Blend the two hues into a smooth, premium gradient while "
    "keeping a clear, lively hue tension between them — high-saturation, fresh, and eye-catching. "
    "Avoid dull, muddy, washed-out, monochrome, or low-contrast results."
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

# fragment「自带装饰/空间感」判定关键词：命中任一即认为该片段已经描述了
# 星芒/波点/光束/几何/bokeh 等元素，build_background_prompt 会跳过常驻的
# rule2（空间感）/ rule3（装饰），只用片段自身，避免装饰双层叠加。
# 全部小写，按子串匹配（如 "sparkl" 覆盖 sparkle/sparkling/sparkles）。
_DECOR_KEYWORDS = (
    "star", "sparkl", "stardust", "starburst", "starlight", "four-point", "four point",
    "bokeh", "dot", "halftone", "grid", "beam", "streak", "light leak", "flare",
    "geometric", "petal", "wave", "sphere", "particle", "glitter", "twinkl", "radial",
    "sunburst", "concentric", "code rain", "digital", "light dust", "light spec",
    "light point", "glowing white", "arch", "curve", "mesh", "texture", "striped",
    "wrinkl", "grunge", "floating",
)


def fragment_has_decor(fragment: str | None) -> bool:
    """判断背景 fragment 是否已自带装饰/空间感描述（命中 _DECOR_KEYWORDS 任一）。

    命中 → 该片段自成一体，生成时跳过常驻 rule2/rule3，只用片段本身，防止装饰
    双层叠加过密；未命中（纯配色片段）→ 保留 rule2/rule3 补足空间感与点缀。
    """
    fr = (fragment or "").lower()
    return any(kw in fr for kw in _DECOR_KEYWORDS)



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


_MODEL_IMG_EXTS = (".png", ".jpg", ".jpeg", ".webp")


@lru_cache(maxsize=4)
def _model_refs(gender: str = "female") -> list[str]:
    """获取指定性别的模特参考图列表（assets/female_models/ 或 assets/male_models/）。

    收录常见图片格式（png/jpg/jpeg/webp，大小写不敏感），去重后排序返回，
    避免历史上只认 .png 而漏掉大量 .jpg 素材导致池子被砍半。
    """
    model_dir = config.ASSETS_DIR / f"{gender}_models"
    if not model_dir.exists():
        return []
    refs = {
        str(p) for p in model_dir.iterdir()
        if p.is_file() and p.suffix.lower() in _MODEL_IMG_EXTS
    }
    return sorted(refs)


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


def pick_model_refs(
    gender: str,
    n: int,
    rng: random.Random | None = None,
    exclude: list[str] | set[str] | None = None,
) -> list[str]:
    """从指定性别的模特池随机抽取 n 张参考图，尽量不重复。

    - 先在「池 - exclude - 黑名单」里随机不重复抽取；
    - 池不足以填满 n 张时，对剩余名额「随机可重复」补齐（含 exclude 里的图），并记日志；
    - 池为空时返回空列表。
    - rng 可注入，便于测试复现；缺省用模块级随机源。

    黑名单（累计被 OpenAI 内容审核拦截 >= 3 次的参考图）并入 exclude 一并剔除，
    永久不再被抽中；若池被拉黑到不足 n 张，仍沿用现有「随机可重复补齐」回退不报错。
    """
    from .model_blacklist import blacklisted_refs

    r = rng or random
    pool = list(_model_refs(gender))
    if not pool:
        return []
    blacklist = blacklisted_refs()
    excluded = set(exclude or ()) | blacklist
    avail = [p for p in pool if p not in excluded]
    picks: list[str] = []
    if avail:
        k = min(n, len(avail))
        picks.extend(r.sample(avail, k))
    if len(picks) < n:
        # 池不足：剩余名额从整池随机可重复补齐（优雅回退，不报错）。
        # 黑名单图永久不参与补齐（区别于跨套 exclude——后者仅尽量避开、允许回退复用）；
        # 若剔除黑名单后整池为空，退回原整池以保证仍能出图不报错。
        refill_pool = [p for p in pool if p not in blacklist] or pool
        shortfall = n - len(picks)
        logger.info(
            f"模特池 {gender}_models 可用 {len(avail)} 张，不足本套所需 {n} 张，"
            f"剩余 {shortfall} 张回退随机可重复抽取"
        )
        picks.extend(r.choices(refill_pool, k=shortfall))
    return picks


def allocate_model_refs(
    page_indexes: list[int],
    rng: random.Random | None = None,
    used: set[str] | None = None,
) -> dict[int, str]:
    """为「一套上架图」按页预分配模特参考图：同性别页内尽量互不重复。

    按 `_gender_for_index` 把页分到 female / male 两组，各组内调用 pick_model_refs
    随机不重复抽取；池不足时优雅回退随机可重复。返回 {page_index: ref_path}，
    池为空的性别其页不出现在结果里（调用方回退原 _pick_model_ref）。

    used：本项目「跨套已用」集合。给定时并入各组的 exclude，让后续套尽量避开前面
    套已用过的模特；本次抽出的结果会并入 used（原地更新）。缺省 None 时行为与
    单套完全一致（零漂移）。
    """
    r = rng or random
    by_gender: dict[str, list[int]] = {}
    for idx in page_indexes:
        by_gender.setdefault(_gender_for_index(idx), []).append(idx)
    assignment: dict[int, str] = {}
    for gender, idxs in by_gender.items():
        refs = pick_model_refs(gender, len(idxs), rng=r, exclude=used)
        for idx, ref in zip(sorted(idxs), refs):
            assignment[idx] = ref
    if used is not None:
        used.update(assignment.values())
    return assignment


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


def _build_corner_model_prompt(
    product: dict, page: dict, background: str = "white", grade_hint: str = ""
) -> str:
    """构建右下角主题模特的 AI 提示词。

    身材曲线（hourglass、紧身 tops 等）仅用于此处；勿写入 build_replace_prompt（内嵌替换）。

    background 控制背景与边缘两段：
    - "white"（默认）：纯白底 + razor-sharp 边缘，供下游 BFS 去白底（Gemini 路径，零漂移）。
    - "transparent"：要求透明背景 + 干净抠像边缘，供下游 preserve alpha 直贴
      （gpt-image 返回真 alpha PNG）。主体人像描述（身材/姿态/主题）两版完全一致。
    grade_hint: 分级尺度约束整段，薄转发；空串（默认）时零漂移。
    """
    # prompt 文本全部解耦到 core/model_prompt_config.json，本函数仅薄转发。
    # 解析优先级、性别铁律、background 切换逻辑与历史逐字一致（零漂移），改 prompt
    # 改 JSON 即可，不用动代码。
    from .model_prompt import build_corner_model_prompt
    return build_corner_model_prompt(product, page, background=background, grade_hint=grade_hint)


def _build_breakout_model_prompt(
    product: dict, page: dict, background: str = "transparent", grade_hint: str = ""
) -> str:
    """构建「突破式内嵌」半身透明人像的 AI 提示词（薄转发到 model_prompt）。

    与 _build_corner_model_prompt 同模式并列，但走**独立**的半身 prompt——强制
    half-body / upper-body 构图，供人物从内嵌框顶冲出。默认透明背景供抠图直贴。
    不复用、不改动 _build_corner_model_prompt。grade_hint 薄转发，空串零漂移。
    """
    from .model_prompt import build_breakout_model_prompt
    return build_breakout_model_prompt(product, page, background=background, grade_hint=grade_hint)


def _build_breakout_scene_model_prompt(
    product: dict, page: dict, background: str = "scene", grade_hint: str = ""
) -> str:
    """构建「突破式内嵌 · 单图变体」的实景人像 AI 提示词（薄转发到 model_prompt）。

    与 _build_breakout_model_prompt 同模式并列，但走**独立**的实景 prompt——人物头/上半身
    在画面上部、下半为贴合主题的真实场景背景，供半图抠图后上半透明冲出框顶、下半填框。
    不复用、不改动 _build_breakout_model_prompt / _build_corner_model_prompt。grade_hint 薄转发，空串零漂移。
    """
    from .model_prompt import build_breakout_scene_model_prompt
    return build_breakout_scene_model_prompt(product, page, background=background, grade_hint=grade_hint)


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
    """主生成：仅背景板；连续无缝的渐变底，带柔和空间感与点缀装饰，但中心留白。

    背景可变描述按三段组织：① 颜色（由 bg_fragment 驱动）② 空间感（渐变 + 极淡的
    半透明几何层次 / 光束 / 雾感）③ 装饰（星芒、光点、空心圆/菱形轮廓）。其中 ② ③
    是否注入取决于所选片段：片段已自带装饰/空间感（fragment_has_decor 命中）时跳过
    常驻 ② ③、只用片段自身，避免装饰双层叠加；纯配色片段才补 ② ③ 补足层次与点缀。
    装饰整体铺开、上方四角更密、往下渐稀，保持构图均衡不拥挤（中心不强制留白）。

    background_hint 由布局提供，替换默认的第 1 条规则正文，使 AI 背景与 PIL 图层
    的摆位保持一致。为 None 时回退默认（不预留任何顶部标题带）。

    bg_fragment 是背景 prompt 池里选中的「可变描述」片段，只驱动配色/渐变基调
    （背景已与主题解耦）。为 None/空时回退池子默认片段（_BUILTIN[0]）。ai_theme
    入参保留仅为调用点兼容，其三段背景字段不再被消费（贴纸仍走 ai_theme，在
    orchestrator 侧）。

    force_corner_overlay 不再影响背景：一套图共用同一张背景，不因某页带模特而改
    底图，模特融合交由 PIL 合成层处理。
    """
    page_name = page.get("page", "")
    pi = palette_index % len(BACKGROUND_PALETTES)
    palette = BACKGROUND_PALETTES[pi]
    elements = _theme_elements_for_page(product, page)
    rule_1_band = background_hint or (
        "Do NOT reserve, lighten, carve out, or treat any band/zone at the top (or "
        "anywhere) as a special slot (no text, no faces, no UI). Depth cues and "
        "decorations may spread across the whole plate, denser in the upper corners and "
        "thinning downward — just keep the overall composition balanced, not crowded."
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

    # 三段式背景描述：① 颜色（fragment 驱动）② 空间感 ③ 装饰。
    # fragment 已自带装饰/空间感（命中 _DECOR_KEYWORDS）时，跳过常驻 rule2/rule3，
    # 只用片段自身，避免装饰双层叠加过密；纯配色片段才补 rule2/rule3。
    has_decor = fragment_has_decor(fragment)

    background_color_block = (
        f"{BACKGROUND_COLOR_GUIDANCE} For this image use exactly this background style: {fragment} "
        "BATCH CONSISTENCY: This image is one of four pages in the same product set — "
        "use the IDENTICAL color family, hue range, and gradient style as the other "
        "pages in this set (no hue drift)."
    )
    rule_2_space = (
        "2. SPACE & DEPTH: Do NOT leave the plate flat or monotone. Build a soft sense of "
        "three-dimensional space using the SAME hue family as the color style above. "
        "Combine an ultra-premium seamless gradient with a FEW subtle, low-opacity depth "
        "cues chosen from: layered translucent geometric panels (large overlapping "
        "rounded rectangles / parallelograms), gentle diagonal light beams or a soft "
        "light streak, a faint radial sunburst or concentric arcs, and hazy atmospheric "
        "bokeh. Keep them tonal and barely-there, mostly toward the upper and edge areas "
        "but free to drift softly across the whole plate — never a hard edge or frame."
    )
    rule_3_decorations = (
        "3. DECORATIONS: Scatter a tasteful, glossy MIX of floating decorations that match "
        "the color style above. Pick a few complementary types (do NOT use all at once) "
        "from this menu, varying the mix for visual interest: twinkling four-point sparkle "
        "stars (a few larger glowing ones plus many tiny ones), delicate glowing stardust "
        "and light particles, soft luminous bokeh dots and translucent spheres, subtle "
        "halftone dot patterns, thin hollow circle outlines, and delicate hollow "
        "diamond/star outlines. Cluster them densely in the upper corners and let them "
        "thin out and drift sparsely across the rest of the plate, with organically varied "
        "sizes and positions. Keep them delicate and premium — never a fixed row or "
        "border, and never so dense that they crowd the composition."
    )
    if has_decor:
        # 片段自带装饰：只保留渐变基调与克制提醒，装饰细节交给片段本身。
        depth_decor_rules = (
            "2. Render the background style above as a smooth, ultra-premium seamless "
            "gradient, and include the decorative elements it describes — keep them "
            "delicate, glossy, and premium, with organically varied sizes and positions, "
            "never a fixed row or border, and never so dense that they crowd the "
            "composition."
        )
    else:
        depth_decor_rules = f"{rule_2_space}\n{rule_3_decorations}"

    return f"""Create a vertical 9:16 App Store marketing BACKGROUND PLATE ONLY for "{product['name'].split('--')[0].strip()}" ({product['type']}), page: {page_name}. Match high-quality "八级图" references: social, glossy, lively, premium, with strong visual hierarchy.{style_note}

{background_color_block}

CRITICAL — BACKGROUND MUST BE CONTINUOUS AND SEAMLESS:
- Do NOT draw any empty content slots, placeholder boxes, sharp UI frames, or white box placeholders that look like a spot where a screenshot / card / interface should sit.
- The background MUST be a continuous, seamless, and smooth gradient field spanning the entire canvas. Soft, whisper-faint translucent geometric panels and small decorative outlines (per the rules below) are welcome as depth/decoration, but they must stay barely-there and never read as a solid frame or a place to put content.
- A real smartphone mockup will be superimposed on top later via code, so your output should be a complete, unbroken abstract backdrop.
- Do NOT draw any app UI, screenshots, status bars, phone bezels, device shells, buttons, or interface layouts.

RULES (match 八级图步骤):
1. {rule_1_band}
{depth_decor_rules}
4. NO typography, text, or letters anywhere.

Output: a beautiful continuous background plate with a smooth gradient, gentle sense of depth, and tasteful floating sparkle/decoration accents (denser in the upper corners, thinning across the rest), 9:16, high resolution, balanced and uncrowded, with absolutely NO placeholder boxes or content slots.""".strip()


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
