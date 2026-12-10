import glob
import hashlib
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
    "Choose ONE of these vibrant duo combinations: "
    # 暖色系（原有 4 组）
    "orange↔pink (analogous 同类色), orange↔red (analogous 同类色), "
    "orange↔purple (intermediate 中差色), pink↔blue (complementary 互补色), "
    # ↓ 冷色系撞色（补现池空缺）
    "cyan↔purple (complementary 互补色), teal↔blue (analogous 同类色), "
    "mint↔sky-blue (analogous 同类色), blue↔violet (intermediate 中差色), "
    # ↓ 高对比互补撞色（视觉冲击最强）
    "yellow↔purple (complementary 互补色), green↔magenta (complementary 互补色), "
    "cyan↔coral (complementary 互补色), lime↔pink (complementary 互补色). "
    "Blend the two hues into a smooth, premium gradient while "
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


# ─────────────────────────────────────────────────────────────────────────────
# 背景装饰「随机清单」骨架（plan bg-diversity/01 起）
#
# 历史上 rule_2（空间感）/ rule_3（装饰）是两段字字固定的字符串，100 张图收到完全
# 一样的装饰指令。这里把它们拆成「清单 + 拼装」：每条 rule 由「前缀 + 从清单里挑几项
# 拼成的菜单 + 分布语 + 后缀」组成。清单必须**包含现有全部措辞**——把整份清单按原
# 顺序全量拼装，即逐字还原改动前的老字符串（见 _build_rule_2_space / _rule_3 的
# 「canonical」分支），故不带任何新维度（bright 档）时输出与改动前一致，零回归。
#
# 非 bright 档（dark_contrast / deep_moody 等）才启用 rng.sample 随机抽取，rng 由
# variant 派生：同一套可复现、跨套抽到不同装饰组合。后续 plan 只需往下面的清单
# 追加取值即可，无需再改拼装逻辑。
# ─────────────────────────────────────────────────────────────────────────────

# rule_2 空间感：可选「深度线索」清单（默认=现有全部措辞，全量按序拼装即老字符串）。
_SPACE_DEPTH_CUES = (
    "layered translucent geometric panels (large overlapping rounded rectangles / parallelograms)",
    "gentle diagonal light beams or a soft light streak",
    "a faint radial sunburst or concentric arcs",
    "hazy atmospheric bokeh",
)
_SPACE_PREFIX = (
    "2. SPACE & DEPTH: Do NOT leave the plate flat or monotone. Build a soft sense of "
    "three-dimensional space using the SAME hue family as the color style above. "
    "Combine an ultra-premium seamless gradient with a FEW subtle, low-opacity depth "
    "cues chosen from: "
)
_SPACE_SUFFIX = (
    " Keep them tonal and barely-there, mostly toward the upper and edge areas "
    "but free to drift softly across the whole plate — never a hard edge or frame."
)

