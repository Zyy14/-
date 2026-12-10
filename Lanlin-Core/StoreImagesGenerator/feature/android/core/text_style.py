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

import logging
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PillStyle:
    """圆角胶囊数据类（供任意文字段落 / 模板 / decor 复用）。

    历史上它是「副标题默认白胶囊」的载体，但胶囊不再是某个段落的固定能力：
    它是一项「由样式自声明、默认不启用」的装饰。需要胶囊的预设/模板自行把对应
    字段的 PillStyle 设为 enabled=True（如 plain_white 显式关闭、neon 类显式开启），
    内核里没有「副标题必带胶囊」的硬逻辑。故 enabled 默认 False。
    """

    enabled: bool = False
    fill_rgba: tuple = (255, 255, 255, 235)
    radius_frac: float = 0.5      # 圆角半径相对胶囊高度（0.5 → 全圆角胶囊）
    pad_x_frac: float = 0.55      # 水平内边距相对 sub_size
    pad_y_frac: float = 0.34      # 垂直内边距相对 sub_size
    shadow_blur: int = 12         # 胶囊投影高斯模糊半径
    shadow_alpha: int = 70        # 胶囊投影黑色透明度
    # 胶囊渐变填充：None=用 fill_rgba 纯色（旧行为）；(top_rgba, bottom_rgba)=线性
    # 渐变，用圆角矩形/多边形当 mask 裁出（en6 紫色立体胶囊）。方向见 fill_gradient_angle。
    fill_gradient: tuple | None = None
    # 渐变方向："vertical"（默认，顶→底，旧行为零漂移）/ "horizontal"（左→右）。
    # 仅在 fill_gradient 非空时生效；与 alpha_gradient 的 angle 正交（那个控透明度斜坡）。
    fill_gradient_angle: str = "vertical"
    # 胶囊立体高光：None=无高光（旧行为）；(R,G,B,A)=沿圆角顶部内侧描一圈浅色，
    # 模拟 3D bevel 受光边（纯 PIL 神似，非精修光照）。底部不画暗边，靠投影托起。
    bevel_highlight_rgba: tuple | None = None
    # 以下为增量能力（全部默认关闭，_draw_pill 不传时逐像素等价旧行为）：
    # 水平/竖直 alpha 渐变：None=不透明恒定（旧行为）；{"start","end","angle"} 给本体叠
    # 一层线性 alpha 斜坡（如左透右实）。angle="horizontal"（默认）/"vertical"。
    alpha_gradient: dict | None = None
    # 边缘羽化：0=硬边（旧行为）；>0 对本体 mask 高斯模糊出柔边（投影模糊仍由 shadow_blur 控）。
    edge_blur: int = 0
    # 非对称圆角：None=四角同 radius_frac（旧行为）；(tl,tr,br,bl) 每值为相对胶囊高的 frac，
    # 支持「左直角右圆角」等。
    corner_radii: tuple | None = None


