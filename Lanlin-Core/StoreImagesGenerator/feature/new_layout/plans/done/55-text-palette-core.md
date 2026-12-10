---
id: 55-text-palette-core
title: 配色纯函数核（背景主色采样 + 配色数据模型 + 对比度兜底）
depends_on: []
max_retries: 3
---

## 背景 / 目标
每页 LLM 智能配色（首版仅文字）需要一块**与外部 IO 无关的纯函数地基**：背景图主色采样、
配色结果的数据结构、以及「不把可读性全押给 LLM」的对比度硬兜底。把这些纯逻辑单独成
`core/text_palette.py`，方便独立单测、被上层（plan 57 的 LLM 编排、plan 58 的渲染注入）复用。

关键事实（已调研确认）：
- 背景色在代码里**不可知**——背景是 Gemini 图像模型按英文 prompt 现画的整张图，真实颜色
  只在像素里。项目已有「采样像素取色 + 按亮度选明暗字」的成熟范式（`core/image_utils.py:369-377`
  状态栏底色），本 plan 复用同款手法做主色采样。
- 文字颜色最终通过 `dataclasses.replace` 覆盖 `TextStyle` 字段注入（plan 58），所以本 plan
  的配色数据模型字段口径要与 `TextStyle` 的颜色字段对齐：`main_fill_gradient`（上下两色或纯色）、
  `main_stroke_rgba`、`sub_color_rgb`、`sub_stroke_rgba` / `sub_stroke_frac`。

本 plan 不接任何 LLM、不碰 orchestrator，只产出可单测的纯函数与数据类。

## 具体改动点
- [1] 新增 `core/text_palette.py`，定义配色数据模型 `TextPalette`（`@dataclass(frozen=True)`）：
  字段对齐 `TextStyle` 颜色口径——
    * `main_fill`: `tuple` 上下两色 `((r,g,b),(r,g,b))`（纯色时上下同色），对应 `main_fill_gradient`；
    * `main_stroke_rgba`: `tuple` RGBA；
    * `sub_color_rgb`: `tuple` RGB；
    * `sub_stroke_rgba`: `tuple | None` RGBA（无副标题描边时 None）；
    * `sub_stroke_frac`: `float`（无描边 0.0）。
  附 `to_style_overrides() -> dict`：把自身投影成 `dataclasses.replace(TextStyle, **kwargs)` 能直接吃的
  字典（键为 `main_fill_gradient` / `main_stroke_rgba` / `sub_color_rgb` / `sub_stroke_rgba` /
  `sub_stroke_frac`），plan 58 注入时直接用。注意 `sub_stroke_rgba` 为 None 时连同 `sub_stroke_frac`
  一起省略，避免覆盖成「无意义描边」。（验收：`.venv/bin/python -m pytest tests/test_text_palette.py -k model`）
- [2] 在 `core/text_palette.py` 实现 `sample_bg_dominant(img_or_bytes) -> tuple[int,int,int]`：
  接受 PIL.Image 或 bytes，缩到 ~120px（复用项目已有降采样手法），取主导色（用直方图/缩放到 1px
  的平均色，简单稳定即可）。对全透明/异常输入要有兜底（返回一个中性色，不抛）。
  （验收：`.venv/bin/python -m pytest tests/test_text_palette.py -k sample`）
- [3] 在 `core/text_palette.py` 实现亮度/对比工具：`relative_luminance(rgb) -> float`（WCAG 相对亮度）
  与 `contrast_ratio(rgb1, rgb2) -> float`（WCAG 对比度 (L1+0.05)/(L2+0.05)）。纯算术，按 WCAG 公式。
  （验收：`.venv/bin/python -m pytest tests/test_text_palette.py -k contrast`）
- [4] 在 `core/text_palette.py` 实现 `enforce_contrast(palette: TextPalette, bg_rgb) -> TextPalette`：
  对 LLM 给的配色做可读性底线校验——
    * 主标题填充 vs 背景对比不足时，按需压暗/提亮填充或加重描边（描边色向暗推）以拉开层次；
    * 副标题填充 vs 背景对比不足时同理；
    * 校验用 [3] 的 `contrast_ratio`，阈值用一个模块常量（如主标题 ≥ 2.5、副标题 ≥ 3.0，可在实现时定标
      并写注释说明依据）。返回**新的** frozen `TextPalette`（不可变，用 `dataclasses.replace`）。
  这是「LLM 负责审美、代码负责可读性底线」的兜底闸门。
  （验收：`.venv/bin/python -m pytest tests/test_text_palette.py -k enforce`）
