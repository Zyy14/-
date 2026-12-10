---
id: 142-ai-headline-title-gen-module
title: 新建 AI 艺术字标题生成模块 core/title_gen.py（照抄 sticker_gen 骨架）
depends_on: []
max_retries: 3
---

## 背景 / 目标

新增一条 AI 艺术字标题通路：把标题文案交给图像模型，按参考图风格画出一整块带效果的
艺术字（主标题 + 副标题一起），绿底抠图后作为透明图层。本 plan 只做**生成通路本身**
（可独立单测、不碰 orchestrator），照抄 `core/sticker_gen.py` 骨架 + 复用现有配色/抠图能力。

设计见 `docs/superpowers/specs/2026-07-24-ai-artword-headline-design.md` 第二/三节。

## 具体改动点

- [1] 新建 `core/title_gen_prompt.json`：`{"base": "...", }` prompt 模板，含槽位
  `{title}` / `{sub}` / `{main_color}` / `{stroke}` / `{sub_color}` / `{shadow}` / `{style}`。
  base 文案要求：绿底（chroma green，纯 #00FF00 类）画一整块艺术字，主标题用 `{title}`、
  副标题用 `{sub}`，主色 `{main_color}`、描边 `{stroke}`、辅色 `{sub_color}`、阴影 `{shadow}`、
  风格 `{style}`；明确要求纯绿底、无背景装饰、文字清晰可读、英文。照抄 `sticker_gen_prompt.json` 的写法。
- [2] 新建 `core/title_styles.json`：照抄 `core/sticker_styles.json` 结构
  `{"default": "...", "styles": [{"id","label_cn","prompt_fragment","ref_image"}]}`；
  至少 2~3 个风格，每个带 `ref_image`（`assets/title_refs/` 下文件名，可为空字符串表示无参考图）。
- [3] 新建 `assets/title_refs/` 目录 + 至少一张占位透明 PNG（固定宽高，如 1536x512）；
  ref 文件缺失时生成走 prompt-only 兜底（不传参考图），不报错。
- [4] 新建 `core/title_gen.py`（照抄 `core/sticker_gen.py` 骨架 + `_extract_image_bytes`）：
  - `derive_main_color(bg_bytes, screenshot_bytes=None, min_ratio=...) -> tuple[int,int,int]`：
    从背景反推主色——`text_palette.sample_bg_dominant(bg_bytes)` 取背景主色 →
    `text_palette._push_for_contrast(bg_rgb, bg_rgb, min_ratio)` 与背景拉开对比；背景采样失败
    → 截图主色兜底 → 仍失败 → 中性色。
  - `_load_prompt_config()` / `load_style_library()` / `valid_style_ids()` / `style_default()` /
    `resolve_title_style(override=...)`：照抄 sticker 那套 lru_cache + 兜底（文件缺失回落内置
    `_FALLBACK_STYLES`，保证含默认风格）。
  - `_load_ref_image(style_id) -> PIL.Image | None`：按风格的 `ref_image` 从 `assets/title_refs/`
    读透明 PNG；缺失/损坏返回 None。
  - `build_title_prompt(title, sub, main_color, stroke, sub_color, shadow, style_id) -> str`：
    模板 + 各槽位替换（照抄 `build_sticker_prompt`；颜色统一转成 `#RRGGBB` 或 `rgb(...)` 文本再填）。
  - `generate_title_bytes(title, sub, main_color, stroke, sub_color, shadow, style_id=None,
    client=None, model_id=None, max_retries=1, out_size=(W,H)) -> bytes | None`：
    调 `client.models.generate_content(model, contents=[prompt, ref_img?], config=...)`
    （`response_modalities=["IMAGE"]` + `image_config` aspect_ratio + `_loosest_safety_settings()`；
    参考图存在则 `contents=[prompt, ref_img]`，照抄 `model_gen.py:202`）→ `_extract_image_bytes`
    → `_remove_solid_background(绿底)` → `getbbox` 裁白 → resize 到 `out_size` 固定宽高 →
    返回透明 PNG 字节。无 client / 无图 / 抠图后为空 / 异常 → 返回 None。
