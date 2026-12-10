"""背景多样性 plan bg-diversity/01：明度基调维度 + rule_2/3 随机清单骨架。

守护三件事：
- 零回归：bg_lightness=bright（默认）时 build_background_prompt 与「全量按序拼装」
  的老字符串逐字一致（_build_rule_2_space(None) / _build_rule_3_decorations(None)）。
- dark_contrast 档往背景 prompt 追加一句纵向「深暗顶→亮底」明度指令。
- rule_2/3 在非 bright 档下由 rng.sample 抽取，跨 variant 抽到不同装饰组合、同 variant 可复现。
"""
from __future__ import annotations

from core.prompt_builder import (
    build_background_prompt,
    _build_rule_2_space,
    _build_rule_3_decorations,
    BG_LIGHTNESS_IDS,
)

_PRODUCT = {"name": "DemoApp--x", "type": "social app", "intro": ""}
_PAGE = {"page": "首页", "index": 1, "title": "欢迎"}
_PLAIN = (
    "A smooth vertical gradient from vibrant sky blue to rich purple-violet, "
    "clean modern minimalist."
)


def test_canonical_rules_are_full_menu_in_order():
    """rng=None → 全量按序拼装，即老 rule_2/rule_3 的逐字复现（零回归基线）。"""
    r2 = _build_rule_2_space(None)
    r3 = _build_rule_3_decorations(None)
    # 关键锚点：结构不变、菜单全量
    assert r2.startswith("2. SPACE & DEPTH:")
    assert "layered translucent geometric panels" in r2
    assert "hazy atmospheric bokeh." in r2
    assert r3.startswith("3. DECORATIONS:")
    assert "twinkling four-point sparkle stars" in r3
    assert "delicate hollow diamond/star outlines" in r3
    # 默认分布：四角更密往下渐稀（老措辞）
    assert "Cluster them densely in the upper corners" in r3
    # 老菜单不含后续 plan 追加的母题（爱心 bokeh 只在随机档才可能出现）
    assert "solid bokeh heart" not in r3


def test_bright_default_zero_regression():
    """bg_lightness 缺省 / bright → prompt 与「全量拼装」逐字一致，不含明度指令。"""
    default = build_background_prompt(_PRODUCT, _PAGE, variant=0, bg_fragment=_PLAIN)
    explicit = build_background_prompt(
        _PRODUCT, _PAGE, variant=0, bg_fragment=_PLAIN, bg_lightness="bright"
    )
    assert default == explicit
    assert "LIGHTNESS TONE" not in default
    # 内嵌了全量按序的老 rule2/rule3
    assert _build_rule_2_space(None) in default
    assert _build_rule_3_decorations(None) in default


def test_bright_stable_across_variants():
    """bright 档不启用 rng：不同 variant 输出完全一致（沿用固定全量拼装）。"""
    a = build_background_prompt(_PRODUCT, _PAGE, variant=0, bg_fragment=_PLAIN)
    b = build_background_prompt(_PRODUCT, _PAGE, variant=7, bg_fragment=_PLAIN)
    assert a == b


def test_dark_contrast_appends_vertical_lightness():
    prompt = build_background_prompt(
        _PRODUCT, _PAGE, variant=0, bg_fragment=_PLAIN, bg_lightness="dark_contrast"
    )
    assert "LIGHTNESS TONE" in prompt
    assert "VERTICAL brightness contrast" in prompt
    assert "dark-to-bright, top-to-bottom" in prompt
    # 明度指令叠加在配色片段之上，不 replace 掉原配色 fragment
    assert _PLAIN in prompt


def test_deep_moody_appends_dimmed_tone():
    prompt = build_background_prompt(
        _PRODUCT, _PAGE, variant=0, bg_fragment=_PLAIN, bg_lightness="deep_moody"
    )
    assert "LIGHTNESS TONE" in prompt
    assert "moody" in prompt.lower()


def test_random_decor_varies_across_variants_and_reproducible():
    def rules(v):
        return build_background_prompt(
            _PRODUCT, _PAGE, variant=v, bg_fragment=_PLAIN, bg_lightness="dark_contrast"
        ).split("RULES")[1]

    variants = [rules(v) for v in range(4)]
    # 非 bright 档启用 rng.sample → 跨 variant 抽到不同装饰组合
    assert len(set(variants)) > 1
    # 同 variant 可复现（rng 由 variant 派生）
    assert rules(0) == rules(0)


