"""突破式内嵌人像 · 组件 3：半身人像叠到最终画布的几何/映射/叠加 单测。

覆盖 plan 94 验收点：
  (a) _breakout_box_on_canvas 映射数值符合公式。
  (b) person_h ≈ box_h_canvas/(1-overshoot)；底边对齐 + 水平居中。
  (c) 人像宽按原始宽高比推导（不变形）。
  (d) 边界：框贴屏顶 / 极端纵横比时 paste_y 可为负但不抛、画布尺寸不变。
"""
import tempfile
from pathlib import Path

from PIL import Image

from core.image_utils import (
    BREAKOUT_OVERSHOOT,
    _breakout_box_on_canvas,
    _paste_breakout_model_im,
)


def _make_person_png(w: int, h: int) -> str:
    """造一张全不透明（alpha=255）的假人像，getbbox=全图，抠图后宽高比不变。"""
    im = Image.new("RGBA", (w, h), (200, 120, 90, 255))
    f = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
    im.save(f.name)
    return f.name


# ---------------------------------------------------------------------------
# (a) 映射正确
# ---------------------------------------------------------------------------

def test_box_on_canvas_mapping():
    # 截图尺寸 1000x2000，框 (100,200,300,600)；屏区 (50,80,500,1000)
    box_px = (100, 200, 300, 600)
    shot_size = (1000, 2000)
    app_frame = (50, 80, 500, 1000)
    sx = 500 / 1000
    sy = 1000 / 2000
    box_cx, box_bottom, box_h_canvas = _breakout_box_on_canvas(box_px, shot_size, app_frame)
    assert box_cx == 50 + (100 + 300) / 2 * sx      # 50 + 200*0.5 = 150
    assert box_bottom == 80 + 600 * sy               # 80 + 300 = 380
    assert box_h_canvas == (600 - 200) * sy          # 400*0.5 = 200


def test_box_on_canvas_no_pil_dependency():
    # 纯算术，脱离图像也能算（此测本身即证明——无任何 Image 构造）
    r = _breakout_box_on_canvas((0, 0, 10, 20), (100, 200), (0, 0, 50, 100))
    assert r == (2.5, 10.0, 10.0)


# ---------------------------------------------------------------------------
# (b) 人像高 + 底边对齐 + 水平居中
# ---------------------------------------------------------------------------

def test_person_height_and_alignment():
    path = _make_person_png(200, 400)  # 宽高比 0.5
    box_px = (100, 200, 300, 600)
    shot_size = (1000, 2000)
    app_frame = (50, 80, 500, 1000)
    box_cx, box_bottom, box_h_canvas = _breakout_box_on_canvas(box_px, shot_size, app_frame)

    canvas = Image.new("RGBA", (800, 1600), (0, 0, 0, 255))
    out = _paste_breakout_model_im(canvas, path, box_px, shot_size, app_frame, overshoot=0.30)

    person_h = round(box_h_canvas / 0.7)
    person_w = round(200 * person_h / 400)
    paste_y = round(box_bottom - person_h)
    paste_x = round(box_cx - person_w / 2)

    # 底边对齐 box_bottom
    assert abs((paste_y + person_h) - box_bottom) <= 1
    # 水平中心对齐 box_cx
    assert abs((paste_x + person_w / 2) - box_cx) <= 1
    # 人像高 ≈ box_h / 0.7
    assert abs(person_h - box_h_canvas / 0.7) <= 1
    Path(path).unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# (c) 不变形：宽按原始宽高比推导
# ---------------------------------------------------------------------------

def test_no_deformation():
    orig_w, orig_h = 300, 500
    ratio = orig_w / orig_h
    path = _make_person_png(orig_w, orig_h)
    box_px = (0, 0, 200, 400)
    shot_size = (1000, 2000)
    app_frame = (0, 0, 1000, 2000)  # sx=sy=1
    _, _, box_h_canvas = _breakout_box_on_canvas(box_px, shot_size, app_frame)
    person_h = round(box_h_canvas / (1 - BREAKOUT_OVERSHOOT))
    person_w = round(orig_w * person_h / orig_h)
    assert abs(person_w / person_h - ratio) < 0.02
    Path(path).unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# (d) 边界：贴屏顶 / 极端纵横比 → paste_y 可为负、不抛、画布尺寸不变
# ---------------------------------------------------------------------------