# rule_3 装饰：可选「装饰母题」清单 + 「分布」清单（默认项=现有措辞）。
# 本图（背景.png）贡献：母题「实心柔焦爱心 bokeh」、分布「四角聚集」。
_DECOR_MOTIFS = (
    "twinkling four-point sparkle stars (a few larger glowing ones plus many tiny ones)",
    "delicate glowing stardust and light particles",
    "soft luminous bokeh dots and translucent spheres",
    "subtle halftone dot patterns",
    "thin hollow circle outlines",
    "delicate hollow diamond/star outlines",
    # ↓ 后续 plan 追加的母题取值
    "a large soft-focus solid bokeh heart glowing in one upper corner",
    # 背景1.png：极淡的线稿轮廓母题（勾边非实心，如爱心）
    "a delicate line-art outline motif (e.g. a barely-there hollow heart contour)",
)
_DECOR_DISTRIBUTIONS = (
    # 默认分布（改动前 rule_3 的原文）
    "Cluster them densely in the upper corners and let them thin out and drift "
    "sparsely across the rest of the plate",
    # ↓ 后续 plan 追加的分布取值（背景.png：四角聚集）
    "Cluster them tightly in the four corners and along the upper edge, leaving the "
    "center and lower area cleaner",
    # 背景1.png：满屏均匀铺开（分布轴的另一端）
    "Scatter them evenly across the full frame — corners, center and lower area alike "
    "— for a balanced all-over spread",
)
# 装饰密度档（plan 02 建）：index 0 = 默认（不追加密度语，canonical 零回归）；
# 后续 plan 往这里追加密度取值。dense 档来自 背景1.png（大量小星点 + 细光尘 + 少量大辉光星）。
_DECOR_DENSITIES = (
    "",  # 默认：不追加任何密度语（逐字还原老字符串）
    " Lean toward a richer, more layered density — plenty of tiny points and fine "
    "light dust with a few larger glowing accents — while still keeping every element "
    "delicate and premium.",
)
_DECOR_PREFIX = (
    "3. DECORATIONS: Scatter a tasteful, glossy MIX of floating decorations that match "
    "the color style above. Pick a few complementary types (do NOT use all at once) "
    "from this menu, varying the mix for visual interest: "
)
_DECOR_SUFFIX = (
    ", with organically varied sizes and positions. Keep them delicate and premium — "
    "never a fixed row or border, and never so dense that they crowd the composition."
)

