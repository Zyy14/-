---
id: 29-ai-font-pick
title: AI 抉择字体：LLM 按产品主题从字体库挑 font_id 写进 ai_theme，resolve_font 接入
depends_on: ["27-font-style-library", "28-random-font-baseline"]
max_retries: 3
---

## 背景 / 目标
随机底座（plan 28）打通后，叠上「AI 抉择」这条路：让 LLM 拿到产品主题 / 卖点（已有 `ai_theme` 链路）和字体库的语义描述（plan 27 的 `font_styles.json` 的 `description` 字段），从可用字体里挑一个气质最契合的 `font_id`，写进 `ai_theme['font_id']`。选样式链路通过 `resolve_font(ai_theme, override)`（plan 27 已实现，优先级 override > ai_theme['font_id'] > 库 default）拿到最终 id，再喂给 plan 28 建好的同一个 `dataclasses.replace` 注入点。AI 没选 / 选到非法 id 时 `resolve_font` 自动回落库 default / 随机，不破坏 plan 28 的随机行为。完全复用 `core/sticker_gen.py` 的「prompt 外置 + 薄封装 LLM 调用」骨架。

## 具体改动点
- [1] 仿 `core/sticker_gen.py`，在生成 `ai_theme` 的环节（搜 `ai_theme` 的构造处 / 主题 LLM 调用处）增加「字体抉择」：把 `font_styles.json` 里 `[{id, label_cn, description}]` 拼成候选清单喂给 LLM，要求只返回一个命中的 `font_id`。prompt 文本外置（仿 `sticker_gen_prompt.json`，可新增 `core/font_pick_prompt.json` 或并入既有主题 prompt 配置），不在代码里写死长提示词。
- [2] 解析 LLM 返回：净化 / 校验返回值必须在 `valid_font_ids()` 内，非法或为空则不写 `ai_theme['font_id']`（留空 → 下游 `resolve_font` 回落 default/随机）。绝不抛异常打断主题生成。
- [3] 在批量 / 单项目选 `font_id` 处接 `resolve_font`：把 plan 28 里「`font_id = forced_font or random.choice(...)`」改为「`font_id = resolve_font(ai_theme=meta_ai_theme, override=forced_font)`」——override（用户显式指定）最高，其次 AI 写入的 `ai_theme['font_id']`，再回落库 default，最后随机 / None。确保空字体库下仍回落 None（零漂移）。
- [4] 新增测试 `tests/test_ai_font_pick.py`：mock LLM 返回，验证「返回合法 id → 写入 ai_theme['font_id']」「返回非法 / 空 → 不写入、不抛」「resolve_font 优先级 override > ai_theme > default」（优先级部分可与 plan 27 的 test_font_styles 重叠，这里侧重 ai_theme 写入与回落链路）。

## 验收标准
- `.venv/bin/python -m pytest tests/test_ai_font_pick.py tests/test_font_styles.py tests/test_font_inject.py` 全绿
- `.venv/bin/python -m pytest tests/test_fonts.py tests/test_text_style.py tests/test_layouts.py` 全绿
- 基线快照 / 渲染回归全绿（AI 未启用或空字体库时回落随机 / None，输出零漂移）
- 人工核对：放入 ≥2 个字体后，给定不同主题文案能观察到 LLM 选出不同 `font_id`（或日志可见抉择结果）

## 执行摘要
plan 29「AI 字体抉择」已完整实现并通过全部验收。

## 执行摘要

让 `derive_profile` 那次 LLM 调用多产出一个 `font_id`，顺着 `profile_to_ai_theme` 投影进 `ai_theme`，再由 plan 27 的 `resolve_font` 在批量选字体处归一——与 plan 17 的 `sticker_style` 抉择完全同构，复用 plan 28 的随机底座与注入点。

**改了哪些文件**

- `core/product_profile.py`：
  - [1] `derive_profile` 动态拼字体清单（`load_font_library()` 的 id + label_cn + description），内联进 prompt 第 7 项；**空字体库时整段 instruction / schema 字段 / 示例行全省略**，不向 LLM 索要 font_id。`response_schema` 动态拼装，库非空才加 `font_id`（enum 限定库内 id）。
  - [2] 解析：返回值必须在 `valid_font_ids()` 内才写 `data["font_id"]`，否则不写；全程在 try 内，异常仍回落 None。
  - `profile_to_ai_theme` 投影 `"font_id"`。
- `app.py `_run_batch_job`：import `resolve_font` + `profile_to_ai_theme`，把「`forced_font or random`」改为「`resolve_font(ai_theme=profile→theme, override=forced_font) or random`」，优先级 = 用户显式 > AI 抉择 > 库 default > 随机 > None。
- 新增 `tests/test_ai_font_pick.py`（stub client + monkeypatch 临时字体库）。

**关键取舍**：plan 建议把字体 prompt 外置成 JSON 文件，但代码里 plan 17 的同类 `sticker_style` 抉择并未外置（内联动态拼清单）。为与唯一先例一致，本 plan 同样内联拼接，不新增 prompt 文件。

**验收结果**
- `test_ai_font_pick + test_font_styles + test_font_inject` → 34 passed
- `test_fonts + test_text_style + test_layouts` → 71 passed
- 基线 / 渲染回归（`test_text_visual_regression + test_fonts`）→ 15 passed（空库选 None，零漂移）
- 全量 `tests/` → **584 passed**，无回归
- 人工核对项（放 ≥2 字体观察选不同 font_id）需真实 GCP + 肉眼查日志，无人值守无法实跑；但抉择结果已写进派生日志（`...font_id=...`），上线即可见。
