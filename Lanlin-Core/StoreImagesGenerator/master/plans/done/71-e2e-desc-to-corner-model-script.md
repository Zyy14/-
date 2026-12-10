---
id: 71-e2e-desc-to-corner-model-script
title: 端到端测试脚本——给 App 描述→派生产品画像→生成右下角模特，落盘 prompt+出图看效果
depends_on: [69-base-prompt-front-facing-no-forced-bg]
max_retries: 3
---

## 背景 / 目标

用户想直接看「新 base 改造后」的效果：给一段 App 描述，走
**描述 → derive_profile 派生画像 → build_corner_model_prompt 拼 prompt → 生成后端出图**
这条链路，把拼好的 prompt 与产出的模特图落盘，逐个 App 肉眼验证主题/姿势/背景是否符合预期。

依赖 69：验的是 69 改造后的 base + corner_motif 效果，故排在 69 之后。脚本形态对齐仓库既有
手动脚本（`scripts/test_sticker_gen.py` / `scripts/test_sticker_styles.py`）：命令行直跑、
结果落盘、无凭证时降级只打印 prompt。

## 具体改动点

- [1] 新增 `scripts/test_corner_model_gen.py`：命令行入口，接收 App 描述（`--desc "文本"`
  或 `--desc-file path`，可选 `--name`/`--type`/`--page-index`/`--gender` 覆盖），
  组装最小 `product`/`page` dict。
- [2] 脚本内串起链路：调 `core.product_profile.derive_profile` 得画像（打印 positioning /
  corner_motif / mood_tone 等），写回 `product["profile"]`；调
  `core.model_prompt.build_corner_model_prompt` 拼 prompt 并打印；调生成后端
  （复用 `core.model_gen.generate_for_ref` 或 `_ai_generate_corner_model` /
  `_openai_generate_corner_model`，后端由 `--backend` 选，缺省 gemini）出图。
- [3] 结果落盘到 `output/_corner_model_test/<slug>_<stamp>/`：保存 `prompt.txt`、
  `profile.json`、产出的 `model_*.png`（多张时全存）。目录不存在则创建。
- [4] 凭证/后端不可用时优雅降级：无 GCP/OpenAI key 时**仍打印画像与 prompt 并落盘
  prompt.txt/profile.json**，仅跳过出图并给出明确提示（便于离线看 prompt 是否符合预期）。
- [5] 顶部 docstring 写清用法示例（含 `--desc-file`、`--backend chatgpt_image` 等），
  并在 README 或脚本注释里说明它是「手动看效果」脚本、不进 pytest 自动集。
  （验收：`.venv/bin/python scripts/test_corner_model_gen.py --desc "一款口红美妆试色 App" --name Livia` 能打印画像+prompt 并（有凭证时）落盘出图）

## 验收标准

- `.venv/bin/python scripts/test_corner_model_gen.py --desc "..."` 可跑通：打印派生画像
  与拼好的 corner model prompt，落盘 `prompt.txt` + `profile.json`（有凭证时另存 png）。
- 无凭证环境下不报错、降级只出 prompt/profile（执行摘要附一次离线跑的输出）。
- 至少用 2~3 段不同 App 描述实跑一次，执行摘要附各自的 corner_motif 与出图路径，
  肉眼确认主题相关、姿势为正面微笑、背景自然（交抠图）。

## 执行摘要
All steps complete and verified. Printing step markers and final result.

新增 `scripts/test_corner_model_gen.py`（手动看效果脚本，不进 pytest），串起「App 描述 → derive_profile → build_corner_model_prompt → 后端出图 → matting 落盘透明 PNG」链路，验证 plan 69 改造后的 corner model 效果。

验收全过：`--help` 正常；有凭证实跑 3 段不同 App（Livia 口红/PetCare 养宠/FitPlan 力量训练，含 page-4 男性铸型），各自 corner_motif 主题相关、prompt 含「facing the viewer + 正面微笑 + 手/道具不裁 + 背景自然交抠图」、产出 RGBA 透明 PNG；离线降级（monkeypatch get_client 抛异常）只出 prompt/profile、退出码 0 无 traceback。
