"""预设维度模板。

参考 chatgpt-image 项目的维度体系（styles.json + _VARIATION_MATRIX），
为每个主题类型提供常见维度分类和示例选项，供设计师在工作区中快速初始化。
维度和选项都可以自由增删改。
"""

from __future__ import annotations

# ── 通用维度（所有主题共享）──

_COMMON_DIMENSIONS: list[dict] = [
    {
        "id": "style_direction",
        "name_zh": "风格方向",
        "description_zh": "整体视觉风格和渲染方式",
        "options": [
            {"id": "gradient_fill", "name_zh": "渐变填充", "prompt_fragment": "smooth gradient fill, vibrant color transitions, polished modern look"},
            {"id": "extrude_3d", "name_zh": "3D 挤出", "prompt_fragment": "bold 3D extruded letters with glossy highlights and dimensional depth"},
            {"id": "neon_glow", "name_zh": "霓虹发光", "prompt_fragment": "luminous neon glow outline, electric bright edges against a darker background"},
            {"id": "flat_solid", "name_zh": "扁平纯色", "prompt_fragment": "clean flat solid color fill, minimal shading, graphic simplicity"},
            {"id": "sticker_pop", "name_zh": "贴纸鼓包", "prompt_fragment": "thick layered outline, subtle drop shadow, peel-off sticker effect, bold colorful"},
        ],
    },
    {
        "id": "color_palette",
        "name_zh": "色彩方案",
        "description_zh": "主色调、配色倾向和色彩情绪",
        "options": [
            {"id": "candy_pastel", "name_zh": "糖果粉彩", "prompt_fragment": "vibrant pastel candy colors, soft pinks, blues, purples, glossy highlight overlays"},
            {"id": "neon_vivid", "name_zh": "霓虹鲜艳", "prompt_fragment": "vibrant neon saturated colors, electric pinks, cyans, high contrast energy"},
            {"id": "warm_sunset", "name_zh": "暖调夕阳", "prompt_fragment": "warm orange to pink gradient palette, golden highlights, inviting warmth"},
            {"id": "cool_ocean", "name_zh": "冷调海洋", "prompt_fragment": "cool blue to teal palette, fresh aqua tones, calm and modern feel"},
            {"id": "monochrome_bold", "name_zh": "单色大胆", "prompt_fragment": "single dominant color with black and white accents, bold contrast, graphic impact"},
        ],
    },
    {
        "id": "background_style",
        "name_zh": "背景风格",
        "description_zh": "背景的处理方式、颜色和氛围",
        "options": [
            {"id": "gradient_soft", "name_zh": "柔和渐变", "prompt_fragment": "soft gradient background, smooth color transition, dreamy atmosphere"},
            {"id": "solid_vibrant", "name_zh": "纯色鲜明", "prompt_fragment": "solid vibrant single-color background, clean and bold, high contrast with foreground"},
            {"id": "cosmic_dark", "name_zh": "宇宙深空", "prompt_fragment": "deep purple-blue cosmic background with scattered stars and subtle nebula glow"},
            {"id": "radial_burst", "name_zh": "放射光芒", "prompt_fragment": "radial light burst background, energetic rays emanating from center, dynamic feel"},
        ],
    },
    {
        "id": "decorative_elements",
        "name_zh": "装饰点缀",
        "description_zh": "散落的装饰元素，如星星、气泡、线条等",
        "options": [
            {"id": "sparkle_stars", "name_zh": "星星闪烁", "prompt_fragment": "scattered small sparkling stars, four-pointed starbursts, glowing dots"},
            {"id": "bubbles_bokeh", "name_zh": "气泡光斑", "prompt_fragment": "floating glossy bubbles, soft bokeh light circles, dreamy particles"},
            {"id": "confetti", "name_zh": "彩色纸屑", "prompt_fragment": "colorful confetti dots, geometric shapes, festive scattered elements"},
            {"id": "minimal_clean", "name_zh": "极简干净", "prompt_fragment": "minimal decorations, clean negative space, no scattered elements"},
        ],
    },
]

# ── 文字 Logo 专用维度 ──

_WORD_DIMENSIONS: list[dict] = [
    {
        "id": "text_form",
        "name_zh": "文字造型",
        "description_zh": "字母的形态、粗细和基本字形",
        "options": [
            {"id": "bubble_rounded", "name_zh": "泡泡圆润", "prompt_fragment": "rounded bubbly plump letterforms, soft inflated balloon-like shapes, playful and friendly"},
            {"id": "bold_geometric", "name_zh": "粗体几何", "prompt_fragment": "bold geometric sans-serif letterforms, clean edges, strong modern presence"},
            {"id": "script_flowing", "name_zh": "手写流畅", "prompt_fragment": "flowing script letterforms, connected cursive style, elegant and dynamic movement"},
            {"id": "chunky_slab", "name_zh": "厚重板式", "prompt_fragment": "chunky thick slab letterforms, heavy weight, impactful and grounded presence"},
        ],
    },
    {
        "id": "text_effect",
        "name_zh": "文字效果",
        "description_zh": "应用在文字上的视觉效果和处理",
        "options": [
            {"id": "glossy_gradient", "name_zh": "光泽渐变", "prompt_fragment": "glossy gradient fill on letters, candy-like sheen, subtle highlight reflections"},
            {"id": "outline_stroke", "name_zh": "描边勾勒", "prompt_fragment": "thick colored outline stroke around letters, white inner fill, sticker-like definition"},
            {"id": "shadow_depth", "name_zh": "阴影立体", "prompt_fragment": "prominent drop shadow creating dimensional depth, layered shadow effect"},
            {"id": "metallic_shine", "name_zh": "金属光泽", "prompt_fragment": "metallic sheen on letter surfaces, reflective chrome or gold finish"},
        ],
    },
]

