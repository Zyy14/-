"""截图手机外框样式预设：机身颜色 + 边框厚度倍率，作为独立于布局的命名维度。

与 core/text_style.py / core/model_spec.py / core/layouts 同构：frozen dataclass +
预设字典 + get_/list_ 查找。加新边框样式 = 字典加一行数据，前端下拉自动带出。

约定：
- 本模块只依赖标准库，不 import image_utils / PIL，保持纯数据抽象。
- width_scale 是「相对基准厚度的绘制倍率」，只作用于 _composite_app_layer_im 的
  机身绘制厚度，不改 layouts.frame_offset_for_width（布局几何真源）——故布局/贴纸
  槽位/标题顶部估算与历史像素一致，只是机身往外扩的视觉宽度按倍率缩放。
- body_rgba 是机身填充色；状态栏文字与原生灵动岛缺口颜色独立，不随机身色变。
- border_rgba 是包在机身外的最外层描边色（历史为白框）；机身彩色时可配彩色描边。
- body_gradient / border_gradient 是可选的竖直渐变（顶→底），各为 ((r,g,b),(r,g,b))；
  非 None 时机身/描边改用竖直渐变绘制（圆角几何不变），None 时回退对应单色 rgba。
  单色 rgba 始终必填，作为渐变缺省时的绘制色，也是 auto 跟随背景「同系挑框」的代表色
  （渐变预设的 body_rgba 取渐变中点色，无需改 pick_frame_style_id_by_bg 逻辑即可参选）。
"""

from __future__ import annotations

import colorsys
from dataclasses import dataclass


@dataclass(frozen=True)
class FrameStyle:
    """截图手机外框（机身）样式。"""

    # 机身填充色（RGBA）。默认接近纯黑，复刻历史极简黑机身。
    body_rgba: tuple = (8, 8, 10, 255)
    # 绘制厚度相对基准（bezel+metal）的倍率，1.0 = 历史厚度。仅作用于绘制，
    # 不动布局几何真源 frame_offset_for_width。
    width_scale: float = 1.0
    # 最外层描边色（RGBA）。默认白色，复刻历史「机身外包一层白框」；机身彩色
    # 预设可配彩色描边。仅作用于 _composite_app_layer_im 的最外层描边绘制。
    border_rgba: tuple = (255, 255, 255, 255)
    # 机身竖直渐变（顶→底），((r,g,b),(r,g,b))；None=用 body_rgba 单色（历史行为）。
    # 非 None 时 _build_phone_sprite 以竖直渐变图 + 圆角 mask 贴入机身，圆角几何不变。
    body_gradient: tuple | None = None
    # 描边竖直渐变（顶→底），语义同 body_gradient；None=用 border_rgba 单色。
    border_gradient: tuple | None = None


