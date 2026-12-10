"""文字样式抽象（与 core/layouts 对称）。

布局（core/layouts）管「文字放哪」，本模块管「文字长啥样」：字号、描边、
阴影、行距、侧边距、副标题白胶囊等全部集中为不可变数据类，把原本散落在
text_overlay.add_headline() 里的魔法数字收口。

约定：
- 本模块只依赖标准库，不 import image_utils / PIL，保持纯数据抽象。
- 所有尺寸都是「相对系数」（*_frac），由 text_overlay 按画布宽 W 或字号换算成像素，
  这样同一套样式在不同画布尺寸上保持视觉一致。
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class PillStyle:
    """副标题白色圆角胶囊。

    参考图里副标题不是裸白字，而是「白色圆角胶囊 + 跟随主题的彩色文字」。
    """

    enabled: bool = True
    fill_rgba: tuple = (255, 255, 255, 235)
    radius_frac: float = 0.5      # 圆角半径相对胶囊高度（0.5 → 全圆角胶囊）
    pad_x_frac: float = 0.55      # 水平内边距相对 sub_size
    pad_y_frac: float = 0.34      # 垂直内边距相对 sub_size
    shadow_blur: int = 12         # 胶囊投影高斯模糊半径
    shadow_alpha: int = 70        # 胶囊投影黑色透明度
    # 胶囊渐变填充：None=用 fill_rgba 纯色（旧行为）；(top_rgba, bottom_rgba)=竖直
    # 线性渐变（顶→底），用圆角矩形当 mask 裁出（en6 紫色立体胶囊）。
    fill_gradient: tuple | None = None
    # 胶囊立体高光：None=无高光（旧行为）；(R,G,B,A)=沿圆角顶部内侧描一圈浅色，
    # 模拟 3D bevel 受光边（纯 PIL 神似，非精修光照）。底部不画暗边，靠投影托起。
    bevel_highlight_rgba: tuple | None = None


@dataclass(frozen=True)
class TextStyle:
    """标题整体文字样式。"""

    font_candidates: tuple = (
        "/System/Library/Fonts/Supplemental/Arial Rounded Bold.ttf",
        "/System/Library/Fonts/SFCompactRounded.ttf",
        "/System/Library/Fonts/SFNSRounded.ttf",
    )
    main_size_frac: float = 0.115     # 大首单词字号相对画布宽 W
    sub_size_frac: float = 0.052      # 副标题字号相对画布宽 W
    min_main: int = 36
    min_sub: int = 18
    line_gap_frac: float = 0.25       # 行距相对 sub_size
    side_margin_frac: float = 0.12    # 文本可用宽 = W * (1 - side_margin_frac)
    main_stroke_frac: float = 0.03    # 首单词白描边宽相对 main_size
    main_stroke_rgba: tuple = (255, 255, 255, 255)
    shadow_offsets: tuple = ((-1, -1), (1, -1), (-1, 1), (1, 1), (0, 2))
    shadow_alpha: int = 160
    shadow_blur: int = 5
    pill: PillStyle = field(default_factory=PillStyle)
    # 副标题文字颜色：None=按 accent_rgb 经 readable_on_white 自动派生；
    # tuple(RGB)=预设固定覆盖（不跟随主题）。
    sub_color_rgb: tuple | None = None
    # 斜体倾斜量（水平错切系数）：0.0=直立（旧行为），正值=顶部右倾。
    # Arial Rounded 无内置 italic 字形，故用仿射 shear 实现，对任何字体生效。
    # 典型值 0.2~0.3（约 11°~17°）。作用于主标题与副标题的文字层及其阴影层。
    italic_shear: float = 0.0
    # 标题构图模式：
    #   "first_word"=首单词独大、其余作副标题（旧行为，像素级不变）；
    #   "block"=整句所有词统一用 main_size 大字、按可用宽换行（en2/en4/en5 观感）。
    # block 模式下若最长行超出可用宽，整体等比缩小字号防溢出（见 text_overlay）。
    title_mode: str = "first_word"
    # 主标题渐变填充：None=用 accent_rgb 纯色（旧行为）；
    # (top_rgb, bottom_rgb)=竖直线性渐变（顶→底），用文字形状当 mask 裁出（en1 白→粉）。
    main_fill_gradient: tuple | None = None
    # 主标题彩色外发光：None=无发光（旧行为）；(R,G,B,A)=发光色，
    # 把文字复制一层染该色、按 main_glow_blur 高斯模糊，垫在描边/填充之下（en1 粉光晕）。
    main_glow_rgba: tuple | None = None
    main_glow_blur: int = 0           # 外发光高斯模糊半径（像素）；main_glow_rgba 为 None 时忽略
    # 主标题胶囊：None=主标题无胶囊（旧行为）；PillStyle=主标题行也画圆角胶囊
    # （复用 _draw_pill，支持渐变/立体高光），文字画在其上（en6 白字嵌紫色立体胶囊）。
    main_pill: "PillStyle | None" = None


# ---- 命名预设：加预设只改这一个 dict（key=id，value=(中文label, TextStyle)）----
# 顺序即前端下拉顺序，第一项为默认。
_PRESETS: dict[str, tuple[str, TextStyle]] = {
    "neon_pill": ("默认霓虹胶囊", TextStyle()),
    "plain_white": ("无胶囊纯白", TextStyle(pill=PillStyle(enabled=False))),
    "big_first": (
        "超大首单词",
        TextStyle(main_size_frac=0.15, main_stroke_frac=0.04),
    ),
    "thin_small": (
        "细体小字",
        TextStyle(
            main_size_frac=0.09,
            sub_size_frac=0.042,
            main_stroke_frac=0.018,
            font_candidates=(
                "/System/Library/Fonts/Supplemental/Arial.ttf",
                "/System/Library/Fonts/SFNS.ttf",
            ),
        ),
    ),
    # 以下 4 套对齐 StoreImages 命名品牌参考的可复现观感（均在 TextStyle/PillStyle
    # 可调字段内，不改引擎）。参考里「彩色胶囊托大首字 / 斜体副标 / 强制黑或白首字 /
    # 无标题」无法只靠预设忠实复现，需改引擎，故未收为预设。
    "bold_outline": (
        # Timio / Framx：首单词粗白描边、轮廓感强。
        "粗描边霓虹",
        TextStyle(main_size_frac=0.13, main_stroke_frac=0.05),
    ),
    "compact_pill": (
        # Corix / Tavox：副标题胶囊更紧凑（小内边距）。
        "紧凑胶囊",
        TextStyle(pill=PillStyle(pad_x_frac=0.40, pad_y_frac=0.24)),
    ),
    "soft_glow": (
        # Tavor / Pivli：弱描边 + 更柔的弥散发光，霓虹更梦幻。
        "柔光弱描边",
        TextStyle(main_stroke_frac=0.02, shadow_alpha=110, shadow_blur=9),
    ),
    "dark_sub": (
        # Medra / Actio：副标题固定近黑，不跟随主题色。
        "固定深色副标",
        TextStyle(sub_color_rgb=(28, 28, 30)),
    ),
    # 以下 3 套对齐 StoreImages/文字 下的 en1~en6 新设计参考，依赖本轮扩充的引擎能力
    # （斜体 shear / block 整句大标题 / 主标题渐变填充与外发光 / 渐变立体胶囊）。
    "italic_neon": (
        # en1「Mask / photo stickers」：斜体超大首字 + 白→粉竖直渐变 + 粉色外发光，
        # 副标题斜体无胶囊。
        "斜体霓虹渐变",
        TextStyle(
            italic_shear=0.22,
            main_size_frac=0.14,
            main_stroke_frac=0.02,
            main_fill_gradient=((255, 255, 255), (255, 78, 168)),
            main_glow_rgba=(255, 78, 168, 200),
            main_glow_blur=20,
            pill=PillStyle(enabled=False),
        ),
    ),
    "block_caps": (
        # en2/en4/en5「Add fun text」「Crop Cover Shot」「See size cut」：
        # 整句同字号大标题、按可用宽换行、无胶囊（文字色跟随主题 accent）。
        "整句大标题",
        TextStyle(
            title_mode="block",
            main_size_frac=0.13,
            main_stroke_frac=0.035,
            pill=PillStyle(enabled=False),
        ),
    ),
    "gradient_pill": (
        # en6「Log / Glow Day」：主标题白字嵌紫色渐变立体胶囊（带受光高光），
        # 副标题斜体白字无胶囊。主标题用白→白渐变锁定纯白（不跟随主题）。
        "渐变立体胶囊",
        TextStyle(
            italic_shear=0.18,
            main_size_frac=0.13,
            main_stroke_frac=0.0,
            main_fill_gradient=((255, 255, 255), (255, 255, 255)),
            main_pill=PillStyle(
                fill_gradient=((150, 102, 240), (92, 50, 178)),
                # 受光高光改亮浅紫高不透明：白色半透明叠紫会发灰浊（像脏边），
                # 亮浅紫近不透明才像玻璃受光边（rim light）。
                bevel_highlight_rgba=(230, 214, 255, 220),
                pad_x_frac=0.42,
                # 垂直内边距加大到 0.5：主标题字号大，g/y/p 的降部会探到基线框
                # 以下，0.30 兜不住（「Log」的 g 尾巴戳出胶囊底），0.5 才能罩住。
                pad_y_frac=0.5,
                shadow_blur=16,
                shadow_alpha=90,
            ),
            pill=PillStyle(enabled=False),
        ),
    ),
}

DEFAULT_TEXT_STYLE_ID = "neon_pill"
# 向后兼容别名：text_overlay 与既有测试仍 import 它，必须等于默认预设。
DEFAULT_TEXT_STYLE = _PRESETS[DEFAULT_TEXT_STYLE_ID][1]


def get_text_style(style_id: str | None) -> TextStyle:
    """按 id 取预设；None / 空 / 未知一律回退默认预设（仿 layouts.get_layout）。"""
    sid = (style_id or "").strip() or DEFAULT_TEXT_STYLE_ID
    return _PRESETS.get(sid, _PRESETS[DEFAULT_TEXT_STYLE_ID])[1]


def list_text_styles() -> list[dict[str, str]]:
    """返回 [{id, label}, ...]，顺序即注册顺序，第一项为默认（仿 layouts.list_layouts）。"""
    return [{"id": sid, "label": label} for sid, (label, _) in _PRESETS.items()]


def readable_on_white(rgb: tuple) -> tuple:
    """把强调色压暗到能在白胶囊上清晰阅读的深色版本。

    参考图副标题是「白底 + 跟随主题的彩色文字」，但每页 accent_rgb 多为高亮色
    （亮黄、暖白、薄荷青），直接画在白胶囊上几乎看不见。本函数按感知亮度把过亮的
    颜色等比压暗（等比缩放 RGB → 保持色相与饱和度不变，只降明度），已经足够暗的
    颜色基本原样返回。

    返回 3 元组 RGB。
    """
    r, g, b = (max(0, min(255, int(c))) for c in rgb[:3])
    # 感知亮度（Rec.601 加权）。
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    # 白胶囊上要清晰，文字亮度需压到该阈值以下。
    target = 120.0
    if lum <= target:
        return (r, g, b)
    factor = target / lum
    return (int(r * factor), int(g * factor), int(b * factor))