def test_lightness_ids_enum():
    assert "bright" in BG_LIGHTNESS_IDS
    assert "dark_contrast" in BG_LIGHTNESS_IDS
    assert "deep_moody" in BG_LIGHTNESS_IDS


def test_corner_shadow_appends_reverse_diagonal():
    """背景26.png：亮上角→暗对下角的对角渐变，corner_glow 的反相。"""
    prompt = build_background_prompt(
        _PRODUCT, _PAGE, variant=0, bg_fragment=_PLAIN, bg_lightness="corner_shadow"
    )
    assert "LIGHTNESS TONE" in prompt
    assert "DIAGONAL brightness gradient" in prompt
    assert "bright corner to dark corner" in prompt
    # 明度指令叠加在配色片段之上，不 replace 掉原配色 fragment
    assert _PLAIN in prompt
    assert "corner_shadow" in BG_LIGHTNESS_IDS


def test_radial_vignette_appends_inverse_center_glow():
    """背景27.png：中心最暗→向边缘渐亮的向心晕影，radial_sunburst 的反相（光纹理轴）。"""
    from core.prompt_builder import BG_LIGHT_TEXTURE_IDS

    prompt = build_background_prompt(
        _PRODUCT, _PAGE, variant=0, bg_fragment=_PLAIN, bg_light_texture="radial_vignette"
    )
    assert "LIGHT TEXTURE" in prompt
    assert "RADIAL vignette" in prompt
    assert "inverse vignette" in prompt
    # 光纹理指令叠加在配色片段之上，不 replace 掉原配色 fragment
    assert _PLAIN in prompt
    assert "radial_vignette" in BG_LIGHT_TEXTURE_IDS
    # none（默认）与缺省逐字一致：新档不污染默认路径（零回归）
    default = build_background_prompt(_PRODUCT, _PAGE, variant=0, bg_fragment=_PLAIN)
    none_explicit = build_background_prompt(
        _PRODUCT, _PAGE, variant=0, bg_fragment=_PLAIN, bg_light_texture="none"
    )
    assert default == none_explicit
    assert "LIGHT TEXTURE" not in default


def test_horizontal_sweep_appends_horizontal_lightness():
    """背景9.png：纯横向 left→right 明度渐变（亮左→暗右），本系列首个横向方向。"""
    prompt = build_background_prompt(
        _PRODUCT, _PAGE, variant=0, bg_fragment=_PLAIN, bg_lightness="horizontal_sweep"
    )
    assert "LIGHTNESS TONE" in prompt
    assert "HORIZONTAL brightness sweep" in prompt
    assert "bright-to-dark, left-to-right" in prompt
    # 明度指令叠加在配色片段之上，不 replace 掉原配色 fragment
    assert _PLAIN in prompt
    assert "horizontal_sweep" in BG_LIGHTNESS_IDS
    # 默认档不受影响（零回归）
    default = build_background_prompt(_PRODUCT, _PAGE, variant=0, bg_fragment=_PLAIN)
    assert "LIGHTNESS TONE" not in default


def test_bg_pattern_none_default_zero_regression():
    """背景4.png 需求：新增「规则图案铺底」维度。默认档 none / 缺省 → 与不传逐字一致，
    不追加任何图案文本（零回归），也不影响明度/光纹理默认路径。"""
    from core.prompt_builder import BG_PATTERN_IDS

    default = build_background_prompt(_PRODUCT, _PAGE, variant=0, bg_fragment=_PLAIN)
    none_explicit = build_background_prompt(
        _PRODUCT, _PAGE, variant=0, bg_fragment=_PLAIN, bg_pattern="none"
    )
    assert default == none_explicit
    assert "REGULAR PATTERN OVERLAY" not in default
    assert "none" in BG_PATTERN_IDS
    assert BG_PATTERN_IDS[0] == "none"  # 首档必须是零回归默认档