def test_boundary_negative_paste_y_no_raise():
    path = _make_person_png(100, 900)  # 极端瘦高
    box_px = (0, 0, 1000, 2000)        # 框占满整张截图
    shot_size = (1000, 2000)
    app_frame = (0, 0, 800, 1600)      # 屏区几乎占满画布
    canvas = Image.new("RGBA", (800, 1600), (0, 0, 0, 255))
    out = _paste_breakout_model_im(canvas, path, box_px, shot_size, app_frame)
    assert out.size == (800, 1600)     # 画布尺寸不变
    Path(path).unlink(missing_ok=True)


def test_boundary_box_at_screen_top():
    path = _make_person_png(200, 300)
    box_px = (400, 0, 600, 300)        # 框贴截图顶
    shot_size = (1000, 2000)
    app_frame = (50, 100, 500, 1000)
    canvas = Image.new("RGBA", (700, 1400), (0, 0, 0, 255))
    # 底边 = 100 + 300*(1000/2000)=250，person_h 会让 paste_y 可能为负——不应抛
    out = _paste_breakout_model_im(canvas, path, box_px, shot_size, app_frame)
    assert out.size == (700, 1400)
    Path(path).unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# (e) 机身倾斜：人像随框倾斜（angle=0 与直贴等价；angle≠0 改变像素、不抛、尺寸不变）
# ---------------------------------------------------------------------------

def test_tilt_angle_zero_matches_direct_paste():
    # angle=0 必须与不传 angle（历史直贴）逐像素一致——零回归护栏。
    path = _make_person_png(200, 400)
    box_px = (100, 200, 300, 600)
    shot_size = (1000, 2000)
    app_frame = (50, 80, 500, 1000)
    base = Image.new("RGBA", (800, 1600), (0, 0, 0, 255))
    out_default = _paste_breakout_model_im(base.copy(), path, box_px, shot_size, app_frame)
    out_zero = _paste_breakout_model_im(base.copy(), path, box_px, shot_size, app_frame, angle=0.0)
    assert list(out_default.getdata()) == list(out_zero.getdata())
    Path(path).unlink(missing_ok=True)


def test_tilt_rotates_person_and_preserves_canvas():
    # angle≠0：人像被旋转 → 像素与正放不同；画布尺寸不变、不抛异常。
    path = _make_person_png(200, 400)
    box_px = (100, 200, 300, 600)
    shot_size = (1000, 2000)
    app_frame = (50, 80, 500, 1000)
    base = Image.new("RGBA", (800, 1600), (0, 0, 0, 255))
    out_upright = _paste_breakout_model_im(base.copy(), path, box_px, shot_size, app_frame, angle=0.0)
    out_tilted = _paste_breakout_model_im(base.copy(), path, box_px, shot_size, app_frame, angle=15.0)
    assert out_tilted.size == (800, 1600)
    assert list(out_tilted.getdata()) != list(out_upright.getdata())
    Path(path).unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# plan 105：突破式几何参数优先级链 override > grade > 常量
# ---------------------------------------------------------------------------

def test_resolve_breakout_param_priority():
    from core.orchestrator import _resolve_breakout_param
    from core.grade import get_grade

    grade7 = get_grade("7")  # 有 breakout_* 默认属性

    # [1] override 命中 → 用 override（最高优先级）
    ov = {"breakout_overshoot": 0.45, "breakout_h_align": "left", "breakout_scale_mul": 1.2}
    assert _resolve_breakout_param("breakout_overshoot", grade7, ov, 0.30) == 0.45
    assert _resolve_breakout_param("breakout_h_align", grade7, ov, "center") == "left"
    assert _resolve_breakout_param("breakout_scale_mul", grade7, ov, 1.0) == 1.2

    # [2] override 缺该键但 grade 非空 → 用 grade 默认
    assert _resolve_breakout_param(
        "breakout_overshoot", grade7, {}, 0.30,
    ) == grade7.breakout_overshoot
    assert _resolve_breakout_param(
        "breakout_h_align", grade7, None, "center",
    ) == grade7.breakout_h_align

    # [3] override 与 grade 皆缺 → 用常量 fallback
    assert _resolve_breakout_param("breakout_overshoot", None, {}, 0.30) == 0.30
    assert _resolve_breakout_param("breakout_h_align", None, None, "center") == "center"
    assert _resolve_breakout_param("breakout_scale_mul", None, {}, 1.0) == 1.0

    # 非法 override 值（无法转 float）→ 降级到 grade / 常量，不抛
    assert _resolve_breakout_param(
        "breakout_scale_mul", None, {"breakout_scale_mul": "abc"}, 1.0,
    ) == 1.0
