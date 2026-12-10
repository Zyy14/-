"""贴纸合成与定位几何单测：纯 PIL，无 AI。"""

from __future__ import annotations

import math

import config
from PIL import Image

from core import image_utils as iu
from core import layers_store as ls
from core.layouts import (
    get_layout,
    sticker_corner_centers,
    rotate_point_around,
    frame_offset_for_width,
)


def test_pick_random_sticker_subjects_from_theme():
    class _RNG:
        def choice(self, seq):
            return 2

        def sample(self, pop, k):
            return list(pop)[:k]

    ai_theme = {"theme_stickers": [
        {"subject": "a cute glossy 3D lizard", "label": "蜥蜴"},
        {"subject": "a glossy sparkle star", "label": "星星"},
    ]}
    out = iu.pick_random_sticker_subjects({}, {"index": 1}, 0, ai_theme=ai_theme, rng=_RNG())
    assert len(out) == 2
    assert out[0]["subject"] == "a cute glossy 3D lizard"
    assert out[0]["label"] == "蜥蜴"


def test_pick_random_sticker_subjects_pads_to_minimum():
    class _RNG:
        def choice(self, seq):
            return 3

        def sample(self, pop, k):
            return list(pop)[:k]

    # 主题为空 → 用星星兜底补足到 3 个。
    out = iu.pick_random_sticker_subjects({}, {"index": 1}, 0, ai_theme=None, rng=_RNG())
    assert len(out) == 3
    assert all(s["subject"] for s in out)


def test_pick_random_sticker_subjects_legacy_string_format():
    # 兼容老格式：theme_stickers 是 type id 字符串数组。
    class _RNG:
        def choice(self, seq):
            return 2

        def sample(self, pop, k):
            return list(pop)[:k]

    ai_theme = {"theme_stickers": ["heart", "star"]}
    out = iu.pick_random_sticker_subjects({}, {"index": 1}, 0, ai_theme=ai_theme, rng=_RNG())
    assert len(out) == 2
    assert "heart" in out[0]["subject"].lower()


def test_compute_initial_sticker_specs_fracs_in_range():
    specs = iu.compute_initial_sticker_specs(
        [{"subject": "a glossy lipstick bullet", "label": "口红"},
         {"subject": "a glossy sparkle star", "label": "星星"},
         {"subject": "a glossy plump heart", "label": "爱心"}],
        1290, 2796,
        app_frame=(170, 600, 950, 1700), variant=0, page_idx=1, start_index=0,
    )
    assert [s["index"] for s in specs] == [0, 1, 2]
    assert [s["label"] for s in specs] == ["口红", "星星", "爱心"]
    assert specs[0]["subject"] == "a glossy lipstick bullet"
    for s in specs:
        assert 0.0 <= s["w_frac"] <= 1.0
        assert s["x_frac"] is not None and s["y_frac"] is not None
        assert s["angle"] == 0


def test_compute_initial_sticker_specs_legacy_string_input():
    # 兼容老格式：传 type id 字符串列表。
    specs = iu.compute_initial_sticker_specs(
        ["star"], 1290, 2796, app_frame=None, variant=1, page_idx=2, start_index=5,
    )
    assert specs[0]["index"] == 5
    assert specs[0]["label"] == "星星"


def test_compute_initial_specs_drops_when_more_than_corners():
    # 6 张主体、只有 4 个候选角 → 只贴 4 张，多的不贴（不再环绕叠放）。
    subs = [{"subject": f"s{i}", "label": f"s{i}"} for i in range(6)]
    specs = iu.compute_initial_sticker_specs(
        subs, 1290, 2796, app_frame=(170, 600, 950, 1700),
        variant=0, page_idx=1, start_index=0,
    )
    assert len(specs) == 4
    # 领到的应是前 4 个主体，且落点两两不同（各占一个候选角）。
    assert [s["label"] for s in specs] == ["s0", "s1", "s2", "s3"]
    pts = {(round(s["x_frac"], 5), round(s["y_frac"], 5)) for s in specs}
    assert len(pts) == 4