# bg_lightness 明度基调 → 追加的明度指令（bright 不追加任何文本，零回归）。
BG_LIGHTNESS_IDS = ("bright", "dark_contrast", "deep_moody", "bright_top_fade", "corner_glow", "vertical_valley", "vertical_crest", "corner_shadow", "horizontal_sweep")
# id→中文名映射：单一真源，供 API/前端展示预览抽到的明度档（键与 BG_LIGHTNESS_IDS 一一对应）。
BG_LIGHTNESS_LABELS = {
    "bright": "明亮基线",
    "dark_contrast": "暗顶亮底",
    "deep_moody": "压暗低调",
    "bright_top_fade": "亮顶暗底",
    "corner_glow": "对角辉光",
    "vertical_valley": "纵向谷形",
    "vertical_crest": "纵向脊峰",
    "corner_shadow": "对角阴影",
    "horizontal_sweep": "横向扫掠",
}
_BG_LIGHTNESS_FRAGMENTS = {
    "dark_contrast": (
        " LIGHTNESS TONE: render a strong VERTICAL brightness contrast within this "
        "single hue family — a deep, near-dark shade of the hue at the very top, "
        "gradually and smoothly brightening into a vivid, luminous version of the "
        "same hue toward the bottom (dark-to-bright, top-to-bottom; do NOT switch to "
        "a different hue, only vary the lightness)."
    ),
    "deep_moody": (
        " LIGHTNESS TONE: keep the whole plate in a deep, moody, dimmed-down register "
        "of this hue — rich, low-key and premium overall, avoiding any bright, "
        "washed-out or overexposed areas."
    ),
    # 背景10.png：纵向「亮顶→暗底」渐变（与 dark_contrast 方向相反）。
    "bright_top_fade": (
        " LIGHTNESS TONE: render a smooth VERTICAL brightness fade within this single "
        "hue family — a bright, luminous version of the hue across the top, gradually "
        "and softly deepening into a rich, darker shade of the SAME hue toward the "
        "bottom (bright-to-dark, top-to-bottom; do NOT switch to a different hue, only "
        "vary the lightness)."
    ),
    # 背景13.png：对角/角落渐变——暗的上方角落 → 明亮的对侧下角，方向为对角线
    #（区别于 dark_contrast/bright_top_fade 的纯纵向，也区别于 deep_moody 的无方向压暗）。
    "corner_glow": (
        " LIGHTNESS TONE: render a smooth DIAGONAL brightness gradient within this "
        "single hue family — a deep, near-dark shade of the hue in one upper corner, "
        "blooming softly and gradually across the plate into a bright, luminous glow of "
        "the SAME hue in the opposite lower corner (dark corner to bright corner, along "
        "a diagonal; do NOT switch to a different hue, only vary the lightness)."
    ),
    # 背景21.png：纵向对称「谷」形——亮顶 + 亮底、竖直中段是同色相里最深/最饱和的段
    #（区别于 dark_contrast/bright_top_fade 的单调纵向、corner_glow 的对角、deep_moody 的无方向压暗）。
    "vertical_valley": (
        " LIGHTNESS TONE: render a symmetric VERTICAL valley within this single hue "
        "family — a bright, luminous version of the hue across BOTH the top and the "
        "bottom edges, deepening smoothly toward the vertical middle into the richest, "
        "most saturated shade of the SAME hue (bright top and bright bottom framing a "
        "deep center band; do NOT switch to a different hue, only vary the lightness and "
        "saturation)."
    ),
    # 背景22.png：纵向对称「脊峰」形——深饱和顶缘 + 深饱和底缘，中间偏上是同色相里
    # 最淡/最亮的一段脊峰（vertical_valley 的镜像：深边缘夹亮内脊，而非亮边缘夹深中段）。
    # 亮暗由饱和度驱动（value 几乎全 1.0），区别于单调纵向 dark_contrast/bright_top_fade、
    # 无方向 deep_moody、对角 corner_glow、以及反相的 vertical_valley。
    "vertical_crest": (
        " LIGHTNESS TONE: render a symmetric VERTICAL crest within this single hue "
        "family — a deep, richly saturated shade of the hue across BOTH the top and the "
        "bottom edges, softening smoothly toward the upper-middle into the palest, most "
        "luminous version of the SAME hue (deep saturated top and bottom framing a "
        "bright pale crest band above center; do NOT switch to a different hue, only vary "
        "the lightness and saturation)."
    ),
    # 背景26.png：对角/角落渐变——明亮的上方角落 → 深暗的对侧下角，方向为对角线。
    # 是 corner_glow 的反相（亮上角→暗对下角，而非暗上角→亮对下角），恰如
    # bright_top_fade 之于 dark_contrast。区别于纯纵向 dark_contrast/bright_top_fade、
    # 对称纵向 vertical_valley/vertical_crest、无方向压暗 deep_moody。
    "corner_shadow": (
        " LIGHTNESS TONE: render a smooth DIAGONAL brightness gradient within this "
        "single hue family — a bright, luminous, pale glow of the hue in one upper "
        "corner, deepening softly and gradually across the plate into a deep, near-dark "
        "richly saturated shade of the SAME hue in the opposite lower corner (bright "
        "corner to dark corner, along a diagonal; do NOT switch to a different hue, only "
        "vary the lightness and saturation)."
    ),
    # 背景9.png：纯横向 left→right 明度渐变——亮的左缘 → 暗的右缘（plane fit
    # dLum/dX≈-42 远大于 dLum/dY≈+9，左侧在顶/底两行都更亮，故是横向而非对角）。
    # 是本系列首个「横向」方向：区别于纯纵向 dark_contrast/bright_top_fade、对角
    # corner_glow/corner_shadow、对称纵向 vertical_valley/vertical_crest、无方向 deep_moody。
    "horizontal_sweep": (
        " LIGHTNESS TONE: render a smooth HORIZONTAL brightness sweep within this single "
        "hue family — a bright, luminous version of the hue down the entire LEFT edge, "
        "gradually and softly deepening into a rich, darker shade of the SAME hue toward "
        "the RIGHT edge (bright-to-dark, left-to-right, uniform top to bottom; do NOT "
        "switch to a different hue, only vary the lightness)."
    ),
}

