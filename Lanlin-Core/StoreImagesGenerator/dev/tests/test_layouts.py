"""布局回归测试。

centered_top 必须与历史实现像素级一致：这些 golden 值是在重构前从旧的
image_utils._calc_app_frame / _theme_sticker_slots / text_overlay 顶部估算中
实测捕获的，任何改动若让它们漂移，即视为回归。
"""

from __future__ import annotations

import config
from PIL import Image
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
    # 新基线：手机下移(PHONE_TOP_FRAC 0.145→0.18)+ 缩小(PHONE_HEIGHT_FRAC 0.835→0.80)后重捕。
    lay = get_layout("centered_top")
    assert lay.app_frame(GOLDEN_CANVAS, (1179, 2556)) == (186, 345, 708, 1536)
    assert lay.app_frame(GOLDEN_CANVAS, (1290, 2796)) == (186, 345, 708, 1536)
    assert lay.app_frame(GOLDEN_CANVAS, (1170, 2532)) == (185, 345, 709, 1536)


# ---------- centered_top: sticker_slots ----------

def test_centered_top_sticker_slots_golden():
    lay = get_layout("centered_top")
    frame = (170, 278, 739, 1603)
    slots = lay.sticker_slots(frame, sz=172)
    assert slots == {
        "left_top": (-12, 551),
        "left_bottom": (-5, 1343),
        "right_top": (943, 551),
        "right_bottom": (916, 1343),
        "top_left": (271, 120),
        "top_right": (636, 141),
        "bottom_left": (256, 1868),
        "bottom_right": (651, 1854),
    }


# ---------- centered_top: model_anchor ----------

def test_centered_top_model_anchor_golden():
    lay = get_layout("centered_top")
    # 历史 _paste_corner_model: x = bw - target_w + int(target_w*0.35), y = bh - target_h
    assert lay.model_anchor(GOLDEN_CANVAS, (600, 998)) == (1080 - 600 + 210, 1920 - 998)


# ---------- centered_top: headline_box ----------

def test_centered_top_headline_box_center():
    # plan「空位带选点」：无 text_pos/block_h 时 headline_box 返回更大空位带的垂直中点。
    # centered_top frame=(170,278,739,1603)：outer=24 → 上带 254 > 下带 15，落上带中点 127。
    lay = get_layout("centered_top")
    frame = (170, 278, 739, 1603)
    center_x, center_y = lay.headline_box(GOLDEN_CANVAS, frame)
    assert center_x == 540
    assert center_y == 127


# ---------- registry / lookup ----------

def test_default_layout_is_centered_top_bleed():
    # 默认布局 = 预设字典首项 centered_top_bleed（出血样式）。
    assert DEFAULT_LAYOUT_ID == "centered_top_bleed"
    assert get_layout(None).id == "centered_top_bleed"
    assert get_layout("").id == "centered_top_bleed"
    assert get_layout("nonexistent").id == "centered_top_bleed"


def test_get_layout_caches_instances():
    assert get_layout("centered_top") is get_layout("centered_top")


def test_list_layouts_shape():
    items = list_layouts()
    assert items[0] == {"id": "centered_top_bleed", "label": "居中吸顶·底部溢出"}
    ids = [it["id"] for it in items]
    assert "centered_top" in ids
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
    # 第一项 = 默认布局 = 出血样式 centered_top_bleed
    assert items[0]["id"] == "centered_top_bleed"
    assert DEFAULT_LAYOUT_ID == "centered_top_bleed"
    assert "centered_top" in ids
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
    assert s.show_title is True
    assert s.title_center == (0.5, 0.12)
    assert s.phone_overflow is False       # 默认不溢出，保证零漂移
    # plan 22：旧 band 推算字段已删除
    assert not hasattr(s, "headline_anchor")
    assert not hasattr(s, "headline_basis")
    assert not hasattr(s, "headline_top_frac")
    assert not hasattr(s, "subtitle_default")


def test_layout_spec_centered_top_values():
    from core.layouts.spec import get_layout_spec
    import config
    label, spec = get_layout_spec("centered_top")
    assert label == "居中吸顶"
    assert spec.phone_anchor == "top"
    assert spec.phone_top_frac == config.PHONE_TOP_FRAC
    # title_center 校准为新参数(top0.18/height0.80)下上空白带中点
    assert spec.title_center == (0.5, 0.08)


