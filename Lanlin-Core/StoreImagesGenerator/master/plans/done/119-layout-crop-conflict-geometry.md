---
id: 119-layout-crop-conflict-geometry
title: layouts 层新增「换图 box 被布局裁切」几何判定纯函数
depends_on: []
max_retries: 3
---

## 背景 / 目标
换图系统（grade_planner + photo_locator）只嗅探「截图里有没有可换的内嵌大图」，产出
的 `replace_box` 是**原始截图像素坐标**；布局系统（scheduler + layouts）独立按套分配
`layout_id`，溢出（`phone_overflow=True`）布局会把手机放大到超出画布、超出部分在合成阶段
被 PIL paste 裁掉。两系统从不互看：若换图框落在被裁区（如吸顶溢出裁底、`top_overflow_*`
裁顶），换图内容会被截断、出废图。

本 plan 只做**最底层的纯几何判定**：给定布局 + 画布尺寸 + 截图原尺寸 + 换图 box，算出该
box 被画布边界裁掉多少（按 box 面积/高度的比例）。纯函数、零 IO、可独立单测。上层
（plan 120 planner 按套降级、plan 121 接线）复用它，本 plan 不改任何调用方，零回归。

关键几何：截图 `(W,H)` 被缩放贴到 `layout.app_frame(canvas_size, (W,H))` 返回的内屏区
`(ax,ay,aw,ah)`（溢出布局下该矩形会超出 `[0,cw]×[0,ch]`）。box `(x0,y0,x1,y1)` 在截图内，
线性映射到画布：`cx0=ax+x0/W*aw`、`cy0=ay+y0/H*ah`（x1/y1 同理）。box 与画布可见区
`[0,cw]×[0,ch]` 的交集即「可见部分」，被裁比例 = 1 - 可见面积/box 面积。

## 具体改动点
- [1] config.py 新增裁切容忍阈值常量：`UI_PHOTO_CROP_TOLERANCE_FRAC = _env_float("UI_PHOTO_CROP_TOLERANCE_FRAC", 0.15)`
  （紧挨现有 `UI_PHOTO_QUOTA_THRESHOLD` 附近，加注释：换图 box 被布局裁掉超过此比例即判「冲突」，
  应放弃换图；默认 0.15，可用环境变量调；直觉是「脸/主体被切才算废，轻微出血可容忍」）。
- [2] core/layouts/base.py 新增模块级纯函数 `replace_box_crop_frac(layout, canvas_size, shot_size, box_px) -> float`：
  返回 box 被画布边界裁掉的比例 ∈ [0.0, 1.0]。实现：调 `layout.app_frame(canvas_size, shot_size)` 拿
  `(ax,ay,aw,ah)`；把 box 四点线性映射到画布坐标；求映射后矩形与 `(0,0,cw,ch)` 的交集面积；
  返回 `1 - clamp(交集面积,0,box面积)/box面积`。边界防御：`W<=0/H<=0/box 面积<=0` → 返回 0.0
  （无从判定，不误伤）；映射后矩形完全在画布外 → 返回 1.0。
- [3] core/layouts/base.py 新增模块级纯函数 `is_replace_box_cropped(layout, canvas_size, shot_size, box_px, tolerance=None) -> bool`：
  `tolerance` 缺省时读 `config.UI_PHOTO_CROP_TOLERANCE_FRAC`；返回 `replace_box_crop_frac(...) > tolerance`。
  这是上层唯一要调的判定入口（薄封装，便于 plan 120 直接 import 用）。
- [4] core/layouts/__init__.py 的 `__all__` 与顶部 import 导出这两个新函数（与 `frame_offset_for_width`
  等模块级函数同样从 base 转出），使 `from core.layouts import is_replace_box_cropped` 可用。
- [5] tests/test_layouts.py 新增用例（验收：`.venv/bin/python -m pytest tests/test_layouts.py`）：
  - 非溢出布局（`centered_top`）+ 居中小 box → `replace_box_crop_frac ≈ 0`、`is_replace_box_cropped` False。
  - 吸顶溢出布局（`centered_top_bleed`）+ box 落在截图下半（会随手机底部溢出被裁）→ crop_frac 显著 >0、
    超默认阈值 → True。
  - 顶部溢出布局（`top_overflow_tilt_left`，`phone_top_frac=-0.12`）+ box 落在截图上半 → 被裁顶 → True。
  - box 完全在可见区内 → False；`tolerance` 传入极大值（如 0.99）时即使有裁也 False（阈值可调验证）。
  - 退化输入：`shot_size=(0,0)` 或零面积 box → crop_frac 0.0、不抛异常。

## 验收标准
- `.venv/bin/python -m pytest tests/test_layouts.py` 全绿（含上述新增用例）。
- 无回归：`.venv/bin/python -m pytest tests/test_layouts.py tests/test_scheduler.py` 全绿
  （scheduler 依赖 layouts 的 list_layouts，确认导出改动不破坏其 import）。
- `.venv/bin/python -c "from core.layouts import is_replace_box_cropped, replace_box_crop_frac; print('ok')"`
  能正常导入打印 ok。

## 执行摘要
（由 Claude 在执行完成后回写，初始留空）