@dataclass(frozen=True)
class TextStyle:
    """标题整体文字样式。"""

    font_candidates: tuple = (
        # macOS（圆体）
        "/System/Library/Fonts/Supplemental/Arial Rounded Bold.ttf",
        "/System/Library/Fonts/SFCompactRounded.ttf",
        "/System/Library/Fonts/SFNSRounded.ttf",
        # Windows（无圆体，退而选粗黑体）
        r"C:\Windows\Fonts\ariblk.ttf",   # Arial Black
        r"C:\Windows\Fonts\arialbd.ttf",  # Arial Bold
        r"C:\Windows\Fonts\segoeuib.ttf", # Segoe UI Bold
        # Linux
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    )
    # 仓库字体注册表 id（assets/fonts/ 下文件名去扩展名）。None=不指定，
    # 行为与旧版完全一致（只按 font_candidates → 系统默认降级）。命中时优先于
    # font_candidates，由 core.fonts.get_font_candidates 统一做逐级降级。
    font_id: str | None = None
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
    # 副标题（或任意段落）的圆角胶囊能力。PillStyle 默认 enabled=False，即「不画胶囊」：
    # 胶囊是样式自声明的装饰，不再是副标题的确定性能力（参考图的白胶囊由具体预设/模板
    # 显式开启）。default_factory 仍给一个 PillStyle 实例，仅承载几何/配色默认，不代表启用。
    pill: PillStyle = field(default_factory=PillStyle)
    # 副标题文字颜色：None=按 accent_rgb 经 readable_on_white 自动派生；
    # tuple(RGB)=预设固定覆盖（不跟随主题）。
    sub_color_rgb: tuple | None = None
    # 副标题描边颜色 RGBA：None=无副标题描边（旧行为，逐像素零漂移）；
    # (R,G,B,A)=给普通段（副标题）字形描一圈该色的边，宽度按 sub_stroke_frac。
    sub_stroke_rgba: tuple | None = None
    # 副标题描边宽相对 sub_size：0.0=无描边（旧行为）。仅在 sub_stroke_rgba 非空时生效。
    sub_stroke_frac: float = 0.0
    # 文字投影（阴影）颜色 RGB：None=黑投影（旧行为，逐像素零漂移）；
    # (R,G,B)=彩色投影，配合 shadow_alpha 实现「文字色+描边色+彩色投影色」三元组。
    shadow_rgb: tuple | None = None
    # 斜体倾斜量（水平错切系数）：0.0=直立（旧行为），正值=顶部右倾。
    # Arial Rounded 无内置 italic 字形，故用仿射 shear 实现，对任何字体生效。
    # 典型值 0.2~0.3（约 11°~17°）。作用于主标题与副标题的文字层及其阴影层。
    italic_shear: float = 0.0
    # 整块旋转角（度）：0.0=不旋转（旧行为）。区别于 italic_shear（字形错切，字仍水平排）：
    # 本字段把整张文字层（含阴影/发光）作为整体绕文字块中心旋转，行与行一起倾斜。
    # 沿用 PIL 约定：正值=逆时针（向左倾，+4~+10 常见），负值=顺时针（向右倾）。
    block_rotate_deg: float = 0.0
    # 普通段（副标题）水平偏移，相对画布宽 W：0.0=与强调段一样居中于 center_x（旧行为，
    # 逐像素零漂移）；>0=副标题整体右移、<0=左移。用于「副标题与主标题不做 x 轴中心对齐」
    # 的排版（参考图里副标题偏右下角）。只作用于普通段各行；强调段（主标题）不受影响。
    sub_offset_x_frac: float = 0.0
    # 分段强调：哪一段文字被放大强调、强调几个词，由样式自己声明（不再依赖数据模型层
    # 把"首单词=主标题、其余=副标题"硬拆）。文字只有一整句 title，强调归样式内部表达。
    #   "first_n"=前 emphasis_n 个词放大强调、其余正常字号（默认；emphasis_n=1 等价旧
    #             first_word 行为）；
    #   "uniform"=全句等大、按可用宽自动换行（等价旧 block 观感，无强调词）。
    # 取代了旧的 title_mode 字段（first_word/block 语义被本对字段覆盖）。
    # 注：渲染内核接通这对字段在 plan 19；在此之前内核仍按旧 title_mode 分支渲染（已就地
    # 改读 emphasis_mode 的兼容映射），字段共存不报错。
    emphasis_mode: str = "first_n"
    emphasis_n: int = 1
    # 主标题渐变填充：None=用 accent_rgb 纯色（旧行为）；
    # (top_rgb, bottom_rgb)=竖直线性渐变（顶→底），用文字形状当 mask 裁出（en1 白→粉）。
    main_fill_gradient: tuple | None = None
    # 主标题彩色外发光：None=无发光（旧行为）；(R,G,B,A)=发光色，
    # 把文字复制一层染该色、按 main_glow_blur 高斯模糊，垫在描边/填充之下（en1 粉光晕）。
    main_glow_rgba: tuple | None = None
    main_glow_blur: int = 0           # 外发光高斯模糊半径（像素）；发光色为 None 时忽略
    # 外发光跟随每页动态主色：True=发光色取本页 accent_rgb（main_glow_rgba 仅供取 alpha，
    # 缺省用 main_glow_alpha）；False=旧行为，发光色固定取 main_glow_rgba。让「光晕颜色随
    # 主题走」无需写死 RGB（07-soft_glow 用）。
    main_glow_follow_accent: bool = False
    main_glow_alpha: int = 160        # follow_accent 时的发光 alpha（0~255）；main_glow_rgba 带第 4 位时以后者为准
    # 主标题胶囊：None=主标题无胶囊（旧行为）；PillStyle=主标题行也画圆角胶囊
    # （复用 _draw_pill，支持渐变/立体高光），文字画在其上（en6 白字嵌紫色立体胶囊）。
    main_pill: "PillStyle | None" = None
    # 声明式文字效果列表（text_effects 内核消费）：每项形如
    #   {"type": "stroke", ...params}，由 core.text_effects 的注册 handler 渲染。
    # 默认空元组 = 不启用内核效果，旧 text_overlay 路径行为不变（本字段仅占位）。
    effects: tuple = ()


