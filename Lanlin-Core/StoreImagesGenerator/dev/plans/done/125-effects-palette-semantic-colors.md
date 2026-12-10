---
id: 125-effects-palette-semantic-colors
title: 打通背景感知配色到 effects——palette.* 语义色
depends_on: [123-effects-subtitle-which-param]
max_retries: 3
---

## 背景 / 目标
项目已有一套背景感知的智能配色系统：`_apply_text_palette`（`core/orchestrator.py`）按背景主色 + mood 调 `pick_palette → get_palette` 从本地配色库（`assets/text_palettes.json`，coral_pop/teal_fresh/… 具名配色组）选一套 `TextPalette`，`to_style_overrides()` 覆盖到 builtin 的 `TextStyle` 颜色字段。但该函数里有一行 `if effects: return None` —— **effects 模板被显式跳过**（注释「颜色覆盖留二期」），导致 effects 路径颜色只能写死 RGB 或 `accent`，无法跟随背景/主题色。

目标：让 effects 模板能用具名语义色引用「本页选中配色」——扩 `resolve_color` 支持 `palette.*` 键、给 `Palette` 携带选中配色、在 orchestrator 侧「模板真用了 `palette.*` 才选色并传入渲染」，且完全复用现有 AI 开关 / cache / `allow_derive`（recompose 零 AI）/ meta 持久化约束。因配色库本身是具名组合，模板作者也间接获得「具名颜色组合自选」能力。默认（模板不写 `palette.*`）时零漂移、零额外 LLM 调用。

## 具体改动点
- [1] 改 `core/text_effects/base.py` 的 `resolve_color(value, accent_rgb, resolved=None)`：新增可选入参 `resolved`（选中配色的 overrides dict，键同 `TextPalette.to_style_overrides()`：`main_fill_gradient`/`main_stroke_rgba`/`sub_color_rgb`/`sub_stroke_rgba`/`shadow_rgb`）。新增语义键解析：`palette.main_fill_top`→`main_fill_gradient[0]`、`palette.main_fill_bottom`→`main_fill_gradient[1]`、`palette.main_stroke`→`main_stroke_rgba`、`palette.sub_color`→`sub_color_rgb`、`palette.sub_stroke`→`sub_stroke_rgba`、`palette.shadow`→`shadow_rgb`。`resolved` 为 None 或该键缺失时回落 `accent`（不抛、零炸）。RGBA 键按需保留 alpha（供 stroke/shadow 用），RGB 键返回三元组。
- [2] 改 `core/text_effects/base.py` 的 `Palette` dataclass：加可选字段 `resolved: dict | None = None`；`resolve()` 透传 `resolved` 给 `resolve_color`。（验收：`.venv/bin/python -m pytest tests/test_text_palette.py`）
- [3] 改 `core/text_effects/__init__.py` 的 `render_text_layer(...)`：加可选入参 `text_palette=None`（overrides dict 或 None），构建 `Palette(accent_rgb=..., resolved=text_palette)`。签名向后兼容（默认 None）。
- [4] 改 `text_overlay.py` 的 `add_headline_im(...)`：加可选入参 `text_palette=None`，透传给 `render_text_layer`。
- [5] 改 `core/orchestrator.py` 的 `_apply_text_palette`：把 `if effects: return None` 改为——effects 模板时，扫描 `effects` 各项参数值里是否出现字符串前缀 `"palette."`（辅助函数 `_uses_palette_semantic(effects)`）：未用→保持返回 `(obj, None)`（零选色、零 LLM）；用了→走与 builtin 相同的 `pick_palette→get_palette→to_style_overrides` 拿 overrides（自动继承 `allow_derive`/`existing`/cache/AI 开关），**但不 replace 进 TextStyle**（effects 不读那些字段），而是把 overrides 通过返回值透出，供渲染入参使用。
- [6] 改 `core/orchestrator.py` 三处渲染调用点（`_render_headline_crop` 及另两处 `add_headline_im`/`add_headline` 调用，见 grep `add_headline` 命中）：把 `_apply_text_palette` 透出的 effects overrides 通过新入参 `text_palette=` 传给 `add_headline_im`。builtin 路径行为不变（overrides 仍走 replace）。
- [7] 补测试 `tests/test_text_palette.py`：`resolve_color`/`Palette` 的 `palette.*` 解析单测——给定 resolved dict 时各键解析到对应色；resolved=None 或键缺失时回落 accent；带 alpha 键（stroke/shadow）保留第 4 位。`_uses_palette_semantic` 对用/不用 `palette.*` 的 effects 分别返回 True/False。（验收：`.venv/bin/python -m pytest tests/test_text_palette.py tests/test_text_effects_handlers.py`）
- [8] 加示例模板 `templates/text_styles/*.json`（新起一个 enabled=false 的，或就近扩 gradient_banner）：主标题 fill 用 `palette.main_fill_top`/`palette.main_fill_bottom`，副标题 `{type:"fill", which:"sub", color:"palette.sub_color"}`，验证 effects + which + palette.* 端到端；无背景/未选色时回落 accent 不炸。
- [9] 更新文档 `docs/text_style参数文档.md` 第一节颜色语义值那块 + 第八节：补 `palette.*` 语义键清单与含义，说明「仅当模板用了 `palette.*` 才触发选色，否则零漂移」，并注明 recompose 零 AI 约束仍成立。

