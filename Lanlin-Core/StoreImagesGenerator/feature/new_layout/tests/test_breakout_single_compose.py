"""plan 97：单图突破式内嵌人像的合成/叠加几何单测（合成假图，不碰 rembg）。"""
import tempfile
from pathlib import Path

from PIL import Image

from core.image_utils import (
    BREAKOUT_SINGLE_TOP_FRAC,
    _breakout_single_geometry,
    _paste_breakout_single_im,
)


def _save_person(w: int, h: int, top_frac: float) -> str:
    """造一张假人像：上半透明、下半不透明红。下半 = 从 top_frac*h 处到底边。"""
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    lower_top = int(round(h * top_frac))
    lower = Image.new("RGBA", (w, h - lower_top), (220, 30, 30, 255))
    im.paste(lower, (0, lower_top))
    out = Path(tempfile.gettempdir()) / f"bsi_person_{w}x{h}.png"
    im.save(out)
    return str(out)


def _canvas(w=1000, h=1600):
    return Image.new("RGBA", (w, h), (10, 200, 30, 255))  # 显眼底色便于判定覆盖


# (a) 几何：公式正确
def test_geometry_formula():
    box_px = (100.0, 200.0, 300.0, 600.0)  # 原始截图坐标
    shot_size = (400, 800)
    app_frame = (50, 60, 800, 1200)  # ax, ay, target_w, target_h
    tf = BREAKOUT_SINGLE_TOP_FRAC

    box_cx, box_top, box_bottom, box_h_canvas, person_h = _breakout_single_geometry(
        box_px, shot_size, app_frame, tf,
    )
    sx = 800 / 400
    sy = 1200 / 800
    exp_cx = 50 + (100 + 300) / 2 * sx
    exp_bottom = 60 + 600 * sy
    exp_h = (600 - 200) * sy

    assert abs(box_cx - exp_cx) < 1e-6
    assert abs(box_bottom - exp_bottom) < 1e-6
    assert abs(box_h_canvas - exp_h) < 1e-6
    assert abs(person_h - box_h_canvas / (1 - tf)) < 1e-6
    assert abs(box_top - (box_bottom - box_h_canvas)) < 1e-6
    paste_y = box_bottom - person_h
    assert abs(paste_y - (box_bottom - person_h)) < 1e-6


def test_geometry_no_pil_dependency():
    # 纯算术：不需要任何图像即可求值
    r = _breakout_single_geometry((0, 0, 100, 100), (100, 100), (0, 0, 100, 100))
    assert len(r) == 5
    assert all(isinstance(v, float) for v in r)


# (b) 盖框 + 圆角
def test_lower_covers_box_and_round_corner():
    # 令框在画布上足够大且居中，便于逐点判定
    box_px = (100.0, 100.0, 300.0, 500.0)
    shot_size = (400, 800)
    app_frame = (0, 0, 800, 1600)
    tf = BREAKOUT_SINGLE_TOP_FRAC

    box_cx, box_top, box_bottom, box_h_canvas, person_h_f = _breakout_single_geometry(
        box_px, shot_size, app_frame, tf,
    )
    # 造人像：宽高比让 person_w 足够宽覆盖框
    person_h = int(round(person_h_f))
    person = _save_person(300, person_h, tf)

    canvas = _canvas(800, 1600)
    out = _paste_breakout_single_im(canvas, person, box_px, shot_size, app_frame, tf)
    px = out.load()

    # 新语义：下半盖框宽 = 真实内嵌框宽 box_w_canvas（不再等于人像原始宽）。
    sx = app_frame[2] / shot_size[0]
    person_w = int(round((box_px[2] - box_px[0]) * sx))
    x_left = int(round(box_cx - person_w / 2))
    x_right = x_left + person_w - 1
    y_top = int(round(box_top))
    y_bot = int(round(box_bottom)) - 1

    def is_person(x, y):
        r, g, b, a = px[x, y]
        return a > 0 and r > 150 and g < 100  # 人像红

    def is_bg(x, y):
        r, g, b, a = px[x, y]
        return (r, g, b) == (10, 200, 30)  # 画布底色

    # 盖框区中心：来自人像下半
    cy = (y_top + y_bot) // 2
    assert is_person(int(round(box_cx)), cy)
    # 框内靠近四角（往内缩 radius 距离）应被人像覆盖
    inset = 30
    assert is_person(x_left + inset, y_top + inset)
    assert is_person(x_right - inset, y_bot - inset)
    # 圆角外的角点（下半区的最外角）应仍是画布底色（圆角遮罩生效、方角未戳出）
    assert is_bg(x_left, y_bot)
    assert is_bg(x_right, y_bot)


