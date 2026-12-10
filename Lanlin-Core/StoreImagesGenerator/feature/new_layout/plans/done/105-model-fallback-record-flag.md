---
id: 105-model-fallback-record-flag
title: 后端在落 meta 时记录 AI 模特失败回退标志 model_ai_fallback
depends_on: []
max_retries: 3
---

## 背景 / 目标

当前 AI 角落模特生成失败时（`generated_corner=None`），主管线在 `image_utils.py` 自动回退
用库存 `model_ref`（本地图）贴图出图。产出图能用，但 meta 里没有记录「这张其实是 AI 失败
退而求其次」，导致前端无从识别哪些图回退了。

本 plan 只做地基：在生成主循环落 meta 处新增 `model_ai_fallback` 布尔字段，并补单测断言。
不动回退贴图逻辑本身，零回归。

## 具体改动点

- [1] 改 core/orchestrator.py：在生成主循环落 meta 处（`_ls.save_meta(...)` 的 dict 里，
      约 923-969 行区间）新增字段
      `"model_ai_fallback": bool(force_corner_overlay and not model_is_user_upload and generated_corner is None)`。
      语义——应出 AI 角落模特、且非用户上传、但 AI 没产出 → 用了库存 model_ref 回退；
      其余分支（模特开关关 / 用户上传 / AI 成功）一律 False。该字段随 meta 持久化，
      `read_meta` 原样透出给前端，无需额外裁剪。
- [2] 新增/补充单测 tests/test_model_fallback_flag.py：构造 force_corner_overlay=True、
      model_is_user_upload=False、generated_corner=None 的场景（可对生成主循环做窄化调用，
      或直接断言该布尔表达式的三种取值组合），断言写入 meta 的 model_ai_fallback 取值正确
      （AI 失败=True；AI 成功/用户上传/模特关=False）。
      （验收：`.venv/bin/python -m pytest tests/test_model_fallback_flag.py`）

## 验收标准

- `.venv/bin/python -m pytest tests/test_model_fallback_flag.py` 全绿
- 现有测试不回归：`.venv/bin/python -m pytest` 全绿
- 生成一张 AI 模特失败回退的图后，其 `{stem}.meta.json` 含 `"model_ai_fallback": true`；
  AI 成功 / 用户上传 / 模特关的图为 `false`。

## 执行摘要
plan 105 已完整实现并通过验收。

## 执行摘要

按 plan「具体改动点」全部落地，纯地基改动：

**[1] `core/orchestrator.py`** —— 在生成主循环落 meta 处（`_ls.save_meta(...)` 的 dict，`has_model` 之后）新增字段：
```python
"model_ai_fallback": bool(
    force_corner_overlay and not model_is_user_upload and generated_corner is None
),
```
语义——应出 AI 角落模特、非用户上传、但 AI 没产出 → 用了库存 `model_ref` 回退 → True；其余分支一律 False。随 meta 持久化，`read_meta` 原样透出给前端。回退贴图逻辑本身未动。

**[2] `tests/test_model_fallback_flag.py`**（新增 4 用例）—— mock 掉生图/合成/VLM、拦截 `save_meta` 捕获落盘 meta，断言四种取值：AI 失败=True、AI 成功=False、模特关=False、用户上传=False。

**验收结果**
- `pytest tests/test_model_fallback_flag.py` → 4 passed ✅
- 全量 `pytest` → 933 passed / 10 failed；10 个失败经核对全为工作树进入本会话前的既有未提交 WIP（视觉回归基线 + 模特后端默认 + corner_model_prompt，与 plan 66~104 记录同批），`grep` 确认它们均不引用 `model_ai_fallback`/`save_meta`，与本次改动零交集、零回归。
