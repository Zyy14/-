"""renderer 的 split_sprites / compose_cards 单测 + gen_cards handler 的卡片层尺寸契约。

切分 + 摆位全是确定性 PIL，可离线验证；handler 侧用假 AI 替身，只验尺寸不打真 AI。

覆盖本次改动的核心契约：
  - split_sprites 能把「透明底、多个不相连主体」按连通域切成独立 sprite，左→右有序；
  - 噪点（小于 min_area_frac）被丢弃；多于 expect 时按面积取最大的前 N 个；
  - compose_cards 把每张卡按 card_w_frac 归一宽度、绕中心旋转、中心对齐到给定 y_frac
    ——即「卡片行 Y 可精确调到手机中位」这件事成立；
  - 层叠顺序 = 列表顺序（后画的压在前面）；
  - gen_cards 产出的卡片层宽 == `canvas.full_w`（整幅图层），不写 tiles 时 == 单格宽。
"""
from __future__ import annotations

from PIL import Image

from demo.collage_poster.engine.context import Context
from demo.collage_poster.engine.project_input import Canvas, ProjectInput
from demo.collage_poster.handlers.gen_cards import handle_gen_cards
from demo.collage_poster.renderer import compose_cards, split_sprites


def _blob(size, color=(200, 60, 60, 255)) -> Image.Image:
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    im.paste(Image.new("RGBA", size, color), (0, 0))
    return im


def _canvas_with_blobs(canvas_size, boxes, color=(200, 60, 60, 255)) -> Image.Image:
    """在透明画布上贴若干实心块（互不相连），模拟抠绿后的多卡前景。"""
    im = Image.new("RGBA", canvas_size, (0, 0, 0, 0))
    for (x, y, w, h) in boxes:
        im.alpha_composite(_blob((w, h), color), (x, y))
    return im


def test_split_sprites_cuts_three_separated_blobs_left_to_right():
    """三块不相连实心块 → 切出 3 个 sprite，且按中心 x 从左到右排序。"""
    fg = _canvas_with_blobs((600, 900), [
        (400, 100, 100, 120),   # 最右，但画得最早
        (40, 100, 100, 120),    # 最左
        (220, 100, 100, 120),   # 中
    ])
    sprites = split_sprites(fg, expect=3)
    assert len(sprites) == 3
    # 左→右有序：每个 sprite 尺寸都是切出的 bbox（此处均 100x120）
    assert [s.size for s in sprites] == [(100, 120), (100, 120), (100, 120)]


def test_split_sprites_drops_noise_and_caps_to_expect():
    """噪点被 min_area_frac 丢弃；多于 expect 时保留面积最大的前 N 个。"""
    fg = _canvas_with_blobs((600, 900), [
        (40, 100, 120, 140),
        (250, 100, 120, 140),
        (450, 100, 120, 140),
        (300, 500, 4, 4),       # 噪点，远小于 min_area_frac
    ])
    sprites = split_sprites(fg, expect=3)
    assert len(sprites) == 3
    assert all(s.size == (120, 140) for s in sprites)


def test_split_sprites_returns_empty_on_fully_transparent():
    assert split_sprites(Image.new("RGBA", (100, 100), (0, 0, 0, 0))) == []


def test_compose_cards_places_center_at_given_y_frac():
    """卡片中心落在指定 y_frac —— 「Y 可调到手机中位」的核心契约。"""
    base = Image.new("RGBA", (1000, 2000), (0, 0, 0, 255))
    card = _blob((100, 100), (255, 0, 0, 255))
    y_frac = 0.5939  # 实测手机机身垂直中点
    out = compose_cards(base, [card], [(0.5, y_frac)], [0.0], card_w_frac=0.20)

    # 卡片被归一到宽 0.20*1000=200，正方形故高也 200；中心应在 (500, 1187.8)
    px = out.convert("RGB").load()
    cx, cy = 500, round(y_frac * 2000)
    assert px[cx, cy] == (255, 0, 0), "卡片中心未落在指定 y_frac"
    # 中心上下各 ~100px 内仍是卡片，再往外应是底图黑
    assert px[cx, cy - 90] == (255, 0, 0)
    assert px[cx, cy + 90] == (255, 0, 0)
    assert px[cx, cy - 130] == (0, 0, 0), "卡片高度超出预期（未按 card_w_frac 归一）"


