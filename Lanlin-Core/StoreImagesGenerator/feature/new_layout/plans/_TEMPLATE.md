---
id: 01-slug
title: 一句话描述这个 plan 做什么
depends_on: []
max_retries: 3
---

## 背景 / 目标
（为什么做这件事，一两句说清动机和目标）

## 具体改动点
- [1] 新增 path/to/new.py：……（验收：`.venv/bin/python -m pytest tests/test_new.py`）
- [2] 改 path/to/file.py：……
- [3] ……

<!--
说明（不会被执行，可删）：
- 用 `- [N]` 给每个步骤稳定编号（N 从 1 起，编号一旦写定就别改，改了断点续传会对不上）。
- 编号步骤支持「步骤级断点续传」：执行被打断后重跑，已完成的步骤不会重做（详见 _RULES.md）。
- 能给独立验收命令的步骤，就在该步行内写明（如上面的「验收：…」），让 claude 打完成标记前先自检。
- 不写编号（仍用普通 `- ` bullet）也能跑，只是退化为「整体重跑」，没有步骤级续传。
-->


## 验收标准
<!-- 只列本 plan「改动模块 + 其直接上游」对应的测试文件，禁止裸 `pytest` 全量。详见 _RULES.md「测试范围规则」。 -->
- `.venv/bin/python -m pytest tests/test_xxx.py` 全绿
- 无回归：`.venv/bin/python -m pytest tests/test_xxx.py tests/test_<直接调用方>.py` 全绿
- 运行 xxx 能看到 ……

## 执行摘要
（由 Claude 在执行完成后回写，初始留空）