# bg_light_texture 光纹理方向（调度器维度，plan 02 建）：新的正交轴，描述贯穿画面的
# 柔和光纹走向。"none"（默认）不追加任何文本、零回归；其余档追加一句极淡光纹指令，
# 叠加在配色/明度之上（不 replace）。vertical_veil 来自 背景1.png（纵向光丝/光帘）。
# radial_vignette 来自 背景27.png：radial_sunburst 的反相——中心最暗、向四边缘渐亮。
BG_LIGHT_TEXTURE_IDS = ("none", "vertical_veil", "radial_sunburst", "diagonal_beam", "radial_vignette")
# id→中文名映射：单一真源，供 API/前端展示预览抽到的光纹理档（键与 BG_LIGHT_TEXTURE_IDS 一一对应）。
BG_LIGHT_TEXTURE_LABELS = {
    "none": "无光纹",
    "vertical_veil": "纵向光帘",
    "radial_sunburst": "放射光芒",
    "diagonal_beam": "斜向光束",
    "radial_vignette": "向心晕影",
}
_BG_LIGHT_TEXTURE_FRAGMENTS = {
    "vertical_veil": (
        " LIGHT TEXTURE: weave in whisper-faint VERTICAL light veils — soft top-to-bottom "
        "light filaments / curtains of light running down the plate — kept extremely "
        "subtle and tonal, never hard streaks."
    ),
    "radial_sunburst": (
        " LIGHT TEXTURE: weave in a whisper-faint RADIAL sunburst / concentric glow "
        "emanating softly from one area, kept extremely subtle and tonal, never a hard "
        "burst."
    ),
    "diagonal_beam": (
        " LIGHT TEXTURE: weave in whisper-faint DIAGONAL light beams crossing the plate "
        "at a gentle angle, kept extremely subtle and tonal, never hard streaks."
    ),
    # 背景27.png：与 radial_sunburst 相反的向心晕影——中心最暗，明度沿半径向四周边缘
    # 平滑抬升（inverse vignette），整体仍是深暗低调，仅在边缘泛出柔光。
    "radial_vignette": (
        " LIGHT TEXTURE: weave in a whisper-faint RADIAL vignette — the very centre "
        "kept darkest and the glow rising softly and concentrically toward the outer "
        "edges/corners (an inverse vignette, opposite of a centre bloom), kept extremely "
        "subtle and tonal, never a hard ring."
    ),
}

