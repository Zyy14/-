"""布局回归测试。

centered_top 必须与历史实现像素级一致：这些 golden 值是在重构前从旧的
image_utils._calc_app_frame / _theme_sticker_slots / text_overlay 顶部估算中
实测捕获的，任何改动若让它们漂移，即视为回归。
"""

from __future__ import annotations

import config
from core.layouts import get_layout, list_layouts, frame_offset_for_width
from core.layouts.registry import DEFAULT_LAYOUT_ID


# 关系型断言（吸底/居中/相对位置）跟随实际出图画布，任何尺寸都成立。
CANVAS = (config.CANVAS_WIDTH, config.CANVAS_HEIGHT)
# 像素级 golden 锚点：这些期望坐标是重构前在 1080×1920 画布下实测捕获的，
# 用于锁定布局算法相对历史实现零漂移，与 App 实际出图尺寸无关，故固定写死。
GOLDEN_CANVAS = (1080, 1920)


# ---------- frame_offset ----------

def test_frame_offset_golden():
    assert frame_offset_for_width(400) == 13
    assert frame_offset_for_width(500) == 17
    assert frame_offset_for_width(1000) == 34


# ---------- centered_top: app_frame ----------

def test_centered_top_app_frame_golden():
    lay = get_layout("centered_top")
    assert lay.app_frame(GOLDEN_CANVAS, (1179, 2556)) == (170, 278, 739, 1603)
    assert lay.app_frame(GOLDEN_CANVAS, (1290, 2796)) == (170, 278, 739, 1603)
    assert lay.app_frame(GOLDEN_CANVAS, (1170, 2532)) == (170, 278, 740, 1603)


# ---------- centered_top: sticker_slots ----------

def test_centered_top_sticker_slots_golden():
    lay = get_layout("centered_top")
    frame = (170, 278, 739, 1603)
    slots = lay.sticker_slots(frame, sz=172)
    assert slots == {
        "left_top": (-12, 419),
        "left_mid": (-17, 914),
        "right_top": (943, 419),
        "bezel_left": (40, 790),
        "bezel_right": (851, 502),
    }


# ---------- centered_top: model_anchor ----------

def test_centered_top_model_anchor_golden():
    lay = get_layout("centered_top")
    # 历史 _paste_corner_model: x = bw - target_w + int(target_w*0.35), y = bh - target_h
    assert lay.model_anchor(GOLDEN_CANVAS, (600, 998)) == (1080 - 600 + 210, 1920 - 998)


# ---------- centered_top: headline_box ----------

def test_centered_top_headline_box_golden():
    lay = get_layout("centered_top")
    # 历史 add_headline 顶部估算：phone_top=278, frame_offset(est)=24,
    # phone_top_outer=254, band_bottom=254-40=214, band_top=int(1920*0.02)=38
    frame = (170, 278, 739, 1603)
    band_top, band_bottom, cx = lay.headline_box(GOLDEN_CANVAS, frame)
    assert band_top == 38
    assert band_bottom == 214
    assert cx == 540


# ---------- registry / lookup ----------

def test_default_layout_is_centered_top():
    assert DEFAULT_LAYOUT_ID == "centered_top"
    assert get_layout(None).id == "centered_top"
    assert get_layout("").id == "centered_top"
    assert get_layout("nonexistent").id == "centered_top"


def test_get_layout_caches_instances():
    assert get_layout("centered_top") is get_layout("centered_top")


def test_list_layouts_shape():
    items = list_layouts()
    assert items[0] == {"id": "centered_top", "label": "居中吸顶（默认）"}
    ids = [it["id"] for it in items]
    assert "phone_bottom" in ids
    for it in items:
        assert set(it.keys()) == {"id", "label"}


# ---------- phone_bottom: app_frame sits at bottom ----------

def test_phone_bottom_app_frame_anchored_to_bottom():
    lay = get_layout("phone_bottom")
    ax, ay, aw, ah = lay.app_frame(CANVAS, (1179, 2556))
    fo = frame_offset_for_width(aw)
    bottom_pad = int(config.CANVAS_HEIGHT * config.SCREEN_BOTTOM_MARGIN_FRAC)
    # 外框底边应贴到 (ch - bottom_pad)
    assert ay + ah + fo == config.CANVAS_HEIGHT - bottom_pad
    # 水平居中
    assert ax == (config.CANVAS_WIDTH - aw) // 2
    # 吸底应比吸顶更靠下
    top_frame = get_layout("centered_top").app_frame(CANVAS, (1179, 2556))
    assert ay > top_frame[1]


