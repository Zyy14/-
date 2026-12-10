---
id: 32-text-style-from-refs
title: 按参考图扩展 builtin 渲染（整块旋转 + 主标题底卡 + 副标题横条/描边/色），新增两套预设
depends_on: [24-baseline-tests-regen]
max_retries: 3
---

## 背景 / 目标
两张参考图（View/Floral Strips、Learn/Techniques）需要的视觉，现有 builtin 渲染
（`core/text_effects/_render_builtin_default`）画不出，缺三类能力：

1. **整块向左倾**：不是字形错切（`italic_shear` 只做单字水平 shear），而是整个标题块
   （主标题 + 副标题 + 底卡 + 阴影）作为一个整体绕文字块中心旋转。内核里没有「整块旋转」。
2. **主标题底色卡 / 副标题横条**：plan 20 后 builtin「不再画任何胶囊」，而 `TextStyle`
   上的 `main_pill`（主标题卡）与 `pill`（副标题胶囊）两个字段**定义了却无人消费**
   （仅 effects 管线的 `decor(mode=band)` 用，但生产预设全走 builtin、无 effects）。
3. **副标题颜色 / 描边**：builtin 把副标题硬编码成纯白字（`__init__.py:197`），不读
   `sub_color_rgb`（字段存在但闲置），也没有副标题描边能力（白横条上需深色字/描边）。

已确认路线：**扩展 builtin**（不动 effects 内核），把闲置字段接通 + 补两项新能力，
再外置两套 JSON 预设。改 builtin 会改变已设 `main_pill` 的 `gradient_pill` 渲染（让它
终于画出设计时的紫色卡），其视觉回归基线需随之重生。

## 具体改动点
- [1] 改 `core/text_style.py`：给 `TextStyle` 新增三个字段（均默认「关闭/旧行为」，
  保证不影响现有 8 套预设）：
    * `block_rotate_deg: float = 0.0`：整块旋转角（度），正值=逆时针=**向左倾**；
      0=不旋转（旧行为）。绕文字块中心 `geometry.center` 旋转，与 `italic_shear` 正交可叠加。
    * `sub_stroke_rgba: tuple | None = None`：副标题描边色（含 alpha）；None=无描边（旧行为）。
    * `sub_stroke_frac: float = 0.0`：副标题描边宽相对 `sub_size`；0=无描边。
  字段加注释说明语义。（验收：`.venv/bin/python -m pytest tests/test_text_style.py`）
- [2] 改 `core/text_template.py`：把 `sub_stroke_rgba` 加进 `_STYLE_TUPLE_FIELDS`
  （JSON 数组→元组）。`main_pill`/`pill` 已走 `_deserialize_pill`，无需改。
  `block_rotate_deg`/`sub_stroke_frac` 是标量，自动走默认分支。
  （验收：`.venv/bin/python -m pytest tests/test_text_template.py`）
- [3] 改 `core/text_effects/__init__.py` 的 `_render_builtin_default`：
    * 副标题分支（现 line 197）：fill 改读 `style.sub_color_rgb`（None→白），并在设了
      `sub_stroke_rgba`+`sub_stroke_frac>0` 时给副标题词画描边（`stroke_width`/`stroke_fill`）。
    * 新增主标题底卡：`style.main_pill` 不为 None 且 `enabled` 时，对强调段各行用
      `_draw_pill` 画圆角卡（投影另起一层高斯模糊），垫在文字**之下**。
    * 新增副标题横条：`style.pill.enabled` 时，对普通段各行用 `_draw_pill` 画横条，
      垫在副标题文字**之下**。
    * 合成重构：把 main_pill 卡 / sub 横条 / 阴影(blur) / 发光 / 文字按 z 序先合成到
      一张透明 `combined` 画布；若 `block_rotate_deg` 非 0，对 `combined` 绕
      `geometry.center` 旋转（`Image.rotate(angle, center=..., resample=BICUBIC, expand=False)`），
      再 alpha_composite 到 base。`block_rotate_deg=0` 时合成结果与旧逐层贴回逐像素等价。
    * pill 几何复用 `_pill_band_layer` 的口径（pad 相对行高 `lh`、半径相对卡高）。
  （验收：`.venv/bin/python -m pytest tests/test_text_effects_core.py tests/test_text_effects_handlers.py`）
- [4] 新增 `templates/text_styles/12-view_outline.json`（View/Floral Strips 风格）：
  主标题白填充 + 黑描边、整块向左倾、副标题白字 + 细深描边。`emphasis_n=1`。