# bg_pattern 规则图案铺底（调度器维度）：与明度/光纹理正交的又一独立轴，描述一层
# **规则等距重复**的图案（网格 / 阵列），铺满上半屏、往下平滑淡出（还原 背景4.png 那种
# 整齐星星网格）。这与 rule_3 的「有机散布、绝不成行成边框」的自由装饰**语义相反**——
# 故每档 fragment 都显式声明「这是刻意的规则平铺、不受上文装饰的 never-a-row 约束」，
# 避免与 _DECOR_SUFFIX 自相矛盾。"none"（默认）不追加任何文本、零回归；其余档追加一句
# 极淡如水印的规则图案指令，叠加在配色/明度/光纹理之上（不 replace）。
BG_PATTERN_IDS = ("none", "star_grid", "dot_grid", "halftone_grid", "halftone_horizontal", "heart_grid", "checker_grid")
# id→中文名映射：单一真源，供 API/前端展示预览抽到的图案档（键与 BG_PATTERN_IDS 一一对应）。
BG_PATTERN_LABELS = {
    "none": "无图案",
    "star_grid": "星星网格",
    "dot_grid": "波点网格",
    "halftone_grid": "半调网点",
    "halftone_horizontal": "横向半调网点",
    "heart_grid": "爱心网格",
    "checker_grid": "棋盘格纹",
}
# 每档措辞共用同一套「极淡水印感 + 上半屏铺满往下淡出 + 明确许可规则平铺」骨架，
# 仅替换重复的图案单元；同色系、绝不喧宾夺主。
_BG_PATTERN_FRAGMENTS = {
    "star_grid": (
        " REGULAR PATTERN OVERLAY: tile a watermark-faint, evenly-spaced repeating GRID "
        "of small soft five-point stars across the upper portion of the plate, densest "
        "near the top and fading smoothly to nothing toward the lower area. Keep it "
        "tonal and same-hue like a subtle watermark, never competing with the gradient. "
        "This regular tiled grid is intentional and is explicitly EXEMPT from the "
        "'never a fixed row' rule above — it SHOULD read as a neat, evenly-spaced array."
    ),
    "dot_grid": (
        " REGULAR PATTERN OVERLAY: tile a watermark-faint, evenly-spaced repeating GRID "
        "of small round polka dots across the upper portion of the plate, densest near "
        "the top and fading smoothly to nothing toward the lower area. Keep it tonal and "
        "same-hue like a subtle watermark, never competing with the gradient. This "
        "regular tiled grid is intentional and is explicitly EXEMPT from the 'never a "
        "fixed row' rule above — it SHOULD read as a neat, evenly-spaced array."
    ),
    "halftone_grid": (
        " REGULAR PATTERN OVERLAY: tile a watermark-faint, evenly-spaced HALFTONE dot "
        "array across the upper portion of the plate, with dots gradually shrinking and "
        "fading from the top toward the lower area (a classic halftone gradient). Keep "
        "it tonal and same-hue like a subtle watermark, never competing with the "
        "gradient. This regular tiled array is intentional and is explicitly EXEMPT from "
        "the 'never a fixed row' rule above — it SHOULD read as a neat, evenly-spaced array."
    ),
    "halftone_horizontal": (
        " REGULAR PATTERN OVERLAY: tile a watermark-faint, evenly-spaced HALFTONE dot "
        "array running SIDEWAYS across the plate, with dots largest and densest on the "
        "brighter side and gradually shrinking and fading toward the opposite (darker) "
        "side (a classic halftone gradient sweeping horizontally, left to right). Keep "
        "it tonal and same-hue like a subtle watermark, never competing with the "
        "gradient. This regular tiled array is intentional and is explicitly EXEMPT from "
        "the 'never a fixed row' rule above — it SHOULD read as a neat, evenly-spaced array."
    ),
    "heart_grid": (
        " REGULAR PATTERN OVERLAY: tile a watermark-faint, evenly-spaced repeating GRID "
        "of small soft hearts across the upper portion of the plate, densest near the "
        "top and fading smoothly to nothing toward the lower area. Keep it tonal and "
        "same-hue like a subtle watermark, never competing with the gradient. This "
        "regular tiled grid is intentional and is explicitly EXEMPT from the 'never a "
        "fixed row' rule above — it SHOULD read as a neat, evenly-spaced array."
    ),
    "checker_grid": (
        " REGULAR PATTERN OVERLAY: tile a watermark-faint, evenly-spaced CHECKERBOARD / "
        "diamond lattice grid of small square (or diagonally-set) tiles across the upper "
        "portion of the plate, densest near the top edge and fading smoothly to nothing "
        "toward the lower area. Keep it tonal and same-hue like a subtle watermark, never "
        "competing with the gradient. This regular tiled grid is intentional and is "
        "explicitly EXEMPT from the 'never a fixed row' rule above — it SHOULD read as a "
        "neat, evenly-spaced checkerboard array."
    ),
}