# ---------- LayoutSpec 预设字典（Task 1） ----------

def test_layout_spec_presets_have_both_migrated():
    from core.layouts.spec import list_layout_specs, DEFAULT_LAYOUT_ID
    items = list_layout_specs()
    ids = [it["id"] for it in items]
    # 第一项必须是默认布局，保持历史默认不变
    assert items[0]["id"] == "centered_top"
    assert DEFAULT_LAYOUT_ID == "centered_top"
    assert "phone_bottom" in ids
    # 加预设安全：数量只增不减
    assert len(items) >= 2
    for it in items:
        assert set(it.keys()) == {"id", "label"}


def test_layout_spec_defaults_snapshot():
    from core.layouts.spec import LayoutSpec
    s = LayoutSpec()
    assert s.phone_anchor == "top"
    assert s.tilt_angles == (0.0,)        # 默认正放，保证零漂移
    assert s.headline_anchor == "top"
    assert s.headline_basis == "estimated"
    assert s.subtitle_default is True


def test_layout_spec_centered_top_values():
    from core.layouts.spec import get_layout_spec
    import config
    label, spec = get_layout_spec("centered_top")
    assert label == "居中吸顶（默认）"
    assert spec.phone_anchor == "top"
    assert spec.phone_top_frac == config.PHONE_TOP_FRAC
    assert spec.headline_basis == "estimated"
    assert spec.headline_top_frac == 0.02


def test_layout_spec_phone_bottom_values():
    from core.layouts.spec import get_layout_spec
    label, spec = get_layout_spec("phone_bottom")
    assert spec.phone_anchor == "bottom"
    assert spec.phone_height_frac == 0.68
    assert spec.headline_basis == "real"
    assert spec.headline_top_frac == 0.04


def test_layout_spec_unknown_falls_back_to_default():
    from core.layouts.spec import get_layout_spec
    _, spec = get_layout_spec("nonexistent")
    assert spec.phone_anchor == "top"   # = centered_top
    _, spec_none = get_layout_spec(None)
    assert spec_none.phone_anchor == "top"


# ---------- 扩充预设（Task 13）：对照 StoreImages 13 套参考图 ----------

def test_layout_presets_extensible():
    # 迁移的两个必在；扩充后总数只增不减（加预设 = 字典加一行，不破测）。
    from core.layouts.spec import list_layout_specs
    ids = [it["id"] for it in list_layout_specs()]
    assert "centered_top" in ids
    assert "phone_bottom" in ids
    assert len(ids) >= 2


def test_centered_top_nosub_is_zero_drift_sibling():
    # 唯一证据支持的新增：单字大标题（如 Actio "Log"）无副标题的同骨架变体。
    # 除 subtitle_default 外，与 centered_top 逐字段相同——保证不引入布局漂移。
    from core.layouts.spec import get_layout_spec
    _, base = get_layout_spec("centered_top")
    label, sub = get_layout_spec("centered_top_nosub")
    assert label == "居中吸顶·仅大标题"
    assert sub.subtitle_default is False        # 唯一区别
    assert base.subtitle_default is True
    # 其余骨架字段必须与 centered_top 完全一致（零漂移）
    assert sub.phone_anchor == base.phone_anchor
    assert sub.phone_top_frac == base.phone_top_frac
    assert sub.phone_height_frac == base.phone_height_frac
    assert sub.tilt_angles == base.tilt_angles
    assert sub.headline_anchor == base.headline_anchor
    assert sub.headline_basis == base.headline_basis
    assert sub.headline_top_frac == base.headline_top_frac
    assert sub.background_hint == base.background_hint


# ---------- ConfigurableLayout 直测（Task 2）：与旧类 golden 完全一致 ----------

def test_configurable_centered_top_headline_box_matches_golden():
    from core.layouts.configurable import ConfigurableLayout
    from core.layouts.spec import get_layout_spec
    label, spec = get_layout_spec("centered_top")
    lay = ConfigurableLayout("centered_top", label, spec)
    frame = (170, 278, 739, 1603)
    band_top, band_bottom, cx = lay.headline_box(GOLDEN_CANVAS, frame)
    # 与现有 test_centered_top_headline_box_golden 完全相同的期望值
    assert band_top == 38
    assert band_bottom == 214
    assert cx == 540