def test_layout_spec_phone_bottom_values():
    from core.layouts.spec import get_layout_spec
    label, spec = get_layout_spec("phone_bottom")
    assert spec.phone_anchor == "bottom"
    assert spec.phone_height_frac == 0.75
    assert spec.title_center == (0.5, 0.11)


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


# ---------- 溢出（出血）预设：centered_top_bleed ----------

def test_centered_top_bleed_is_zero_drift_sibling_except_overflow():
    # 与 centered_top 同骨架，仅 phone_overflow / phone_height_frac / phone_top_frac 不同——其余字段一致。
    from core.layouts.spec import get_layout_spec
    _, base = get_layout_spec("centered_top")
    label, bleed = get_layout_spec("centered_top_bleed")
    assert label == "居中吸顶·底部溢出"
    assert bleed.phone_overflow is True          # 唯一开关
    assert base.phone_overflow is False
    assert bleed.phone_height_frac == config.PHONE_HEIGHT_FRAC  # 与全局屏高一致(0.80)
    assert bleed.phone_top_frac == 0.24           # 比 centered_top 更靠下，露出上半屏
    # 其余骨架字段与 centered_top 一致
    assert bleed.phone_anchor == base.phone_anchor
    # title_center 各按自身 top_frac 校准到空白带中点：bleed(top0.24)=0.11 ≠ centered_top(top0.18)=0.08
    assert bleed.title_center == (0.5, 0.11)
    assert bleed.show_title == base.show_title
    assert bleed.background_hint == base.background_hint


