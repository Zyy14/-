"""布局参数化：LayoutSpec(frozen) + 命名预设字典。

与 core/text_style.py 的 _PRESETS 对称：加新布局 = 字典加一行 LayoutSpec 数据，
不写新类、不写新文件。坐标计算由 core/layouts/configurable.py 的单个
ConfigurableLayout 统一实现，所有方法读本 spec。

只依赖 config，绝不 import image_utils（避免循环依赖，与 base.py 同约定）。

文字职责收敛（plan 22）：布局对文字只保留两样——是否展示标题（show_title）+ 标题块
初始几何中心（title_center，归一化坐标）。定位语义统一为「中心点居中」：title_center
（布局默认中心）与拖拽 text_pos（覆盖中心）走同一坐标系，都表示文字块的几何中心。
原先承载的 subtitle_default（分段归样式）、headline_anchor / headline_basis /
headline_top_frac（band 推算）四字段已删除——分段交给 TextStyle，定位交给中心点。
"""

from __future__ import annotations

from dataclasses import dataclass

import config


# 背景提示词正文常量（去重复用；语义见各预设注释）。
_HINT_CLEAN = (
    "Keep the WHOLE plate evenly clean and premium with a smooth, continuous "
    "gradient — do NOT reserve, lighten, carve out, or treat any band/zone at "
    "the top (or anywhere) differently (no text, no faces, no UI)."
)
_HINT_PHONE_BOTTOM = (
    "Keep the WHOLE plate evenly clean and premium with a smooth, continuous "
    "gradient — do NOT reserve, lighten, carve out, or treat any band/zone "
    "differently (no text, no faces, no UI). A phone mockup placed near the "
    "bottom edge must read clearly."
)
_HINT_TEXT_BOTTOM = (
    "Keep the WHOLE plate evenly clean and premium with a smooth, continuous "
    "gradient — do NOT reserve, lighten, carve out, or treat any band/zone "
    "differently (no text, no faces, no UI). The BOTTOM area must stay calm so "
    "a title placed there reads clearly."
)


@dataclass(frozen=True)
class LayoutSpec:
    """一个命名布局的全部可变量。

    模特相关字段 NOT here —— 模特是独立维度（core/model_spec.py），避免组合爆炸。
    文字相关字段也只保留 show_title + title_center 两样（见模块 docstring）。
    """

    # 手机摆位
    phone_anchor: str = "top"                      # top=吸顶 / bottom=吸底
    phone_top_frac: float = config.PHONE_TOP_FRAC  # 仅吸顶用：外框顶距画布顶占比
    phone_height_frac: float = config.PHONE_HEIGHT_FRAC  # 屏高占画布高偏好（搜索上限）

    # 溢出（出血）模式：True 时放开画布上限，phone_height_frac 可 >1.0，让手机放大到
    # 超出画布，超出部分在合成时由 PIL paste 自动裁切（沿 phone_anchor 的对边溢出：
    # 吸顶→底部溢出，吸底→顶部溢出）。默认 False = 历史行为，手机必完整装入，零漂移。
    phone_overflow: bool = False

    # 环绕出血：手机越过某一画布边缘时，在对侧以同一部完整手机的平移副本继续出现。
    # () 保持历史的边界裁切；可选 ("x",)、("y",) 或 ("x", "y")。合成发生在完整
    # sprite 旋转之后，因而倾斜手机与四角出血也保持连续。
    wrap_axes: tuple[str, ...] = ()

    # 手机倾斜：按页索引轮换的角度序列（度）。(0.0,) = 正放，默认像素级不变。
    tilt_angles: tuple = (0.0,)

    # 跨页延伸（方案 B）：本布局的手机是否向右溢出、延伸到下一页接续贴出。
    # 仅作声明标记，供跨页渲染阶段识别。默认 False = 历史行为。
    phone_extends_next: bool = False
    # 跨页延伸「接收页」标记（方案 B）：本布局是否为「上一页延伸手机的接收页」——
    # 合成前先把上一页那部右溢手机在本页左缘纯算重建贴出（见 image_utils._composite_prev_extend_im），
    # 再叠本页自身内容。仅作声明标记，供编排层识别哪些页要走延伸接收分支；接收页所需的
    # 「上一页布局 + 上一页截图」由编排层运行时传入（保并发，见 base.resolve_extend_receive_geometry）。
    # 默认 False = 历史行为，不进延伸接收分支。
    phone_extends_from_prev: bool = False
    # 手机水平偏移（归一化，相对画布宽），正=右移 / 负=左移。默认 0.0 = 居中不变，
    # int(round(cw*0.0))=0，逐像素等价历史。与 phone_overflow 叠加即「手机偏右、右侧出画布被裁」。
    phone_h_shift: float = 0.0

    # 文字（plan 22 收敛）：布局只声明「是否展示标题」+「标题块初始几何中心」。
    show_title: bool = True                 # 布局默认是否展示标题
    title_center: tuple = (0.5, 0.12)       # 归一化几何中心 (x_frac, y_frac)，x/y ∈ [0,1]

    # 注入 AI 背景 prompt 的第 1 条规则正文（直接存字面量）。
    # 默认不预留顶部标题带：整张背景均匀干净、连续渐变。
    background_hint: str = _HINT_CLEAN