- [5] 新增 `tests/test_text_palette.py`：覆盖 [1]~[4]——
    * `TextPalette.to_style_overrides()` 在「有/无副标题描边」两种情况下产出正确字典（None 时省略 sub_stroke_*）；
    * `sample_bg_dominant` 对纯色图、渐变图、全透明图、bytes 输入分别返回合理主色且不抛；
    * `contrast_ratio` 对黑白返回 21（理论极值）、同色返回 1.0；
    * `enforce_contrast` 对「低对比配色」会推高对比、对「已达标配色」保持不变（幂等）。
  （验收：`.venv/bin/python -m pytest tests/test_text_palette.py`）

## 验收标准
- `.venv/bin/python -m pytest tests/test_text_palette.py` 全绿
- `core/text_palette.py` 不 import orchestrator / product_profile / 任何网络客户端（纯函数核，无外部 IO）
- `TextPalette.to_style_overrides()` 产出的键全部是 `TextStyle` 的合法字段名（可在测试里用
  `dataclasses.fields(TextStyle)` 断言）

## 执行摘要
已完整实现 plan 55 并通过全部验收。

## 执行摘要

按 plan 55「具体改动点」全部落地，产出每页 LLM 智能配色的**纯函数地基**，新增 **2 个文件**，不接 LLM、不碰 orchestrator。

**新增 `core/text_palette.py`**（只依赖 stdlib + PIL，零外部 IO）：
- **[1] `TextPalette`**（`@dataclass(frozen=True)`）：字段对齐 `TextStyle` 颜色口径——`main_fill`（上下两色元组）/ `main_stroke_rgba` / `sub_color_rgb` / `sub_stroke_rgba`（可 None）/ `sub_stroke_frac`。`to_style_overrides()` 投影成 `replace(TextStyle, **kw)` 直接可吃的字典，键为 `main_fill_gradient` / `main_stroke_rgba` / `sub_color_rgb` / `sub_stroke_rgba` / `sub_stroke_frac`；`sub_stroke_rgba` 为 None 时连同 `sub_stroke_frac` 一起省略，避免覆盖成「无意义描边」。
- **[2] `sample_bg_dominant(img_or_bytes)`**：接受 PIL.Image 或 bytes，降采样到 ~120px，按 **alpha 加权**求平均主色（透明像素不污染），全透明/异常/非法输入返回中性灰 `(128,128,128)`，绝不抛。
- **[3] `relative_luminance` / `contrast_ratio`**：严格按 WCAG 公式（sRGB 线性化 → 0.2126/0.7152/0.0722 加权；对比度 `(L1+0.05)/(L2+0.05)`）。黑白=21、同色=1.0。
- **[4] `enforce_contrast(palette, bg_rgb)`**：可读性底线闸门。主标题填充对比 < 2.5 时把上下两色朝黑/白中对比更高端推、并把描边推暗拉开层次；副标题对比 < 3.0 时同理推高。达标配色原样返回（幂等），返回新的 frozen 实例。

**新增 `tests/test_text_palette.py`**（16 用例）：覆盖 to_style_overrides 有/无副标题描边、键均为 TextStyle 合法字段且 replace 可吃；sample 对纯色/渐变/全透明/bytes/非法输入；contrast 黑白=21/同色=1/对称/亮度边界；enforce 推高低对比 + 幂等 + 返回新 frozen 实例。

**验收结果**
- `pytest tests/test_text_palette.py` → **16 passed**
-分步子集 `-k model/sample/contrast/enforce` → 各 3/6/4/3 passed
- 导入自检：`text_palette` 导入正常，字段列表正确；grep 确认无 orchestrator/product_profile/网络客户端 import（唯一命中是 docstring 行）
- `to_style_overrides()` 键经 `dataclasses.fields(TextStyle)` 断言全部合法
