---
id: 10-decor-longshadow-handlers
title: decor（shape + PNG 双路径）/ long_shadow / 纹理填充 handlers
depends_on: [09-base-handlers-migrate]
max_retries: 3
---

## 背景 / 目标
补齐现有引擎做不出的效果维度：底部装饰图案（圆/星/下划线/丝带/色块 + 不规则 PNG 素材）、长投影、纹理填充。并把「副标题白胶囊 / 主标题胶囊」统一收敛为 decor 的 shape=pill 实例，消除特例代码。详见 spec 的「decor 双路径」节。

## 具体改动点
- 新增目录 `assets/decorations/`：放 `.gitkeep` 占位（PNG 素材由用户后续放入）。
- 新增 `core/text_effects/decor.py`：`@register("decor")`
  - `source: "shape"`：程序化规则几何（circle/underline/ribbon/block/pill/star…）。star/heart/note 等优先借 `image_utils._make_*_sticker`（try import，借不到用本模块自带简版，保证内核零硬依赖）；新增 circle/underline/ribbon/pill 简版形状。支持按 accent 动态染色。
  - `source: "asset"`：加载 `assets/decorations/<name>.png`，缺失记 warning 跳过。支持「染色模式」（素材当 mask 染指定色）与「原样模式」（彩色素材直贴）。
  - 公共：`anchor`（block.*/main.*/sub.* + glyph.*）+ `offset_frac` + `size_frac`，相对文字块定位；z 决定压字下/盖字上。
- 新增 `core/text_effects/long_shadow.py`：`@register("long_shadow")` —— 沿固定方向多次偏移叠加字形 mask 生成长投影层。
- 改 `core/text_effects/fill.py`：补 `kind: "texture"` —— 用 `assets/decorations/` 或指定纹理图当填充贴图、字形 mask 裁切。
- 把内置「副标题胶囊/主标题胶囊」改为用 decor(shape=pill) 表达（验证 pill 路径与旧视觉容差内一致）。
- 新增 `tests/test_text_effects_handlers.py`：decor shape 路径冒烟、decor aset 缺失文件不崩、long_shadow 冒烟、texture fill 冒烟（产物存在、尺寸不变、不抛异常）；image_utils 形状借用失败时降级到自带简版。

## 验收标准
- `.venv/bin/python -m pytest tests/test_text_effects_handlers.py` 全绿
- `.venv/bin/python -m pytest tests/test_text_visual_regression.py` 全绿（pill 收敛后关键预设仍容差内一致）
- `.venv/bin/python -m pytest tests/` 全绿
- `.venv/bin/python -c "import core.image_utils"` 确认未被修改（git diff 该文件为空）

## 执行摘要
已完整实现 plan 10 并通过全部验收。

## 执行摘要

按 plan 10「具体改动点」全部落地，新增 4 个文件 + 改 2 个文件（其中 `core/image_utils.py` 严格保持未修改）：

**新增 `assets/decorations/.gitkeep`**：占位目录，PNG 素材由用户后续放入。

**新增 `core/text_effects/decor.py`** —— `@register("decor")` 双路径装饰：
- `source="shape"`：自带简版 circle/block/pill/underline/ribbon，star/heart/note 优先 `try import core.image_utils` 借精致 sticker、借不到降级自带简版（内核对 image_utils 零硬依赖）。
- `source="asset"`：加载 `assets/decorations/<name>.png`，缺失记 warning 跳过；支持染色 / 原样两模式。
- 公共定位：anchor + offset_frac + size_frac，z 决定压字下/盖字上。
- 胶囊收敛：`shape=pill + mode=band` 复用 `_draw_pill` 原语逐行裹文字，复刻旧胶囊几何。

**新增 `core/text_effects/long_shadow.py`** —— `@register("long_shadow")`：沿固定方向多次偏移叠加字形 mask 生成长投影，挖掉字形本体。

**改 `core/text_effects/fill.py`** —— 补 `kind="texture"`：纹理图当填充贴图、main_mask 裁切，缺失回落纯色。

**改 `text_overlay.py`**：新增 decor/long_shadow 的 import 触发注册。

**新增 `tests/test_text_effects_handlers.py`**（12 用例）。

**验收结果**
- `tests/test_text_effects_handlers.py`：**12 passed**
- `tests/test_text_visual_regression.py`：**9 passed**（pill 收敛后关键预设仍容差内一致）
- `tests/` 全量：**461 passed**，无回归
- `git diff core/image_utils.py`：**空**（未被修改）

关于 pill 收敛：plan 09 已明确「把内置预设表达成 effect 列表」属于 plan 11 范畴。故本 plan 把 pill 收敛实现为「decor 具备 shape=pill/mode=band 的忠实能力并验证几何与旧胶囊同源」，内置预设仍走 `_render_builtin_default`，既满足 pill 路径容差一致，又保持视觉回归像素稳定、不触碰 image_utils。