# ---- 命名预设：加预设只改这一个 dict（key=id，value=(中文label, FrameStyle)）----
# 顺序即前端下拉顺序，第一项为默认。
# 彩色边框统一沿用默认细枠厚度（width_scale=2/3），与当前默认方向一致，
# 只换机身色与描边色；机身色-描边色对照见各行注释。
_THIN = 2.0 / 3.0
_FRAME_PRESETS: dict[str, tuple[str, FrameStyle]] = {
    # 默认：黑色细边框，厚度为历史的 2/3（比当前黑宽边框细 1/3）。
    "black_thin": ("黑色细边框（默认）", FrameStyle(body_rgba=(8, 8, 10, 255), width_scale=_THIN)),
    # 白色边框，保持历史厚度（当前宽度）。
    "white": ("白色边框", FrameStyle(body_rgba=(250, 250, 250, 255), width_scale=1.0)),
    # ---- 彩色机身 + 描边（机身色-描边色）----
    # FF82CB-FFFFFF
    "pink": ("粉色边框", FrameStyle(body_rgba=(255, 130, 203, 255), width_scale=_THIN)),
    # FFE11C-FFFFFF
    "yellow": ("黄色边框", FrameStyle(body_rgba=(255, 225, 28, 255), width_scale=_THIN)),
    # 26FFA5-FFFFFF
    "mint": ("薄荷绿边框", FrameStyle(body_rgba=(38, 255, 165, 255), width_scale=_THIN)),
    # 5100FF-FFFFFF
    "violet": ("蓝紫边框", FrameStyle(body_rgba=(81, 0, 255, 255), width_scale=_THIN)),
    # FFA820-FFF71A（橙机身 + 亮黄描边）
    "amber_yellow": ("琥珀橙+黄描边", FrameStyle(body_rgba=(255, 168, 32, 255), width_scale=_THIN, border_rgba=(255, 247, 26, 255))),
    # A92195-FFFFFF
    "magenta": ("品红边框", FrameStyle(body_rgba=(169, 33, 149, 255), width_scale=_THIN)),
    # AD09FF-FFFFFF
    "purple": ("紫色边框", FrameStyle(body_rgba=(173, 9, 255, 255), width_scale=_THIN)),
    # FFA820-FFFFFF（橙机身 + 白描边）
    "amber_white": ("琥珀橙+白描边", FrameStyle(body_rgba=(255, 168, 32, 255), width_scale=_THIN)),
    # ---- 竖直渐变机身 + 渐变描边（顶→底）----
    # body_rgba/border_rgba 取各自渐变中点色：既是渐变缺省兜底，也是 auto「同系挑框」代表色。
    # 蓝→紫渐变机身，白描边。中点≈(65,65,230) 蓝紫系。
    "grad_blue_violet": ("渐变·蓝紫", FrameStyle(
        body_rgba=(65, 65, 230, 255), width_scale=_THIN,
        body_gradient=((50, 130, 255), (81, 0, 255)),
    )),
    # 粉→橙渐变机身，白描边。中点≈(255,149,118) 暖橙粉系。
    "grad_pink_orange": ("渐变·粉橙", FrameStyle(
        body_rgba=(255, 149, 118, 255), width_scale=_THIN,
        body_gradient=((255, 130, 203), (255, 168, 32)),
    )),
    # 薄荷→蓝渐变机身 + 同向渐变描边（青绿系）。中点≈(48,178,210)。
    "grad_mint_cyan": ("渐变·薄荷青", FrameStyle(
        body_rgba=(48, 178, 210, 255), width_scale=_THIN,
        body_gradient=((38, 255, 165), (58, 100, 255)),
        border_rgba=(200, 255, 240, 255),
        border_gradient=((230, 255, 245), (200, 235, 255)),
    )),
    # 黄(FFD448)→白渐变机身 + 50% 透明白描边。中点≈(255,233,163) 暖黄系。
    "grad_yellow_white": ("渐变·黄白", FrameStyle(
        body_rgba=(255, 233, 163, 255), width_scale=_THIN,
        body_gradient=((255, 212, 72), (255, 255, 255)),
        border_rgba=(255, 255, 255, 128),
    )),
    # 品红(FF26FF)→白渐变机身 + 白描边。中点≈(255,146,255) 品红粉系。
    "grad_magenta_white": ("渐变·品红白", FrameStyle(
        body_rgba=(255, 146, 255, 255), width_scale=_THIN,
        body_gradient=((255, 38, 255), (255, 255, 255)),
    )),
}

DEFAULT_FRAME_STYLE_ID = "black_thin"
# 向后兼容别名：等于默认预设。
DEFAULT_FRAME_STYLE = _FRAME_PRESETS[DEFAULT_FRAME_STYLE_ID][1]

# 「自动（跟随背景）」哨兵 id：非具体预设，表示「合成期按框四周背景像素动态挑框」。
# 前端下拉首项、后端未显式指定时的默认。真正解析在 image_utils 合成期（那时才有背景像素），
# get_frame_style 无背景上下文，遇到它一律回退默认预设（防御）。
AUTO_FRAME_STYLE_ID = "auto"