# ---- 命名预设：加布局只改这一个 dict（key=id，value=(中文label, LayoutSpec)）----
# 顺序即前端下拉顺序，第一项为默认（当前 = centered_top_bleed 出血样式）。
#
# title_center 折算约定（plan 22）：原「吸顶标题在上」band（estimated/real top）等价为
# 顶部中心 y≈0.10；原 phone_bottom（手机吸底、文案在上）中心 y≈0.15；原「文案在下」
# （headline_anchor=bottom）中心 y≈0.85。具体像素由 plan 24 重生视觉基线锁定。
_LAYOUT_PRESETS: dict[str, tuple[str, LayoutSpec]] = {
    # ---- 溢出（出血）：与 centered_top 同骨架，区别是 phone_overflow + 放大屏高 + 下压顶距 ----
    # 手机吸顶到 phone_top_frac=0.24（比 centered_top 更靠下），屏高放大到
    # phone_height_frac=0.835，底部连同左右一并溢出画布边缘，由合成阶段 PIL paste 自动
    # 裁切（image_utils §6 canvas.paste）。露出屏幕上半部 + 顶部状态栏，是 App Store
    # 大图最常见的"聚焦上半屏"出血样式。标题落在顶部安全区（中心 y≈0.10）。
    "centered_top_bleed": (
        "居中吸顶·底部溢出",
        LayoutSpec(
            phone_anchor="top",
            phone_top_frac=0.24,
            phone_height_frac=config.PHONE_HEIGHT_FRAC,        # 放大屏高，配合下压顶距让底部+左右溢出被裁
            phone_overflow=True,           # 唯一开关：放开画布上限，允许溢出
            title_center=(0.5, 0.11),      # 新参数(top0.24/height0.80)下上空白带中点
            background_hint=_HINT_CLEAN,
        ),
    ),
    # 与 pink-journal 第 3 格相同：手机从底部溢出，溢出去的一截从画布顶部接回来。
    "bottom_wrap_to_top": (
        "底部溢出·顶部接回",
        LayoutSpec(
            phone_anchor="top",
            phone_top_frac=0.54,
            phone_height_frac=config.PHONE_HEIGHT_FRAC,
            phone_overflow=True,
            wrap_axes=("y",),
            title_center=(0.5, 0.42),
            background_hint=_HINT_CLEAN,
        ),
    ),
    "centered_top": (
        "居中吸顶",
        LayoutSpec(
            phone_anchor="top",
            phone_top_frac=config.PHONE_TOP_FRAC,
            phone_height_frac=config.PHONE_HEIGHT_FRAC,
            title_center=(0.5, 0.08),      # 新参数(top0.18/height0.80)下上空白带中点
            background_hint=_HINT_CLEAN,
        ),
    ),
    # ---- 手机吸底：手机锚底，标题在上方（中心 y≈0.11）----
    "phone_bottom": (
        "手机吸底",
        LayoutSpec(
            phone_anchor="bottom",
            phone_height_frac=0.75,
            title_center=(0.5, 0.11),      # 吸底(height0.75)下上空白带中点
            background_hint=_HINT_PHONE_BOTTOM,
        ),
    ),
    # ---- 手机吸底 + 大左倾 + 右溢延伸（方案 B 延伸页）：对照 LIVE Meet & Mingle 第 1 页 ----
    # 手机偏下、明显左倾、整体右移并向右溢出画布，右半被合成裁掉、接续到下一页贴出
    # （phone_extends_next=True 供跨页渲染阶段识别）。手机吸底+溢出 → 上方仍留空白带，
    # 标题落上带（x 恒居中，见 resolve_headline_center §②，title_center 的 x 分量仅在
    # 极端出血无空白带时才生效）。文案落偏左上，避开右溢的手机。
    "phone_bottom_extend_tilt_left": (
        "手机吸底·大左倾·右溢延伸",
        LayoutSpec(
            phone_anchor="top",
            phone_top_frac=0.28,
            phone_height_frac=0.8,        # 放大屏高，配合右移让右侧溢出被裁
            phone_overflow=True,           # 放开画布上限，允许右侧溢出
            phone_extends_next=True,       # 声明：右半接续到下一页
            phone_h_shift=0.15,            # 右移 22% 画布宽，右半溢出被裁
            tilt_angles=(15.0,),            # 明显左倾 +9°（比原 6° 更斜，顶向左）
            title_center=(0.28, 0.12),     # 文案落左上（x 仅编辑器初值参考，出图恒居中上带）
            background_hint=_HINT_PHONE_BOTTOM,
        ),
    ),
    # ---- 手机吸底 + 大左倾 + 接续上一页（方案 B 接收页）：与上面成对，第 2 页 ----
    # 先在左缘纯算重建上一页那部右溢手机的右半（phone_extends_from_prev=True），再叠本页
    # 自身手机（同吸底+同左倾角，视觉连贯）。本页手机也右移，给左缘让位给接续半边，
    # 文案落到中/右侧空白。
    "phone_bottom_extend_receive_tilt_right": (
        "手机吸底·大右倾·接续上一页",
        LayoutSpec(
            phone_anchor="top",
            phone_height_frac=0.7,
            phone_overflow=True,
            phone_extends_from_prev=True,  # 声明：本页为接收页，左缘接续上一页右溢半边
            phone_top_frac=0.02,            # 本页自身手机右移，左缘留给上一页接续半边
            tilt_angles=(-8.0,),            # 与延伸页同角度，视觉连贯
            title_center=(0.7, 0.12),      # 文案落到右侧上带空白
            background_hint=_HINT_PHONE_BOTTOM,
        ),
    ),
    # ---- 手机吸底 + 大左倾 + 右溢延伸（方案 B 延伸页）：对照 LIVE Meet & Mingle 第 1 页 ----
    # 手机偏下、明显左倾、整体右移并向右溢出画布，右半被合成裁掉、接续到下一页贴出
    # （phone_extends_next=True 供跨页渲染阶段识别）。手机吸底+溢出 → 上方仍留空白带，
    # 标题落上带（x 恒居中，见 resolve_headline_center §②，title_center 的 x 分量仅在
    # 极端出血无空白带时才生效）。文案落偏左上，避开右溢的手机。
    "phone_bottom_extend_more_tilt_left": (
        "手机吸底·大左倾·右溢延伸-2",
        LayoutSpec(
            phone_anchor="bottom",
            # phone_top_frac=0.2,
            phone_height_frac=0.8,        # 放大屏高，配合右移让右侧溢出被裁
            phone_overflow=True,           # 放开画布上限，允许右侧溢出
            phone_extends_next=True,       # 声明：右半接续到下一页
            phone_h_shift=0.15,            # 右移 22% 画布宽，右半溢出被裁
            tilt_angles=(12.0,),            # 明显左倾 +9°（比原 6° 更斜，顶向左）
            title_center=(0.28, 0.12),     # 文案落左上（x 仅编辑器初值参考，出图恒居中上带）
            background_hint=_HINT_PHONE_BOTTOM,
        ),
    ),
    # ---- 手机吸底 + 大左倾 + 接续上一页（方案 B 接收页）：与上面成对，第 2 页 ----
    # 先在左缘纯算重建上一页那部右溢手机的右半（phone_extends_from_prev=True），再叠本页
    # 自身手机（同吸底+同左倾角，视觉连贯）。本页手机也右移，给左缘让位给接续半边，
    # 文案落到中/右侧空白。
    "phone_bottom_extend_receive_more_tilt_right": (
        "手机吸底·大右倾·接续上一页-2",
        LayoutSpec(
            phone_anchor="top",
            phone_height_frac=0.75,
            phone_overflow=True,
            phone_extends_from_prev=True,  # 声明：本页为接收页，左缘接续上一页右溢半边
            phone_top_frac=0.02,            # 本页自身手机右移，左缘留给上一页接续半边
            tilt_angles=(-8.0,),            # 与延伸页同角度，视觉连贯
            title_center=(0.7, 0.12),      # 文案落到右侧上带空白
            background_hint=_HINT_PHONE_BOTTOM,
        ),
    ),
    # ---- 对照 StoreImages 13 套参考图扩充：page-1~3 实测证据仅支持「居中吸顶」骨架 ----
    # 13 套全部为正放手机 + 顶部标题 + 右侧模特（=已有 centered_top + right_large）。
    # 唯一证据支持的新增：单字大标题（如 Actio "Log"）的同骨架变体（分段交给 TextStyle）。
    # "centered_top_nosub": (
    #     "居中吸顶·仅大标题",
    #     LayoutSpec(
    #         phone_anchor="top",
    #         phone_top_frac=config.PHONE_TOP_FRAC,
    #         phone_height_frac=config.PHONE_HEIGHT_FRAC,
    #         title_center=(0.5, 0.10),      # 与 centered_top 同骨架，零漂移
    #         background_hint=_HINT_CLEAN,
    #     ),
    # ),
    # ---- 微倾斜：与 centered_top 完全同骨架，唯一区别是手机恒定小角度倾斜 ----
    # 仅旋转 phone_body（image_utils.py §7.1，expand=True 不裁切、按原中心贴回），
    # 标题/背景/摆位全部不变，故零额外漂移。拆成左/右两个独立预设，每个全页恒定一个角度。
    "centered_top_tilt_left": (
        "居中吸顶·左倾斜",
        LayoutSpec(
            phone_anchor="top",
            phone_top_frac=config.PHONE_TOP_FRAC,
            phone_height_frac=config.PHONE_HEIGHT_FRAC,
            tilt_angles=(4.0,),            # 唯一区别：恒定左倾 +4°（逆时针，顶向左）
            title_center=(0.5, 0.08),
            background_hint=_HINT_CLEAN,
        ),
    ),
    "centered_top_overflow_tilt_left": (
        "居中吸顶·左倾斜·大角度",
        LayoutSpec(
            phone_anchor="top",
            phone_top_frac=config.PHONE_TOP_FRAC,
            phone_height_frac=config.PHONE_HEIGHT_FRAC,
            tilt_angles=(8.0,),
            title_center=(0.5, 0.08),      # 新参数(top0.18/height0.80)下上空白带中点
            background_hint=_HINT_CLEAN,
        ),
    ),
    "centered_bottom_overflow_tilt_left": (
        "底部溢出·左倾斜·大角度",
        LayoutSpec(
            phone_anchor="top",
            phone_top_frac=0.24,
            phone_overflow=True,
            phone_height_frac=config.PHONE_HEIGHT_FRAC,
            tilt_angles=(8.0,),
            title_center=(0.5, 0.11),      # 溢出(top0.24)下上空白带中点
            background_hint=_HINT_CLEAN,
        ),
    ),
    "top_overflow_tilt_left": (
        "顶部溢出·左倾斜·大角度",
        LayoutSpec(
            phone_anchor="top",
            phone_top_frac=-0.12,
            phone_overflow=True,
            phone_height_frac=config.PHONE_HEIGHT_FRAC,
            tilt_angles=(8.0,),
            title_center=(0.5, 0.85),      # 顶部溢出(top-0.12)几乎无上带→落下半区
            background_hint=_HINT_CLEAN,
        ),
    ),
    "centered_top_tilt_right": (
        "居中吸顶·右倾斜",
        LayoutSpec(
            phone_anchor="top",
            phone_top_frac=config.PHONE_TOP_FRAC,
            phone_height_frac=config.PHONE_HEIGHT_FRAC,
            tilt_angles=(-4.0,),           # 唯一区别：恒定右倾 -4°（顺时针，顶向右）
            title_center=(0.5, 0.08),      # 新参数(top0.18/height0.80)下上空白带中点
            background_hint=_HINT_CLEAN,
        ),
    ),
    # ---- 5° 微倾斜：与上面 4° 两个预设完全同骨架，唯一区别是角度换成 5°（参考图实测角度）----
    "centered_top_tilt_left_5": (
        "居中吸顶·左倾斜5°",
        LayoutSpec(
            phone_anchor="top",
            phone_top_frac=config.PHONE_TOP_FRAC,
            phone_height_frac=config.PHONE_HEIGHT_FRAC,
            tilt_angles=(5.0,),            # 恒定左倾 +5°（逆时针，顶向左）
            title_center=(0.5, 0.08),
            background_hint=_HINT_CLEAN,
        ),
    ),
    "centered_top_tilt_right_5": (
        "居中吸顶·右倾斜5°",
        LayoutSpec(
            phone_anchor="top",
            phone_top_frac=config.PHONE_TOP_FRAC,
            phone_height_frac=config.PHONE_HEIGHT_FRAC,
            tilt_angles=(-5.0,),           # 恒定右倾 -5°（顺时针，顶向右）
            title_center=(0.5, 0.08),
            background_hint=_HINT_CLEAN,
        ),
    ),
    "centered_top_overflow_tilt_right": (
        "居中吸顶·右倾斜·大角度",
        LayoutSpec(
            phone_anchor="top",
            phone_top_frac=config.PHONE_TOP_FRAC,
            phone_height_frac=config.PHONE_HEIGHT_FRAC,
            tilt_angles=(-8.0,),
            title_center=(0.5, 0.08),      # 新参数(top0.18/height0.80)下上空白带中点
            background_hint=_HINT_CLEAN,
        ),
    ),
    "centered_bottom_overflow_tilt_right": (
        "底部溢出·右倾斜·大角度",
        LayoutSpec(
            phone_anchor="top",
            phone_top_frac=0.24,
            phone_overflow=True,
            phone_height_frac=config.PHONE_HEIGHT_FRAC,
            tilt_angles=(-8.0,),
            title_center=(0.5, 0.11),      # top0.24 溢出下上空白带中点
            background_hint=_HINT_CLEAN,
        ),
    ),
    "top_overflow_tilt_right": (
        "顶部溢出·右倾斜·大角度",
        LayoutSpec(
            phone_anchor="top",
            phone_top_frac=-0.12,
            phone_overflow=True,
            phone_height_frac=config.PHONE_HEIGHT_FRAC,
            tilt_angles=(-8.0,),
            title_center=(0.5, 0.85),      # 顶部溢出无上带 → 标题落下带中点
            background_hint=_HINT_CLEAN,
        ),
    ),
    # ---- 手机吸顶 + 标题在下：phone_bottom 的镜像（手机吸顶，标题落到下半区，中心 y≈0.85）----
    "centered_top_text_bottom": (
        "手机吸顶·文案在下",
        LayoutSpec(
            phone_anchor="top",
            phone_top_frac=0.02,
            phone_height_frac=config.PHONE_HEIGHT_FRAC,
            title_center=(0.5, 0.92),       # 手机吸顶(top0.02) → 下空白带中点
            background_hint=_HINT_TEXT_BOTTOM,
        ),
    ),
    "centered_top_overflow_text_bottom": (
        "手机吸顶-溢出-文案在下",
        LayoutSpec(
            phone_anchor="top",
            phone_top_frac=-0.1,
            phone_overflow=True,
            phone_height_frac=config.PHONE_HEIGHT_FRAC,
            title_center=(0.5, 0.86),       # 顶部溢出(top-0.1) → 下空白带中点
            background_hint=_HINT_TEXT_BOTTOM,
        ),
    ),
    # 小机模右倾 + 标题在上：手机吸顶且比常规小一圈、整台在画布内，顶部留出标题带。
    "centered_top_tilt_right_small": (
        "居中吸顶·右倾斜·小机模·标题在上",
        LayoutSpec(
            phone_anchor="top",
            phone_top_frac=0.22,
            phone_height_frac=0.68,        # 比常规 0.80 小一圈
            tilt_angles=(-20.0,),          # 右倾 -20°（顺时针，顶向右）
            title_center=(0.5, 0.11),      # 手机上方空白带中点
            background_hint=_HINT_CLEAN,
        ),
    ),
    # ---- 截图右溢延伸（方案 B）：手机偏右 + 向右溢出被裁，右半接续到下一页贴出 ----
    # phone_extends_next=True 只作声明，供跨页渲染阶段识别；本页手机整体右移(phone_h_shift>0)、
    # 右侧出画布部分合成期被 PIL paste 裁掉。文案落到左侧空白带（title_center 偏左）。
    "phone_extend_right_tilt_left": (
        "截图右溢延伸-左倾",
        LayoutSpec(
            phone_anchor="top",
            phone_top_frac=0.06,
            phone_overflow=True,
            phone_height_frac=config.PHONE_HEIGHT_FRAC,
            phone_extends_next=True,
            phone_h_shift=0.22,             # 右移 22% 画布宽，右半溢出被裁
            tilt_angles=(6.0,),             # 轻微左倾，强化“延伸”动感
            title_center=(0.3, 0.5),        # 文案落到左侧空白
            background_hint=_HINT_CLEAN,
        ),
    ),
    "phone_extend_right_flat": (
        "截图右溢延伸-正放",
        LayoutSpec(
            phone_anchor="top",
            phone_top_frac=0.06,
            phone_overflow=True,
            phone_height_frac=config.PHONE_HEIGHT_FRAC,
            phone_extends_next=True,
            phone_h_shift=0.22,             # 右移 22% 画布宽，右半溢出被裁
            title_center=(0.3, 0.5),        # 文案落到左侧空白
            background_hint=_HINT_CLEAN,
        ),
    ),
    # ---- 跨页延伸「接收页」（方案 B）：与上面两个延伸布局成对使用 ----
    # phone_extends_from_prev=True 声明本页要先在左缘纯算重建上一页那部右溢手机的右半，
    # 再叠本页自身内容。本页自身手机整体右移(phone_h_shift>0)、给左缘让位给接续半边，
    # 文案落到中/右侧空白（title_center 偏右）。上一页布局 + 截图由编排层运行时传入。
    "phone_extend_receive_tilt_left": (
        "截图右溢接续-左倾",
        LayoutSpec(
            phone_anchor="top",
            phone_top_frac=0.06,
            phone_overflow=True,
            phone_height_frac=config.PHONE_HEIGHT_FRAC,
            phone_extends_from_prev=True,
            phone_h_shift=0.22,             # 本页自身手机右移，左缘留给上一页接续半边
            tilt_angles=(6.0,),             # 与延伸页同角度，视觉连贯
            title_center=(0.7, 0.5),        # 文案落到右侧空白
            background_hint=_HINT_CLEAN,
        ),
    ),
    "phone_extend_receive_flat": (
        "截图右溢接续-正放",
        LayoutSpec(
            phone_anchor="top",
            phone_top_frac=0.06,
            phone_overflow=True,
            phone_height_frac=config.PHONE_HEIGHT_FRAC,
            phone_extends_from_prev=True,
            phone_h_shift=0.22,             # 本页自身手机右移，左缘留给上一页接续半边
            title_center=(0.7, 0.5),        # 文案落到右侧空白
            background_hint=_HINT_CLEAN,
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
