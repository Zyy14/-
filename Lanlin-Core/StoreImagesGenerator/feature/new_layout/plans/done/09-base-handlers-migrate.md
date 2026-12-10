---
id: 09-base-handlers-migrate
title: 基础 effect handlers（fill/stroke/glow）+ add_headline_im 全迁移到 pipeline
depends_on: [08-text-effects-core]
max_retries: 3
---

## 背景 / 目标
实现最基础的三个 effect handler，并把 `text_overlay.add_headline_im` 的渲染内核从硬编码图层重写为走 effect pipeline，**保持函数签名不变**。完成后默认产物视觉与现在一致（视觉基线 + 容差守护）。详见 spec 的「core/text_effects 内核」「测试」节。

## 具体改动点
- 新增 `core/text_effects/fill.py`：`@register("fill")` —— 纯色 / 竖直渐变（复用现 `_vertical_gradient` 思路）/ 纹理填充占位（纹理留到 plan 10，本 plan 先纯色+渐变）。用字形主体 mask 裁切。
- 新增 `core/text_effects/stroke.py`：`@register("stroke")` —— 字形描边，width_frac 相对字号，颜色支持语义值。
- 新增 `core/text_effects/glow.py`：`@register("glow")` —— 字形+描边 mask 染发光色、按 alpha 缩放后高斯模糊成光晕。
- 改 `text_overlay.py`：`add_headline_im` 内核改为调 `core.text_effects.render_text_layer`；删除旧的硬编码图层合成（gradient_on/glow_on/shadow 分支等）。`add_headline` / `add_headline_im` 签名与返回不变。文字阴影作为内置默认效果保留（对齐旧 shadow_offsets/shadow_alpha 行为）。
- 改 `core/text_style.py`：把当前内置「默认风格」用到的效果（霓虹首单词 = fill 纯色 accent + stroke 白 + 文字阴影）表达为内核可消费的形式，确保不传自定义 effects 时产出 = 旧 neon_pill 视觉。
- 新增 `tests/_baseline/` + `tests/test_text_visual_regression.py`：迁移前用 git 当前版本对关键预设（至少 neon_pill / plain_white / big_first）生成基线图存档（脚本或 fixture 内生成），新管线产物与基线做容差比对（尺寸一致 + 像素差异均值 < 阈值，如 < 2/255）。
- 调整/替换 `tests/test_text_style.py` 中旧的逐字节 `*_zero_drift` 断言为容差回归（保留默认值快照类断言）。

## 验收标准
- `.venv/bin/python -m pytest tests/test_text_visual_regression.py` 全绿（关键预设与基线容差内一致）
- `.venv/bin/python -m pytest tests/test_text_style.py tests/test_layouts.py tests/test_text_effects_core.py tests/test_fonts.py` 全绿
- `.venv/bin/python -m pytest tests/` 全绿（全量回归不破其它模块）
- 旧硬编码合成分支已从 `text_overlay.py` 删除（grep 确认 `gradient_on`/`glow_on` 等不再出现）

## 执行摘要

> 状态：**核心迁移已完成并通过全部验收测试**（手动在会话中执行，绕过此前流水线连续 ECONNRESET 网络中断）。剩 1 个收尾项（zero_drift 断言改容差形式）未做，详见末尾「剩余待办」。

### 已完成改动

**新增 3 个 effect handler**（均 `@register` 到内核注册表）：
- `core/text_effects/fill.py` — `@register("fill")`：`kind="solid"` 纯色 / `kind="gradient"` 竖直渐变（按字形 bbox 高展开），用 `geometry.main_mask` 裁切。纹理填充按 plan 留到 10。
- `core/text_effects/stroke.py` — `@register("stroke")`：逐主标题词用 `fill=(0,0,0,0)+stroke_width/stroke_fill` 画描边环，`width_frac` 相对字号，颜色经 `Palette` 解析、支持第 4 位 alpha。
- `core/text_effects/glow.py` — `@register("glow")`：字形+描边实心 mask 染发光色、按 alpha 缩放、高斯模糊成光晕，默认 `z=Z_GLOW`。

**`core/text_effects/base.py`**：
- `Geometry` 新增 `word_draws`（每词精确绘制落点 word/font/x/y/size/is_main/line_height），供 handler 与内置默认渲染用「与旧代码完全相同的 PIL 调用」逐词重绘，锁住像素。
- `lines` 补 `y_top`(float)/`lh`(int)，给 pill 框精确浮点坐标。
- 从 `text_overlay.py` 搬入并复刻：`_vertical_gradient`、`_shear_layer`、`_draw_pill`（逐像素一致）。