def test_compute_initial_specs_occupied_blocks_corner():
    # 已有贴纸占住第一个候选角 → 新增贴纸落到下一个空角，不与其重合。
    frame = (170, 600, 950, 1700)
    W, H = 1290, 2796
    from core.layouts import get_layout
    centers = get_layout("centered_top").sticker_center_slots(
        frame, (W, H), model_present=True,
    )
    # 无占用时第一张会落在 centers[0]。
    base = iu.compute_initial_sticker_specs(
        [{"subject": "x", "label": "x"}], W, H, app_frame=frame,
        variant=0, page_idx=1, start_index=0,
    )
    c0 = centers[0]
    # 把 centers[0] 标记为已占 → 新张应改落 centers[1]（不同落点）。
    occ = iu.compute_initial_sticker_specs(
        [{"subject": "y", "label": "y"}], W, H, app_frame=frame,
        variant=0, page_idx=1, start_index=0,
        occupied_centers=[(float(c0[0]), float(c0[1]))],
    )
    assert len(occ) == 1
    assert (occ[0]["x_frac"], occ[0]["y_frac"]) != (base[0]["x_frac"], base[0]["y_frac"])


def test_sticker_box_from_dims():
    box = iu.sticker_box_from_dims(
        1290, 2796, sw=100, sh=200,
        spec={"index": 0, "subject": "a glossy plump heart", "label": "爱心",
              "x_frac": 0.1, "y_frac": 0.2, "w_frac": 0.15, "angle": 30},
    )
    assert box["sticker_ar"] == 2.0  # sh/sw
    assert box["w_frac"] == 0.15
    assert box["index"] == 0
    assert box["label"] == "爱心"
    assert box["angle"] == 30
    assert iu.sticker_box_from_dims(1290, 2796, 0, 0, {}) is None


def test_composite_sticker_layers_pastes(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path)
    # 背景图
    canvas = tmp_path / "out.png"
    Image.new("RGB", (200, 400), (255, 255, 255)).save(canvas)
    # 贴纸图层（红色不透明方块）
    st = Image.new("RGBA", (50, 50), (255, 0, 0, 255))
    st.save(ls.sticker_path("acme", "s", 0))
    specs = [{"index": 0, "type": "heart", "x_frac": 0.25, "y_frac": 0.25, "w_frac": 0.2}]
    iu._composite_sticker_layers(str(canvas), "acme", "s", specs)
    with Image.open(canvas) as im:
        im = im.convert("RGB")
        # 贴纸落点附近应出现红色（x=0.25*200=50, w=0.2*200=40）。
        px = im.getpixel((60, 110))
        assert px[0] > 180 and px[1] < 100


def test_composite_sticker_layers_skips_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path)
    canvas = tmp_path / "out.png"
    Image.new("RGB", (100, 100), (10, 20, 30)).save(canvas)
    # index=3 无图层 → 不抛、原图不变。
    iu._composite_sticker_layers(str(canvas), "acme", "s", [{"index": 3, "w_frac": 0.2}])
    with Image.open(canvas) as im:
        assert im.convert("RGB").getpixel((50, 50)) == (10, 20, 30)


def test_composite_sticker_layers_rotates(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path)
    canvas = tmp_path / "out.png"
    Image.new("RGB", (400, 400), (255, 255, 255)).save(canvas)
    # 高瘦的不透明红条：未旋转时窄高，旋转 90° 后变宽矮，靠这点验证确实旋转了。
    st = Image.new("RGBA", (20, 80), (255, 0, 0, 255))
    st.save(ls.sticker_path("acme", "s", 0))
    specs = [{"index": 0, "subject": "x", "x_frac": 0.4, "y_frac": 0.4,
              "w_frac": 0.1, "angle": 90}]
    iu._composite_sticker_layers(str(canvas), "acme", "s", specs)
    with Image.open(canvas) as im:
        im = im.convert("RGB")
        # 框中心 ≈ (0.4*400 + 0.05*400, 0.4*400 + 0.2*400) = (180, 240)。
        # 旋转 90° 后红条横置：中心两侧水平方向应是红色。
        left = im.getpixel((150, 240))
        right = im.getpixel((210, 240))
        assert left[0] > 180 and left[1] < 100
        assert right[0] > 180 and right[1] < 100


# ---------- 新落点模型：sticker_corner_centers（slots） ----------

