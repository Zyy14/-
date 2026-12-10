"""布局参数化：LayoutSpec(frozen) + 命名预设字典。

与 core/text_style.py 的 _PRESETS 对称：加新布局 = 字典加一行 LayoutSpec 数据，
不写新类、不写新文件。坐标计算由 core/layouts/configurable.py 的单个
ConfigurableLayout 统一实现，所有方法读本 spec。

只依赖 config，绝不 import image_utils（避免循环依赖，与 base.py 同约定）。
"""

from __future__ import annotations

from dataclasses import dataclass

import config


@dataclass(frozen=True)
class LayoutSpec:
    """一个命名布局的全部可变量。

    模特相关字段 NOT here —— 模特是独立维度（core/model_spec.py），避免组合爆炸。
    """

    # 手机摆位
    phone_anchor: str = "top"                      # top=吸顶 / bottom=吸底
    phone_top_frac: float = config.PHONE_TOP_FRAC  # 仅吸顶用：外框顶距画布顶占比
    phone_height_frac: float = config.PHONE_HEIGHT_FRAC  # 屏高占画布高偏好（搜索上限）

    # 手机倾斜：按页索引轮换的角度序列（度）。(0.0,) = 正放，默认像素级不变。
    tilt_angles: tuple = (0.0,)

    # 文案带
    headline_anchor: str = "top"        # top=文案带在手机上方；bottom=在手机下方
    headline_basis: str = "estimated"   # estimated=复刻历史估算宽怪癖；real=用真实 frame
    headline_top_frac: float = 0.02     # 文案带上边界占画布高（centered_top=0.02, phone_bottom=0.04）

    # 副标题：本布局默认有无副标题（每页可 override，见 core/overrides.py）
    subtitle_default: bool = True

    # 注入 AI 背景 prompt 的第 1 条规则正文（直接存字面量）。
    # 默认不预留顶部标题带：整张背景均匀干净、连续渐变。
    background_hint: str = (
        "Keep the WHOLE plate evenly clean and premium with a smooth, continuous "
        "gradient — do NOT reserve, lighten, carve out, or treat any band/zone at "
        "the top (or anywhere) differently (no text, no faces, no UI)."
    )


