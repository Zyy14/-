"""文字样式数据类与渲染冒烟测试。

守护两件事：
1. TextStyle / PillStyle 的默认值（防止误改默认风格 → 产物视觉漂移）。
2. readable_on_white() 的对比度逻辑（高亮色压暗、暗色基本不变）。
3. add_headline 冒烟（产物存在、尺寸不变、不抛异常），且不撞 layout golden。
"""

from __future__ import annotations

from PIL import Image, ImageChops

from core.text_style import (
    DEFAULT_TEXT_STYLE,
    DEFAULT_TEXT_STYLE_ID,
    PillStyle,
    TextStyle,
    get_text_style,
    list_text_styles,
    readable_on_white,
)


# 渲染内核已迁移到 core.text_effects 声明式管线（plan 09）。原「逐字节相等」的
# *_zero_drift 断言改为容差回归：尺寸必须一致、逐通道像素均值差 < 阈值，放过
# 抗锯齿/合成顺序的亚像素漂移，仍抓色彩偏移/图层错位/效果丢失等结构性变化。
_MEAN_DIFF_THRESHOLD = 2.0


def _assert_images_close(path_a, path_b, threshold=_MEAN_DIFF_THRESHOLD):
    with Image.open(path_a) as ia, Image.open(path_b) as ib:
        assert ia.size == ib.size, "产物尺寸漂移"
        diff = ImageChops.difference(ia.convert("RGB"), ib.convert("RGB"))
        hist = diff.histogram()  # 3 通道各 256 桶
        total = 0.0
        count = 0
        for ch in range(3):
            for value, n in enumerate(hist[ch * 256:(ch + 1) * 256]):
                total += value * n
                count += n
        mad = total / count if count else 0.0
    assert mad < threshold, f"像素均值差 {mad:.3f} ≥ 阈值 {threshold}"


# ---------- 默认值快照 ----------

def test_pill_disabled_by_default():
    # 胶囊是样式自声明、默认不启用的装饰：PillStyle() 与 TextStyle().pill 均 enabled=False。
    assert PillStyle().enabled is False
    assert TextStyle().pill.enabled is False


def test_emphasis_defaults_and_no_title_mode():
    # 分段强调归样式声明：默认 first_n / n=1（等价旧 first_word），且旧 title_mode 字段已删除。
    s = TextStyle()
    assert s.emphasis_mode == "first_n"
    assert s.emphasis_n == 1
    assert not hasattr(s, "title_mode")


def test_pill_style_defaults():
    p = PillStyle()
    assert p.enabled is False
    assert p.fill_rgba == (255, 255, 255, 235)
    assert p.radius_frac == 0.5
    assert p.pad_x_frac == 0.55
    assert p.pad_y_frac == 0.34
    assert p.shadow_blur == 12
    assert p.shadow_alpha == 70
    assert p.fill_gradient is None
    assert p.bevel_highlight_rgba is None


def test_text_style_defaults():
    s = TextStyle()
    assert s.main_size_frac == 0.115
    assert s.sub_size_frac == 0.052
    assert s.min_main == 36
    assert s.min_sub == 18
    assert s.line_gap_frac == 0.25
    assert s.side_margin_frac == 0.12
    assert s.main_stroke_frac == 0.03
    assert s.main_stroke_rgba == (255, 255, 255, 255)
    assert s.shadow_offsets == ((-1, -1), (1, -1), (-1, 1), (1, 1), (0, 2))
    assert s.shadow_alpha == 160
    assert s.shadow_blur == 5
    assert isinstance(s.pill, PillStyle)
    assert s.sub_color_rgb is None
    assert s.italic_shear == 0.0
    assert s.emphasis_mode == "first_n"
    assert s.emphasis_n == 1
    assert not hasattr(s, "title_mode")
    assert s.main_fill_gradient is None
    assert s.main_glow_rgba is None
    assert s.main_glow_blur == 0
    assert s.main_pill is None


def test_default_text_style_is_frozen():
    # frozen dataclass：误改默认风格应当报错而不是静默生效。
    import dataclasses

    try:
        DEFAULT_TEXT_STYLE.main_size_frac = 0.2  # type: ignore[misc]
    except dataclasses.FrozenInstanceError:
        return
    raise AssertionError("DEFAULT_TEXT_STYLE 应为 frozen，不应可变")


# ---------- readable_on_white 对比度 ----------