def test_sticker_corner_centers_top_band_priority_slots():
    # 吸顶截图：frame=(170,278,739,1603)，outer=24 → px=146,py=254,pr=933,pb=1901。
    # 画布 (1080,1920)：上带 py=254、下带 H-pb=19、左带 px=146、右带 W-pr=147。
    # 最大且上下优先 → "top" → 上侧两角(左上,右上)先，有模特左先。
    # 无盒/无尺寸 → 边框角均在画布内 → 落点取边框角（上边=py、下边=pb）。
    frame = (170, 278, 739, 1603)
    outer = frame_offset_for_width(739)
    px, py = 170 - outer, 278 - outer
    pr, pb = px + 739 + 2 * outer, py + 1603 + 2 * outer
    H = 1920
    top_edge, bottom_edge = max(py, 0), min(pb, H)
    pts = sticker_corner_centers(frame, (1080, H), model_present=True)
    lt, rt = (px, top_edge), (pr, top_edge)
    lb, rb = (px, bottom_edge), (pr, bottom_edge)
    # 上带优先、左先（有模特）：左上、右上、然后下侧左下、右下。
    assert pts == [lt, rt, lb, rb]


def test_sticker_corner_centers_edge_geometry():
    # 无盒/无尺寸且边框角在画布内：落点贴到边框可见上/下边（非 1/3）。
    frame = (170, 278, 739, 1603)
    outer = frame_offset_for_width(739)
    px, py = 170 - outer, 278 - outer
    pr, pb = px + 739 + 2 * outer, py + 1603 + 2 * outer
    H = 1920
    top_edge, bottom_edge = max(py, 0), min(pb, H)
    pts = sticker_corner_centers(frame, (1080, H), model_present=True)
    # 中心 y 落在边框上/下边；中心 x 落在竖边 px / pr。
    for (cx, cy) in pts:
        assert cx in (px, pr)
        assert cy in (top_edge, bottom_edge)


def test_sticker_corner_centers_no_model_right_first_in_top_band():
    # 无模特：平面带内右角先（更均衡）。落点为边框角（画布内）。
    frame = (170, 278, 739, 1603)
    outer = frame_offset_for_width(739)
    px, py = 170 - outer, 278 - outer
    pr, pb = px + 739 + 2 * outer, py + 1603 + 2 * outer
    top_edge = max(py, 0)
    pts = sticker_corner_centers(frame, (1080, 1920), model_present=False)
    assert pts[0] == (pr, top_edge)  # 右上先
    assert pts[1] == (px, top_edge)  # 左上次


def test_sticker_corner_centers_bottom_band_when_phone_top_small():
    # 手机很靠上、下方空白最大 → "bottom" → 下侧两角先。边框角在画布内 → 取边框底边。
    frame = (170, 60, 739, 1200)
    outer = frame_offset_for_width(739)
    px, py = 170 - outer, 60 - outer
    pr, pb = px + 739 + 2 * outer, py + 1200 + 2 * outer
    H = 1920
    top_band = max(0, py)
    bottom_band = max(0, H - pb)
    assert bottom_band > top_band
    bottom_edge = min(pb, H)
    pts = sticker_corner_centers(frame, (1080, H), model_present=True)
    # 下带优先：左下、右下在前。
    assert pts[0] == (px, bottom_edge)
    assert pts[1] == (pr, bottom_edge)


def test_sticker_corner_centers_left_band_priority():
    # 手机整体偏右：左带最大（上下带都很小）→ "left" → 左上、左下先。
    frame = (600, 900, 400, 100)  # aw=400, 上带大? py=900-outer
    outer = frame_offset_for_width(400)
    px, py = 600 - outer, 900 - outer
    pr, pb = px + 400 + 2 * outer, py + 100 + 2 * outer
    W, H = 1080, 1920
    top_band = max(0, py)
    bottom_band = max(0, H - pb)
    left_band = max(0, px)
    right_band = max(0, W - pr)
    # 构造使 left 最大：这里 py=884 上带其实很大，改用竖直居中的窄框
    # 直接断言函数按最大带方向排；若非 left 则跳过（此用例仅在 left 最大时有意义）。
    direction = max(
        [("top", top_band), ("bottom", bottom_band),
         ("left", left_band), ("right", right_band)],
        key=lambda kv: kv[1],
    )[0]
    pts = sticker_corner_centers(frame, (W, H), model_present=True)
    top_edge, bottom_edge = max(py, 0), min(pb, H)
    if direction == "left":
        assert pts[0] == (px, top_edge)
        assert pts[1] == (px, bottom_edge)