def test_bottom_wrap_to_top_is_selectable_and_wraps_vertically():
    """下拉里的纵向环绕：参数对齐 pink-journal 第 3 格，合成时从布局读 wrap_axes。"""
    from core.image_utils import _composite_app_layer_im
    from core.layouts.spec import get_layout_spec

    label, spec = get_layout_spec("bottom_wrap_to_top")
    assert label == "底部溢出·顶部接回"
    assert spec.phone_overflow is True
    assert spec.phone_top_frac == 0.54
    assert spec.wrap_axes == ("y",)
    assert spec.title_center == (0.5, 0.42)
    assert any(item["id"] == "bottom_wrap_to_top" for item in list_layouts())

    lay = get_layout("bottom_wrap_to_top")
    canvas = Image.new("RGBA", (CANVAS[0] // 4, CANVAS[1] // 4), (10, 20, 30, 255))
    shot = Image.new("RGBA", (200, 400), (220, 30, 40, 255))
    out, _frame = _composite_app_layer_im(canvas, shot, layout=lay)
    # 手机从中下伸出画面，溢出去的一截应回到顶部，顶部不再是纯背景。
    assert out.getpixel((out.width // 2, 2)) != (10, 20, 30, 255)


def test_centered_top_bleed_phone_overflows_canvas_bottom():
    # 溢出布局：手机外框底边必须超出画布底（被裁），手机吸顶在自身 top_frac=0.24 处。
    lay = get_layout("centered_top_bleed")
    ax, ay, aw, ah = lay.app_frame(CANVAS, (1179, 2556))
    fo = frame_offset_for_width(aw)
    # 吸顶：外框顶 = bleed 自身 phone_top_frac(0.24) * 画布高
    assert ay == int(config.CANVAS_HEIGHT * 0.24)
    # 屏高放大 + 顶距下压，外框底必越过画布底边 → 溢出被裁
    assert ay + ah + fo > config.CANVAS_HEIGHT
    # 水平居中（宽超画布时 ax 可为负，表示左右也溢出）
    assert ax == (config.CANVAS_WIDTH - aw) // 2


def test_non_overflow_layouts_stay_within_canvas():
    # 护栏：默认/吸底等非溢出布局，手机外框必完整落在画布内（零漂移保证）。
    for lid in ("centered_top", "phone_bottom"):
        lay = get_layout(lid)
        ax, ay, aw, ah = lay.app_frame(CANVAS, (1179, 2556))
        fo = frame_offset_for_width(aw)
        assert ay >= 0
        assert ay + ah + fo <= config.CANVAS_HEIGHT
        assert ax >= 0


def test_composite_app_layer_bleed_smoke(tmp_path):
    # 溢出布局合成冒烟：超界 paste 不报错，画布尺寸不变。
    from PIL import Image
    from core import image_utils
    from core.layouts import get_layout

    canvas_p = tmp_path / "canvas.png"
    shot_p = tmp_path / "shot.png"
    Image.new("RGB", (config.CANVAS_WIDTH, config.CANVAS_HEIGHT), (20, 20, 30)).save(canvas_p)
    Image.new("RGB", (1179, 2556), (200, 210, 220)).save(shot_p)

    out = image_utils._composite_app_layer(
        str(canvas_p), str(shot_p), pi=0, layout=get_layout("centered_top_bleed")
    )
    assert out is not None
    with Image.open(canvas_p) as im:
        assert im.size == (config.CANVAS_WIDTH, config.CANVAS_HEIGHT)


# ---------- ConfigurableLayout 直测（Task 2）：与旧类 golden 完全一致 ----------

def test_configurable_centered_top_headline_box_matches_golden():
    from core.layouts.configurable import ConfigurableLayout
    from core.layouts.spec import get_layout_spec
    label, spec = get_layout_spec("centered_top")
    lay = ConfigurableLayout("centered_top", label, spec)
    frame = (170, 278, 739, 1603)
    # 空位带选点：上带 254 > 下带 15，落上带中点 127。
    center_x, center_y = lay.headline_box(GOLDEN_CANVAS, frame)
    assert center_x == 540
    assert center_y == 127


def test_configurable_centered_top_app_frame_matches_golden():
    from core.layouts.configurable import ConfigurableLayout
    from core.layouts.spec import get_layout_spec
    label, spec = get_layout_spec("centered_top")
    lay = ConfigurableLayout("centered_top", label, spec)
    # 继承自 BaseSingleColumn，必须与现有 golden 逐像素一致（新参数下的基线）
    assert lay.app_frame(GOLDEN_CANVAS, (1179, 2556)) == (186, 345, 708, 1536)
    assert lay.app_frame(GOLDEN_CANVAS, (1170, 2532)) == (185, 345, 709, 1536)


def test_configurable_centered_top_sticker_slots_match_golden():
    from core.layouts.configurable import ConfigurableLayout
    from core.layouts.spec import get_layout_spec
    label, spec = get_layout_spec("centered_top")
    lay = ConfigurableLayout("centered_top", label, spec)
    slots = lay.sticker_slots((170, 278, 739, 1603), sz=172)
    assert slots == {
        "left_top": (-12, 551),
        "left_bottom": (-5, 1343),
        "right_top": (943, 551),
        "right_bottom": (916, 1343),
        "top_left": (271, 120),
        "top_right": (636, 141),
        "bottom_left": (256, 1868),
        "bottom_right": (651, 1854),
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


def test_configurable_phone_bottom_headline_uses_title_center():
    # 空位带选点：phone_bottom 手机吸底 → 上带远大于下带 → 标题落上带中点、x 居中。
    from core.layouts.configurable import ConfigurableLayout
    from core.layouts.spec import get_layout_spec
    from core.layouts import frame_offset_for_width
    label, spec = get_layout_spec("phone_bottom")
    lay = ConfigurableLayout("phone_bottom", label, spec)
    frame = lay.app_frame(CANVAS, (1179, 2556))
    ax, ay, aw, ah = frame
    outer = frame_offset_for_width(aw)
    py, pb = ay - outer, ay + ah + outer
    top_band, bottom_band = max(0, py), max(0, CANVAS[1] - pb)
    assert top_band > bottom_band            # 前提：吸底 → 上带更大
    cx, cy = lay.headline_box(CANVAS, frame)
    assert cx == CANVAS[0] // 2
    assert cy == int(round(top_band / 2.0))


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
    # 默认布局（tilt=(0.0,)）不进入旋转分支：不传 layout 与显式传默认布局产物一致。
    from PIL import Image, ImageChops
    from core import image_utils
    from core.layouts import get_layout, DEFAULT_LAYOUT_ID

    canvas_a = tmp_path / "a.png"
    canvas_b = tmp_path / "b.png"
    shot_p = tmp_path / "shot.png"
    for cp in (canvas_a, canvas_b):
        Image.new("RGB", (config.CANVAS_WIDTH, config.CANVAS_HEIGHT), (20, 20, 30)).save(cp)
    Image.new("RGB", (1179, 2556), (200, 210, 220)).save(shot_p)

    image_utils._composite_app_layer(str(canvas_a), str(shot_p), pi=0, layout=None)
    image_utils._composite_app_layer(str(canvas_b), str(shot_p), pi=0, layout=get_layout(DEFAULT_LAYOUT_ID))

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


# ---------- 完全无空白带时回退 title_center 落下半区 ----------

def test_headline_box_title_center_bottom_half():
    # 新语义：block_h 存在且**完全无空白带**（手机外框占满画布，上/下带均为 0）时，
    # headline_box 才回退 title_center；title_center=(0.5,0.85) → 中心落下半区、x 居中。
    # （有空白带但块装不下的情形改为贴画布边缘，见 block_h_overflow 测试。）
    from core.layouts.configurable import ConfigurableLayout
    from core.layouts.spec import LayoutSpec
    from core.layouts import frame_offset_for_width

    lay = ConfigurableLayout(
        "btm", "下标题",
        LayoutSpec(title_center=(0.5, 0.85)),
    )
    # 构造无空白带 frame：外框顶 ≤ 0 且外框底 ≥ H。
    aw = 1000
    outer = frame_offset_for_width(aw)
    ay = -outer - 5           # py = ay - outer < 0
    ah = CANVAS[1] + 10       # pb = ay + ah + outer > H
    frame = (140, ay, aw, ah)
    cx, cy = lay.headline_box(CANVAS, frame, block_h=10 ** 9)
    assert cx == CANVAS[0] // 2
    assert cy > CANVAS[1] // 2          # 落在下半区
    assert cy == int(round(0.85 * CANVAS[1]))


# ---------- plan：resolve_headline_center 空位带选点 / 覆盖 / 回退 ----------

def test_resolve_headline_center_picks_larger_bottom_band():
    # 吸顶布局：手机外框靠上 → 下带 > 上带 → 标题落下带中点。
    from core.layouts import resolve_headline_center, frame_offset_for_width
    W, H = 1080, 1920
    ay, ah, aw = 100, 600, 700
    frame = (190, ay, aw, ah)
    outer = frame_offset_for_width(aw)
    py, pb = ay - outer, ay + ah + outer
    top_band, bottom_band = max(0, py), max(0, H - pb)
    assert bottom_band > top_band  # 前提：下带更大
    cx, cy = resolve_headline_center((W, H), frame)
    assert cx == W // 2
    assert cy == int(round(pb + bottom_band / 2.0))


def test_resolve_headline_center_picks_upper_band_when_bleed():
    # 出血布局：手机外框底溢出画布 → 下带≈0 → 标题落上带中点。
    from core.layouts import resolve_headline_center, frame_offset_for_width
    W, H = 1080, 1920
    ay, ah, aw = 400, 1700, 700   # 外框底 > H，下带为 0
    frame = (190, ay, aw, ah)
    outer = frame_offset_for_width(aw)
    py = ay - outer
    assert ay + ah + outer > H     # 前提：下带溢出为 0
    cx, cy = resolve_headline_center((W, H), frame)
    assert cx == W // 2
    assert cy == int(round(max(0, py) / 2.0))


def test_resolve_headline_center_text_pos_override_verbatim():
    # 有 text_pos 覆盖 → 原样返回覆盖中心，不走选带（保护所见即所得）。
    from core.layouts import resolve_headline_center
    W, H = 1080, 1920
    frame = (190, 100, 700, 600)
    cx, cy = resolve_headline_center(
        (W, H), frame, text_pos={"x_frac": 0.3, "y_frac": 0.7}
    )
    assert (cx, cy) == (int(round(0.3 * W)), int(round(0.7 * H)))


def test_resolve_headline_center_block_h_fits_centers_in_band():
    # 新语义：block_h 装得下选中带（block_h ≤ 带高）→ 在空白带内垂直居中（优先中心点），
    # 不再贴边。此 frame 下带更大 → 落下带垂直中点。
    from core.layouts import resolve_headline_center, frame_offset_for_width
    from core.layouts.spec import LayoutSpec
    W, H = 1080, 1920
    ay, ah, aw = 100, 600, 700
    frame = (190, ay, aw, ah)
    outer = frame_offset_for_width(aw)
    pb = ay + ah + outer
    bottom_band = H - pb
    spec = LayoutSpec(title_center=(0.5, 0.85))
    block_h = 10                # 远小于带高 → 居中
    cx, cy = resolve_headline_center((W, H), frame, spec=spec, block_h=block_h)
    assert cx == W // 2
    assert cy == int(round(pb + bottom_band / 2.0))   # 下带垂直中点


def test_resolve_headline_center_block_h_nofit_bottom_aligns_to_bottom_edge():
    # 新语义：block_h > 选中带高但该侧仍有空白带 → 不回退 title_center，改为贴画布
    # 对应边缘 + margin 往外挤。下带更大 → 块底贴到 H - HEADLINE_EDGE_MARGIN_FRAC*H。
    import config
    from core.layouts import resolve_headline_center, frame_offset_for_width
    from core.layouts.spec import LayoutSpec
    W, H = 1080, 1920
    ay, ah, aw = 100, 600, 700
    frame = (190, ay, aw, ah)
    outer = frame_offset_for_width(aw)
    pb = ay + ah + outer
    bottom_band = H - pb
    spec = LayoutSpec(title_center=(0.5, 0.85))
    block_h = bottom_band + 200   # 装不下下带
    cx, cy = resolve_headline_center((W, H), frame, spec=spec, block_h=block_h)
    margin = config.HEADLINE_EDGE_MARGIN_FRAC * H
    assert cx == W // 2
    assert cy == int(round((H - margin) - block_h / 2.0))


def test_resolve_headline_center_block_h_nofit_top_aligns_to_top_edge():
    # 新语义：上带更大且 block_h 装不下上带 → 块顶贴到 margin（往上挤），x 居中。
    import config
    from core.layouts import resolve_headline_center, frame_offset_for_width
    from core.layouts.spec import LayoutSpec
    W, H = 1080, 1920
    ay, ah, aw = 1000, 700, 700   # 手机靠下 → 上带 > 下带
    frame = (190, ay, aw, ah)
    outer = frame_offset_for_width(aw)
    py = ay - outer
    pb = ay + ah + outer
    top_band, bottom_band = max(0, py), max(0, H - pb)
    assert top_band > bottom_band     # 前提：上带更大
    spec = LayoutSpec(title_center=(0.5, 0.85))
    block_h = top_band + 200          # 装不下上带
    cx, cy = resolve_headline_center((W, H), frame, spec=spec, block_h=block_h)
    margin = config.HEADLINE_EDGE_MARGIN_FRAC * H
    assert cx == W // 2
    assert cy == int(round(margin + block_h / 2.0))


# ---------- 小机模右倾·标题在上：centered_top_tilt_right_small ----------

def test_centered_top_tilt_right_small_spec():
    lay = get_layout("centered_top_tilt_right_small")
    assert lay.id == "centered_top_tilt_right_small"
    assert lay.label == "居中吸顶·右倾斜·小机模·标题在上"
    assert lay.phone_rotation(0) == -20.0         # 右倾：顺时针，顶向右
    assert lay.spec.phone_overflow is False
    assert lay.spec.title_center[1] < lay.spec.phone_top_frac   # 标题在手机上方
    ref = get_layout("centered_top_tilt_right_5")
    small = lay.app_frame(CANVAS, (1179, 2556))
    normal = ref.app_frame(CANVAS, (1179, 2556))
    assert small[3] < normal[3]                   # 机模比常规小
    assert small[1] + small[3] <= config.CANVAS_HEIGHT   # 整台在画布内
    assert "centered_top_tilt_right_small" in [it["id"] for it in list_layouts()]