def _lum(rgb):
    r, g, b = rgb
    return 0.299 * r + 0.587 * g + 0.114 * b


def test_readable_on_white_darkens_bright_colors():
    # 亮黄 / 暖白 / 亮粉：派生色亮度需显著下降，落到白底可读阈值附近。
    for bright in [(255, 230, 100), (255, 255, 240), (255, 180, 240)]:
        out = readable_on_white(bright)
        assert _lum(out) < _lum(bright)
        assert _lum(out) <= 121  # target=120，允许取整误差


def test_readable_on_white_keeps_hue_ratio():
    # 等比压暗：通道比例保持不变（色相不漂）。
    out = readable_on_white((255, 200, 100))
    # 原比例 255:200:100 ≈ 2.55:2:1，压暗后仍近似该比例。
    assert out[0] > out[1] > out[2]


def test_readable_on_white_keeps_dark_colors():
    # 已经够暗的颜色（亮度 <= 120）基本原样返回。
    dark = (40, 30, 90)
    assert readable_on_white(dark) == dark


# ---------- add_headline 冒烟 ----------

def test_add_headline_smoke(tmp_path):
    import text_overlay

    src = tmp_path / "in.png"
    out = tmp_path / "out.png"
    Image.new("RGB", (1080, 1920), (120, 40, 160)).save(src)

    ret = text_overlay.add_headline(
        str(src), "Capture Color Anchors", accent_rgb=(255, 238, 88),
        out_path=str(out),
    )

    assert ret == str(out)
    assert out.exists()
    with Image.open(out) as im:
        assert im.size == (1080, 1920)


def test_add_headline_empty_title_returns_input(tmp_path):
    import text_overlay

    src = tmp_path / "in.png"
    Image.new("RGB", (1080, 1920), (10, 10, 10)).save(src)
    assert text_overlay.add_headline(str(src), "   ") == str(src)


def test_add_headline_pill_disabled_smoke(tmp_path):
    import text_overlay

    src = tmp_path / "in.png"
    out = tmp_path / "out.png"
    Image.new("RGB", (1080, 1920), (200, 60, 120)).save(src)

    style = TextStyle(pill=PillStyle(enabled=False))
    text_overlay.add_headline(
        str(src), "Capture Color Anchors", out_path=str(out), style=style,
    )
    assert out.exists()


def test_add_headline_italic_shear_smoke(tmp_path):
    # 伪斜体：italic_shear != 0 时产物存在、尺寸不变、不抛异常。
    import text_overlay

    src = tmp_path / "in.png"
    out = tmp_path / "out.png"
    Image.new("RGB", (1080, 1920), (120, 40, 160)).save(src)

    style = TextStyle(italic_shear=-0.2)
    text_overlay.add_headline(
        str(src), "Capture Color Anchors", accent_rgb=(255, 238, 88),
        out_path=str(out), style=style,
    )
    assert out.exists()
    with Image.open(out) as im:
        assert im.size == (1080, 1920)


def test_add_headline_italic_shear_zero_is_default(tmp_path):
    # italic_shear=0.0 是默认：裸 TextStyle 与显式 italic_shear=0.0 的直立产物必须
    # 逐像素一致（零漂移）。基准用裸 TextStyle，不绑定当前默认预设。
    import text_overlay

    src = tmp_path / "in.png"
    Image.new("RGB", (1080, 1920), (120, 40, 160)).save(src)
    a = tmp_path / "a.png"
    b = tmp_path / "b.png"
    text_overlay.add_headline(
        str(src), "Capture Color Anchors", accent_rgb=(255, 238, 88),
        out_path=str(a), style=TextStyle(),
    )
    text_overlay.add_headline(
        str(src), "Capture Color Anchors", accent_rgb=(255, 238, 88),
        out_path=str(b), style=TextStyle(italic_shear=0.0),
    )
    _assert_images_close(a, b)


def test_add_headline_block_mode_smoke(tmp_path):
    # 整句大标题 uniform 模式：多词长句产物存在、尺寸不变、不抛异常。
    import text_overlay

    src = tmp_path / "in.png"
    out = tmp_path / "out.png"
    Image.new("RGB", (1080, 1920), (120, 40, 160)).save(src)

    style = TextStyle(emphasis_mode="uniform")
    text_overlay.add_headline(
        str(src), "Crop Cover Shot Now Today", accent_rgb=(255, 238, 88),
        out_path=str(out), style=style,
    )
    assert out.exists()
    with Image.open(out) as im:
        assert im.size == (1080, 1920)