- [5] 新建 `tests/test_title_gen.py`（fake client，仿 `tests/test_sticker_gen*.py`，不打真实 AI）：
  - `derive_main_color`：背景采样成功→与背景拉开对比；背景采样失败→截图兜底；全失败→中性色。
  - `build_title_prompt`：各槽位（title/sub/main_color/stroke/sub_color/shadow/style）正确替换。
  - `generate_title_bytes` 成功路径：fake client 返回绿底图 → 输出为透明 PNG、尺寸 == out_size、
    含透明像素（alpha < 255 存在）。
  - 失败路径：client=None / fake 返回无图 / 返回纯绿底（抠图后全透明）→ 返回 None。
  （验收：`.venv/bin/python -m pytest tests/test_title_gen.py`）

## 验收标准
- `.venv/bin/python -m pytest tests/test_title_gen.py` 全绿
- 无回归（复用未改动，确认上游抠图/配色仍绿）：
  `.venv/bin/python -m pytest tests/test_title_gen.py tests/test_sticker_gen.py tests/test_text_palette.py`
  （若这些文件名不存在，用 `grep -rln "sample_bg_dominant\|_push_for_contrast\|_remove_solid_background" tests/` 反查并纳入命中项）
- `python -c "import core.title_gen"` 能导入无异常；`core/title_gen_prompt.json` / `core/title_styles.json` 可被 `json.loads` 解析

## 执行摘要
plan 142 全部改动点已实现，验收全绿。

**新增 5 个文件，零改既有模块**（故回归面为零）：

- `core/title_gen_prompt.json` — 7 个槽位（`{title}`/`{sub}`/`{main_color}`/`{stroke}`/`{sub_color}`/`{shadow}`/`{style}`）的绿底 prompt 模板，照抄 `sticker_gen_prompt.json` 写法，额外强调英文逐字精确拼写。附 `no_sub`/`no_shadow` 兜底文案，缺副标题/阴影时不留空槽。
- `core/title_styles.json` — 3 个风格（立体粗体/描边贴纸字/渐变金属字），结构照抄 `sticker_styles.json` 加 `ref_image` 字段；后两个留空串即走 prompt-only。
- `assets/title_refs/bold_3d_pop.png` — 1536x512 透明底占位参考图，后续人工替换同名文件即可，不必改码。
- `core/title_gen.py:1` — 照抄 `sticker_gen.py` 骨架：`derive_main_color`（背景主色 → `_push_for_contrast` 拉开对比，背景→截图→中性三级兜底）、那套 `lru_cache` 风格库 + `_FALLBACK_STYLES`、`_load_ref_image`、`build_title_prompt`、`generate_title_bytes`（`contents=[prompt, ref_img?]` → 抠绿底 → `getbbox` 裁白 → 等比缩放居中到固定 1536x512）。所有硬失败路径统一返回 None，留给上游回退 PIL。
- `tests/test_title_gen.py` — 20 用例，fake client 不打真实 AI。

验收：`tests/test_title_gen.py` **20 passed**；按 plan 指定的 grep 反查上游（命中 `test_text_palette.py`/`test_sticker_gen.py`/`test_palette_e2e.py`，连同 `test_text_palette_library.py`）**102 passed**；`import core.title_gen` 无异常；两个 JSON 均可 `json.loads`。

一处需要说明的判断：测试初稿拿 `min_ratio=7.0` 配背景 (120,160,90)，但该背景对黑色的最大可达对比只有 6.97，阈值本身不可达——是用例取值问题，不是实现问题。改为用可达阈值验证单调性，另加一条用例覆盖「不可达时饱和到黑/白」的正确行为。

`DeprecationWarning: Image.Image.getdata` 来自既有 `core/text_palette.py:121`，非本次引入，未动。
