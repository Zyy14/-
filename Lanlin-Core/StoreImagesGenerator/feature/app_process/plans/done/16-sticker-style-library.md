---
id: 16-sticker-style-library
title: 新增风格库 sticker_styles.json + sticker_gen 加载/解析/拼接 + base 模板挖槽
depends_on: []
max_retries: 3
---

## 背景 / 目标

当前 AI 贴纸只有一种写死的风格（光泽 3D），风格形容词硬编码在 `core/sticker_gen_prompt.json` 的 base 模板里，代码无任何「风格」概念。本 plan 打地基：把风格抽成一份外置风格库（单一事实源），并在 `core/sticker_gen.py` 提供加载 / 解析最终风格 id / 拼 prompt 的函数，base 模板挖出 `{style}` 槽位。本 plan 不碰 LLM 与 orchestrator，纯单测可独立验收。

风格片段直接复用 `scripts/test_sticker_styles.py` 中已真实出图验证过的 7 段（去掉 claymorphism）。

## 具体改动点

- [1] 新增 `core/sticker_styles.json`：顶层 `{"default": "glossy_3d", "styles": [...]}`，`styles` 为 7 个对象 `{id, label_cn, prompt_fragment}`。id 与片段照搬下表（片段取自 `scripts/test_sticker_styles.py` 的 `STYLE_LIBRARY`，**不含 claymorphism**）：
  - `glossy_3d` / 光泽3D / "a cute glossy 3D-rendered icon with soft studio reflections, smooth rim lighting, premium app-marketing sticker style, vibrant saturated colors"
  - `flat_vector` / 扁平矢量 / "a clean FLAT VECTOR icon, solid color fills, simple geometric shapes, minimal modern iOS-style flat design, NO gradients, NO 3D, NO shadows"
  - `sticker_outline` / 描边贴纸 / "a die-cut sticker with a thick white outline/border around it, bold flat colors, slight drop shadow inside the white border, playful cartoon sticker style"
  - `hand_drawn` / 手绘 / "a hand-drawn illustration with bold confident marker/crayon strokes, solid filled colors, visible sketchy outline, warm friendly storybook style"
  - `paper_cut` / 剪纸 / "a layered paper-cut craft illustration, flat matte paper textures stacked in layers with soft paper drop shadows between layers, clean cutout shapes"
  - `gradient_flat` / 渐变扁平 / "a modern flat icon filled with smooth soft color GRADIENTS (not 3D), clean crisp shapes, fresh airy duotone gradient style, NO studio reflections"
  - `pixel_art` / 像素 / "a retro PIXEL ART icon, crisp pixelated blocks, limited vibrant palette, 8-bit / 16-bit video game sprite style, sharp pixel edges"