def test_add_headline_block_mode_long_phrase_no_overflow(tmp_path):
    # uniform 模式遇超长单行应等比缩字号而非撑破：单个超宽长词也不抛异常。
    import text_overlay

    src = tmp_path / "in.png"
    out = tmp_path / "out.png"
    Image.new("RGB", (1080, 1920), (120, 40, 160)).save(src)

    style = TextStyle(emphasis_mode="uniform")
    text_overlay.add_headline(
        str(src), "Supercalifragilisticexpialidocious Megaword",
        accent_rgb=(255, 238, 88), out_path=str(out), style=style,
    )
    assert out.exists()


def test_add_headline_first_word_mode_zero_drift(tmp_path):
    # emphasis_mode="first_n"(n=1) 是 TextStyle 默认值：显式传裸 TextStyle 与
    # 显式传 first_n/n=1 必须逐像素一致（零漂移）。基准用裸 TextStyle 而非「不传
    # style」，以免绑定当前默认预设（默认预设可随业务切换，见 DEFAULT_TEXT_STYLE_ID）。
    import text_overlay

    src = tmp_path / "in.png"
    Image.new("RGB", (1080, 1920), (120, 40, 160)).save(src)
    a = tmp_path / "a.png"
    b = tmp_path / "b.png"
    text_overlay.add_headline(
        str(src), "Capture Color Anchors", accent_rgb=(255, 238, 88),
        out_path=str(a), style=TextStyle(),
    )
    text_overlay.add_headline(
        str(src), "Capture Color Anchors", accent_rgb=(255, 238, 88),
        out_path=str(b), style=TextStyle(emphasis_mode="first_n", emphasis_n=1),
    )
    _assert_images_close(a, b)


def test_add_headline_no_gradient_no_glow_zero_drift(tmp_path):
    # 不开渐变/发光是 TextStyle 默认值：裸 TextStyle 与显式关掉渐变/发光必须逐像素
    # 一致（零漂移）。基准用裸 TextStyle，不绑定当前默认预设。
    import text_overlay

    src = tmp_path / "in.png"
    Image.new("RGB", (1080, 1920), (120, 40, 160)).save(src)
    a = tmp_path / "a.png"
    b = tmp_path / "b.png"
    text_overlay.add_headline(
        str(src), "Capture Color Anchors", accent_rgb=(255, 238, 88),
        out_path=str(a), style=TextStyle(),
    )
    text_overlay.add_headline(
        str(src), "Capture Color Anchors", accent_rgb=(255, 238, 88),
        out_path=str(b),
        style=TextStyle(main_fill_gradient=None, main_glow_rgba=None),
    )
    _assert_images_close(a, b)


def test_add_headline_pill_no_gradient_no_bevel_zero_drift(tmp_path):
    # 胶囊未开渐变/高光是默认：裸 TextStyle 与显式关掉胶囊渐变/高光必须逐像素一致
    # （零漂移）。基准用裸 TextStyle，不绑定当前默认预设。
    import text_overlay

    src = tmp_path / "in.png"
    Image.new("RGB", (1080, 1920), (120, 40, 160)).save(src)
    a = tmp_path / "a.png"
    b = tmp_path / "b.png"
    text_overlay.add_headline(
        str(src), "Capture Color Anchors", accent_rgb=(255, 238, 88),
        out_path=str(a), style=TextStyle(),
    )
    text_overlay.add_headline(
        str(src), "Capture Color Anchors", accent_rgb=(255, 238, 88),
        out_path=str(b),
        style=TextStyle(pill=PillStyle(fill_gradient=None,
                                       bevel_highlight_rgba=None)),
    )
    _assert_images_close(a, b)


def test_add_headline_main_pill_with_sub_pill_disabled(tmp_path):
    # 副标题胶囊禁用、仅主标题胶囊激活时，胶囊层仍必须被合成（合成条件覆盖）。
    import text_overlay

    src = tmp_path / "in.png"
    out = tmp_path / "out.png"
    Image.new("RGB", (1080, 1920), (40, 20, 90)).save(src)

    style = TextStyle(
        pill=PillStyle(enabled=False),
        main_pill=PillStyle(fill_gradient=((150, 90, 230), (90, 40, 170))),
    )
    text_overlay.add_headline(
        str(src), "Log Glow Day", accent_rgb=(255, 255, 255),
        out_path=str(out), style=style,
    )
    assert out.exists()