def get_frame_style(style_id: str | None) -> FrameStyle:
    """按 id 取预设；None / 空 / 未知 / "auto" 一律回退默认（仿 model_spec.get_model_spec）。

    注意："auto" 的真正解析在合成期 pick_frame_style_id_by_bg（需背景像素），本函数只是
    无上下文时的兜底，故与未知 id 同样回退默认。
    """
    sid = (style_id or "").strip() or DEFAULT_FRAME_STYLE_ID
    return _FRAME_PRESETS.get(sid, _FRAME_PRESETS[DEFAULT_FRAME_STYLE_ID])[1]


def list_frame_styles() -> list[dict[str, str]]:
    """返回 [{id, label}, ...]，首项为「自动（跟随背景）」，其后为注册顺序的具体预设。"""
    auto = {"id": AUTO_FRAME_STYLE_ID, "label": "自动（跟随背景）"}
    presets = [{"id": sid, "label": label} for sid, (label, _) in _FRAME_PRESETS.items()]
    return [auto, *presets]


# 「和谐同系」自动挑框的可读性底线：候选机身与背景的明度差（HSV 的 V，0~1）需 ≥ 此阈值，
# 否则机身会糊进背景、边界发虚。低于阈值的彩色候选一律淘汰，回落黑/白。
_MIN_VALUE_DELTA = 0.25
# 背景饱和度低于此值视为「中性/近无彩」（灰/黑/白），此时谈不上「同系」，直接走黑白兜底。
_MIN_BG_SATURATION = 0.15


def _hue_distance(h1: float, h2: float) -> float:
    """色相环距离（0~0.5），h 为 colorsys 的 [0,1) 归一化色相。"""
    d = abs(h1 - h2) % 1.0
    return min(d, 1.0 - d)


def pick_frame_style_id_by_bg(bg_rgb: tuple[int, int, int]) -> str:
    """按框四周背景主色，挑一个「和谐同系且对比足够」的边框预设 id。

    算法（和谐同系）：
    - 背景与各彩色预设机身转 HSV；只保留与背景明度差 ΔV ≥ _MIN_VALUE_DELTA 的候选
      （保证机身不糊进背景）。
    - 合格候选中选「色相环距最小」者——即与背景最同系/邻近的颜色，达成柔和统一。
    - 无彩色候选合格（背景太灰、或与各彩色都明度相近）→ 回落黑/白里与背景明度差更大者，
      黑白对任意背景都既和谐又对比足。
    纯数据、只依赖标准库，供合成期在拿到背景像素后调用。
    """
    r, g, b = (max(0, min(255, int(c))) for c in bg_rgb)
    bh, bs, bv = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)

    # 背景近中性（灰/黑/白）：无色相可言，「同系」失去意义，直接走黑白兜底
    # （背景暗→白框，背景亮→黑框），既和谐又对比足。
    if bs < _MIN_BG_SATURATION:
        return "white" if bv < 0.5 else "black_thin"

    best_id: str | None = None
    best_hue_dist = 2.0
    for sid, (_label, style) in _FRAME_PRESETS.items():
        # 黑/白在同系判断里不参与色相比较（近无彩），留作兜底。
        if sid in ("black_thin", "white"):
            continue
        fr, fg, fb = style.body_rgba[:3]
        fh, fs, fv = colorsys.rgb_to_hsv(fr / 255.0, fg / 255.0, fb / 255.0)
        if abs(fv - bv) < _MIN_VALUE_DELTA:
            continue  # 明度差不足，会糊在一起，淘汰
        hue_dist = _hue_distance(bh, fh)
        if hue_dist < best_hue_dist:
            best_hue_dist = hue_dist
            best_id = sid

    if best_id is not None:
        return best_id

    # 兜底：黑 vs 白，取与背景明度差更大的一边（背景暗→白框，背景亮→黑框）。
    return "white" if bv < 0.5 else "black_thin"
