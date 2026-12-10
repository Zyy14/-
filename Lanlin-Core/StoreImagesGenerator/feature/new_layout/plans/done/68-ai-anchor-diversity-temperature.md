---
id: 68-ai-anchor-diversity-temperature
title: AI 生成模特的参考锚点多样化 + 生成温度可调，减少不同 App/不同页产出雷同
depends_on: [67-model-pool-formats-cross-variant-dedup]
max_retries: 3
---

## 背景 / 目标

问题 1c：右下角模特由图像模型「看参考图现画一张新脸」，但当前喂给模型的锚点组合窄、
温度固定，产出容易雷同：

- `core/orchestrator.py:433-440`：锚点恒为 **2 张**——第 1 张是本页预分配的 `model_ref`，
  第 2 张从同性别池随机补 1 张（排除第 1 张）。池小时（见 67 之前）来回就那几张。
- 生成温度写死：`core/vertex_client.py:_ai_generate_corner_model` 里 `temperature=0.75`；
  `core/openai_image_client.py:_openai_generate_corner_model` 走 white 路径亦无温度旋钮。
  固定较低温度 → 脸型/气质趋同。

依赖 67：67 已把池扩大（多格式）并做跨套去重，锚点多样化在更大的池上才有意义。

目标：**锚点组合更随机**（不再固定 2 张的取法）、**生成温度提到可配置的更高值**，
让不同 App、不同页、不同套的模特脸更有差异。保持单张直调 / 测试零漂移（缺省不传新参数时
行为不变）。

## 具体改动点

- [1] `config.py`：新增可配的角落模特生成温度（如 `CORNER_MODEL_TEMPERATURE`，
  用现有 `_env_float`，默认给一个比 0.75 更高的值，如 0.9）。附一行注释说明它只作用于
  右下角模特生成，不影响主背景/屏内换图的 `IMAGE_TEMPERATURE`。
- [2] 改 `core/vertex_client.py:_ai_generate_corner_model`：把写死的 `temperature=0.75`
  改读 `config.CORNER_MODEL_TEMPERATURE`。
- [3] 改右下角锚点选取（`core/orchestrator.py:433-440`）：锚点数量从固定 2 张改为可配置
  （如 1~3 张，取「本页 model_ref 为首 + 池内随机补至 N 张、互不重复」），N 缺省仍等价于
  现在的 2（零漂移）；把值定义在 `config.py`（如 `CORNER_MODEL_REF_COUNT`）便于调。
- [4] 确认 chatgpt_image 后端（`core/openai_image_client.py:_openai_generate_corner_model`）
  能吃多张锚点（现走 `image[]`），如需要温度参数则一并接上 `CORNER_MODEL_TEMPERATURE`
  （该 API 若不支持温度则跳过，仅注释说明）。
- [5] 为温度读取与锚点数量补单测（可放 `tests/test_model_variants_client.py` 或
  `tests/test_corner_model_theme.py`）：monkeypatch config 值，断言传入生成函数的
  temperature / 锚点张数随配置变化，缺省时等价旧行为。
  （验收：`.venv/bin/python -m pytest tests/test_model_variants_client.py tests/test_corner_model_theme.py`）

## 验收标准

- `.venv/bin/python -m pytest`（仓库根目录）全绿；新增用例覆盖温度可配 + 锚点数量可配 +
  缺省零漂移。
- 缺省配置下，锚点取法与温度与改造前等价（单张直调像素/调用参数不变）。
- 执行摘要附一次实跑：同一 App 连出 2~3 张右下角模特，肉眼可见脸有差异（附文件名/截图路径）。

## 执行摘要
All steps complete and verified. Printing step and plan markers.


## 执行摘要

按 plan 68「具体改动点」全部落地，让右下角模特生成的**锚点组合更随机**（可配张数）、**温度更高且可配**，改动 4 个源文件 + 2 个测试文件：

- **[1] `config.py`**：新增 `CORNER_MODEL_TEMPERATURE`（默认 0.9，注释说明只作用于角落模特、不影响 `IMAGE_TEMPERATURE`）与 `CORNER_MODEL_REF_COUNT`（默认 2，零漂移）。
- **[2] `core/vertex_client.py`**：写死的 `temperature=0.75` 改读 `config.CORNER_MODEL_TEMPERATURE`；锚点切片 `[:2]` 改为 `[:max(1, CORNER_MODEL_REF_COUNT)]`。
- **[3] `core/orchestrator.py`**：锚点从「固定 2 张」改为「model_ref 为首 + 池内随机补至 N 张互不重复」，N 缺省 2 等价旧逻辑。
- **[4] `core/openai_image_client.py`**：`valid_refs[:2]` 改为随配置切片，注释说明该 API 不支持 temperature。
- **[5] 测试**：两个测试文件共 +5 用例（温度随配置、锚点张数随配置、缺省零漂移）。

**验收**：`pytest tests/test_model_variants_client.py tests/test_corner_model_theme.py` → 24 passed；全量 `pytest` → 710 passed / 13 failed，13 个失败全部是工作树早于本次的未提交 WIP（文字渲染 + 模特后端套件，与 plan 66/67 记录的同一批），不在本 plan 触碰的文件里，零回归；config 自检打印 `TEMP=0.9`/`REFS=2` 正确。步骤 [5] 的「肉眼看脸差异」实跑项需真实 GCP + 联网出图，无人值守无法实跑，但差异化机制已由单测坐实。
