---
name: store-image-style
description: 调整上架图（App Store 截图大图）的版式与文字样式——布局摆位、标题字号/描边/阴影、副标题白胶囊、强调色与色系。当用户要改上架图长相（版式、文字、颜色、字号、胶囊）时使用。
---

# 上架图版式与文字样式

本项目用 PIL 分层合成上架大图：背景（AI 生成或本地上传）→ 手机 mockup → 贴纸/模特 → 标题文案。
版式由三个**互相正交的命名预设维度**组合而成，用户只选名字、不调数值：

- **布局** `core/layouts/spec.py`：管「手机/文案放哪」——手机摆位、倾斜、文案带坐标、标题上下、有无副标题、背景提示。
- **文字样式** `core/text_style.py`：管「文字长啥样」——字号、描边、阴影、行距、侧边距、副标题白胶囊。
- **模特** `core/model_spec.py`：管「模特摆哪、多大」——位置左/中/右 + 大小（每页可选）。

改完**必跑** `.venv/bin/python -m pytest tests/ -q`，golden 漂移即回归。

## 文字样式：core/text_style.py

两个 frozen dataclass，`DEFAULT_TEXT_STYLE = TextStyle()` 是默认风格。`add_headline(style=None)`
默认用它，所以改默认值 = 改全局产出风格。字段都是**相对系数**（按画布宽 W 或字号换算成像素）。

`TextStyle` 关键字段：
- `main_size_frac` (0.115) / `sub_size_frac` (0.052)：首单词大字 / 副标题字号相对 W。改大改小标题就在这。
- `min_main` (36) / `min_sub` (18)：字号下限，小画布兜底。
- `main_stroke_frac` (0.03) / `main_stroke_rgba`：首单词白描边宽（相对 main_size）与颜色。
- `shadow_offsets` / `shadow_alpha` (160) / `shadow_blur` (5)：文字投影的偏移点阵、黑色透明度、高斯模糊半径。
- `line_gap_frac` (0.25) / `side_margin_frac` (0.12)：行距（相对 sub_size）/ 文本可用宽 = W*(1-0.12)。
- `font_candidates`：圆体字体路径候选，按序取第一个存在的。
- `pill`：副标题白胶囊（`PillStyle`）。

`PillStyle` 关键字段：
- `enabled` (True)：关掉 → 副标题回退「纯白字 + 阴影」（接近历史风格）。
- `fill_rgba` ((255,255,255,235))：胶囊填充色与透明度。
- `radius_frac` (0.5)：圆角半径相对胶囊高度，0.5 = 全圆角。
- `pad_x_frac` (0.55) / `pad_y_frac` (0.34)：胶囊内边距相对 sub_size。
- `shadow_blur` (12) / `shadow_alpha` (70)：胶囊投影。

`readable_on_white(rgb)`：把高亮强调色等比压暗到白底可读的深色（保持色相，亮度压到 ≤120）。
副标题文字颜色由它从每页 `accent_rgb` **自动派生**，零配置、跟随主题。

### 命名预设（用户可选）

`core/text_style.py` 维护 `_PRESETS` 注册表（id → (中文label, TextStyle)），前端下拉从
`list_text_styles()` 取，`get_text_style(id)` 按 id 取（未知/缺省回退默认 `neon_pill`）。

**全集一律以代码注册表为准**，别凭记忆列——代码新增了预设,文档不跟着更新就会漏:
```bash
.venv/bin/python -c "from core import text_style; [print(s['id']) for s in text_style.list_text_styles()]"
```

举例几个常用预设(非全集):
- `neon_pill`（默认霓虹胶囊）= `TextStyle()`，即 `DEFAULT_TEXT_STYLE`。
- `plain_white`（无胶囊纯白）= `pill.enabled=False`。
- `big_first`（超大首单词）= 放大 `main_size_frac` + 加粗描边。
- `bold_outline`（粗描边霓虹）= 放大首单词 + 加粗白描边（对齐 Timio/Framx 轮廓感）。
- `soft_glow`（柔光弱描边）= 弱描边 + 更柔弥散发光（对齐 Tavor/Pivli 梦幻霓虹）。
- `dark_sub`（固定深色副标）= `sub_color_rgb` 固定近黑、不跟随主题（对齐 Medra/Actio）。

> 参考里有几种观感（彩色胶囊托大首字、斜体副标、强制黑/白首字、无标题）超出当前
> `TextStyle`/`PillStyle` 可调范围，只靠预设无法忠实复现，需改引擎，故未收为预设。

**加预设只改一处**：在 `_PRESETS` dict 里加一行 `"id": ("中文label", TextStyle(...))`。
前端 `/api/text_styles` 自动带出，无需改前端 / 后端透传（已沿 layout 链路打通）。

`sub_color_rgb`（TextStyle 字段，默认 None）：副标题文字色。None = 按 `accent_rgb` 经
`readable_on_white` 自动派生（跟随主题）；填 tuple(RGB) = 该预设固定覆盖、不跟随主题。

常见改动：
- **改标题大小**：调 `main_size_frac` / `sub_size_frac`。
- **改描边粗细/颜色**：调 `main_stroke_frac` / `main_stroke_rgba`。
- **关胶囊**：`TextStyle(pill=PillStyle(enabled=False))`，或改 `DEFAULT_TEXT_STYLE`。
- **改胶囊圆角/留白/底色**：调 `PillStyle` 对应字段。
- **临时换风格不动全局**：构造一个 `TextStyle(...)` 传给 `add_headline(style=...)`，别改 `DEFAULT_TEXT_STYLE`。

## 布局：core/layouts/（参数化预设）