# (c) COVER 到真实框宽：不拉伸内容（等比缩放）、盖框宽 = 真实内嵌框宽
def test_cover_fills_box_width_without_distortion():
    box_px = (100.0, 100.0, 300.0, 500.0)  # 框宽(截图) = 200
    shot_size = (400, 800)
    app_frame = (0, 0, 800, 1600)          # sx = 2 → box_w_canvas = 400
    tf = BREAKOUT_SINGLE_TOP_FRAC
    _, box_top, box_bottom, box_h_canvas, person_h_f = _breakout_single_geometry(
        box_px, shot_size, app_frame, tf,
    )
    person_h = int(round(person_h_f))
    # 造一张与框比例不同的偏方人像，考验 cover 是否真按框宽铺满而非按原图比例
    person = _save_person(250, person_h, tf)
    canvas = _canvas(800, 1600)
    out = _paste_breakout_single_im(canvas, person, box_px, shot_size, app_frame, tf)
    assert out.size == (800, 1600)
    px = out.load()

    box_cx = (box_px[0] + box_px[2]) / 2 * (app_frame[2] / shot_size[0])
    box_w_canvas = int(round((box_px[2] - box_px[0]) * (app_frame[2] / shot_size[0])))
    x_left = int(round(box_cx - box_w_canvas / 2))
    x_right = x_left + box_w_canvas - 1
    y_bot = int(round(box_bottom)) - 1

    def is_person(x, y):
        r, g, b, a = px[x, y]
        return a > 0 and r > 150 and g < 100

    # 下半盖框区左右两侧（往内缩过圆角）都应被人像覆盖 → 证明确实铺满了真实框宽
    inset = 30
    cy = (int(round(box_top)) + y_bot) // 2
    assert is_person(x_left + inset, cy)
    assert is_person(x_right - inset, cy)


# (d) 倾斜
def test_angle_zero_equals_direct():
    box_px = (100.0, 100.0, 300.0, 500.0)
    shot_size = (400, 800)
    app_frame = (0, 0, 800, 1600)
    person = _save_person(300, 700, BREAKOUT_SINGLE_TOP_FRAC)

    a = _paste_breakout_single_im(_canvas(), person, box_px, shot_size, app_frame)
    b = _paste_breakout_single_im(_canvas(), person, box_px, shot_size, app_frame, angle=0.0)
    assert a.tobytes() == b.tobytes()


def test_angle_nonzero_changes_pixels_same_size():
    box_px = (100.0, 100.0, 300.0, 500.0)
    shot_size = (400, 800)
    app_frame = (0, 0, 800, 1600)
    person = _save_person(300, 700, BREAKOUT_SINGLE_TOP_FRAC)

    a = _paste_breakout_single_im(_canvas(), person, box_px, shot_size, app_frame, angle=0.0)
    b = _paste_breakout_single_im(_canvas(), person, box_px, shot_size, app_frame, angle=8.0)
    assert a.size == b.size == (1000, 1600)
    assert a.tobytes() != b.tobytes()


# (e) 边界：框贴屏顶时 paste_y 可为负，不抛，画布尺寸不变
def test_boundary_negative_paste_y_and_extreme_ar():
    # 框贴近屏顶 → box_top 很小 → paste_y 为负
    box_px = (100.0, 0.0, 300.0, 400.0)
    shot_size = (400, 800)
    app_frame = (0, 0, 800, 1600)
    tf = BREAKOUT_SINGLE_TOP_FRAC
    _, box_top, box_bottom, box_h_canvas, person_h_f = _breakout_single_geometry(
        box_px, shot_size, app_frame, tf,
    )
    paste_y = box_bottom - person_h_f
    assert paste_y < 0  # 冲出屏顶

    # 极端纵横比人像
    person = _save_person(60, int(round(person_h_f)), tf)
    canvas = _canvas(800, 1600)
    out = _paste_breakout_single_im(canvas, person, box_px, shot_size, app_frame, tf, angle=5.0)
    assert out.size == (800, 1600)


