---
id: 143-ai-headline-orchestrator-step-c-fork
title: generate_single Step C 按 headline_mode 分叉（AI 艺术字落盘+贴回+meta+回退 PIL）
depends_on: [142-ai-headline-title-gen-module]
max_retries: 3
---

## 背景 / 目标

在生成时（`generate_single` 的 Step C，`core/orchestrator.py:902` 一带）新增标题维度
`headline_mode`（`pil` 默认 | `ai_artword`）。`ai_artword` 走 142 的 `title_gen` 生成一整块
透明艺术字，落盘 `__headline_ai.png`，`resolve_headline_center` 居中贴回，替代 PIL 标题；
硬失败（无图/拦截/抠图空/异常）自动回退 PIL `add_headline`，保证每张图恒有标题。

核心原则：AI 只在生成时跑一次、产出透明 PNG 落盘；meta 落字段供 recompose 复用。
设计见 spec 第三节「生成时」+ 第四节错误处理。

## 具体改动点

- [1] `generate_single(...)` 签名加入参 `headline_mode: str = "pil"` 与
  `title_style_id: str | None = None`（默认 pil，零行为漂移）。调用链上游（app.py 端点）
  在 145 再透传；本 plan 只保证默认值不改变现有行为。
- [2] Step C（orchestrator.py:902，`if show_headline:` 块内）分叉：
  - `headline_mode != "ai_artword"`（默认）→ 完全走现状 `_apply_text_palette` + `add_headline`，不动。
  - `headline_mode == "ai_artword"` → 新 AI 分支（整体包 try，失败 warning 后 fall through 到 PIL 分支）：
    1. 反推主色：`main_color = title_gen.derive_main_color(bg_bytes=data, screenshot_bytes=...)`。
    2. 取配色库描边/辅色/阴影：复用 `_apply_text_palette(...)` 拿到 overrides
       （`TextPalette.to_style_overrides` 那套 stroke/sub_color/shadow）。
    3. 拼 prompt + 生成：`title_gen.generate_title_bytes(title, sub, main_color, stroke,
       sub_color, shadow, style_id=title_style_id)`；返回 None 视为硬失败 → 回退 PIL。
    4. 落盘 `__headline_ai.png`（与其它图层同目录/命名习惯，参照 stickers/model 落盘写法）。
    5. 贴回：`from .layouts import resolve_headline_center` 取 `(hcx, hcy)`（参照 orchestrator.py:846
       现有用法）→ 打开落盘图层 resize 到固定宽高 → 居中锚定到 `(hcx, hcy)`；超画布等比缩入 →
       `alpha_composite` 贴到 `tmp_out_path`。
- [3] meta 落盘新增字段：`headline_mode` / `title_style_id`（归一后的最终风格）/
  `main_color`（反推主色）/ `headline_ai_layer`（`__headline_ai.png` 相对路径）。仅 `ai_artword`
  分支写；`pil` 分支不写这些键（或写 `headline_mode="pil"` 保持 meta 可辨识，二选一，注释说明）。
- [4] 「暂不纳入调度器」落一行注释即可：在 Step C 分叉处或 `scheduler_config.json` 附近注明
  `headline_mode` 默认 pil、暂不进 `core/scheduler.py`，仅用户显式选 AI 才走（对应 spec 第二节
  「先不纳入」，本期不改 scheduler.py）。
- [5] 补/扩单测覆盖分叉：在 `tests/test_title_gen.py` 或新建 orchestrator 侧测试里，用 fake client
  覆盖「`headline_mode="ai_artword"` 且 `generate_title_bytes` 返回 None → 回退 PIL（最终图有 PIL 标题、
  不抛异常）」这条关键回退路径。若 generate_single 难以在单测直接驱动，退而在 title_gen 层
  验证「硬失败返回 None 触发上层回退」的契约，并在 plan 执行摘要说明覆盖方式。
  （验收：`.venv/bin/python -m pytest tests/test_title_gen.py`）