- [2] 改 `core/sticker_gen_prompt.json`：把 base 模板首句 `A single, isolated, cute glossy 3D-rendered icon of {subject}.` 改成 `A single, isolated {subject}, drawn as {style}.`；其余绿底 chroma-key 抠图段（含「主体不含绿色」「razor-sharp edges」等）原样保留不动。
- [3] 在 `core/sticker_gen.py` 新增 `_DEFAULT_STYLE = "glossy_3d"`、`_STYLES_PATH`（指向 sticker_styles.json）与 `_FALLBACK_STYLES`（内置最小库，至少含 glossy_3d 片段，供文件读不到时兜底）。
- [4] 在 `core/sticker_gen.py` 新增 `load_style_library() -> dict`（lru_cache）：读 JSON 返回 `{id: {label_cn, prompt_fragment}}`；文件缺失/解析失败时记 warning 并回落 `_FALLBACK_STYLES`；保证返回值里一定含 `_DEFAULT_STYLE`。
- [5] 在 `core/sticker_gen.py` 新增 `valid_style_ids() -> list[str]`（返回库内全部 id）与 `style_default() -> str`（读库 default，非法/缺失回落 `_DEFAULT_STYLE`）。
- [6] 在 `core/sticker_gen.py` 新增 `resolve_sticker_style(ai_theme: dict | None = None, override: str | None = None) -> str`：优先级 override > `ai_theme["sticker_style"]` > 库 default；任何不在 `valid_style_ids()` 里的值都回落库 default。
- [7] 改 `core/sticker_gen.py` 的 `build_sticker_prompt`：签名改为 `build_sticker_prompt(subject, style_id=None)`，先 `resolve_sticker_style(override=style_id)` 归一，再把 base 模板里的 `{style}` 替换成该风格的 `prompt_fragment`、`{subject}` 替换成 `resolve_subject(subject)`；模板缺 `{style}` 槽位时不报错（replace 找不到原样跳过）。
- [8] 改 `core/sticker_gen.py` 的 `generate_sticker_bytes`：签名加 `style_id: str | None = None`，内部调 `build_sticker_prompt(subject, style_id)`；其余 Gemini 调用 / 抠图逻辑不变。日志里带上最终风格 id。
- [9] 新增 `tests/test_sticker_styles.py`（纯单测、不调 API）：覆盖 (a) `load_style_library()` 含 7 个 id 且有 default；(b) `valid_style_ids()` 与库文件一致；(c) `resolve_sticker_style` 优先级 override>ai_theme>default 且非法 id 全回落 default；(d) `build_sticker_prompt(subj, style_id)` 对每种风格都把片段填入、subject 出现、绿底抠图段保留，且非 glossy_3d 的风格结果里不含 "3D-rendered" 字样。（验收：`.venv/bin/python -m pytest tests/test_sticker_styles.py -q`）

## 验收标准
- `.venv/bin/python -m pytest tests/test_sticker_styles.py -q` 全绿
- `.venv/bin/python -c "from core.sticker_gen import load_style_library, valid_style_ids, resolve_sticker_style, build_sticker_prompt; print(valid_style_ids()); print(resolve_sticker_style(override='bogus')); print('3D-rendered' in build_sticker_prompt('a lizard','pixel_art'))"` 输出 7 个 id、`glossy_3d`、`False`
- `.venv/bin/python -c "import core.orchestrator, core.product_profile"` 无导入错误（确认未破坏现有调用方）

## 执行摘要
## 执行摘要

按 plan 16「具体改动点」全部落地，把贴纸风格抽成外置单一事实源，并在 `core/sticker_gen.py` 提供加载/归一/拼 prompt 的函数。改动/新增 **3 个文件**（不碰 LLM 与 orchestrator）：

**[1] 新增 `core/sticker_styles.json`**：`{"default": "glossy_3d", "styles": [...]}`，7 个 `{id, label_cn, prompt_fragment}`，片段照搬 `scripts/test_sticker_styles.py` 的 `STYLE_LIBRARY`（去 claymorphism）。

**[2] 改 `core/sticker_gen_prompt.json`**：base 首句改为 `A single, isolated {subject}, drawn as {style}.`，绿底 chroma-key 抠图段原样保留。

**[3-8] 改 `core/sticker_gen.py`**：新增 `_STYLES_PATH`/`_DEFAULT_STYLE`/`_FALLBACK_STYLES`；`load_style_library()`（lru_cache，三层兜底且保证含默认风格）、`valid_style_ids()`、`style_default()`、`resolve_sticker_style(ai_theme, override)`（优先级 override > ai_theme > 库 default，非法全回落）；`build_sticker_prompt(subject, style_id=None)` 填 `{style}`+`{subject}` 缺槽位不报错；`generate_sticker_bytes(..., style_id=None)` 内部归一并在日志带风格 id。

**[9] 新增 `tests/test_sticker_styles.py`**（17 用例，纯单测）。

**验收结果**
- `pytest tests/test_sticker_styles.py -q`：**17 passed**
- 一行核对命令输出：7 个 id、`glossy_3d`、`False`
- `import core.orchestrator, core.product_profile` 无导入错误

执行摘要已回写进 `plans/16-sticker-style-library.md`。