# ---------------------------------------------------------------------------
# plan 105：h_align / scale_mul / clamp / 参数优先级
# ---------------------------------------------------------------------------


def _person():
    return _save_person(300, 700, BREAKOUT_SINGLE_TOP_FRAC)


def test_h_align_center_scale_one_zero_regression():
    # h_align="center" + scale_mul=1.0 必须与不传（历史直贴）逐像素一致——零回归护栏。
    box_px = (100.0, 100.0, 300.0, 500.0)
    shot_size = (400, 800)
    app_frame = (0, 0, 800, 1600)
    person = _person()
    a = _paste_breakout_single_im(_canvas(), person, box_px, shot_size, app_frame)
    b = _paste_breakout_single_im(
        _canvas(), person, box_px, shot_size, app_frame,
        h_align="center", scale_mul=1.0,
    )
    assert a.tobytes() == b.tobytes()


def test_h_align_left_right_shift_direction():
    # left 偏移人像重心向左、right 向右——通过下半盖框区左右缘的覆盖情况判定方向。
    box_px = (100.0, 100.0, 300.0, 500.0)
    shot_size = (400, 800)
    app_frame = (0, 0, 800, 1600)
    person = _person()
    _, box_top, box_bottom, _bh, _ph = _breakout_single_geometry(
        box_px, shot_size, app_frame, BREAKOUT_SINGLE_TOP_FRAC,
    )
    cy = (int(round(box_top)) + int(round(box_bottom)) - 1) // 2

    def load(h_align):
        out = _paste_breakout_single_im(
            _canvas(), person, box_px, shot_size, app_frame, h_align=h_align,
        )
        return out.load()

    def person_x_range(px, y):
        xs = [x for x in range(800) if px[x, y][3] > 0
              and px[x, y][0] > 150 and px[x, y][1] < 100]
        return (min(xs), max(xs)) if xs else (None, None)

    l_lo, l_hi = person_x_range(load("left"), cy)
    c_lo, c_hi = person_x_range(load("center"), cy)
    r_lo, r_hi = person_x_range(load("right"), cy)
    # 中心点：left < center < right
    lc = (l_lo + l_hi) / 2
    cc = (c_lo + c_hi) / 2
    rc = (r_lo + r_hi) / 2
    assert lc < cc < rc


def test_scale_mul_enlarges_person():
    # scale_mul > 1 → 人像更高（person_h 更大）；scale_mul < 1 → 更矮。等比不变形。
    box_px = (100.0, 100.0, 300.0, 500.0)
    shot_size = (400, 800)
    app_frame = (0, 0, 800, 1600)
    tf = BREAKOUT_SINGLE_TOP_FRAC
    person = _person()

    def top_person_y(scale_mul):
        # 人像顶边所在 y（最上一行仍有人像像素）——scale 越大越高、顶边越靠上（y 越小）。
        out = _paste_breakout_single_im(
            _canvas(), person, box_px, shot_size, app_frame, tf,
            scale_mul=scale_mul,
        )
        px = out.load()
        cx = int(round((box_px[0] + box_px[2]) / 2 * (app_frame[2] / shot_size[0])))
        for y in range(1600):
            r, g, b, a = px[cx, y]
            if a > 0 and r > 150 and g < 100:
                return y
        return 1600

    small = top_person_y(0.8)
    big = top_person_y(1.3)
    # scale_mul 越大人像越高，顶边越靠上（y 更小）
    assert big < small


def test_clamp_out_of_range_no_raise():
    from core.image_utils import _clamp_breakout_params

    # overshoot 越界被 clamp 到 [0, 0.9]；scale_mul 到 [0.3, 3]；非法 h_align → center
    ov, ha, sm = _clamp_breakout_params(1.5, "diagonal", 99.0)
    assert ov == 0.9 and ha == "center" and sm == 3.0
    ov, ha, sm = _clamp_breakout_params(-0.5, "left", 0.01)
    assert ov == 0.0 and ha == "left" and sm == 0.3
    # 非数值也不抛
    ov, ha, sm = _clamp_breakout_params("x", None, "y")
    assert 0.0 <= ov <= 0.9 and ha == "center" and 0.3 <= sm <= 3.0