## 验收标准
<!-- 改动模块：core/orchestrator.py 的 generate_single Step C + core/title_gen（142 已建）。上游/相关测试如下。 -->
- `.venv/bin/python -m pytest tests/test_title_gen.py` 全绿
- 无回归（Step C 现有 PIL 标题路径 + 配色注入不受影响）：
  `.venv/bin/python -m pytest tests/test_title_gen.py tests/test_text_palette.py`
  外加用 `grep -rln "generate_single\|add_headline\|_apply_text_palette" tests/` 反查命中的
  orchestrator/标题相关测试文件，全部纳入并全绿
- 默认路径零漂移：不传 `headline_mode`（默认 pil）时，现有 orchestrator 生成测试结果不变
- meta 断言：`ai_artword` 成功路径下 meta 含 `headline_mode/title_style_id/main_color/headline_ai_layer`

## 执行摘要
## 执行摘要

plan 143 的 5 个改动点全部落地，验收通过。改动文件：`core/orchestrator.py`、`core/layers_store.py`、`tests/test_title_gen.py`（142 已建的 `core/title_gen.py` 等未动）。

**[1]** `generate_single` 新增入参 `headline_mode: str = "pil"` / `title_style_id: str | None = None`，docstring 说明语义与回退；入口处归一为 `headline_mode_final`（只认 `"ai_artword"`，空/非法一律 `"pil"`）。上游 app.py 透传留给 145。

**[2]** Step C（`core/orchestrator.py:1071`）分叉：`ai_artword` 时调新增模块级 helper `_try_ai_artword_headline`（`core/orchestrator.py:292`）——反推主色 → 取 `_apply_text_palette` overrides 的 stroke/sub_color/shadow → `_split_headline_text` 拆主/副标题（与 `text_effects/base.py::Geometry._build` 的 emphasis_mode 分段同源）→ `generate_title_bytes` → 落盘 → 居中贴回；返回 None 或抛异常则只 warning 并 fall through 到原 `add_headline`。贴回抽成**公开**函数 `paste_ai_headline_layer`（纯 PIL：`resolve_headline_center` 定中心、超画布等比缩入、`alpha_composite`），供 144 的 recompose 复用。默认 pil 路径的代码与调用参数完全未变。

**[3]** 图层走新增的 `layers_store.headline_ai_path()`（`{stem}__headline_ai.png`，已进 `clear_layers` 清理集）。meta 恒写 `headline_mode`，写的是**实际落地的模式**而非入参——AI 硬失败回退 PIL 时写 `"pil"`，避免 recompose 去找不存在的图层；另三键仅 AI 成功时展开写入。

**[4]** 「暂不纳入调度器」注释落在归一处与分叉处，`scheduler.py` / `scheduler_config.json` 未动。

**[5]** 测试扩在 `tests/test_title_gen.py`，直接驱动 `generate_single`（mock `_finalize_composite`/corner 生成/`_extract_image`/`get_client`，spy `add_headline` 与 `save_meta`，产物落 tmp_path）：覆盖关键回退路径（`generate_title_bytes` 返回 None → `add_headline` 被调一次、不抛异常、meta 记 `"pil"` 且无 AI 键）、AI 成功路径（跳过 PIL、图层真落盘、meta 四键齐全）、默认与非法 mode 零调 AI，外加 `_split_headline_text` 与 `paste_ai_headline_layer` 直测。

验收结果：`tests/test_title_gen.py` **27 passed**；加 `test_text_palette.py` **77 passed**。grep 反查命中的 19 个上游文件分 4 批后台跑，合计 **232 passed / 8 failed**——8 条失败全部落在已归档的预先失败清单内且逐条一致：`test_batch_generate.py::test_batch_generate_pairs_extend_and_receive_across_pages`（`list.remove(x): x not in list`，根因在 `app.py::_pick_variant_styles`）+ `test_text_visual_regression.py` 的 7 条（baseline 与本机字体环境漂移）。这两组都与标题维度无关。批3 耗时 26 分钟，卡在既有 retry 的真实 `time.sleep`，非死锁。