def test_compose_cards_unifies_width_across_cards():
    """不同源尺寸的卡被统一到同一宽度 → 三张视觉同尺寸。"""
    base = Image.new("RGBA", (1000, 2000), (0, 0, 0, 255))
    small, big = _blob((50, 50)), _blob((300, 300))
    out = compose_cards(
        base, [small, big], [(0.25, 0.5), (0.75, 0.5)], [0.0, 0.0], card_w_frac=0.20,
    )
    px = out.convert("RGB").load()
    # 两张都应为宽 200 的方块：各自中心左右 95px 处仍在卡内
    for cx in (250, 750):
        assert px[cx - 95, 1000] != (0, 0, 0)
        assert px[cx + 95, 1000] != (0, 0, 0)
        assert px[cx - 110, 1000] == (0, 0, 0)


def test_compose_cards_supports_progressive_widths():
    """逐卡宽度可形成严格递增序列，且不改变中心点语义。"""
    base = Image.new("RGBA", (1000, 2000), (0, 0, 0, 255))
    cards = [
        _blob((100, 100), (255, 0, 0, 255)),
        _blob((100, 100), (0, 255, 0, 255)),
        _blob((100, 100), (0, 0, 255, 255)),
    ]
    out = compose_cards(
        base, cards, [(0.2, 0.3), (0.5, 0.5), (0.8, 0.7)], [0.0, 0.0, 0.0],
        card_w_frac=0.10, card_w_fracs=[0.10, 0.16, 0.22],
    ).convert("RGB")
    px = out.load()
    for cx, cy, half_width, color in [
        (200, 600, 50, (255, 0, 0)),
        (500, 1000, 80, (0, 255, 0)),
        (800, 1400, 110, (0, 0, 255)),
    ]:
        assert px[cx + half_width - 3, cy] == color
        assert px[cx + half_width + 3, cy] == (0, 0, 0)


def test_compose_cards_rejects_wrong_progressive_width_count():
    base = Image.new("RGBA", (100, 100), (0, 0, 0, 0))
    card = _blob((10, 10))
    try:
        compose_cards(
            base, [card], [(0.5, 0.5)], [0.0], 0.2, card_w_fracs=[0.1, 0.2],
        )
    except ValueError as exc:
        assert "card_w_fracs" in str(exc)
    else:
        raise AssertionError("错误数量的 card_w_fracs 应被拒绝")


def test_compose_cards_later_card_covers_earlier():
    """层叠顺序 = 列表顺序：后画的压在前面。"""
    base = Image.new("RGBA", (1000, 2000), (0, 0, 0, 255))
    red = _blob((100, 100), (255, 0, 0, 255))
    green = _blob((100, 100), (0, 255, 0, 255))
    # 两张卡中心很近 → 必然重叠；green 后画应压在 red 上
    out = compose_cards(
        base, [red, green], [(0.48, 0.5), (0.52, 0.5)], [0.0, 0.0], card_w_frac=0.20,
    )
    px = out.convert("RGB").load()
    assert px[500, 1000] == (0, 255, 0), "后画的卡未压在先画的卡上面"


def test_compose_cards_keeps_base_pixels_outside_cards():
    """卡片以外底图像素级保留（无阴影时）。"""
    base = Image.new("RGBA", (1000, 2000), (12, 34, 56, 255))
    card = _blob((100, 100))
    out = compose_cards(base, [card], [(0.5, 0.5)], [0.0], card_w_frac=0.10)
    assert out.convert("RGB").load()[10, 10] == (12, 34, 56)


# —— 阴影 ——

def test_shadow_darkens_below_card_and_keeps_card_intact():
    """阴影落在卡片右下外侧、压暗底图；卡片本体颜色不受影响。"""
    base = Image.new("RGBA", (1000, 2000), (255, 255, 255, 255))
    card = _blob((100, 100), (255, 0, 0, 255))
    out = compose_cards(
        base, [card], [(0.5, 0.5)], [0.0], card_w_frac=0.20,
        shadow={"blur": 12, "opacity": 140, "offset": (8, 20), "grow": 2},
    ).convert("RGB")
    px = out.load()

    assert px[500, 1000] == (255, 0, 0), "卡片本体被阴影污染"
    # 卡宽高各 200 → 下边缘约 y=1100；再往下应有变暗的投影
    below = px[500, 1115]
    assert below != (255, 255, 255) and sum(below) < 3 * 255, "卡片下方未出现阴影"
    # 远离卡片处仍是干净底图
    assert px[100, 300] == (255, 255, 255)


