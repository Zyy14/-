---
id: 31-batch-read-panel-settings
title: 批量生成读取面板的模特后端等设置（补齐前端漏传字段）
depends_on: []
max_retries: 3
---

## 背景 / 目标
批量生成（多选项目，`/api/batch_generate`）目前无视面板上「模特后端」下拉，永远走默认
gemini。根因在前端：`static/app.js` 的 `batchGenerate()` 请求体只带了 `project_ids /
variants / model / color_family`，漏传了 `model_backend`。后端 `api_batch_generate`
（app.py:2612）其实**已经会读** `data.model_backend` 并经 `_model_backend` 透传到
`_run_batch_job`，链路是通的，只是前端没给值。

对照单产品入口 `/api/generate` 的请求体（app.js:2570 一带），后端 `api_batch_generate`
（app.py:2608-2613）会读取的键里，批量前端同样漏传的还有 `text_style / model_spec /
frame_style`。本 plan 把这几项一并补齐，使批量与单产品入口口径一致，全部读取面板当前选值。

注意：批量入口后端**不读** `layout / bg_prompt / background_source`（批量是每项目随机
布局、走各项目自身设置），故不补这三项，避免传了不被读的死字段。

## 具体改动点
- [1] 改 `static/app.js` 的 `batchGenerate()` 请求体（约 app.js:3496 的 `JSON.stringify({...})`）：
  在现有 `project_ids / variants / model / color_family` 基础上补四行，与单产品入口
  （app.js:2576-2581）同样用已存在的 `selected*()` 取面板当前值：
  - `text_style: selectedTextStyle() || null,`
  - `model_spec: selectedModelSpec() || null,`
  - `model_backend: selectedModelBackend() || null,`
  - `frame_style: selectedFrameStyle() || null,`
  这些 `selected*()` 函数（app.js:140-154）已存在且按当前 panel(example/upload) 取值，
  无需新增；后端 `api_batch_generate`（app.py:2608-2613）已就绪，**不改后端**。
- [2] 自检后端无需改：确认 `app.py:2612` 仍是 `model_backend_id = (data.get("model_backend") or "").strip() or None`，
  且写入 job 的 `_model_backend`（app.py:2645）、`_run_batch_job` 取 `job.get("_model_backend")`
  并下发到生成。只读不改，确认链路即可。

## 验收标准
- `.venv/bin/python -m pytest tests/test_batch_generate.py` 全绿
- 代码核对：`static/app.js` 的 `batchGenerate()` 请求体含 `model_backend`、`text_style`、
  `model_spec`、`frame_style` 四个键，取值来自对应 `selected*()`；与单产品入口 app.js:2576-2581 一致
- 手动验证（可选）：批量面板选「ChatGPT Image（透明背景）」后端并提交，批量 job 的
  `_model_backend` 为 `chatgpt_image`（而非默认 gemini）

## 执行摘要
两个步骤都已完成并通过验收。

## 执行摘要

按 plan 31「具体改动点」落地，修复批量生成无视面板「模特后端」等下拉的问题，**仅改前端 1 个文件**。

**[1] `static/app.js` `batchGenerate()` 请求体（约 L3536-3539）**
在原有 `project_ids / variants / model / color_family` 基础上补四行，取值全部复用已存在的 `selected*()`（按当前 panel 取值），与单产品入口 `/api/generate`（L2609-2615）口径一致：
- `text_style: selectedTextStyle() || null`
- `model_spec: selectedModelSpec() || null`
- `model_backend: selectedModelBackend() || null`
- `frame_style: selectedFrameStyle() || null`

按 plan 要求未补 `layout / bg_prompt / background_source`——批量入口后端不读这三项，避免死字段。

**[2] 后端无需改（只读核对）**
确认链路本就通：`api_batch_generate` 读 `data.model_backend`→`model_backend_id`（app.py:2649），并连同 `text_style/font_id/model_spec/frame_style` 一起写进 job 的 `_model_backend` 等内部键（L2680-2684），`_run_batch_job` 取 `job.get("_model_backend")`（L850）下发生成。此前缺值纯因前端漏传。

**验收结果**
- `.venv/bin/python -m pytest tests/test_batch_generate.py` → **12 passed**
- 代码核对：`batchGenerate()` 请求体已含 `model_backend / text_style / model_spec / frame_style` 四键，取值来自对应 `selected*()`，与单产品入口一致
- `node --check static/app.js` 通过

手动浏览器验证项（选 ChatGPT Image 后端提交、查 job `_model_backend` 为 `chatgpt_image`）属无人值守环境无法实跑，但链路已逐段核对覆盖。
