"""跨页延伸（方案 B）接收页单测：验证接收页在左缘纯算重建上一页那部右溢手机的右半。

覆盖：
  - 配对解析入口 resolve_extend_receive_geometry 返回上一页手机几何 + 倾斜角；
  - _composite_prev_extend_im 确实在接收页左缘贴出非空手机像素，
    贴附坐标 = x_prev - canvas_width（左半越界被裁，只露右半）；
  - 接续半边与上一页右溢半边几何互补（右缘 == (x_prev - W) + target_w）；
  - 上一页布局非延伸 / prev_extend 缺省 → 不触发（零回归防线）。

不触发真实 AI/生图，只在内存里造截图 + 纯背景画布走合成内核。
"""
from __future__ import annotations

from PIL import Image

import config
from core.image_utils import _composite_prev_extend_im, _finalize_composite
from core.layouts import get_layout, resolve_extend_receive_geometry
from core.frame_style import get_frame_style


W, H = config.CANVAS_WIDTH, config.CANVAS_HEIGHT
_BG = (40, 60, 90)
_SHOT_WH = (1179, 2556)


def _mk_shot(c=(180, 200, 230)) -> Image.Image:
    return Image.new("RGBA", _SHOT_WH, c + (255,))


def _mk_canvas() -> Image.Image:
    return Image.new("RGBA", (W, H), _BG + (255,))


def _count_non_bg(img: Image.Image, box) -> int:
    """box=(x0,y0,x1,y1) 区域内与纯背景色不同的像素数。"""
    crop = img.convert("RGB").crop(box)
    return sum(1 for px in crop.getdata() if px != _BG)


# ---------- 配对解析入口 ----------

def test_resolve_geometry_matches_prev_app_frame():
    """接收页解析出的上一页手机几何 == 上一页布局 app_frame，倾斜角随上一页轮换。"""
    prev = get_layout("phone_extend_right_tilt_left")
    geo = resolve_extend_receive_geometry(prev, (W, H), _SHOT_WH, prev_page_index=1)
    assert geo["frame"] == prev.app_frame((W, H), _SHOT_WH)
    assert geo["angle"] == prev.phone_rotation(1) == 6.0


def test_receive_layout_declares_from_prev():
    """接收页布局带 phone_extends_from_prev，延伸页带 phone_extends_next。"""
    recv = get_layout("phone_extend_receive_tilt_left")
    prev = get_layout("phone_extend_right_tilt_left")
    assert recv.phone_extends_from_prev is True
    assert prev.phone_extends_next is True


# ---------- 左缘接续半边 ----------

def test_prev_extend_pastes_nonempty_left_band():
    """接收页左缘应出现非空手机像素（重建的上一页右半）。"""
    prev = get_layout("phone_extend_right_tilt_left")
    canvas = _mk_canvas()
    before = canvas.tobytes()
    out = _composite_prev_extend_im(
        canvas, _mk_shot(), prev, pi=0, prev_page_index=1,
        frame_style=get_frame_style(None),
    )
    assert out.tobytes() != before  # 画布确被改动

    x_prev, _, target_w, _ = prev.app_frame((W, H), _SHOT_WH)
    right_edge = (x_prev - W) + target_w
    assert right_edge > 0  # 右半确有一段落在接收页画布内

    # 左缘 [0, right_edge] 带内应有大量非空像素（含机身白描边/黑框/截图）。
    band = _count_non_bg(out, (0, 0, max(1, right_edge), H))
    assert band > 5000, f"接续半边像素过少: {band}"


def _count_screen_color(img: Image.Image, box, tol=12) -> int:
    """box 区域内接近截图屏幕填充色 (180,200,230) 的像素数。

    屏幕色是蓝灰，辉光是红系——用屏幕色近似匹配可稳健定位「机身+截图」所在，
    不受辉光软边缘干扰（辉光不会命中屏幕色）。
    """
    sc = (180, 200, 230)
    crop = img.convert("RGB").crop(box)
    n = 0
    for r, g, b in crop.getdata():
        if abs(r - sc[0]) <= tol and abs(g - sc[1]) <= tol and abs(b - sc[2]) <= tol:
            n += 1
    return n