# ── 卡通 Logo 专用维度 ──

_CARTOON_DIMENSIONS: list[dict] = [
    {
        "id": "character_type",
        "name_zh": "角色类型",
        "description_zh": "主体 IP 形象的种类",
        "options": [
            {"id": "cute_animal", "name_zh": "萌系动物", "prompt_fragment": "cute kawaii animal mascot, round body, big expressive eyes, friendly character"},
            {"id": "ghost_blob", "name_zh": "幽灵/团子", "prompt_fragment": "adorable ghost or blob creature, simple rounded silhouette, minimal features, charming"},
            {"id": "anthro_object", "name_zh": "拟人物体", "prompt_fragment": "anthropomorphic everyday object with face and limbs, playful character design"},
        ],
    },
    {
        "id": "expression",
        "name_zh": "表情动态",
        "description_zh": "角色的面部表情和情绪",
        "options": [
            {"id": "happy_cheerful", "name_zh": "开心快乐", "prompt_fragment": "happy cheerful expression, wide smile, bright sparkling eyes"},
            {"id": "winking_playful", "name_zh": "俏皮眨眼", "prompt_fragment": "winking playfully, one eye closed, mischievous charming smile"},
            {"id": "surprised_excited", "name_zh": "惊喜兴奋", "prompt_fragment": "surprised excited expression, wide open eyes, small open mouth, energetic"},
        ],
    },
    {
        "id": "framing",
        "name_zh": "取景构图",
        "description_zh": "角色在画面中的取景方式",
        "options": [
            {"id": "big_head_closeup", "name_zh": "大头特写", "prompt_fragment": "big-head close-up filling most of the frame, face as focal point"},
            {"id": "full_body", "name_zh": "全身展示", "prompt_fragment": "full-body view, entire character visible head to toe, centered and balanced"},
            {"id": "corner_peek", "name_zh": "角落探出", "prompt_fragment": "character peeking from corner or edge, playful partial reveal, dynamic composition"},
        ],
    },
]

# ── 美妆 Logo 专用维度 ──

_BEAUTY_DIMENSIONS: list[dict] = [
    {
        "id": "figure_style",
        "name_zh": "人物风格",
        "description_zh": "人物的绘制风格",
        "options": [
            {"id": "anime_portrait", "name_zh": "动漫肖像", "prompt_fragment": "anime-style portrait, large expressive eyes, stylized hair, soft shading"},
            {"id": "silhouette_elegant", "name_zh": "剪影优雅", "prompt_fragment": "elegant silhouette figure, clean outline, minimal detail, sophisticated shape"},
        ],
    },
    {
        "id": "beauty_mood",
        "name_zh": "美妆氛围",
        "description_zh": "整体的美学调性",
        "options": [
            {"id": "glamorous", "name_zh": "华丽璀璨", "prompt_fragment": "glamorous sparkling aesthetic, luxury feel, golden shimmer accents"},
            {"id": "natural_fresh", "name_zh": "自然清新", "prompt_fragment": "natural fresh look, soft botanical elements, gentle earth-tone palette"},
            {"id": "bold_edgy", "name_zh": "前卫大胆", "prompt_fragment": "bold edgy aesthetic, high contrast, dramatic lighting, modern urban vibe"},
        ],
    },
]

# ── 主题 → 维度映射 ──

_THEME_TEMPLATES: dict[str, list[dict]] = {
    "word": _COMMON_DIMENSIONS + _WORD_DIMENSIONS,
    "cartoon": _COMMON_DIMENSIONS + _CARTOON_DIMENSIONS,
    "beauty": _COMMON_DIMENSIONS + _BEAUTY_DIMENSIONS,
    "fruit": _COMMON_DIMENSIONS + _WORD_DIMENSIONS,
    "flat_social": _COMMON_DIMENSIONS + _CARTOON_DIMENSIONS,
}

# 不在上面列表的主题统一用通用维度
_DEFAULT_TEMPLATE = _COMMON_DIMENSIONS


def get_templates(theme: str) -> list[dict]:
    """获取主题对应的维度模板列表。"""
    return _THEME_TEMPLATES.get(theme, _DEFAULT_TEMPLATE)


def get_all_unique_templates() -> list[dict]:
    """获取所有不重复的维度模板（按 ID 去重，通用维度优先）。"""
    seen: set[str] = set()
    result: list[dict] = []
    all_pools = [_COMMON_DIMENSIONS, _WORD_DIMENSIONS, _CARTOON_DIMENSIONS, _BEAUTY_DIMENSIONS]
    for pool in all_pools:
        for dim in pool:
            if dim["id"] not in seen:
                seen.add(dim["id"])
                result.append(dim)
    return result


def get_all_dimension_ids(theme: str) -> list[str]:
    """获取主题下所有预设维度的 ID 列表（用于引导 AI 分析对齐）。"""
    return [dim["id"] for dim in get_templates(theme)]


def get_dimension_names(theme: str) -> dict[str, str]:
    """获取 {id: name_zh} 映射（用于分析提示词）。"""
    return {dim["id"]: dim["name_zh"] for dim in get_templates(theme)}
