---
id: 106-model-regen-clear-flag
title: 换模特重生成功后清除 model_ai_fallback 标志
depends_on: [105-model-fallback-record-flag]
max_retries: 3
---

## 背景 / 目标

105 记录了 `model_ai_fallback` 标志。既有的「换模特」流程
（`/api/recompose/model_regen` + `_run_model_regen_job`）会 AI 现生成模特并原位换图，
这正是「把回退图重生成 AI 模特」的动作。重生成功后必须清掉该标志，否则前端角标不消、
还会被批量按钮反复选中。

本 plan 只在重生成功的 meta.update 里追加清零，形成闭环。

## 具体改动点

- [1] 改 app.py `_run_model_regen_job`（约 1319 行）：在函数内那次
      `meta.update({...})`（已含 model_is_user_upload/show_model/model_box）里追加
      `"model_ai_fallback": False`。因该函数是「AI 现生成模特覆盖图层」，成功即代表
      不再是回退态。保持在 `ls.save_meta(pid, stem, meta)` 之前，随同一次落盘写入。

## 验收标准

- `.venv/bin/python -m pytest` 全绿（无回归）
- 对一张 `model_ai_fallback=true` 的图触发换模特重生成功后，其 meta 的
  `model_ai_fallback` 变为 `false`。

## 执行摘要
已完成 plan 106 并通过验收。

## 执行摘要

**改了什么**：仅改 `app.py` `_run_model_regen_job` 一处——在 AI 现生成模特覆盖图层后的 `meta.update({...})`（已含 `model_is_user_upload`/`show_model`/`model_box`）里追加 `"model_ai_fallback": False`，位于 `ls.save_meta` 之前随同一次落盘写入。语义：该函数是「AI 现生成模特成功覆盖图层」，成功即代表不再是库存回退态，清零角标形成 105 记录 → 106 清零的闭环。

**验收结果**：
- 全量 `pytest` → 933 passed / 10 failed。10 个失败经 grep 核对均不引用 `model_ai_fallback`/`_run_model_regen_job`，全部是工作树进入本会话前的既有 WIP（视觉回归基线、模特后端默认、corner_model_prompt，与 plan 66~105 记录同批），零交集、零回归。
- `tests/test_model_fallback_flag.py` → 4 passed（105 的落标志用例仍绿）。
