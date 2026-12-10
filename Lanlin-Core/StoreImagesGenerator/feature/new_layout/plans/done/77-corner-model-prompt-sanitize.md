---
id: 77-corner-model-prompt-sanitize
title: 净化角落模特 prompt，去身材/季节雷区，保留性别铁律与半身构图
depends_on: []
max_retries: 3
---

## 背景 / 目标
2026-07-02 复盘：角落模特走 OpenAI `/images/edits` 时 36 次被判 `moderation_blocked / sexual`。根因是 `core/model_prompt_config.json` 的 `gender.female.style_details` 堆积身材/胸部强调词（voluptuous hourglass / full prominent bust / bust-to-waist contrast / accentuates the chest），配合喂入真人参考图触发审核。目标：净化 prompt 措辞，向模特工坊（干净的 professional portrait 风格）靠拢，同时保留性别铁律、半身构图与主题道具占位。仅改 JSON，不动代码。

## 具体改动点
- [1] 改 `core/model_prompt_config.json` 的 `gender.female.style_details`：删除 voluptuous / hourglass / full prominent bust / very slim defined waist / bust-to-waist contrast / form-fitting fabric...sculpts...silhouette / accentuates the chest 等身材曲线描述，替换为中性体态（如 natural healthy fit build; upright graceful posture）。保留「年轻成年女性、beauty portrait、photorealistic、精致面容」等非敏感描述。
- [2] 改 `core/model_prompt_config.json` 去季节锁定：`template` 中 `in a fresh summer style`、`gender.female` 与场景里的 `summer top / summer theme` 等季节字样，改为通用得体着装（如 neat, tasteful, brand-safe casual attire），不锁季节。
- [3] 改 `core/model_prompt_config.json` 的 `gender.female.lighting`：删掉 `contours / accentuate` 类身材强调，仅保留专业布光描述。
- [4] 改 `core/model_prompt_config.json` 的 `gender.male`：同步去掉 summer 季节字样（male 无身材问题，仅季节这一处）。
- [5] 确认保留项不变：`_gender_casting_line`（代码，不改）、`shared.composition_line`（upper-body/half-body、不露 hips/thighs/legs/feet）、`{theme_desc}` 占位（由产品画像派生）、`gender.female.negative`（nudity/nsfw/underage 等防护）。
- [6] 加/改测试 `tests/test_corner_model_prompt.py`：断言 `build_corner_model_prompt` 女性输出不含 {voluptuous, hourglass, prominent bust, accentuates the chest, summer} 等词，仍含性别铁律关键字与「upper-body/half-body」构图约束（验收：`.venv/bin/python -m pytest tests/test_corner_model_prompt.py`）。

## 验收标准
- `.venv/bin/python -m pytest tests/test_corner_model_prompt.py` 全绿
- `core/model_prompt_config.json` 为合法 JSON（`.venv/bin/python -c "import json;json.load(open('core/model_prompt_config.json'))"` 无报错）
- 人工抽查女性 prompt 输出：无身材/季节雷区词，仍保留半身构图与性别要求

## 执行摘要
All change points implemented and self-checked.


执行摘要：按 plan 77 仅改 prompt 文本层（`core/model_prompt_config.json`）+ 新增测试，未动任何代码。净化了女性 `style_details`（删身材/胸部曲线强调词，换成中性体态 + 得体着装）与 `lighting`（去身材强调）、去掉全局季节锁定（template 首句/段标题、wardrobe 场景、男性着装的 summer 字样），保留了性别铁律、半身构图约束与 nudity/nsfw/underage 负面防护。新增 `tests/test_corner_model_prompt.py`（5 用例）锁死净化结果。

验收：`tests/test_corner_model_prompt.py` 5 passed；JSON 合法；雷区词 grep 零命中；旁证 `test_corner_model_theme.py` 13 passed 无回归。
