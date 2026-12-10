---
id: 102-model-prompt-grade-hint
title: 模特 prompt 分级差异注入——三套构造器加 grade_hint 形参并拼接
depends_on: [100-grade-redefine-config]
max_retries: 3
---

## 背景 / 目标
把各级尺度差异（露肤度/表情/诱惑性/外放比例）以整段 prompt 片段（`grade.model_prompt_hint`）注入三套模特 prompt 构造器，不拆结构化字段。核心铁律：`grade=None`（零回归路径）时 `grade_hint=""`，三套 prompt 与现状逐字一致，零漂移。

## 具体改动点
- [1] 改 `core/model_prompt.py`：`build_corner_model_prompt` / `build_breakout_model_prompt` / `build_breakout_scene_model_prompt` 各增可选入参 `grade_hint: str = ""`，非空时作为额外约束段拼进 prompt（位置在主体描述之后、negative 之前）；空串时输出与现状逐字一致。
- [2] 改 `core/prompt_builder.py`：`_build_corner_model_prompt` / `_build_breakout_model_prompt` / `_build_breakout_scene_model_prompt` 各加 `grade_hint: str = ""` 形参，薄转发给 `model_prompt.build_*`。
- [3] 改 `core/orchestrator.py`：在调用三套 prompt 构造处，计算 `grade_hint = grade.model_prompt_hint if grade else ""` 并透传下去。
- [4] 补充测试（`tests/test_breakout_halfbody_prompt.py` 或新增 `tests/test_grade_hint_inject.py`）：grade_hint 非空时片段被拼进三套 prompt；grade_hint="" 时三套 prompt 逐字与现状一致（零漂移）（验收：`.venv/bin/python -m pytest tests/test_breakout_halfbody_prompt.py tests/test_breakout_scene_model.py`）。

## 验收标准
- `.venv/bin/python -m pytest tests/test_breakout_halfbody_prompt.py tests/test_breakout_scene_model.py` 全绿
- grade_hint="" 时三套 prompt 输出与改动前逐字一致（有测试断言零漂移）
- grade_hint 非空时片段出现在主体描述之后、negative 之前

## 执行摘要
All steps complete and verified.


## 执行摘要

按 plan 102 全部四个改动点落地，把分级尺度差异以整段 prompt 片段（`grade.model_prompt_hint`）注入三套模特 prompt 构造器，`grade=None` 零回归路径逐字零漂移。

- **[1] `core/model_prompt.py`**：新增 helper `_inject_grade_hint`，把 `GRADE / SCALE CONSTRAINTS:` 段插到 `NEGATIVE PROMPTS` 之前（主体描述之后、negative 之前），空/纯空白时原样返回。三套 `build_*` 各增 `grade_hint: str = ""` 并末尾统一注入。
- **[2] `core/prompt_builder.py`**：三个薄封装各加 `grade_hint` 形参透传。
- **[3] `core/orchestrator.py`**：角落模特两处调用 + 两处突破式调用计算 `grade.model_prompt_hint if grade else ""` 并透传；两个 breakout 生成函数加 `grade_hint` 形参。连带给 `_openai_generate_corner_model` / `_ai_generate_corner_model` 加 `grade_hint`，仅在无 `prompt_override` 时用。
- **[4] 新增 `tests/test_grade_hint_inject.py`**（8 用例），断言零漂移与注入位置。

验收：`pytest tests/test_breakout_halfbody_prompt.py tests/test_breakout_scene_model.py` → 16 passed；新测试 8 passed；回归 27 passed，无回归。核心铁律「grade_hint 空则逐字零漂移」由测试断言坐实，非空片段确认落在主体之后、negative 之前。
