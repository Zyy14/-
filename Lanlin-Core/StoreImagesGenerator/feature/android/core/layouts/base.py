"""布局策略基类。

把原本散落在 image_utils / text_overlay / prompt_builder 里的「手机摆位、贴纸锚点、
模特锚点、文案带、背景提示」等硬编码假设，集中到一个 Layout 抽象里。

约定：
- 所有坐标都以最终画布（config.CANVAS_WIDTH x CANVAS_HEIGHT）为基准。
- frame 指「截图内屏区」矩形 (ax, ay, aw, ah)，不含手机黑边/金属边。
- 本模块只依赖 config，绝不 import image_utils，避免与 image_utils 形成循环依赖。
"""

from __future__ import annotations

import config


def text_pos_to_xy(
    text_pos, canvas_size: tuple[int, int]
) -> tuple[int, int] | None:
    """把文字位置覆盖 {x_frac, y_frac} 解析为画布绝对像素 (x, y)。

    与贴纸/模特/截图框同坐标系（相对整画布的 fraction）。x_frac/y_frac 缺失或非法
    → 返回 None（调用方回落默认 band）。fraction 钳制到 [0, 1]，避免拖出画布。
    """
    if not isinstance(text_pos, dict):
        return None
    try:
        xf = float(text_pos["x_frac"])
        yf = float(text_pos["y_frac"])
    except (KeyError, TypeError, ValueError):
        return None
    W, H = canvas_size
    xf = min(1.0, max(0.0, xf))
    yf = min(1.0, max(0.0, yf))
    return int(round(xf * W)), int(round(yf * H))


def resolve_headline_center(
    canvas_size: tuple[int, int],
    frame: tuple[int, int, int, int],
    spec=None,
    text_pos=None,
    block_h: int | float | None = None,
) -> tuple[int, int]:
    """标题几何中心的唯一真源（渲染路径与编辑器初值路径共用）。

    三段优先级：
      ① text_pos 有效 → 走 text_pos_to_xy 返回覆盖中心（用户拖拽，所见即所得，行为不变）。
      ② 无覆盖 → 用 frame（截图内屏区）算出手机外框上/下两条空位带，取更大一条。
         空位带定义：外框 = 内屏区外扩单侧 outer=frame_offset_for_width(aw)；
         上带 = [0, py]（py=ay-outer），下带 = [pb, H]（pb=ay+ah+outer）。
         带高钳到 [0, +∞)（溢出布局某条带可能为负 → 视为 0）。
         - 无 block_h（编辑器初值）：center_y = 该带垂直中点（拖拽即覆盖，不影响出图）。
         - 有 block_h 且装得下（block_h ≤ 选中带高）：**在空白带内垂直居中**（优先中心点，
           = 空白地方的中心）。因块装得下，居中后必不与手机外框重叠。
         - 有 block_h 但装不下（block_h > 选中带高，居中必压手机外框）：贴画布对应边缘 +
           HEADLINE_EDGE_MARGIN_FRAC*H 留白，把文字往外侧挤——上带块顶贴上边距、下带块底贴
           下边距。允许标题压角落模特/前景，只尽量避让手机外框那一侧。
      ③ 有 block_h 但完全无空白带（band_h ≤ 0，极端出血手机占满画布）→ 回退 spec.title_center
         折算的画布绝对中心；spec 缺省（None）时仍返回带中点。

    纯函数、无副作用，便于单测。block_h 缺省 None 时只承担「有覆盖/选带」，取带中点，
    供编辑器初值等无需真实文字高度的场景使用（与出图落点在装得下时一致）。
    """
    W, H = canvas_size
    # ① 用户拖拽覆盖优先
    xy = text_pos_to_xy(text_pos, canvas_size)
    if xy is not None:
        return xy

    # ② 选更大的空位带
    ax, ay, aw, ah = frame
    outer = frame_offset_for_width(aw)
    py = ay - outer          # 手机外框顶（含黑边/金属边）
    pb = ay + ah + outer     # 手机外框底
    top_band = max(0, py)
    bottom_band = max(0, H - pb)
    if top_band >= bottom_band:
        band = "top"
        band_h = top_band
        center_y = top_band / 2.0
    else:
        band = "bottom"
        band_h = bottom_band
        center_y = pb + bottom_band / 2.0
    center_x = int(round(0.5 * W))

    # 有真实块高时（编辑器初值不传 block_h，仍取上面的带中点近似，拖拽即覆盖，不受影响）：
    #   装得下（block_h ≤ band_h）：在空白带内垂直居中——优先中心点，即「空白地方的中心」。
    #     center_y 已是选中带的垂直中点，块居中于此必不压手机外框（因块比带矮），直接沿用。
    #   装不下（block_h > band_h）：居中会压手机外框 → 贴画布对应边缘 + margin 往外挤：
    #     下带块底贴 H - margin、上带块顶贴 margin。允许压角落模特/前景，只朝外侧躲手机。
    if block_h is not None and band_h > 0:
        if block_h <= band_h:
            return center_x, int(round(center_y))  # 空白带内居中（优先中心点）
        margin = config.HEADLINE_EDGE_MARGIN_FRAC * H
        half = block_h / 2.0
        if band == "bottom":
            cy = (H - margin) - half         # 块底贴下边距，往下挤
        else:
            cy = margin + half               # 块顶贴上边距，往上挤
        return center_x, int(round(cy))

    # ③ 完全无空白带（band_h ≤ 0，极端出血）→ 回退布局默认 title_center（需 spec）
    if block_h is not None and spec is not None:
        xf, yf = spec.title_center
        return int(round(xf * W)), int(round(yf * H))

    return center_x, int(round(center_y))