def test_configurable_centered_top_app_frame_matches_golden():
    from core.layouts.configurable import ConfigurableLayout
    from core.layouts.spec import get_layout_spec
    label, spec = get_layout_spec("centered_top")
    lay = ConfigurableLayout("centered_top", label, spec)
    # 继承自 BaseSingleColumn，必须与现有 golden 逐像素一致
    assert lay.app_frame(GOLDEN_CANVAS, (1179, 2556)) == (170, 278, 739, 1603)
    assert lay.app_frame(GOLDEN_CANVAS, (1170, 2532)) == (170, 278, 740, 1603)


def test_configurable_centered_top_sticker_slots_match_golden():
    from core.layouts.configurable import ConfigurableLayout
    from core.layouts.spec import get_layout_spec
    label, spec = get_layout_spec("centered_top")
    lay = ConfigurableLayout("centered_top", label, spec)
    slots = lay.sticker_slots((170, 278, 739, 1603), sz=172)
    assert slots == {
        "left_top": (-12, 419),
        "left_mid": (-17, 914),
        "right_top": (943, 419),
        "bezel_left": (40, 790),
        "bezel_right": (851, 502),
    }


def test_configurable_phone_bottom_anchored_to_bottom():
    from core.layouts.configurable import ConfigurableLayout
    from core.layouts.spec import get_layout_spec
    import config
    label, spec = get_layout_spec("phone_bottom")
    lay = ConfigurableLayout("phone_bottom", label, spec)
    ax, ay, aw, ah = lay.app_frame(CANVAS, (1179, 2556))
    fo = frame_offset_for_width(aw)
    bottom_pad = int(config.CANVAS_HEIGHT * config.SCREEN_BOTTOM_MARGIN_FRAC)
    assert ay + ah + fo == config.CANVAS_HEIGHT - bottom_pad
    assert ax == (config.CANVAS_WIDTH - aw) // 2


def test_configurable_phone_bottom_headline_uses_real_frame():
    from core.layouts.configurable import ConfigurableLayout
    from core.layouts.spec import get_layout_spec
    label, spec = get_layout_spec("phone_bottom")
    lay = ConfigurableLayout("phone_bottom", label, spec)
    frame = lay.app_frame(CANVAS, (1179, 2556))
    ax, ay, aw, ah = frame
    band_top, band_bottom, cx = lay.headline_box(CANVAS, frame)
    # real basis：band_bottom = (ay - frame_offset(aw)) - 40
    assert band_bottom == (ay - frame_offset_for_width(aw)) - 40
    assert band_top == int(config.CANVAS_HEIGHT * 0.04)


# ---------- phone_rotation ----------

def test_default_layout_phone_rotation_is_zero():
    # 默认布局（迁移自 centered_top）tilt_angles=(0.0,)，任何页都不倾斜——零漂移。
    lay = get_layout("centered_top")
    assert lay.phone_rotation(0) == 0.0
    assert lay.phone_rotation(3) == 0.0


def test_base_layout_phone_rotation_default_zero():
    # 基类默认实现返回 0.0，保证不重写该方法的布局保持正放。
    from core.layouts.base import Layout
    assert Layout().phone_rotation(0) == 0.0


def test_configurable_phone_rotation_cycles_by_page():
    # 临时造一个带多角度的 spec，验证按页索引取模轮换。
    from core.layouts.spec import LayoutSpec
    from core.layouts.configurable import ConfigurableLayout
    spec = LayoutSpec(tilt_angles=(-4.0, 4.0))
    lay = ConfigurableLayout("tmp_tilt", "临时", spec)
    assert lay.phone_rotation(0) == -4.0
    assert lay.phone_rotation(1) == 4.0
    assert lay.phone_rotation(2) == -4.0  # 取模回到首角
    assert lay.phone_rotation(3) == 4.0


# ---------- 手机倾斜合成冒烟 ----------