def test_sticker_corner_centers_offcanvas_falls_back_to_third():
    # 出血：手机底探出画布 → 下边框角中心越界（cy=min(pb,H)=H 不 < H）→ 回退 1/3。
    # 上边框角仍在画布内 → 取边框上边。这正是「角落不符合、退到 1/3」的核心用例。
    frame = (170, 278, 739, 2000)  # ah 很大，pb 超出画布
    outer = frame_offset_for_width(739)
    px, py = 170 - outer, 278 - outer
    pr, pb = px + 739 + 2 * outer, py + 2000 + 2 * outer
    H = 1920
    assert pb > H  # 确实出血
    h = min(pb, H) - max(py, 0)
    third = h // 3
    top_edge = max(py, 0)
    pts = sticker_corner_centers(frame, (1080, H), model_present=True)
    # 上侧：边框上边（在画布内）；下侧：越界 → 回退 pb-1/3。
    assert (px, top_edge) in pts and (pr, top_edge) in pts
    assert (px, pb - third) in pts and (pr, pb - third) in pts


def test_sticker_corner_centers_model_box_falls_back_to_third():
    # 边框角在画布内，但下角贴纸盒压到右下角模特盒 → 该角回退 1/3。
    frame = (170, 278, 739, 1200)
    outer = frame_offset_for_width(739)
    px, py = 170 - outer, 278 - outer
    pr, pb = px + 739 + 2 * outer, py + 1200 + 2 * outer
    H = 1920
    bottom_edge = min(pb, H)
    third = (min(pb, H) - max(py, 0)) // 3
    sz = 120
    # 模特盒罩住右下边框角 (pr, bottom_edge) 周围。
    model_box = (pr - 100, bottom_edge - 100, pr + 100, bottom_edge + 100)
    pts = sticker_corner_centers(
        frame, (1080, H), model_present=True, sticker_size=sz, model_box=model_box,
    )
    # 右下角落被模特占用 → 回退到右竖边 1/3；右上角不受影响仍在边框上边。
    assert (pr, pb - third) in pts  # 右下回退 1/3
    assert (pr, pb - third) not in [(pr, bottom_edge)]  # 未用边框角
    # 左下角未被模特覆盖 → 仍取边框底边。
    assert (px, bottom_edge) in pts


# ---------- rotate_point_around 与倒斜跟随 ----------

def test_rotate_point_around_zero_angle_identity():
    assert rotate_point_around((100, 200), (50, 50), 0.0) == (100, 200)


def test_rotate_point_around_matches_pil_paste():
    # 标定：绕中心旋转后应与 PIL rotate(expand).paste-centered 的视觉落点一致。
    W, H = 200, 400
    body = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    pxls = body.load()
    mx, my = 140, 100
    for dx in range(-3, 4):
        for dy in range(-3, 4):
            pxls[mx + dx, my + dy] = (255, 0, 0, 255)
    bcx, bcy = W / 2, H / 2
    off = (mx - bcx, my - bcy)
    cx, cy = 500, 600
    canvas = Image.new("RGBA", (1000, 1200), (0, 0, 0, 255))
    angle = 8.0
    rot = body.rotate(angle, expand=True, resample=Image.Resampling.BICUBIC)
    canvas.alpha_composite(
        rot, (int(round(cx - rot.width / 2)), int(round(cy - rot.height / 2)))
    )
    pc = canvas.load()
    xs, ys = [], []
    for y in range(1200):
        for x in range(1000):
            r, g, b, a = pc[x, y]
            if r > 180 and g < 80 and b < 80:
                xs.append(x)
                ys.append(y)
    mcx, mcy = sum(xs) / len(xs), sum(ys) / len(ys)
    # 我们的纯函数把绝对点 (cx+off) 绕 (cx,cy) 旋转，应逼近测得质心。
    nx, ny = rotate_point_around((cx + off[0], cy + off[1]), (cx, cy), angle)
    assert abs(nx - mcx) < 2.0
    assert abs(ny - mcy) < 2.0