def frame_offset_for_width(target_w: int) -> int:
    """外框相对截图的单侧 inset（黑边 + 金属边）。

    与 image_utils._composite_app_layer 的合成必须保持一致，因此作为唯一真源放在这里，
    image_utils 通过 import 复用它。
    """
    bezel_w = max(4, int(target_w * config.BEZEL_WIDTH_FRAC))
    metal_w = max(4, int(target_w * config.METAL_WIDTH_FRAC))
    return bezel_w + metal_w


def resolve_extend_receive_geometry(
    prev_layout,
    canvas_size: tuple[int, int],
    app_size: tuple[int, int],
    prev_page_index: int = 1,
) -> dict:
    """跨页延伸「接收页」侧的配对解析入口（方案 B）。

    约定（保并发，已核实）：一组图的页在 app.py 里**并发**生成，接收页**不能依赖上一页的
    产物文件**。故不做「读上一页产物」，改由编排层在运行时把「上一页布局对象 + 上一页截图」
    传进来，本函数用它们**纯算重建**出上一页那部右溢手机在其自身画布上的几何——同一截图 +
    同一布局参数 → 同一几何，接收页独立算得出，不破坏并发。

    入参：
      prev_layout   —— 上一页用的延伸布局对象（phone_extends_next=True 的那个）。
      canvas_size   —— 画布尺寸 (cw, ch)，两页同尺寸。
      app_size      —— 上一页截图原始尺寸 (aw, ah)。
      prev_page_index —— 上一页的页索引，供 phone_rotation(pi) 轮换角度对齐上一页所用角度。

    返回 dict：
      frame  —— 上一页手机屏区 (x, y, target_w, target_h)（上一页自身画布坐标）。
      angle  —— 上一页手机倾斜角（PIL 约定），供接收页重建 sprite 时同角旋转。

    接收页据此把 sprite 贴在 (x - cw) 处（左半越界自动裁），只露右半，与上一页右溢半边互补。
    """
    x, y, target_w, target_h = prev_layout.app_frame(canvas_size, app_size)
    angle = 0.0
    if hasattr(prev_layout, "phone_rotation"):
        try:
            angle = float(prev_layout.phone_rotation(prev_page_index))
        except Exception:  # noqa: BLE001
            angle = 0.0
    return {"frame": (x, y, target_w, target_h), "angle": angle}


def _rects_intersect(
    a: tuple[float, float, float, float],
    b: tuple[float, float, float, float],
) -> bool:
    """两个 (x0,y0,x1,y1) 矩形是否相交（含边接触不算相交）。"""
    ax0, ay0, ax1, ay1 = a
    bx0, by0, bx1, by1 = b
    return ax0 < bx1 and ax1 > bx0 and ay0 < by1 and ay1 > by0