def test_composite_app_layer_tilt_smoke(tmp_path):
    from PIL import Image
    from core import image_utils
    from core.layouts.configurable import ConfigurableLayout
    from core.layouts.spec import LayoutSpec

    canvas_p = tmp_path / "canvas.png"
    shot_p = tmp_path / "shot.png"
    Image.new("RGB", (config.CANVAS_WIDTH, config.CANVAS_HEIGHT), (20, 20, 30)).save(canvas_p)
    Image.new("RGB", (1179, 2556), (200, 210, 220)).save(shot_p)

    tilted = ConfigurableLayout("t_smoke", "倾斜冒烟", LayoutSpec(tilt_angles=(5.0,)))
    out = image_utils._composite_app_layer(str(canvas_p), str(shot_p), pi=0, layout=tilted)

    assert out is not None
    x, y, tw, th = out
    assert tw > 0 and th > 0
    with Image.open(canvas_p) as im:
        assert im.size == (config.CANVAS_WIDTH, config.CANVAS_HEIGHT)


def test_composite_app_layer_zero_tilt_unchanged(tmp_path):
    # 默认布局（tilt=(0.0,)）不进入旋转分支：与不传 layout 的产物一致。
    from PIL import Image, ImageChops
    from core import image_utils
    from core.layouts import get_layout

    canvas_a = tmp_path / "a.png"
    canvas_b = tmp_path / "b.png"
    shot_p = tmp_path / "shot.png"
    for cp in (canvas_a, canvas_b):
        Image.new("RGB", (config.CANVAS_WIDTH, config.CANVAS_HEIGHT), (20, 20, 30)).save(cp)
    Image.new("RGB", (1179, 2556), (200, 210, 220)).save(shot_p)

    image_utils._composite_app_layer(str(canvas_a), str(shot_p), pi=0, layout=None)
    image_utils._composite_app_layer(str(canvas_b), str(shot_p), pi=0, layout=get_layout("centered_top"))

    with Image.open(canvas_a) as ia, Image.open(canvas_b) as ib:
        diff = ImageChops.difference(ia.convert("RGB"), ib.convert("RGB"))
        assert diff.getbbox() is None  # 逐像素一致


def test_composite_app_layer_tilt_changes_pixels(tmp_path):
    # 行为护栏：非零倾斜必须真的改变像素（否则旋转分支被静默跳过也能通过冒烟测试）。
    from PIL import Image, ImageChops
    from core import image_utils
    from core.layouts import get_layout
    from core.layouts.configurable import ConfigurableLayout
    from core.layouts.spec import LayoutSpec

    canvas_a = tmp_path / "flat.png"
    canvas_b = tmp_path / "tilt.png"
    shot_p = tmp_path / "shot.png"
    for cp in (canvas_a, canvas_b):
        Image.new("RGB", (config.CANVAS_WIDTH, config.CANVAS_HEIGHT), (20, 20, 30)).save(cp)
    Image.new("RGB", (1179, 2556), (200, 210, 220)).save(shot_p)

    image_utils._composite_app_layer(str(canvas_a), str(shot_p), pi=0, layout=get_layout("centered_top"))
    tilted = ConfigurableLayout("t_diff", "倾斜差异", LayoutSpec(tilt_angles=(6.0,)))
    image_utils._composite_app_layer(str(canvas_b), str(shot_p), pi=0, layout=tilted)

    with Image.open(canvas_a) as ia, Image.open(canvas_b) as ib:
        diff = ImageChops.difference(ia.convert("RGB"), ib.convert("RGB"))
        # 6度倾斜后机身角落与正放不同，必有像素差异。
        assert diff.getbbox() is not None


# ---------- headline_anchor=bottom ----------

def test_headline_box_bottom_anchor():
    from core.layouts.configurable import ConfigurableLayout
    from core.layouts.spec import LayoutSpec

    lay = ConfigurableLayout(
        "btm", "下标题",
        LayoutSpec(headline_anchor="bottom", headline_basis="real"),
    )
    # 用一个手机居上的合成 frame（ay=200, ah=750），手机外框底约 967px，
    # 画布下半有足够空间放文案带。
    # centered_top golden frame (ay=278, ah=1603) 手机外框底=1905px，
    # 加 40px 后超出画布，不适合 bottom-anchor 场景。
    frame = (239, 200, 601, 750)  # ax, ay, aw, ah — 手机居上半段
    band_top, band_bottom, cx = lay.headline_box(CANVAS, frame)
    ax, ay, aw, ah = frame
    fo = frame_offset_for_width(aw)
    phone_bottom_outer = ay + ah + fo
    # band_top 应在手机外框底之下（留呼吸间距）
    assert band_top >= phone_bottom_outer
    # band_bottom 应在画布内、且高于底边
    assert band_bottom <= CANVAS[1]
    assert band_bottom > band_top
    assert cx == CANVAS[0] // 2