布局已参数化为「`LayoutSpec`（frozen dataclass）+ 命名预设字典 + 单个 `ConfigurableLayout` 实现类」，
与 `text_style.py` 的 `_PRESETS` 对称——**加新布局 = 字典加一行数据，不写新类、不写新文件**。
原 `centered_top.py` / `phone_bottom.py` 两个类文件已删除，迁成 `core/layouts/spec.py` 的两行
`LayoutSpec` 数据，等价由 `tests/test_layouts.py` 的 golden 像素级守护。

`core/layouts/spec.py` 的 `_LAYOUT_PRESETS`（第一项为默认）。**全集以代码为准**，别背清单：
```bash
.venv/bin/python -c "from core import layouts; [print(l['id'], l['label']) for l in layouts.list_layouts()]"
```
举例（非全集）：`centered_top`（默认，手机吸顶居中、文案在上、有副标题，golden 守护其几何像素级不变）、
`phone_bottom`（手机吸底、文案占上方）、`centered_top_nosub`（同骨架但 `subtitle_default=False`）。

`LayoutSpec` 字段：`phone_anchor`(top/bottom) / `phone_top_frac` / `phone_height_frac` /
`tilt_angles`(按页轮换的倾斜角元组，`(0.0,)`=正放) / `headline_anchor`(top/bottom) /
`headline_basis`(estimated 复刻历史估算宽怪癖 / real 用真实 frame) / `headline_top_frac` /
`subtitle_default` / `background_hint`。

加新布局：在 `_LAYOUT_PRESETS` 加一行 `"id": ("中文label", LayoutSpec(...))`。
`registry.py` 的 `LAYOUTS` 从该字典动态生成 `ConfigurableLayout` 实例，前端下拉由
`list_layouts()` 自动带出，无需改 registry / 前端。

几何常量在 `config.py`（`PHONE_TOP_FRAC` / `PHONE_HEIGHT_FRAC` / `APP_WIDTH_FRAC` /
`SCREEN_BOTTOM_MARGIN_FRAC` / `BEZEL_WIDTH_FRAC` / `METAL_WIDTH_FRAC` 等）。改这些影响所有继承
`BaseSingleColumn` 的布局，会撞 layout golden——确认是有意改动再改 golden。

## 模特：core/model_spec.py（独立维度，每页可选）

模特是**独立于布局**的命名维度（避免组合爆炸），结构同 `text_style` / `layouts`：frozen
`ModelSpec` + `_MODEL_PRESETS` 字典 + `get_model_spec` / `list_model_specs`。
字段：`side`(left/center/right) / `scale`(相对历史基准倍率，1.0=历史) / `overflow_frac`(向边缘溢出比例)。
默认 `right_large`(side=right, scale=1.0, overflow=0.35) = 历史右下角行为，像素级不变。

加模特预设：在 `_MODEL_PRESETS` 加一行 `"id": ("中文label", ModelSpec(side=..., scale=...))`。
前端走 `/api/model_specs` 自动带出。**整页不要模特**用逐页 `corner_model: off`（显隐不在 ModelSpec 内）。

## 副标题控制

- 「只要大标题、不要副标题」：逐页 `subtitle: off`，或选 `subtitle_default=False` 的布局预设（如 `centered_top_nosub`）。
- 「整页完全无标题」：逐页 `headline: off`。
- `add_headline(show_subtitle=False)` 时清空 `rest_words`，只画首词大标题。默认 `True` 向后兼容。

## 强调色与色系：core/prompt_builder.py

- `PALETTE_ACCENTS`：各色系的标题首单词强调色（RGB），按页索引取色。
- `COLOR_FAMILY_IDS`：色系 id 元组，与 `PALETTE_ACCENTS` 一一对应。全集以代码为准
  （`.venv/bin/python -c "from core.prompt_builder import COLOR_FAMILY_IDS; print(COLOR_FAMILY_IDS)"`）。
- 副标题胶囊文字色不在这里配——由 `readable_on_white(accent)` 从同一 `accent_rgb` 自动派生。

## 调用链

`core/orchestrator.py` 的 `generate_single` 接 `text_style_id` → `get_text_style()` 得 `TextStyle`
→ 以 `style=` 传给 `text_overlay.add_headline`。前端选预设经 `/api/generate` 的 `text_style` 字段，
沿 `app.py` 的 generate/retry/batch 三链路透传（与 `layout` / `color_family` 同模式）。
不传 / 未知 id 回退默认预设 `neon_pill`，产出像素级不变。改默认全局风格仍可直接改 `_PRESETS["neon_pill"]`。

`model_spec_id`（`/api/generate` 的 `model_spec` 字段）与 `show_subtitle` 同沿三链路透传：
`generate_single` 解 `apply_page_override` 的 6 元组拿 `show_subtitle` / `model_override`，
经 `get_model_spec()` 取 `ModelSpec` 喂 `_finalize_composite` → `_paste_corner_model`，
把 `show_subtitle` 喂 `add_headline`。逐页 `model_spec` override 优先于面板级 `model_spec_id`。

## 安全栏

- 改完必跑 `.venv/bin/python -m pytest tests/ -q`（仓库根目录、显式 `tests/`——裸 `pytest` 会因 `scratch/` collection error）。布局/模特/副标题改动至少守住 `tests/test_layouts.py` / `tests/test_model_spec.py` / `tests/test_overrides.py` 全绿。
- layout golden 只守护**几何**（手机框/贴纸/模特/文案带坐标），不覆盖文字渲染——纯视觉改动不该撞它；
  若撞了，说明动到了几何，确认是否有意。
- 产物对照 `StoreImages/`（如 StoreImages03、04）参考图核对版式与配色。