# ---- 命名预设：加布局只改这一个 dict（key=id，value=(中文label, LayoutSpec)）----
# 顺序即前端下拉顺序，第一项为默认（必须是 centered_top，保持历史默认）。
_LAYOUT_PRESETS: dict[str, tuple[str, LayoutSpec]] = {
    "centered_top": (
        "居中吸顶（默认）",
        LayoutSpec(
            phone_anchor="top",
            phone_top_frac=config.PHONE_TOP_FRAC,
            phone_height_frac=config.PHONE_HEIGHT_FRAC,
            headline_anchor="top",
            headline_basis="estimated",
            headline_top_frac=0.02,
            subtitle_default=True,
            background_hint=(
                "Keep the WHOLE plate evenly clean and premium with a smooth, "
                "continuous gradient — do NOT reserve, lighten, carve out, or treat "
                "any band/zone at the top (or anywhere) differently (no text, no "
                "faces, no UI)."
            ),
        ),
    ),
    "phone_bottom": (
        "手机吸底",
        LayoutSpec(
            phone_anchor="bottom",
            phone_height_frac=0.68,
            headline_anchor="top",
            headline_basis="real",
            headline_top_frac=0.04,
            subtitle_default=True,
            background_hint=(
                "Keep the WHOLE plate evenly clean and premium with a smooth, "
                "continuous gradient — do NOT reserve, lighten, carve out, or treat "
                "any band/zone differently (no text, no faces, no UI). A phone "
                "mockup placed near the bottom edge must read clearly."
            ),
        ),
    ),
    # ---- 对照 StoreImages 13 套参考图扩充：page-1~3 实测证据仅支持「居中吸顶」骨架 ----
    # 13 套全部为正放手机 + 顶部标题 + 右侧模特（=已有 centered_top + right_large）。
    # 参考图未出现倾斜/下标题/左中模特，故不臆造 tilt/bottom/left 预设。
    # 唯一证据支持的新增：单字大标题（如 Actio "Log"）无副标题的同骨架变体。
    "centered_top_nosub": (
        "居中吸顶·仅大标题",
        LayoutSpec(
            phone_anchor="top",
            phone_top_frac=config.PHONE_TOP_FRAC,
            phone_height_frac=config.PHONE_HEIGHT_FRAC,
            headline_anchor="top",
            headline_basis="estimated",   # 与 centered_top 同骨架，零漂移
            headline_top_frac=0.02,
            subtitle_default=False,        # 唯一区别：单字标题不带副标
            background_hint=(
                "Keep the WHOLE plate evenly clean and premium with a smooth, "
                "continuous gradient — do NOT reserve, lighten, carve out, or treat "
                "any band/zone at the top (or anywhere) differently (no text, no "
                "faces, no UI)."
            ),
        ),
    ),
    # ---- 微倾斜：与 centered_top 完全同骨架，唯一区别是手机恒定小角度倾斜 ----
    # 仅旋转 phone_body（image_utils.py §7.1，expand=True 不裁切、按原中心贴回），
    # 文案带/背景/摆位全部不变，故零额外漂移。拆成左/右两个独立预设，每个全页恒定一个角度。
    "centered_top_tilt_left": (
        "居中吸顶·左倾斜",
        LayoutSpec(
            phone_anchor="top",
            phone_top_frac=config.PHONE_TOP_FRAC,
            phone_height_frac=config.PHONE_HEIGHT_FRAC,
            tilt_angles=(4.0,),            # 唯一区别：恒定左倾 +4°（逆时针，顶向左）
            headline_anchor="top",
            headline_basis="estimated",    # 与 centered_top 同骨架，零漂移
            headline_top_frac=0.02,
            subtitle_default=True,
            background_hint=(
                "Keep the WHOLE plate evenly clean and premium with a smooth, "
                "continuous gradient — do NOT reserve, lighten, carve out, or treat "
                "any band/zone at the top (or anywhere) differently (no text, no "
                "faces, no UI)."
            ),
        ),
    ),
    "centered_top_tilt_right": (
        "居中吸顶·右倾斜",
        LayoutSpec(
            phone_anchor="top",
            phone_top_frac=config.PHONE_TOP_FRAC,
            phone_height_frac=config.PHONE_HEIGHT_FRAC,
            tilt_angles=(-4.0,),           # 唯一区别：恒定右倾 -4°（顺时针，顶向右）
            headline_anchor="top",
            headline_basis="estimated",    # 与 centered_top 同骨架，零漂移
            headline_top_frac=0.02,
            subtitle_default=True,
            background_hint=(
                "Keep the WHOLE plate evenly clean and premium with a smooth, "
                "continuous gradient — do NOT reserve, lighten, carve out, or treat "
                "any band/zone at the top (or anywhere) differently (no text, no "
                "faces, no UI)."
            ),
        ),
    ),
    # ---- 手机吸顶 + 文案在下：phone_bottom 的镜像（手机吸底+文案在上）----
    # 手机压低（height_frac=0.68）给底部腾出文案带；headline_anchor="bottom" 让文案带落到
    # 手机外框下方 +40px 到画布底 4% 之间（见 configurable.headline_box 的 bottom 分支）。
    "centered_top_text_bottom": (
        "手机吸顶·文案在下",
        LayoutSpec(
            phone_anchor="top",
            phone_top_frac=config.PHONE_TOP_FRAC,
            phone_height_frac=0.60,         # 压低手机，给底部文案带腾出 ~330px 空间
            headline_anchor="bottom",       # 文案带在手机下方
            headline_basis="real",          # bottom 分支用真实 frame 推位置
            headline_top_frac=0.02,          # bottom 分支不读此值，留默认
            subtitle_default=True,
            background_hint=(
                "Keep the WHOLE plate evenly clean and premium with a smooth, "
                "continuous gradient — do NOT reserve, lighten, carve out, or treat "
                "any band/zone differently (no text, no faces, no UI). The BOTTOM "
                "area must stay calm so a title placed there reads clearly."
            ),
        ),
    ),
}

DEFAULT_LAYOUT_ID = next(iter(_LAYOUT_PRESETS))  # 单一真源：默认 = 预设字典首项


def get_layout_spec(layout_id: str | None) -> tuple[str, LayoutSpec]:
    """按 id 取 (label, spec)；None/空/未知一律回退默认（仿 text_style.get_text_style）。"""
    lid = (layout_id or "").strip() or DEFAULT_LAYOUT_ID
    return _LAYOUT_PRESETS.get(lid, _LAYOUT_PRESETS[DEFAULT_LAYOUT_ID])


def list_layout_specs() -> list[dict[str, str]]:
    """返回 [{id, label}, ...]，顺序即注册顺序，第一项为默认。"""
    return [{"id": lid, "label": label} for lid, (label, _) in _LAYOUT_PRESETS.items()]