## 验收标准
<!-- 改动触及 core/text_effects/base.py + __init__.py + text_overlay.py + core/orchestrator.py 的配色注入。直接上游测试见下。 -->
- `.venv/bin/python -m pytest tests/test_text_palette.py tests/test_text_effects_handlers.py` 全绿（含新增 palette.* 用例）
- 无回归：`.venv/bin/python -m pytest tests/test_text_palette.py tests/test_text_effects_handlers.py tests/test_text_effects_pill_upgrade.py tests/test_batch_generate.py` 全绿
- 不写 `palette.*` 的既有 effects 模板：`_apply_text_palette` 不触发选色（无新增 LLM 调用），渲染逐像素零漂移
- 示例模板用 `palette.*` + `which:"sub"` 能端到端渲染出「主标题渐变 + 副标题配色」，无背景时回落 accent 不抛

## 执行摘要
All steps complete and verified. Here's the summary of what I did.

## 执行摘要

打通了背景感知智能配色系统到 effects 渲染路径。此前 `_apply_text_palette` 里 `if effects: return None` 让 effects 模板完全跳过选色，颜色只能写死 RGB 或 `accent`。现在 effects 模板可用 `palette.*` 语义键引用「本页选中配色」，且默认（不写 `palette.*`）零选色、零额外 LLM、逐像素零漂移，recompose 零 AI 约束不变。

改动文件：
- `core/text_effects/base.py` — `resolve_color` 加 `resolved` 参数 + 6 个 `palette.*` 语义键解析；`Palette` 加 `resolved` 字段
- `core/text_effects/__init__.py` — `render_text_layer` 加 `text_palette=` 入参
- `text_overlay.py` — `add_headline_im` / `add_headline` 透传 `text_palette=`
- `core/text_effects/{fill,stroke,glow,shadow,decor}.py` — 因 RGBA 语义键让 `resolve()` 返回 4 元组，改成「取 `[:3]` 当 RGB、第 4 位当 alpha」，避免 PIL 收到 5 元组报错；非 palette 路径逐像素等价旧行为
- `core/orchestrator.py` — 新增 `_uses_palette_semantic`；effects 模板仅命中 `palette.*` 才选色、overrides 经返回值透出（不 replace 进 TextStyle），三处渲染调用点接线
- `templates/text_styles/21-palette_semantic.json` — enabled=false 示例模板
- `tests/test_text_palette.py` — 6 个新用例
- `docs/text_style参数文档.md` — 第八节补 `palette.*` 语义键清单与触发规则

验收：`test_text_palette.py`(41)、`+test_text_effects_handlers.py`(69)、无回归四件套 107 passed；端到端脚本确认主标题渐变+副标题配色渲染正常、无背景回落 accent 不抛。视觉回归 7 failed 与本机预先失败清单一致（字体环境漂移，非新增回归）。
