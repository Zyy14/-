---
id: 87-grade-planner
title: 页计划器 core/grade_planner.py（级别规则 + 内容探测 → 每页确定决策）
depends_on: [86-grade-registry]
max_retries: 3
---

## 背景 / 目标
把「级别规则 + 内容现实」合成一张确定的**页计划**，是「先规划后生成」的落地点。
planner 在批量并发之前跑一次，产出 `{page_index: PagePlan}`，下游各页据此执行（none
跳过、replace 复用已定位的框不重探 VLM、corner 外放）。本 plan 只做 planner 本体 +
单测，不改 `generate_single`（下一 plan 做），保证可独立验收。

探测成本与现状持平：先用现有 `core/image_utils._largest_embedded_photo_ratio`（纯像素、
免费）粗筛，仅对通过粗筛的候选页调 `core/photo_locator.locate_largest_embedded_photo`
（VLM）拿内嵌框。

## 具体改动点
- [1] 新增 `core/grade_planner.py`，定义 `@dataclass(frozen=True) PagePlan`：
  `person: str`（"none" | "replace" | "corner"）/ `replace_box: tuple | None`
  （内嵌时 VLM 定位框，下游复用不重探）/ `reason: str`（决策原因，可解释/日志）。
  模块 docstring 说明其为「级别规则 + 内容探测的合成结果」。
- [2] 实现探测阶段辅助 `_probe_pages(grade, pages, client) -> dict[int, tuple|None]`：
  返回 `{page_index: replace_box or None}`。逻辑：
  - 若 `grade.allow_replace is False`（5/8 级）→ 直接对所有页返回 None（跳过探测，
    无需内嵌信息）。
  - 否则逐页：先 `_largest_embedded_photo_ratio(page.get("screenshot")) >=
    config.UI_PHOTO_AREA_THRESHOLD` 粗筛；通过者调
    `locate_largest_embedded_photo(client, shot)`，命中且
    `area_frac >= config.UI_PHOTO_AREA_THRESHOLD` 则记 `loc["box_px"]`，否则 None。
    读 `page.get("screenshot")` 作为截图路径（与 `generate_single` 一致）。
- [3] 实现 `plan_pages(grade, pages, client) -> dict[int, PagePlan]`（分配阶段，按
  `page["index"]` 升序消费 `max_personages` 配额）：
  - 5 级（max==0）：全部 `PagePlan("none", None, ...)`。
  - 8 级（allow_corner, allow_replace==False, max==-1）：每页
    `PagePlan("corner", None, ...)`（无上限）。**逐页等价现状**。
  - 6 级（allow_replace, prefer_replace, not allow_corner, max==2）：按页序，有内嵌框
    且配额未尽 → `replace`（带 box）直至配额用尽；无框 / 配额尽 → `none`；**绝不外放**。
  - 7 级（both, prefer_replace, max==3）：按页序，有内嵌框且配额未尽 → `replace`；
    无框但配额未尽 → `corner`（外放兜底）；配额尽 → `none`。
  - 通用配额语义：`max==-1` 视作无上限；`max==0` 全 none；正数按页序截断。
  - 每页 `reason` 写明决策依据（如 "6级:内嵌#1/2"、"7级:无框外放兜底"、"配额已尽"）。
  - 整体计划打一条 info 日志（page_index→person 概览），便于复现排查。
- [4] 新增 `tests/test_grade_planner.py`，用 fake client + fake 探测（monkeypatch
  `grade_planner._largest_embedded_photo_ratio` 与 `locate_largest_embedded_photo`，
  不真调 VLM）：
  (a) 5 级 → 全 none。
  (b) 6 级：3 页里 2 页有内嵌框 → 那 2 页 replace（带各自 box）、无框页 none；
      再造「3 页全有框」→ 只前 2 页 replace、第 3 页 none（配额 2 截断）；断言**无任何
      页是 corner**。
  (c) 7 级：有框页 replace、无框页 corner、总「非 none」页数 ≤3；造「4 页全有框」→
      前 3 页 replace、第 4 页 none。
  (d) **8 级：每页 corner、replace_box 恒 None（零回归锁死断言）**；且断言此路径未调用
      `locate_largest_embedded_photo`（allow_replace False 跳过探测）。
  (e) 配额边界：可内嵌页数 > 上限时按 `page["index"]` 升序截断（乱序输入也按 index 序）。
  （验收：`.venv/bin/python -m pytest tests/test_grade_planner.py`）

## 验收标准
- `.venv/bin/python -m pytest tests/test_grade_planner.py` 全绿
- 代码核对：`plan_pages` 对 8 级输出每页 `person=="corner"`；对 5 级全 `"none"`；
  6 级永不产出 `"corner"`
- `core/grade_planner.py` 探测阶段对 5/8 级不调用 VLM（allow_replace False 早返回）

## 执行摘要
## 执行摘要

按 plan 87「具体改动点」全部落地，新增 planer 本体 + 单测，不改 `generate_single`，可独立验收。

**改了哪些文件**
- **新增 `core/grade_planner.py`**：`PagePlan`（frozen dataclass：`person`/`replace_box`/`reason`）；`_probe_pages`（5/8 级 allow_replace False 整段跳过 VLM，其余先纯像素粗筛再 VLM 定位，命中且面积达标才记框）；`plan_pages`（按 `page["index"]` 升序消费 `max_personages` 配额——5 级全 none、8 级每页 corner 无上限且 box恒 None、6 级有框 replace/无框 none/绝不 corner、7 级有框 replace/无框 corner 兜底/配额尽 none）。每页写 `reason`，整体打一条 info 概览日志。只依赖 stdlib + config + core.grade + 两个探测函数。
- **新增 `tests/test_grade_planner.py`**：8 用例覆盖验收 (a)–(e) 及粗筛跳过，用 monkeypatch 掉粗筛与 VLM，不真调 VLM。

**验收结果**
- `.venv/bin/python -m pytest tests/test_grade_planner.py` → **8 passed**（该venv 原缺 pytest，已补装）
- 代码核对：8 级每页 `person=="corner"`、5 级全 `"none"`、6 级永无 `"corner"`
- 5/8 级探测阶段早返回不调 VLM（用例 spy==[] 坐实）
