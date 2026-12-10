---
id: 05-random-model-no-repeat-per-set
title: 模特参考图改随机抽取，且一套上架图（4 页）内不重复
depends_on: [04-fix-corner-model-matting]
max_retries: 3
---

## 背景 / 目标

用户反馈：**上架图里的模特来来去去就那么几个人**。读代码确认根因（非随机）：

- `core/prompt_builder.py:_pick_model_ref(index, variant)` = `refs[(index-1+variant) % len]`
  —— 是按图序 + 方案号的**确定性轮换**，同一组合永远命中同一张，不随机。
- `core/orchestrator.py:340` AI 角落模特参考恒取 `_model_refs(gender)[:2]`（永远头两张），
  AI 每次看同样两张脸，生成的人自然雷同。
- 生成是「variant 外层、page 内层」逐张独立调用 `generate_single`，没有「本套已用过哪些
  模特」的共享状态，因此无法天然做到「一套内不重复」。

用户诉求：**在现给的 `assets/<gender>_models/` 文件夹下随机取模特，但同一套上架图（4 页）
内不重复**。性别铁律不变（`_gender_for_index`：图 1~3 女、图 4 男），故去重压力集中在
女性池——一套需要 3 个不同女性 + 1 个男性，要求 `female_models/` 至少有 3 张可用。

依赖 04：04 已统一抠图路径，本 plan 只换「选哪张模特」，不动「怎么抠/怎么贴」。

## 具体改动点

- 设计「一套内不重复」的模特分配：在一套生成的入口（`app.py:_generate_product_images`
  或 `_run_job`，即拿到 `batch_stamp` 的那层）按性别预分配本套各页的模特参考图——
  女性池随机不重复抽取供图 1~3，男性池抽 1 张供图 4；池不足时回退「随机可重复」并记日志，
  不报错。把分配结果（如 `{page_index: ref_path}`）透传进 `generate_single`。
- 改 `core/orchestrator.py:generate_single`：新增可选入参（如 `model_ref_override` /
  `corner_ref_paths`），优先用上层预分配的随机模特；缺省时回退现有 `_pick_model_ref`
  （保持单张直调 / 测试零漂移）。`livia` 特例与「本地上传覆盖」`resolve_model_override`
  的优先级**高于**随机分配，保持不变。
- 改 AI 角落模特参考选取（`core/orchestrator.py:340` `_model_refs(gender)[:2]`）：
  从随机的 2 张参考图取（可复用本套预分配结果或就地随机），不再恒取头两张，让 AI 生成的
  脸有差异。
- `core/prompt_builder.py`：新增随机抽取辅助（如 `pick_model_refs(gender, n, rng, exclude)`），
  `rng` 可注入便于测试；保留 `_pick_model_ref` 作单张回退不删。
- 注意 `_model_refs` 有 `@lru_cache`——随机化只在「选取」层做，缓存的是「池列表」本身，
  不受影响。

## 验收标准

- `.venv/bin/python -m pytest`（仓库根目录）全绿；为新随机/去重逻辑加单测
  （注入固定 `rng`，断言一套 4 页女性模特互不相同、池不足时优雅回退）。
- 连续生成同一项目两套，肉眼/日志可见模特参考图随机变化，不再固定那几张
  （执行摘要附一次实跑的每页 `model_ref` 文件名，证明套内不重复 + 跨套有变化）。
- `livia` 特例与本地上传覆盖路径行为不变（相关用例若有则全绿）。

## 执行摘要
plan 05 已完整实现并通过验收。

## 执行摘要

把「选哪张模特」从确定性轮换改为「池内随机、同一套上架图内不重复」，不动抠图/贴图链路（沿用 04 的统一抠图）。

**改动文件**

- `core/prompt_builder.py`：新增 `pick_model_refs(gender, n, rng, exclude)`（先在「池−exclude」内随机不重复抽，池不足时剩余名额随机可重复补齐 + 日志，池空返回 `[]`，`rng` 可注入）与 `allocate_model_refs(page_indexes, rng)`（按 `_gender_for_index` 分 female/male 两组各自不重复抽，返回 `{page_index: ref}`）。保留 `_pick_model_ref` 作单张回退不删。顶部加 `import random/logging` + `logger`。
- `core/orchestrator.py` `generate_single`：新增可选 `model_ref_override`，非 livia 分支优先用它、缺省回退 `_pick_model_ref`（单张直调零漂移）；优先级 livia → 随机/轮换 → 本地上传覆盖不变。AI 角落模特参考由恒取 `_model_refs(gender)[:2]` 改为「本页 model_ref 为锚点 + 池内随机补 1 张不同的」。
- `app.py` `_generate_product_images`：每个 variant（一套 4 页）生成前调 `allocate_model_refs` 预分配，透传 `model_ref_override` 进 `generate_single`。
- `generator.py`：re-export 两个新 helper。
- `tests/test_model_random_pick.py`：新增 10 用例。

**验收**

- `.venv/bin/python -m pytest`（仓库根目录）：**409 passed**（399 旧 + 10 新），无回归。
- 实跑真实资源池两套：套1 `{1:model_01, 2:model_14, 3:model_02, 4:model_07}`、套2 `{1:model_07, 2:model_02, 3:model_09, 4:model_07}` —— 每套图 1~3（女性）互不相同、跨套明显变化，证明「套内不重复 + 跨套有变化」。
- livia 特例与本地上传覆盖优先级未变（相关用例全绿）。