# 图案出现频率控制：主流程 _pick_variant_styles 与预览 preview_bg_prompt 兜底随机时，
# 都按此**加权池**抽 bg_pattern，而非在 BG_PATTERN_IDS 上等概率（否则 none 仅占 1/7≈14%，
# 图案几乎每套必带）。设计意图：大多数背景保持素净、图案作偶发点缀，故把「无图案」提到 ~50%。
# 实现：把 "none" 复制成「与图案档数量相等」的份数，与各图案档并列——none 份数 = 图案档数
# → none 占 50%、6 个图案合计占 50%（每档约 8.3%）。此写法**自适应**：增删图案档时 none 份数
# 自动跟随、50% 比例恒定，无需手改。主流程 _dedup_picker 不放回洗牌一轮即精确 50/50 且保留
# 套间去重；预览 random.choice 独立采样期望 50%。要调整频率只改这里的份数倍率即可。
_BG_PATTERN_MOTIFS = tuple(p for p in BG_PATTERN_IDS if p != "none")  # 6 个非 none 图案档
BG_PATTERN_WEIGHTED_POOL = ("none",) * len(_BG_PATTERN_MOTIFS) + _BG_PATTERN_MOTIFS


def _oxford_join(items: list[str]) -> str:
    """把清单项拼成 "a, b, and c"（单项直出、双项用 " and "），复现老字符串的连接风格。"""
    if len(items) == 1:
        return items[0]
    if len(items) == 2:
        return f"{items[0]} and {items[1]}"
    return ", ".join(items[:-1]) + ", and " + items[-1]


def _build_rule_2_space(rng: random.Random | None) -> str:
    """空间感规则。rng=None → 全量按序拼装（逐字还原老字符串）；否则 rng.sample 抽 2~3 项。"""
    if rng is None:
        cues = list(_SPACE_DEPTH_CUES)
    else:
        k = rng.randint(2, min(3, len(_SPACE_DEPTH_CUES)))
        cues = rng.sample(list(_SPACE_DEPTH_CUES), k)
    return f"{_SPACE_PREFIX}{_oxford_join(cues)}.{_SPACE_SUFFIX}"