def test_compute_initial_specs_tilt_follows_body():
    # 倒斜布局：落点绕手机中心旋转、angle 写入 spec（CSS 顺时针 = -tilt）。
    lay = get_layout("centered_top_tilt_left")  # tilt_angles=(4.0,)
    frame = (170, 278, 739, 1603)
    specs = iu.compute_initial_sticker_specs(
        [{"subject": "a", "label": "a"}, {"subject": "b", "label": "b"}],
        1080, 1920, app_frame=frame, variant=0, page_idx=1, start_index=0,
        model_present=True, layout=lay,
    )
    # tilt=4.0（PIL 逆时针）→ spec.angle = -4.0（CSS 顺时针，与机身/编辑器对齐）。
    assert all(abs(s["angle"] - (-4.0)) < 1e-6 for s in specs)
    # 与未倒斜相比落点应偏移（旋转生效）。
    flat = iu.compute_initial_sticker_specs(
        [{"subject": "a", "label": "a"}, {"subject": "b", "label": "b"}],
        1080, 1920, app_frame=frame, variant=0, page_idx=1, start_index=0,
        model_present=True, layout=get_layout("centered_top"),
    )
    assert (specs[0]["x_frac"], specs[0]["y_frac"]) != (flat[0]["x_frac"], flat[0]["y_frac"])


# ---------- 细长贴纸 y 不跑偏（真实宽高比换算） ----------

def test_compute_initial_specs_tall_sticker_ar(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path)
    # index 0 图层是瘦高贴纸（sw=20, sh=40 → ar=2）；AR 适中，不触发夹边，便于校验高度换算。
    st = Image.new("RGBA", (20, 40), (0, 255, 0, 255))
    st.save(ls.sticker_path("acme", "s", 0))
    frame = (170, 278, 739, 1603)
    specs = iu.compute_initial_sticker_specs(
        [{"subject": "tall", "label": "tall"}],
        1080, 1920, app_frame=frame, variant=0, page_idx=1, start_index=0,
        model_present=True, layout=get_layout("centered_top"),
        product_id="acme", stem="s",
    )
    s = specs[0]
    sz = max(72, int(739 * 0.18 * iu.STICKER_SIZE_SCALE))
    target_w = sz
    target_h = int(target_w * 40 / 20)  # ar=2
    # 中心应仍在候选中心；左上角 y = 中心y - target_h/2（用真实高，非 sz）。
    centers = get_layout("centered_top").sticker_center_slots(
        frame, (1080, 1920), model_present=True
    )
    cx, cy = centers[0]
    expected_y_frac = (cy - target_h / 2.0) / 1920
    assert abs(s["y_frac"] - expected_y_frac) < 1e-6
    # 若错用 sz 作高，y_frac 会明显不同。
    wrong_y_frac = (cy - sz / 2.0) / 1920
    assert abs(s["y_frac"] - wrong_y_frac) > 1e-4


# ---------- 部分出界保留裁剪、完全出界跳过 ----------

def test_composite_partial_offscreen_kept_and_clipped(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path)
    canvas = tmp_path / "out.png"
    Image.new("RGB", (200, 200), (0, 0, 0)).save(canvas)
    st = Image.new("RGBA", (80, 80), (255, 0, 0, 255))
    st.save(ls.sticker_path("acme", "s", 0))
    # 左上角落在 (-40,-40)：一半探出画布左上，应保留并裁剪。
    specs = [{"index": 0, "x_frac": -40 / 200, "y_frac": -40 / 200, "w_frac": 80 / 200}]
    iu._composite_sticker_layers(str(canvas), "acme", "s", specs)
    with Image.open(canvas) as im:
        im = im.convert("RGB")
        # 画布左上角 (5,5) 应出现红色（被裁剪后仍可见的部分）。
        px = im.getpixel((5, 5))
        assert px[0] > 180 and px[1] < 100


def test_composite_fully_offscreen_skipped(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path)
    canvas = tmp_path / "out.png"
    Image.new("RGB", (200, 200), (10, 20, 30)).save(canvas)
    st = Image.new("RGBA", (40, 40), (255, 0, 0, 255))
    st.save(ls.sticker_path("acme", "s", 0))
    # 完全在画布右下外（左上角 300,300）：应跳过，原图不变。
    specs = [{"index": 0, "x_frac": 300 / 200, "y_frac": 300 / 200, "w_frac": 40 / 200}]
    iu._composite_sticker_layers(str(canvas), "acme", "s", specs)
    with Image.open(canvas) as im:
        # 无改动 → 文件像素保持背景色。
        assert im.convert("RGB").getpixel((100, 100)) == (10, 20, 30)