def test_prev_extend_paste_x_equals_xprev_minus_canvas():
    """接续半边贴附坐标 = x_prev - canvas_width（正放，避开旋转软边缘干扰）。

    正放布局下：上一页手机整体左移一个画布宽后，只有 [x_prev-W, x_prev-W+target_w] 的屏区
    落在本页画布内。用屏幕色定位：左缘含屏幕色、右缘之外无屏幕色，证明确实左移了整画布宽。
    """
    prev = get_layout("phone_extend_right_flat")  # 正放，angle=0
    canvas = _mk_canvas()
    out = _composite_prev_extend_im(
        canvas, _mk_shot(), prev, pi=0, prev_page_index=1,
        frame_style=get_frame_style(None),
    )
    x_prev, _, target_w, _ = prev.app_frame((W, H), _SHOT_WH)
    receive_x = x_prev - W
    assert receive_x < 0  # 左半越界被裁
    screen_right = receive_x + target_w  # 接续屏区右缘（本页画布坐标）

    # 左缘 [0, screen_right] 内应有大量屏幕色（重建的上一页右半屏区）。
    left = _count_screen_color(out, (0, 0, max(1, screen_right), H))
    assert left > 5000, f"接续屏区屏幕色像素过少: {left}"

    # 屏区右缘往右（+机身白边黑框宽裕量）之外不应再有屏幕色，证明左移量 == 整画布宽 W。
    from core.layouts import frame_offset_for_width
    outer = frame_offset_for_width(target_w)
    beyond = min(W, screen_right + outer * 3)
    tail = _count_screen_color(out, (beyond, 0, W, H))
    assert tail == 0, f"屏区右缘之外不应有屏幕色（左移量应为整画布宽），实测 {tail}"


def test_prev_extend_complements_prev_overflow():
    """接续半边覆盖的是上一页被裁掉的右溢部分：接收页右缘对应上一页 x 坐标应 > 画布宽。"""
    prev = get_layout("phone_extend_right_flat")
    x_prev, _, target_w, _ = prev.app_frame((W, H), _SHOT_WH)
    # 上一页手机右缘（自身画布坐标）超出画布宽 → 那部分在上一页被裁，正是接收页要补的。
    assert x_prev + target_w > W
    # 接收页里这段的右缘 = 上一页右缘 - W，落在画布内。
    assert 0 < (x_prev + target_w) - W <= W


# ---------- 零回归防线 ----------

def test_non_extend_prev_layout_no_op():
    """上一页布局非延伸（phone_extends_next=False）→ 不动画布。"""
    non_extend_prev = get_layout("centered_top")  # 无 phone_extends_next
    canvas = _mk_canvas()
    before = canvas.tobytes()
    out = _composite_prev_extend_im(
        canvas, _mk_shot(), non_extend_prev, pi=0,
        frame_style=get_frame_style(None),
    )
    assert out.tobytes() == before  # 纹丝不动


def test_finalize_without_prev_extend_untouched_left_band(tmp_path):
    """_finalize_composite 不传 prev_extend（默认 None）→ 接收布局下左缘无接续半边。

    对照组：同一接收布局，一次带 prev_extend、一次不带，带的那次左缘非空像素应显著更多。
    """
    bg = _mk_canvas().convert("RGB")
    shot = _mk_shot()
    shot_path = tmp_path / "prev_shot.png"
    shot.convert("RGB").save(shot_path)

    recv_layout = get_layout("phone_extend_receive_flat")
    prev_layout = get_layout("phone_extend_right_flat")

    # 无 prev_extend
    p_none = tmp_path / "none.png"
    bg.save(p_none)
    _finalize_composite(
        str(p_none), "", "overlay", None,
        force_corner_overlay=False, layout=recv_layout,
        show_stickers=False, variant=0,
    )
    x_prev, _, target_w, _ = prev_layout.app_frame((W, H), _SHOT_WH)
    right_edge = max(1, (x_prev - W) + target_w)
    with Image.open(p_none) as im_none:
        band_none = _count_non_bg(im_none, (0, 0, right_edge, H))

    # 带 prev_extend
    p_ext = tmp_path / "ext.png"
    bg.save(p_ext)
    _finalize_composite(
        str(p_ext), "", "overlay", None,
        force_corner_overlay=False, layout=recv_layout,
        show_stickers=False, variant=0,
        prev_extend={
            "shot": str(shot_path), "layout": prev_layout, "page_index": 1,
        },
    )
    with Image.open(p_ext) as im_ext:
        band_ext = _count_non_bg(im_ext, (0, 0, right_edge, H))

    assert band_ext > band_none + 5000, (
        f"带 prev_extend 左缘应多出接续半边: none={band_none} ext={band_ext}"
    )
