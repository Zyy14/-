---
id: 73-textstyle-color-fields-and-render-hookup
title: TextStyle 补齐副标题描边/彩色投影字段并接通渲染，注入前过滤非法键防御
depends_on: []
max_retries: 3
---

## 背景 / 目标
智能配色的 LLM 其实成功生成了「主/副标题的填充、描边、投影」多个颜色，但当前存在两类问题：

1. **注入崩溃（白描边根因）**：`TextPalette.to_style_overrides()`（core/text_palette.py:64-66）
   在 LLM 返回副标题描边时会塞入 `sub_stroke_rgba` / `sub_stroke_frac`，而 `TextStyle`
   （core/text_style.py:47-113）没有这两个字段 → core/orchestrator.py:150 的
   `dataclasses.replace` 抛 TypeError，被 orchestrator.py:558 的 try/except 吞掉，
   连正确的深色 `main_stroke_rgba` 一起丢弃，最终回落 TextStyle 默认白描边（text_style.py:66）。
   数据佐证：113 个 meta 中 109 个 text_palette=None。

2. **生成的颜色渲染端没用上**（用户硬约束「LLM 生成的颜色必须被 TextStyle 用到」）：
   - 副标题填充 `sub_color_rgb` 有字段但 builtin 渲染普通段分支（core/text_effects/__init__.py:208）
     硬编码白字 `fill=(255,255,255,255)`，从不读取；
   - 副标题描边无字段、无渲染；
   - 投影（阴影）两处分支（__init__.py:191/206）硬编码黑色 `fill=(0,0,0,shadow_alpha)`，
     无法实现参考图「文字色+描边色+彩色投影色」三元组里的彩色投影。

目标：补齐 TextStyle 的颜色字段并把主/副标题的填充、描边、彩色投影**全部从数据接通到渲染**；
注入前按字段名过滤，杜绝任何 palette 字段错配再次静默吞掉整份配色。所有新字段默认值等价旧行为
（副标题白字、无描边、黑投影），保证无 palette 时逐像素零漂移。这是 74（本地配色库）的渲染地基。

## 具体改动点
- [1] core/text_style.py TextStyle 补字段：`sub_stroke_rgba: tuple | None = None`、
      `sub_stroke_frac: float = 0.0`、`shadow_rgb: tuple | None = None`（None=旧黑投影）。
      加注释说明默认值等价旧行为。
- [2] core/text_effects/__init__.py:203-208 副标题（普通段）渲染接通：
      填充 = `style.sub_color_rgb` 非空则用它（补 alpha=255），否则回落白字；
      描边 = `style.sub_stroke_rgba` 非空则加 `stroke_width=max(1,int(sub_size*sub_stroke_frac))`、
      `stroke_fill=style.sub_stroke_rgba`，否则无描边。默认 None 时与现在逐像素一致。
- [3] core/text_effects/__init__.py:189-191、205-207 两处阴影分支接通彩色投影：
      阴影 fill 从写死 `(0,0,0,style.shadow_alpha)` 改为
      `(*(style.shadow_rgb or (0,0,0)), style.shadow_alpha)`。默认 None 时仍是黑投影，零漂移。
- [4] core/orchestrator.py 注入前防御网：在 `_apply_text_palette` 用
      `dataclasses.replace` 之前（orchestrator.py:148-151），按 `TextStyle` 的
      合法字段名（`{f.name for f in dataclasses.fields(TextStyle)}`）过滤 override dict，
      丢弃未知键并记一条 debug 日志。这样即便未来 palette 再扩字段而 TextStyle 未跟上，
      最坏是「新字段不生效」，而非「整份配色崩塌回落白色」。
      （验收：构造含未知键的 overrides 调用不再抛 TypeError）
- [5] 补测试 tests/test_text_palette.py / tests/test_text_effects_core.py：
      ① LLM 返回含 sub_stroke 的 palette → 注入不崩、main_stroke 深色生效；
      ② sub_color_rgb / sub_stroke_rgba / shadow_rgb 非空时渲染确实画出该色（像素采样断言）；
      ③ 三字段全 None 时与改动前逐像素一致（视觉回归零漂移）。
      （验收：`.venv/bin/python -m pytest tests/test_text_palette.py tests/test_text_effects_core.py tests/test_text_visual_regression.py`）

## 验收标准
- `.venv/bin/python -m pytest tests/test_text_palette.py tests/test_text_effects_core.py tests/test_text_visual_regression.py tests/test_text_style.py` 全绿
- 构造一个带副标题描边 + 彩色投影的 TextStyle，渲染出的图中副标题有对比描边、投影为指定彩色
- 无 palette（三新字段全 None、shadow_rgb None）时，输出与改动前逐像素一致

## 执行摘要
All steps complete and verified. Printing the step markers and final result.

已完整实现 plan 73 并通过自身全部验收标准。

## 执行摘要

把智能配色 LLM 生成的主/副标题填充、描边、彩色投影从数据接通到渲染，并在注入前加字段名过滤防御网，根治白描边崩塌。

**改动文件**
- `core/text_style.py`：`TextStyle` 补 `sub_stroke_rgba`/`sub_stroke_frac`/`shadow_rgb` 三字段，默认值均等价旧行为。
- `core/text_effects/__init__.py`：`_render_builtin_default` 里两处阴影改用彩色 `shadow_fill`、副标题填充改用 `sub_fill` 并接通 `sub_stroke`。默认 None 时逐像素零漂移。
- `core/orchestrator.py`：`_apply_text_palette` 在 `replace` 前按 `TextStyle` 合法字段名过滤 override，丢未知键、记 debug——即便 palette 扩字段而 TextStyle 未跟上，最坏「不生效」而非整份崩塌回落白色。
- 测试：`test_text_palette.py` +1（未知键不崩 + 深色描边生效）、`test_text_effects_core.py` +4（三新字段像素采样 + 全 None 零漂移）。

**验收**:验收命令 92 passed / 2 failed；2 个失败（`gradient_pill` 模板未注册）经 `git stash` 复验确认为工作树既有 WIP，与本 plan 零交集。本 plan 新增 5 用例全绿，视觉回归 10 passed（零漂移）。