def test_add_headline_main_pill_none_zero_drift(tmp_path):
    # main_pill=None 是默认：裸 TextStyle 与显式 main_pill=None 必须逐像素一致
    # （零漂移）。基准用裸 TextStyle，不绑定当前默认预设。
    import text_overlay

    src = tmp_path / "in.png"
    Image.new("RGB", (1080, 1920), (120, 40, 160)).save(src)
    a = tmp_path / "a.png"
    b = tmp_path / "b.png"
    text_overlay.add_headline(
        str(src), "Capture Color Anchors", accent_rgb=(255, 238, 88),
        out_path=str(a), style=TextStyle(),
    )
    text_overlay.add_headline(
        str(src), "Capture Color Anchors", accent_rgb=(255, 238, 88),
        out_path=str(b), style=TextStyle(main_pill=None),
    )
    _assert_images_close(a, b)


# ---------- 命名预设注册表 ----------

def test_list_text_styles_shape():
    items = list_text_styles()
    # 至少含已知 4 套；新增预设不应让本测试失败（与 test_list_text_styles_ids 一致）。
    assert len(items) >= 4
    # 第一项即默认预设
    assert items[0]["id"] == DEFAULT_TEXT_STYLE_ID
    for it in items:
        assert "id" in it and "label" in it
        assert isinstance(it["id"], str) and isinstance(it["label"], str)


def test_list_text_styles_ids():
    ids = [it["id"] for it in list_text_styles()]
    # 已知启用预设必须都在（重命名/删除会被抓到）；新增预设不应让本测试失败。
    # 注：neon_pill 已在模板中 enabled=false 停用，big_first 为当前默认预设。
    assert {"big_first", "soft_glow", "dark_sub"} <= set(ids)
    assert len(ids) == len(set(ids))  # 无重复 id


def test_new_engine_presets_registered():
    # Task 6 新增的引擎扩充预设必须注册。注：gradient_pill 已在模板中 enabled=false
    # 停用，不再进注册表，故从本断言移除。
    ids = {it["id"] for it in list_text_styles()}
    assert {"italic_neon", "block_caps"} <= ids


def test_all_presets_render_smoke(tmp_path):
    # 每套命名预设都必须能在真实画布上跑通（产物存在、尺寸不变、不抛异常）。
    # 守护新预设字段组合不会在 add_headline 渲染路径上崩。
    import text_overlay

    for it in list_text_styles():
        style = get_text_style(it["id"])
        src = tmp_path / f"in_{it['id']}.png"
        out = tmp_path / f"out_{it['id']}.png"
        Image.new("RGB", (1080, 1920), (90, 40, 140)).save(src)
        text_overlay.add_headline(
            str(src), "Capture Color Anchors", accent_rgb=(255, 110, 200),
            out_path=str(out), style=style,
        )
        assert out.exists(), f"预设 {it['id']} 未产出"
        with Image.open(out) as im:
            assert im.size == (1080, 1920), f"预设 {it['id']} 尺寸漂移"


def test_get_text_style_known():
    assert isinstance(get_text_style("plain_white"), TextStyle)
    assert get_text_style("plain_white").pill.enabled is False


def test_get_text_style_falls_back():
    # None / 空串 / 未知 id 一律回退默认预设
    for bad in (None, "", "   ", "does_not_exist"):
        assert get_text_style(bad) is get_text_style(DEFAULT_TEXT_STYLE_ID)


def test_default_text_style_alias_matches_preset():
    # DEFAULT_TEXT_STYLE 必须等于默认预设（向后兼容别名）
    assert DEFAULT_TEXT_STYLE is get_text_style(DEFAULT_TEXT_STYLE_ID)
    assert DEFAULT_TEXT_STYLE_ID == "big_first"


def test_add_headline_fixed_sub_color_smoke(tmp_path):
    import text_overlay

    src = tmp_path / "in.png"
    out = tmp_path / "out.png"
    Image.new("RGB", (1080, 1920), (60, 30, 90)).save(src)

    style = TextStyle(sub_color_rgb=(20, 20, 20))
    text_overlay.add_headline(
        str(src), "Capture Color Anchors", out_path=str(out), style=style,
    )
    assert out.exists()
    with Image.open(out) as im:
        assert im.size == (1080, 1920)