**`core/text_effects/__init__.py`**：
- `render_text_layer` 改为分派：`style.effects` 为空 → 走新增的 `_render_builtin_default()`（**逐像素复刻**旧 `add_headline_im` 合成：胶囊投影+本体 → 文字阴影 → 外发光 → 文字(描边环+渐变填充 / 或单次合并调用) → 副标题文字 → italic_shear，胶囊保持直立）；非空 → 走 handler 管线。
- **关键保真发现**：默认非渐变路径必须用旧代码的**单次** `td.text(fill=accent, stroke_width, stroke_fill)` 合并调用——实测拆成独立 stroke 层 + fill 层再 alpha_composite 会产生 ~0.56 均值像素差（描边内边缘 AA 过渡不同）。故内置默认渲染保留单次合并调用；fill/stroke 独立 handler 仅服务未来 JSON 模板显式 effects（plan 11 接入），其容差由视觉回归阈值守护。

**`text_overlay.py`**（已从 415 行瘦身到 96 行）：
- `add_headline_im` 改为「一进一出」薄壳，转发 `render_text_layer`，签名与返回不变。
- 旧硬编码合成全部删除（grep 确认无 `gradient_on`/`glow_on`/`_draw_pill`/`shadow_layer` 等残留）。
- 删除内部 helper `_shear_layer`/`_vertical_gradient`/`_draw_pill`/`_wrap_words`（已在 base.py 重实现）。
- **保留** `_font_path`/`_load_font`：`core/image_utils.py:495` 仍 `from text_overlay import _load_font`（状态栏 "9:41" 时间字体，与标题无关），不可删。
- import 清理为 `Image, ImageFont` + `render_text_layer` + 导入 fill/stroke/glow 模块触发注册。

> 注：`core/text_style.py` 本 plan **未改动**。内置预设的 `effects` 仍为空 `()`，靠 `_render_builtin_default` 复刻旧视觉即满足「不传 effects = 旧 neon_pill 视觉」，无需把默认风格表达为 effect 列表（那属于 plan 11 模板外置范畴）。

### 验收结果（全部通过 ✅）
- `tests/test_text_visual_regression.py`：**9 passed**（9 个预设与基线像素均值差 < 2/255）
- `tests/test_text_effects_core.py tests/test_layouts.py tests/test_fonts.py`：**55 passed**
- `tests/test_text_style.py`：**26 passed**（含旧逐字节 `*_zero_drift` 断言，迁移做到逐字节零漂移故依然全过）
- `tests/`（全量）：**449 passed in 160s**，无回归
- grep 确认 `text_overlay.py` 旧硬编码分支（`gradient_on`/`glow_on` 等）已清零

### 剩余待办（下个窗口接续）
1. **plan 第 18 行**：把 `tests/test_text_style.py` 中 6 处逐字节 `*_zero_drift` 断言（`Image.open(a).tobytes() == Image.open(b).tobytes()`，约在 161/214/233/253/293 行附近，及 italic_shear_zero 177 行）改为**容差回归**（仿 `test_text_visual_regression` 的 `_mean_abs_diff < 阈值`），保留默认值快照类断言。当前它们仍是逐字节且全过，功能无碍，但 plan 要求改容差形式以给未来 effects 路径的亚像素 AA 差异留余量。
2. 改完跑 `tests/test_text_style.py` 与全量 `tests/` 复验全绿。
3. 把 `plans/.state.json` 中 `09-base-handlers-migrate` 状态从 `failed` 改为 `done`（user 已确认代码完成后代为标记）。

### 关键文件落点（便于下个窗口定位）
- handler：`core/text_effects/{fill,stroke,glow}.py`
- 内核分派 + 内置默认渲染：`core/text_effects/__init__.py`（`render_text_layer` / `_render_builtin_default`）
- 几何 + word_draws + 复刻 helper：`core/text_effects/base.py`
- 薄壳：`text_overlay.py`（`add_headline` / `add_headline_im`）
- 基线图：`tests/_baseline/*.png`（9 张，由迁移前旧代码生成，已验证与旧代码一致）
- 用例数据：`tests/_baseline_cases.py`（CASES 9 项）