def _build_rule_3_decorations(rng: random.Random | None) -> str:
    """装饰规则。rng=None → 全量按序拼装 + 默认分布 + 默认密度（逐字还原老字符串）；否则 rng.sample 抽项。"""
    if rng is None:
        motifs = list(_DECOR_MOTIFS[:6])  # 老字符串只含前 6 项（不含后续追加母题）
        distribution = _DECOR_DISTRIBUTIONS[0]
        density = _DECOR_DENSITIES[0]  # 默认档 = 空串，零回归
    else:
        k = rng.randint(3, min(5, len(_DECOR_MOTIFS)))
        motifs = rng.sample(list(_DECOR_MOTIFS), k)
        distribution = rng.choice(list(_DECOR_DISTRIBUTIONS))
        density = rng.choice(list(_DECOR_DENSITIES))
    return f"{_DECOR_PREFIX}{_oxford_join(motifs)}. {distribution}{_DECOR_SUFFIX}{density}"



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
    """按图序与方案号轮换选取一张模特参考图，跳过黑名单。

    池里还有未被拉黑的图时，不会抽中黑名单。全部被拉黑时才退回原池，避免无图可出。
    """
    from .model_blacklist import blacklisted_refs

    gender = _gender_for_index(index)
    refs = _model_refs(gender)
    if not refs:
        return None
    usable = [path for path in refs if path not in blacklisted_refs()] or refs
    return usable[(index - 1 + variant) % len(usable)]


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

    采用耗尽集（累计被确认选用 >= 3 次的参考图，见 model_usage）与黑名单同级：
    并入 exclude 硬剔除、且永久不参与回退补齐，让模特雨露均沾、缓解多套撞脸。
    """
    from .model_blacklist import blacklisted_refs
    from .model_usage import exhausted_refs

    r = rng or random
    pool = list(_model_refs(gender))
    if not pool:
        return []
    # 硬剔除集：内容审核黑名单 ∪ 采用耗尽集。两者都永久不参与回退补齐。
    blacklist = blacklisted_refs() | exhausted_refs()
    excluded = set(exclude or ()) | blacklist
    avail = [p for p in pool if p not in excluded]
    picks: list[str] = []
    if avail:
        k = min(n, len(avail))
        picks.extend(r.sample(avail, k))
    if len(picks) < n:
        # 池不足：剩余名额从整池随机可重复补齐（优雅回退，不报错）。
        # 黑名单+采用耗尽图永久不参与补齐（区别于跨套 exclude——后者仅尽量避开、允许
        # 回退复用）；若剔除后整池为空，退回原整池以保证仍能出图不报错。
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
        # 不发 HARM_CATEGORY_IMAGE_*：官方 SDK 认识这些枚举，但 aaai 等中转站
        # protobuf 不认，请求会 400 Invalid value at 'safety_settings[4].category'。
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
    bg_lightness: str | None = None,
    bg_light_texture: str | None = None,
    bg_pattern: str | None = None,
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

    bg_lightness 是「明度基调」调度器维度：None/"bright"（默认）→ 不追加任何明度
    文本、且 rule_2/rule_3 走全量按序拼装，输出与本维度引入前逐字一致（零回归）；
    "dark_contrast" → 追加一句纵向「深暗顶→亮底」的明度指令，叠加在配色 fragment
    之上（不 replace）；"deep_moody" → 追加整体压暗指令。非 bright 档同时激活 rng.sample
    随机装饰拼装，rng 由 variant 派生（同套可复现、跨套抽到不同装饰组合）。

    bg_light_texture 是「光纹理方向」调度器维度：None/"none"（默认）→ 不追加任何文本
    （零回归）；"vertical_veil" / "radial_sunburst" / "diagonal_beam" → 各追加一句极淡的
    光纹理指令，叠加在配色/明度之上（不 replace）。

    bg_pattern 是「规则图案铺底」调度器维度：None/"none"（默认）→ 不追加任何文本
    （零回归）；"star_grid" / "dot_grid" / "halftone_grid" / "heart_grid" / "checker_grid"
    → 各追加一句极淡如水印的规则重复图案指令（铺满上半屏往下淡出），与明度/光纹理正交，
    只叠加不 replace、不碰 rng。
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

    # 明度基调（调度器维度）：bright / 缺省 → 不追加任何明度文本、且 rule2/3 走全量按序
    # 拼装（rng=None）逐字还原老字符串（零回归基线）。非 bright 档才追加一句纵向/整体
    # 明度指令，并激活 rng.sample 随机装饰拼装（rng 由 variant 派生：同套可复现、跨套不同）。
    lightness = (bg_lightness or "bright").strip().lower()
    lightness_fragment = _BG_LIGHTNESS_FRAGMENTS.get(lightness, "")
    # 光纹理方向（调度器维度）：none/缺省 → 不追加文本（零回归）；否则追加极淡光纹指令。
    light_texture = (bg_light_texture or "none").strip().lower()
    light_texture_fragment = _BG_LIGHT_TEXTURE_FRAGMENTS.get(light_texture, "")
    # 规则图案铺底（调度器维度）：none/缺省 → 不追加文本（零回归）；否则追加一句极淡的
    # 规则重复图案指令，与明度/光纹理正交，同样只叠加不 replace、不碰 rng。
    pattern = (bg_pattern or "none").strip().lower()
    pattern_fragment = _BG_PATTERN_FRAGMENTS.get(pattern, "")
    rng = None
    if lightness in _BG_LIGHTNESS_FRAGMENTS:
        seed = int(hashlib.sha1(f"{variant}|{lightness}".encode("utf-8")).hexdigest(), 16)
        rng = random.Random(seed)

    background_color_block = (
        f"{BACKGROUND_COLOR_GUIDANCE} For this image use exactly this background style: {fragment} "
        "BATCH CONSISTENCY: This image is one of four pages in the same product set — "
        "use the IDENTICAL color family, hue range, and gradient style as the other "
        "pages in this set (no hue drift)."
        f"{lightness_fragment}"
        f"{light_texture_fragment}"
        f"{pattern_fragment}"
    )
    rule_2_space = _build_rule_2_space(rng)
    rule_3_decorations = _build_rule_3_decorations(rng)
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