def sticker_corner_centers(
    frame: tuple[int, int, int, int],
    canvas_size: tuple[int, int],
    *,
    model_present: bool = True,
    sticker_size: int | None = None,
    model_box: tuple[float, float, float, float] | None = None,
    headline_box: tuple[float, float, float, float] | None = None,
) -> list[tuple[int, int]]:
    """按落点模型返回四角候选落点（贴纸**几何中心**，画布绝对像素），已排序。

    每个角**两级落点**（角落优先，不行退到 1/3）：
    - 手机外框 = 截图内屏区 (ax,ay,aw,ah) 外扩单侧 outer=frame_offset_for_width(aw)，
      得 (px,py)-(pr,pb)、宽高 pw/ph。
    - 截图画布内可见高 h = min(pb,H) - max(py,0)（出血裁到画布外的部分不计入）。
    - **首选：边框角**——中心贴到外框可见部分的上/下边角：
        上角 y = max(py,0)      下角 y = min(pb,H)
        中心 x 落在左/右竖边 px / pr。
    - **回退：同竖边 1/3 点**（历史落点）——当首选边框角触发以下任一条件时改用：
        ① 角落中心完全落在画布外（0<=cx<W 且 0<=cy<H 不成立）；
        ② sticker_size + model_box 给定且角落贴纸盒与模特盒相交；
        ③ sticker_size + headline_box 给定且角落贴纸盒与标题盒相交。
      回退点：上角→ (x, py+h/3)，下角→ (x, pb-h/3)，与该竖边同侧。
      **若回退点仍压模特/标题**，沿竖边继续上移（每步半个贴纸高）到不压为止，
      下限为贴纸顶贴到边框可见顶——避免右下角被大模特占用时贴纸卡在仍重叠的 1/3 点。
    - 空白边方向：上带=max(0,py)、下带=max(0,H-pb)、左带=max(0,px)、右带=max(0,W-pr)，
      取余量最大者、**上下优先**（平局按 上>下>左>右）。据此把空白边侧两角排在前。
    - 平面带（上/下）内两角为左右一对：model_present 时安全侧（左）优先，避开右下角模特。

    sticker_size / model_box / headline_box 均可选：缺省时回退判断只保留条件①
    （纯几何、越界即退），与历史行为、既有单测兼容。返回 4 个中心点，
    compute_initial_sticker_specs 按 index 顺序取位、超出环绕。纯函数、无副作用。
    """
    ax, ay, aw, ah = frame
    W, H = canvas_size
    outer = frame_offset_for_width(aw)
    px, py = ax - outer, ay - outer
    pw, ph = aw + outer * 2, ah + outer * 2
    pr, pb = px + pw, py + ph

    # 截图画布内可见高（出血部分不计入）；异常时回落外框全高，避免除零/负值。
    h = min(pb, H) - max(py, 0)
    if h <= 0:
        h = ph
    third = h // 3

    # 边框可见部分的上/下边（首选角落落点用）。
    top_edge = max(py, 0)
    bottom_edge = min(pb, H)

    def _sticker_rect(cx: float, cy: float) -> tuple[float, float, float, float] | None:
        """给定中心与贴纸尺寸，返回贴纸包围盒；无尺寸则 None（跳过相交判断）。"""
        if not sticker_size:
            return None
        half = sticker_size / 2.0
        return (cx - half, cy - half, cx + half, cy + half)

    def _hits_obstacle(cx: float, cy: float) -> bool:
        """贴纸盒（若有尺寸）是否压到模特/标题盒。无尺寸恒 False（不参与避让）。"""
        rect = _sticker_rect(cx, cy)
        if rect is None:
            return False
        if model_box is not None and _rects_intersect(rect, model_box):
            return True
        if headline_box is not None and _rects_intersect(rect, headline_box):
            return True
        return False

    def _resolve(x_edge: int, prefer_top: bool) -> tuple[int, int]:
        """在一条竖边上解析落点：先试边框角；不合格退到 1/3；1/3 仍压障碍则继续上移。

        「上移」= 沿竖边把中心往画布上方抬（y 减小），每步半个贴纸高，直到贴纸盒不再
        压模特/标题，或抬到不能再抬（贴纸顶贴到边框可见顶 top_edge）为止。这样右下角
        被大模特占用时，贴纸会一路让到模特上方，而不是卡在仍重叠的 1/3 点上。
        """
        corner_y = top_edge if prefer_top else bottom_edge
        third_y = (py + third) if prefer_top else (pb - third)
        # 条件①：角落中心越界。
        in_canvas = 0 <= x_edge < W and 0 <= corner_y < H
        if in_canvas and not _hits_obstacle(x_edge, corner_y):
            return (x_edge, corner_y)  # 边框角可用。

        # 回退到 1/3；若仍压障碍，沿竖边逐步上移到不压为止。
        cy = float(third_y)
        step = max(1.0, (sticker_size or 0) / 2.0) or 1.0
        # 上移下限：贴纸整体不高于边框可见顶（中心 = top_edge + 半高）。
        half = (sticker_size / 2.0) if sticker_size else 0.0
        min_cy = top_edge + half
        guard = 0
        while _hits_obstacle(x_edge, cy) and cy > min_cy and guard < 1000:
            cy = max(min_cy, cy - step)
            guard += 1
        return (x_edge, int(round(cy)))

    # 四角候选中心（贴纸中心落在左/右竖边上）：边框角优先，否则 1/3。
    lt = _resolve(px, prefer_top=True)
    rt = _resolve(pr, prefer_top=True)
    lb = _resolve(px, prefer_top=False)
    rb = _resolve(pr, prefer_top=False)

    # 四条空白带余量。
    top_band = max(0, py)
    bottom_band = max(0, H - pb)
    left_band = max(0, px)
    right_band = max(0, W - pr)

    # 取最大余量方向，上下优先（平局排序：上 > 下 > 左 > 右）。
    bands = [
        ("top", top_band),
        ("bottom", bottom_band),
        ("left", left_band),
        ("right", right_band),
    ]
    direction = max(bands, key=lambda kv: kv[1])[0]

    # 平面带内左右一对：有模特时安全侧（左）先。竖直带内上下一对：上先。
    if direction == "top":
        primary = [lt, rt] if model_present else [rt, lt]
        secondary = [lb, rb] if model_present else [rb, lb]
    elif direction == "bottom":
        primary = [lb, rb] if model_present else [rb, lb]
        secondary = [lt, rt] if model_present else [rt, lt]
    elif direction == "left":
        primary = [lt, lb]
        secondary = [rt, rb]
    else:  # right
        primary = [rt, rb]
        secondary = [lt, lb]

    return primary + secondary