def test_star_grid_appends_regular_pattern():
    """star_grid：还原背景4 的整齐星星网格——追加一句极淡的规则重复图案指令，
    且明确许可规则平铺（EXEMPT from 'never a fixed row'），叠加不 replace 配色。"""
    from core.prompt_builder import BG_PATTERN_IDS

    prompt = build_background_prompt(
        _PRODUCT, _PAGE, variant=0, bg_fragment=_PLAIN, bg_pattern="star_grid"
    )
    assert "REGULAR PATTERN OVERLAY" in prompt
    assert "repeating GRID" in prompt
    # 显式绕过 rule_3 的「绝不成行」约束，避免 prompt 自相矛盾
    assert "EXEMPT from" in prompt
    # 上半屏铺、往下淡出
    assert "fading smoothly to nothing toward the lower area" in prompt
    # 图案指令叠加在配色片段之上，不 replace 掉原配色 fragment
    assert _PLAIN in prompt
    assert "star_grid" in BG_PATTERN_IDS


def test_bg_pattern_orthogonal_to_lightness_and_texture():
    """图案维度与明度/光纹理正交：三者可同时叠加、互不 replace。"""
    prompt = build_background_prompt(
        _PRODUCT, _PAGE, variant=0, bg_fragment=_PLAIN,
        bg_lightness="dark_contrast", bg_light_texture="radial_sunburst",
        bg_pattern="heart_grid",
    )
    assert "LIGHTNESS TONE" in prompt
    assert "LIGHT TEXTURE" in prompt
    assert "REGULAR PATTERN OVERLAY" in prompt
    assert _PLAIN in prompt


def test_halftone_horizontal_appends_sideways_gradient():
    """背景9.png 需求：横向半调网点——大点在亮侧、向暗侧缩小淡出的横向 halftone 灰阶。
    与纵向 halftone_grid 区分（方向 sideways / left to right），仍是极淡水印、显式许可规则平铺。"""
    from core.prompt_builder import BG_PATTERN_IDS, BG_PATTERN_LABELS

    prompt = build_background_prompt(
        _PRODUCT, _PAGE, variant=0, bg_fragment=_PLAIN, bg_pattern="halftone_horizontal"
    )
    assert "REGULAR PATTERN OVERLAY" in prompt
    assert "HALFTONE" in prompt
    # 关键：横向方向，区别于纵向 halftone_grid 的 top→lower
    assert "SIDEWAYS" in prompt
    assert "left to right" in prompt
    # 大点在亮侧、向暗侧缩小淡出
    assert "shrinking and fading toward the opposite (darker) side" in prompt
    # 显式绕过 rule_3 的「绝不成行」约束
    assert "EXEMPT from" in prompt
    # 叠加不 replace 配色
    assert _PLAIN in prompt
    # 已登记进 id 清单与中文标签（单一真源）
    assert "halftone_horizontal" in BG_PATTERN_IDS
    assert BG_PATTERN_LABELS["halftone_horizontal"] == "横向半调网点"


def test_bg_pattern_weighted_pool_none_is_half():
    """图案频率控制：加权池里 none（无图案）恰占 50%，6 个图案档合计 50%。
    主流程与预览兜底随机都引用此池，避免图案几乎每套必带（等概率下 none 仅 1/7）。
    自适应校验：none 份数 == 图案档数量，增删图案档时 50% 比例恒定。"""
    from core.prompt_builder import BG_PATTERN_IDS, BG_PATTERN_WEIGHTED_POOL

    motifs = [p for p in BG_PATTERN_IDS if p != "none"]
    none_count = sum(1 for p in BG_PATTERN_WEIGHTED_POOL if p == "none")
    motif_count = sum(1 for p in BG_PATTERN_WEIGHTED_POOL if p != "none")
    # none 复制份数 == 图案档数量 → 恰好一半
    assert none_count == len(motifs)
    assert none_count == motif_count
    assert none_count / len(BG_PATTERN_WEIGHTED_POOL) == 0.5
    # 池里每个元素都是合法 id（不引入池外值），且 6 个图案各出现恰好一次
    assert set(BG_PATTERN_WEIGHTED_POOL) == set(BG_PATTERN_IDS)
    for m in motifs:
        assert BG_PATTERN_WEIGHTED_POOL.count(m) == 1