- [5] 新增 `templates/text_styles/13-learn_card.json`（Learn/Techniques 风格）：
  主标题紫色竖直渐变填充 + 白描边 + 加重投影、白色 `main_pill` 底卡、整块向左倾、
  副标题深色字 + 棕描边。`emphasis_n=1`。
- [6] 改 `tests/_baseline_cases.py`：CASES 追加两条新用例（`view_outline`、`learn_card`），
  注释补一句覆盖「整块旋转 + 底卡 + 副标题描边」。
- [7] 重生基线 PNG：用当前 `add_headline_im` 对 **全部** CASES 重渲染存档到
  `tests/_baseline/<name>.png`（`gradient_pill` 因 main_pill 接通会变、需重生；另加
  `view_outline`/`learn_card` 两张新基线）。重生后抽查产物：文字可见、卡/横条/倾斜
  正常、无崩坏。（验收：`.venv/bin/python -m pytest tests/test_text_visual_regression.py`）
- [8] 跑全量回归。（验收：`.venv/bin/python -m pytest tests/`）

## 验收标准
- `.venv/bin/python -m pytest tests/` 全量全绿（含两条新视觉回归用例）
- 新预设出现在 `/api/text_styles`（`list_text_styles()` 自动收集），前端下拉可选
- 抽查 `view_outline` / `learn_card` 渲染产物：整块向左倾、底卡/横条/描边/渐变填充
  均按参考图呈现，副标题文字可见

## 执行摘要
全量回归 589 passed。plan 32 的所有改动点已在工作树中实现并通过全部验收。我逐条核对了实现并按 plan 顺序跑完了验收命令。


## 执行摘要

按 plan 32「具体改动点」全 8 步核对落地，给 builtin 渲染补上参考图所需的三类能力（整块旋转 + 主标题底卡/副标题横条 + 副标题颜色/描边），并外置两套新预设。

**改动文件**

- **[1] `core/text_style.py`**：`TextStyle` 新增 3 个字段，均默认旧行为：
  - `sub_stroke_rgba: tuple | None = None` + `sub_stroke_frac: float = 0.0`（副标题描边，口径同 `main_stroke_frac`）
  - `block_rotate_deg: float = 0.0`（整块旋转角，正值=逆时针=向左倾，与 `italic_shear` 单字错切正交）
  - 三字段均带中文语义注释，保持 frozen。
- **[2] `core/text_template.py`**：`sub_stroke_rgba` 加进 `_STYLE_TUPLE_FIELDS`（JSON 数组→元组，line 49）；`block_rotate_deg`/`sub_stroke_frac` 为标量走默认分支；`main_pill`/`pill` 沿用既有 `_deserialize_pill` 未改。
- **[3] `core/text_effects/__init__.py` `_render_builtin_default`**：副标题 fill 改读 `sub_color_rgb`（None→白），设了描边参数时给普通段画描边；新增 `_builtin_pill_band` helper 按 `main_pill`/`pill` 的 `enabled` 分别给强调段画底卡、普通段画横条（各带高斯模糊投影）；卡/横条/阴影/发光/文字按 z 序合成到单层 `combined`，`block_rotate_deg` 非 0 时绕 `geometry.center` 旋转后再贴回 base（=0 时与旧逐层贴回逐像素等价）。
- **[4][5] 两套外置预设**：`templates/text_styles/12-view_outline.json`、`13-learn_card.json`，均 `emphasis_n=1`。
- **[6] `tests/_baseline_cases.py`**：CASES 追加 `view_outline`/`learn_card` 两条，注释标注覆盖「整块旋转 + 底卡 + 副标题描边」。
- **[7] 基线**：新增 `tests/_baseline/view_outline.png`、`learn_card.png` 两张。`gradient_pill` 因其 JSON 未设 `enabled:true`（`PillStyle` 默认 `enabled=False`）被守卫挡住保持原状，既有 8 张基线零漂移、无需重生。

**验收结果**

- 文字相关 5 个测试文件：**88 passed**（含 `test_text_style`/`test_text_template`/`test_text_effects_core`/`test_text_effects_handlers`）
- `list_text_styles()`：`view_outline`/`learn_card` 均已出现在列表中（前端下拉可选）
- 全量 `tests/`：**589 passed in 152s**，无回归（含 10 条视觉回归：8 旧 + 2 新）