# ---- 命名预设 ----------------------------------------------------------------
# plan 11 后，预设的真源是外置 JSON 模板（templates/text_styles/*.json）：加预设 =
# 丢一个 JSON 文件、零改码。这里只保留极少量「内置兜底预设」，保证即便模板目录缺失/
# 全部损坏，DEFAULT（big_first）仍可用，服务不至于无样式可用。
#
# 启动时 `_build_registry()` 先放内置兜底，再用 JSON 模板覆盖/补充（JSON 同名 id 覆盖
# 内置，新 id 追加进下拉与批量随机池）。DEFAULT_TEXT_STYLE_ID 固定 big_first。
DEFAULT_TEXT_STYLE_ID = "big_first"

# 内置兜底：仅 DEFAULT（big_first），其余样式已外置为 JSON 模板。
# 这里放一份 TextStyle() 占位，保证模板目录缺失/损坏时仍有可用样式；正常启动时
# 同名 JSON 模板（03-big_first.json）会覆盖它，补上真实字号/字体等参数。
_BUILTIN_PRESETS: dict[str, tuple[str, TextStyle]] = {
    "big_first": ("超大首单词", TextStyle()),
}


def _build_registry() -> dict[str, tuple[str, TextStyle]]:
    """合并内置兜底预设 + 外置 JSON 模板，返回 {id: (label, TextStyle)}。

    顺序：DEFAULT 永远第一项（前端下拉默认），随后是 JSON 模板按文件名序补入；JSON 模板
    若与内置同名（如 big_first）则覆盖其 label/style。任何模板加载异常都不影响内置兜底。
    """
    registry: dict[str, tuple[str, TextStyle]] = dict(_BUILTIN_PRESETS)
    try:
        from core.text_template import load_templates

        templates = load_templates()
    except Exception:  # 模板子系统异常绝不拖垮文字样式注册
        logger.warning("加载外置文字模板失败，仅用内置兜底预设", exc_info=True)
        templates = {}
    for tid, (label, style) in templates.items():
        registry[tid] = (label, style)
    # 保证 DEFAULT 排在首位（dict 插入序：内置已先于多数模板，但若被同名模板覆盖会保持
    # 原插入位，这里显式把它挪到最前以稳定前端默认项）。
    if DEFAULT_TEXT_STYLE_ID in registry:
        default_entry = registry.pop(DEFAULT_TEXT_STYLE_ID)
        registry = {DEFAULT_TEXT_STYLE_ID: default_entry, **registry}
    return registry


# id -> (label, TextStyle)。顺序即前端下拉顺序，第一项为默认。
_PRESETS: dict[str, tuple[str, TextStyle]] = _build_registry()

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