def rotate_point_around(
    point: tuple[float, float], center: tuple[float, float], angle_deg: float
) -> tuple[float, float]:
    """把 point 绕 center 旋转 angle_deg（度），与机身合成同一视觉方向。

    合成里 phone_body 用 PIL `rotate(angle, expand=True)` 后按中心贴回，实测其在画布
    （y 向下）上的视觉效果等价于：
        nx = cx + dx*cos - (-dy)*sin ... 经实测标定为
        nx = cx + dx*cosθ + dy*sinθ
        ny = cy - dx*sinθ + dy*cosθ
    （dx=x-cx, dy=y-cy）。贴纸落点绕手机中心用同一变换即与斜置机身贴合。
    """
    import math

    cx, cy = center
    dx, dy = point[0] - cx, point[1] - cy
    th = math.radians(angle_deg)
    cos_t, sin_t = math.cos(th), math.sin(th)
    nx = cx + dx * cos_t + dy * sin_t
    ny = cy - dx * sin_t + dy * cos_t
    return nx, ny


class Layout:
    """布局接口。子类按需重写各方法。"""

    id: str = "base"
    label: str = "Base"

    def app_frame(
        self, canvas_size: tuple[int, int], app_size: tuple[int, int]
    ) -> tuple[int, int, int, int]:
        """返回截图内屏区矩形 (ax, ay, aw, ah)。"""
        raise NotImplementedError

    def sticker_slots(
        self, frame: tuple[int, int, int, int], sz: int
    ) -> dict[str, tuple[int, int]]:
        """返回贴纸/装饰锚点（相对手机外框）。"""
        raise NotImplementedError

    def ordered_sticker_slots(
        self,
        frame: tuple[int, int, int, int],
        sz: int,
        *,
        model_present: bool = True,
    ) -> list[tuple[int, int]]:
        """按优先级返回贴纸落点列表（贴纸左上角，画布绝对像素）。

        默认实现：回落到 sticker_slots 的字典值（无优先级语义），子类按需重写以
        实现「空位边 → 角落 → 中部」的有序排布。
        """
        return list(self.sticker_slots(frame, sz).values())

    def sticker_center_slots(
        self,
        frame: tuple[int, int, int, int],
        canvas_size: tuple[int, int],
        *,
        model_present: bool = True,
        sticker_size: int | None = None,
        model_box: tuple[float, float, float, float] | None = None,
        headline_box: tuple[float, float, float, float] | None = None,
    ) -> list[tuple[int, int]]:
        """按落点模型返回四角候选落点（贴纸**几何中心**，画布绝对像素），已排序。

        委托模块级纯函数 sticker_corner_centers：每角先试边框角，遇越界/压模特/压
        标题则退到该竖边 1/3 点；空白边侧两角优先、上下优先，有模特时安全侧（左）先。
        sticker_size/model_box/headline_box 透传给回退判断（可选）。倒斜跟随由
        compute_initial_sticker_specs 处理。
        """
        return sticker_corner_centers(
            frame, canvas_size, model_present=model_present,
            sticker_size=sticker_size, model_box=model_box,
            headline_box=headline_box,
        )

    def model_anchor(
        self, canvas_size: tuple[int, int], model_size: tuple[int, int]
    ) -> tuple[int, int] | None:
        """返回右下角模特粘贴的左上角坐标；None 表示该布局不贴角模特。"""
        return None

    def headline_box(
        self,
        canvas_size: tuple[int, int],
        frame: tuple[int, int, int, int],
        text_pos=None,
        block_h=None,
    ) -> tuple[int, int]:
        """返回文字块的几何中心点 (center_x, center_y)（画布绝对像素）。

        文字块按此中心点居中排版（水平中心 + 垂直中心）。定位语义统一为「中心点居中」：
        无用户拖拽时中心落在截图上/下更大的一条空位带的垂直中点；用户拖拽 text_pos
        覆盖同样表示几何中心，两者走同一坐标系（见 resolve_headline_center）。

        text_pos（可选）：用户拖拽产生的文字位置覆盖 {x_frac, y_frac}（相对整画布）。
        None → 走空位带选点；有覆盖 → 以该绝对中心定位文字块。
        block_h（可选）：文字块真实高度；给定且装不下选中带时回退布局默认 title_center。
        """
        raise NotImplementedError

    def background_hint(self) -> str:
        """返回背景提示词里「TOP 标题带」那条规则的正文（不含序号）。仅 AI 背景生效。"""
        raise NotImplementedError

    def compose(self, ctx: dict) -> bool:
        """完全自定义模板的逃生通道。返回 True 表示该布局已自行完成合成，
        调度器将跳过标准流水线。批次一的所有布局都返回 False。
        """
        return False

    def phone_rotation(self, page_index: int) -> float:
        """返回该页手机倾斜角度（度，逆时针为正）。默认 0.0 = 正放，不触发倾斜分支。"""
        return 0.0