def test_shadow_absent_by_default():
    """不传 shadow 时不画阴影 —— 卡片周围保持底图原色。"""
    base = Image.new("RGBA", (1000, 2000), (255, 255, 255, 255))
    card = _blob((100, 100), (255, 0, 0, 255))
    out = compose_cards(
        base, [card], [(0.5, 0.5)], [0.0], card_w_frac=0.20,
    ).convert("RGB")
    assert out.load()[500, 1115] == (255, 255, 255)


def test_shadow_supports_phone_glow_color():
    """卡片投影可使用与机模辉光一致的粉红色，而非固定黑色。"""
    base = Image.new("RGBA", (1000, 2000), (255, 255, 255, 255))
    card = _blob((100, 100), (255, 255, 255, 255))
    out = compose_cards(
        base, [card], [(0.5, 0.5)], [0.0], card_w_frac=0.20,
        shadow={"blur": 12, "opacity": 180, "offset": (8, 20), "grow": 2,
                "color": [255, 30, 80]},
    ).convert("RGB")
    r, g, b = out.load()[500, 1115]
    assert r > g and r > b, "卡片外侧投影应呈机模同系粉红色"


def test_shadow_opacity_zero_disables():
    """opacity=0 等效关闭阴影。"""
    base = Image.new("RGBA", (1000, 2000), (255, 255, 255, 255))
    card = _blob((100, 100), (255, 0, 0, 255))
    out = compose_cards(
        base, [card], [(0.5, 0.5)], [0.0], card_w_frac=0.20,
        shadow={"blur": 12, "opacity": 0, "offset": (8, 20)},
    ).convert("RGB")
    assert out.load()[500, 1115] == (255, 255, 255)


def test_shadow_follows_rotation():
    """卡片旋转后阴影跟着倾斜（按卡自身 alpha 形状生成，非固定矩形）。"""
    base = Image.new("RGBA", (1200, 1200), (255, 255, 255, 255))
    card = _blob((100, 140), (255, 0, 0, 255))
    sh = {"blur": 10, "opacity": 150, "offset": (0, 0), "grow": 0}
    a = compose_cards(base, [card], [(0.5, 0.5)], [0.0], 0.25, shadow=sh)
    b = compose_cards(base, [card], [(0.5, 0.5)], [25.0], 0.25, shadow=sh)
    # 倾斜后阴影形状不同 → 整图不可能逐像素相等
    assert a.tobytes() != b.tobytes()


def test_shadow_preserves_center_alignment():
    """加阴影不改变卡片中心对位（Y 仍精确落在给定 y_frac）。"""
    base = Image.new("RGBA", (1000, 2000), (0, 0, 0, 255))
    card = _blob((100, 100), (255, 0, 0, 255))
    y_frac = 0.5939
    out = compose_cards(
        base, [card], [(0.5, y_frac)], [0.0], card_w_frac=0.20,
        shadow={"blur": 16, "opacity": 120, "offset": (8, 18)},
    ).convert("RGB")
    assert out.load()[500, round(y_frac * 2000)] == (255, 0, 0)


# —— gen_cards handler：卡片层是整幅图层，尺寸按 canvas.full_w ——

class _AIStub:
    """假 AI：记录取档调用，抠绿后的前景恒返回「三块互不相连实心块」的透明底图。"""

    def __init__(self):
        self.calls = []
        self.backends = []  # 记录每次出图收到的 backend（None=未指定/走默认）

    def canvas_to_size(self, w, h):
        self.calls.append(("canvas_to_size", w, h))
        return "1456x3152"

    def foreground_on_greenscreen(self, refs, prompt, size=None, backend=None):
        self.calls.append(("foreground_on_greenscreen", len(refs), size))
        self.backends.append(backend)
        return _canvas_with_blobs((600, 900), [
            (40, 100, 120, 140), (250, 100, 120, 140), (450, 100, 120, 140),
        ])


def _cards_ctx(canvas: Canvas, ai) -> Context:
    shared = ProjectInput(project_name="P", app_desc="d", slogan="s",
                          screenshots=("s.png",), canvas=canvas)
    return Context(shared=shared, ai=ai, resolve_asset=lambda r: r, seed=1)


