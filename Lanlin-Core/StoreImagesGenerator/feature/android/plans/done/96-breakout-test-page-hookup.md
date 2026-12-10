---
id: 96-breakout-test-page-hookup
title: 单页测试页 /test 加突破式内嵌开关（手动触发，透传到 generate_single）
depends_on: [95-breakout-pipeline-manual-entry]
max_retries: 3
---

## 背景 / 目标

阶段一的突破流程（plan 95）已在 `generate_single` 落成独立手动入参 `breakout: bool`，但目前只能通过代码调用触发。本 plan 把它接到单页测试页 `/test`，加一个开关让人能一键出图、肉眼验证「框内无人场景 + 半身人像从框顶冲出 30%」的视觉效果。

只接测试页，不动批量 / 项目正式出图路径（那属于阶段二并入自动决策的范畴）。

设计文档：`docs/superpowers/specs/2026-07-07-突破式内嵌人像-design.md`（阶段一）。
测试页现状：`app.py` 的 `/test`（`test_page`）、`/api/test_generate`（`api_test_generate`）、`_run_test_job`。

## 具体改动点

- [1] 改 `templates/test.html`：在生成表单里加一个突破式内嵌开关（如 checkbox「突破式内嵌（半身冲出框顶）」），
  默认关闭。点生成时把其布尔值随请求体一起 POST 给 `/api/test_generate`（字段名 `breakout`）。
- [2] 改 `app.py` `api_test_generate`：从请求 JSON 读 `breakout`（`bool(data.get("breakout"))`，默认 False），
  存进 job 的内部键（如 `_breakout`），随 job 注册。
- [3] 改 `app.py` `_run_test_job`：从 job 取 `_breakout`，透传给 `generator.generate_single(..., breakout=job.get("_breakout", False))`。
  突破开启时与现有 planner 路径互斥/共存的处理：突破为真时不依赖 page_plan 的人像决策（突破分支在 generate_single 内部已与
  普通 replace / 角落模特互斥），仍可正常传 grade/page_plan（突破分支优先）。
- [4] 手动冒烟：`.venv/bin/python -m pytest tests/` 确认无回归；启动服务打开 `/test` 勾选开关出一张，
  肉眼确认半身人像从内嵌框顶冲出（此为人工验收，写入执行摘要说明肉眼结果）。

## 验收标准
- `.venv/bin/python -m pytest tests/` 全绿（无回归）
- `/test` 页出现突破式内嵌开关；勾选后出图能看到半身人像从内嵌框顶向上冲出、下半身落在框内
- 不勾选时出图行为与改动前完全一致（零回归）

## 执行摘要
三个代码改动点均已在工作树中落地并逐条核对无误，全量测试跑完（883 passed / 9 failed，9 个失败经 `git stash` 剥离复现确认为既有 WIP，与本 plan 零交集）。执行摘要已回写。


**执行摘要**：把 plan 95 的突破式内嵌手动入参 `breakout` 接到 `/test` 单页测试页——`templates/test.html` 加 checkbox「突破式内嵌（半身冲出框顶）」并随请求体 POST `breakout`；`app.py` `api_test_generate` 读 `bool(data.get("breakout"))` 存进 job 的 `_breakout`；`_run_test_job` 取出透传给 `generate_single(breakout=...)`，与既有 grade/planer 路径共存（突破分支内部已互斥且优先）。默认不勾选路径与改动前逐字等价，零回归。全量测试 883 passed，9 个失败全为工作树既有 WIP（模特后端默认 + 文字视觉回归基线），与本 plan 无交集。肉眼出图验收需真实 GCP + 起服务，无人值守跳过。