class BaseSingleColumn(Layout):
    """单列单手机的通用布局。

    通过 phone_anchor（"top" / "bottom"）决定手机吸顶还是吸底；
    其余尺寸/贴纸/模特逻辑与历史实现保持一致。
    """

    phone_anchor: str = "top"
    # 仅 phone_anchor == "top" 时使用：手机外框顶部相对画布高度的占比。
    phone_top_frac: float = config.PHONE_TOP_FRAC
    # 手机屏高占画布高度的偏好比例（搜索上限）。默认与全局 PHONE_HEIGHT_FRAC 一致；
    # 吸底布局通常调小，给顶部标题腾出更大空间。
    phone_height_frac: float = config.PHONE_HEIGHT_FRAC
    # 溢出（出血）模式：True 时放开画布上限，phone_height_frac 可 >1.0，手机放大到超出
    # 画布、超出部分由合成阶段 PIL paste 自动裁切。默认 False = 历史行为，零漂移。
    phone_overflow: bool = False
    # 手机水平偏移（归一化，相对画布宽），正=右移 / 负=左移。默认 0.0 = 居中不变，
    # int(round(cw*0.0))=0，逐像素等价历史（见 app_frame 的 x 计算）。
    phone_h_shift: float = 0.0

    def _fit_phone_height(
        self, canvas_size: tuple[int, int], app_size: tuple[int, int], limit_h: int
    ) -> tuple[int, int]:
        """在 limit_h 高度上限内，等比挑选最大的 (target_w, target_h)。

        逻辑与历史 _calc_app_frame 的搜索循环逐字一致。

        溢出模式（phone_overflow=True）：跳过搜索，直接按 phone_height_frac 取屏高
        （可 >1.0），宽度等比推导。放开 limit_h / max_outer_w 两个上限，让手机超出
        画布，超出部分在合成阶段由 PIL paste 自动裁切。
        """
        cw, ch = canvas_size
        aw, ah = app_size

        if self.phone_overflow:
            target_h = max(1, int(ch * self.phone_height_frac))
            target_w = max(1, int(aw * target_h / ah))
            return target_w, target_h

        max_outer_w = int(cw * config.APP_WIDTH_FRAC)
        pref_h = int(ch * self.phone_height_frac)

        target_h = 1
        for candidate in range(min(pref_h, limit_h), 0, -1):
            target_w = max(1, int(aw * candidate / ah))
            fo = frame_offset_for_width(target_w)
            if target_w + 2 * fo <= max_outer_w and candidate + fo <= limit_h:
                target_h = candidate
                break

        target_w = max(1, int(aw * target_h / ah))
        return target_w, target_h

    def app_frame(
        self, canvas_size: tuple[int, int], app_size: tuple[int, int]
    ) -> tuple[int, int, int, int]:
        cw, ch = canvas_size
        bottom_pad = int(ch * config.SCREEN_BOTTOM_MARGIN_FRAC)

        # 水平偏移（跨页延伸方案 B）：只动 x，不动尺寸/y。phone_h_shift=0 时
        # int(round(cw*0.0))==0，与历史逐像素一致。与 phone_overflow 叠加的语义是：
        # 手机整体偏右（正偏移），右侧超出画布的部分由合成阶段 PIL paste 自动裁切，
        # 尺寸/取屏高逻辑（_fit_phone_height）完全不受偏移影响。
        x_shift = int(round(cw * self.phone_h_shift))

        if self.phone_anchor == "bottom":
            # 吸底：可用高度从画布顶到底边距，挑尺寸后把外框底边贴到 (ch - bottom_pad)。
            limit_h = max(1, ch - bottom_pad)
            target_w, target_h = self._fit_phone_height(canvas_size, app_size, limit_h)
            fo = frame_offset_for_width(target_w)
            # 外框底边 = y + target_h + fo = ch - bottom_pad  =>  y = ch - bottom_pad - fo - target_h
            y = ch - bottom_pad - fo - target_h
            x = (cw - target_w) // 2 + x_shift
            return x, y, target_w, target_h

        # 吸顶（默认）：完全复刻历史 _calc_app_frame。
        top = int(ch * self.phone_top_frac)
        limit_h = max(1, ch - top - bottom_pad)
        target_w, target_h = self._fit_phone_height(canvas_size, app_size, limit_h)
        x = (cw - target_w) // 2 + x_shift
        y = top
        return x, y, target_w, target_h

    def sticker_slots(
        self, frame: tuple[int, int, int, int], sz: int
    ) -> dict[str, tuple[int, int]]:
        ax, ay, aw, ah = frame
        outer = frame_offset_for_width(aw)
        phone_x, phone_y = ax - outer, ay - outer
        phone_w, phone_h = aw + outer * 2, ah + outer * 2
        # 围绕截图四周悬浮：左侧两点、右侧两点、顶部两点、底部两点。
        # 横向锚点贴在手机外框左右外侧；纵向锚点贴在外框上下外侧，并沿宽度方向错位，
        # 让贴纸真正环绕截图一圈而非只挤在左右。
        return {
            # 左侧
            "left_top": (phone_x - int(sz * 0.92), phone_y + int(phone_h * 0.18)),
            "left_bottom": (phone_x - int(sz * 0.88), phone_y + int(phone_h * 0.66)),
            # 右侧
            "right_top": (phone_x + phone_w + int(sz * 0.06), phone_y + int(phone_h * 0.18)),
            "right_bottom": (phone_x + phone_w - int(sz * 0.10), phone_y + int(phone_h * 0.66)),
            # 顶部（手机外框上方）
            "top_left": (phone_x + int(phone_w * 0.16), phone_y - int(sz * 0.78)),
            "top_right": (phone_x + phone_w - int(phone_w * 0.16) - sz, phone_y - int(sz * 0.66)),
            # 底部（手机外框下方）
            "bottom_left": (phone_x + int(phone_w * 0.14), phone_y + phone_h - int(sz * 0.22)),
            "bottom_right": (phone_x + phone_w - int(phone_w * 0.14) - sz, phone_y + phone_h - int(sz * 0.30)),
        }

    def ordered_sticker_slots(
        self,
        frame: tuple[int, int, int, int],
        sz: int,
        *,
        model_present: bool = True,
    ) -> list[tuple[int, int]]:
        """按优先级返回贴纸落点（贴纸左上角，画布绝对像素），供 2-3 张依次取位。

        优先级：
          ① 空位边——phone_anchor=="top"（手机吸顶）→ 手机下方空白带；
            =="bottom"（手机吸底）→ 手机上方空白带。
          ② 截图角落——取空位边那一侧、并避开右下角模特。
          ③ 截图中部左/右——取避模特那一侧。
        model_present=True（默认）表示该图右下角贴了模特，角落/中部优先安全侧（左侧）；
        False 时可用右侧，排布更均衡。

        返回至少 4 个落点（含一个兜底角），compute_initial_sticker_specs 取位超出时
        按 index 环绕复用。坐标语义与 sticker_slots 一致（相对手机外框）。
        """
        ax, ay, aw, ah = frame
        outer = frame_offset_for_width(aw)
        px, py = ax - outer, ay - outer
        pw, ph = aw + outer * 2, ah + outer * 2
        pr, pb = px + pw, py + ph

        # 模特固定贴右下角 → 安全侧为左。无模特时角落/中部放右侧，避免都挤在左边。
        safe_left = model_present

        if self.phone_anchor == "bottom":
            # 手机吸底 → 空位在上方。
            gap = (px + int(pw * 0.18), py - int(sz * 0.88))          # 上方空白带，靠左
            corner = (
                (px - int(sz * 0.50)) if safe_left else (pr - int(sz * 0.50)),
                py - int(sz * 0.35),
            )                                                         # 上方角（避模特侧）
            mid = (
                (px - int(sz * 0.78)) if safe_left else (pr - int(sz * 0.22)),
                py + int(ph * 0.40),
            )                                                         # 中部（避模特侧）
            extra = (pr - int(sz * 0.50), py - int(sz * 0.35))        # 上方另一角兜底
        else:
            # 手机吸顶（默认）→ 空位在下方。
            gap = (px + int(pw * 0.18), pb - int(sz * 0.12))          # 下方空白带，靠左
            corner = (
                (px - int(sz * 0.50)) if safe_left else (pr - int(sz * 0.50)),
                pb - int(sz * 0.65),
            )                                                         # 下方角（避模特→左下）
            mid = (
                (px - int(sz * 0.78)) if safe_left else (pr - int(sz * 0.22)),
                py + int(ph * 0.40),
            )                                                         # 中部（避模特侧）
            extra = (px - int(sz * 0.50), py + int(sz * 0.05))        # 左上角兜底（远离右下模特）

        return [gap, corner, mid, extra]

    def model_anchor(
        self, canvas_size: tuple[int, int], model_size: tuple[int, int]
    ) -> tuple[int, int] | None:
        bw, bh = canvas_size
        target_w, target_h = model_size
        x_shift = int(target_w * 0.35)
        x = bw - target_w + x_shift
        y = bh - target_h
        return x, y