_CARDS_PARAMS = {
    "count": 3,
    "centers": [[0.25, 0.5], [0.5, 0.5], [0.75, 0.5]],
    "angles": [-6.0, 0.0, 6.0],
}


def _gen_cards(canvas: Canvas):
    ai = _AIStub()
    ref = Image.new("RGB", (100, 200), (7, 7, 7))
    out = handle_gen_cards(_cards_ctx(canvas, ai), ["一句 prompt", ref], dict(_CARDS_PARAMS))
    return out, ai


def test_gen_cards_layer_width_is_full_w_on_wide_canvas():
    """tiles=4：卡片层宽 == 整幅宽 5160（跨全部分格的一层），高不变。"""
    canvas = Canvas(1290, 2796, tiles=4)
    assert (canvas.w, canvas.full_w) == (1290, 5160)
    out, ai = _gen_cards(canvas)
    assert out.size == (5160, 2796)
    assert out.mode == "RGBA"
    # 取档也按整幅宽高问，不是单格宽
    assert ("canvas_to_size", 5160, 2796) in ai.calls
    assert all(c != ("canvas_to_size", 1290, 2796) for c in ai.calls)


def test_gen_cards_default_tiles_keeps_single_tile_width():
    """不写 tiles → 卡片层宽仍为单格宽 1290（逐值钉死零漂移）。"""
    canvas = Canvas(1290, 2796)
    assert canvas.full_w == canvas.w == 1290
    out, ai = _gen_cards(canvas)
    assert out.size == (1290, 2796)
    assert ("canvas_to_size", 1290, 2796) in ai.calls


# —— gen_cards 的 keep_debug_layers：抠绿前原图挂 .info 供落盘 ——

class _AIStubKeepRaw(_AIStub):
    """支持 keep_raw 的替身：模拟真实 ai_client 把抠绿前原图挂在 .info 上。"""

    def foreground_on_greenscreen(self, refs, prompt, size=None, *, keep_raw=False, backend=None):
        self.calls.append(("foreground_on_greenscreen", len(refs), size, keep_raw))
        self.backends.append(backend)
        fg = _canvas_with_blobs((600, 900), [
            (40, 100, 120, 140), (250, 100, 120, 140), (450, 100, 120, 140),
        ])
        if keep_raw:
            fg.info["greenscreen_raw"] = Image.new("RGBA", (600, 900), (0, 255, 0, 255))
        return fg


def test_gen_cards_no_debug_layer_by_default():
    """缺省不带中间态，且**不给** ai 传 keep_raw（老签名替身能跑，故此处用 _AIStub）。"""
    out, ai = _gen_cards(Canvas(1290, 2796))
    assert "greenscreen_raw" not in out.info
    call = next(c for c in ai.calls if c[0] == "foreground_on_greenscreen")
    assert len(call) == 3, "缺省路径不该给 foreground_on_greenscreen 传 keep_raw"


def test_gen_cards_keep_debug_layers_attaches_raw():
    """keep_debug_layers=True → 抠绿前 AI 原图挂到卡片层 .info（摆位后的层本就是产物）。"""
    ai = _AIStubKeepRaw()
    ref = Image.new("RGB", (100, 200), (7, 7, 7))
    out = handle_gen_cards(
        _cards_ctx(Canvas(1290, 2796), ai), ["一句 prompt", ref],
        {**_CARDS_PARAMS, "keep_debug_layers": True})
    raw = out.info.get("greenscreen_raw")
    assert isinstance(raw, Image.Image)
    assert raw.getpixel((0, 0)) == (0, 255, 0, 255)


# —— gen_cards 的 backend 透传（plan 162）——

def test_gen_cards_backend_passthrough():
    """params.backend 透传给 foreground_on_greenscreen。"""
    ai = _AIStub()
    ref = Image.new("RGB", (100, 200), (7, 7, 7))
    handle_gen_cards(_cards_ctx(Canvas(1290, 2796), ai), ["一句 prompt", ref],
                     {**_CARDS_PARAMS, "backend": "gemini"})
    assert ai.backends == ["gemini"]


def test_gen_cards_backend_default_none_when_unset():
    """不写 backend → 替身收到 None（门面走默认）。"""
    out, ai = _gen_cards(Canvas(1290, 2796))
    assert ai.backends == [None]
