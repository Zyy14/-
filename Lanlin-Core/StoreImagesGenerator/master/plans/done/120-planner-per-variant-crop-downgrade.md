---
id: 120-planner-per-variant-crop-downgrade
title: grade_planner 按套冲突降级 + 配额兜底重算
depends_on: [119-layout-crop-conflict-geometry]
max_retries: 3
---

## 背景 / 目标
换图 box 是**按页定一次**（全套共用），但 `layout_id` 是**按套**分配的（同一页在不同套里
布局可能不同）。所以「这页换图会不会被布局裁切」在不同套里答案不同——判定必须**按套**做。

更关键：`plan_pages` 第三趟兜底（`corner_fallback_when_no_big_photo`）在 planner 阶段就用
`did_big_photo_replace` 定死了「整套有没有大图换图」。若把冲突降级放到单张图生成时（generate_single）
再做，planner 早已认定「这套有大图换图、不用补兜底模特」，实际那张换图却被裁废/降级——最坏
情况整套一个模特都没有、兜底也没触发（正是 6 级要避免的）。所以**冲突降级必须前移进 planner，
并参与整套的配额分配 + 兜底重算**。

做法：把探测（VLM 定位，随截图内容、每项目一次即可）与分配（纯逻辑、按套）解耦。新增按套
入口 `plan_pages_for_variant`，接收「本套各页的实际 layout」，在分配前用 plan 119 的
`is_replace_box_cropped` 把「换图会被本套布局裁切」的页当作**无框**处理，再照常跑两趟配额
分配 + 第三趟兜底。这样 6 级「整套换图全被裁」会正确触发首图外放模特。

本 plan 只改 grade_planner，不改 app.py 接线（plan 121 接）。旧 `plan_pages` 保留、行为不变
（现有 13 个 planner 测试零回归）。

## 具体改动点
- [1] core/grade_planner.py 把探测阶段抽成独立可复用函数：现有 `_probe_pages(grade, pages, client)`
  已是纯探测、返回 `{idx: (box, counts_quota) or None}`，保持不动（它不依赖布局，按套复用同一份探测结果）。
- [2] core/grade_planner.py 把「分配阶段」从 `plan_pages` 抽出为纯逻辑函数
  `_assign_from_probe(grade, ordered_pages, probed) -> dict[int, PagePlan]`：把现有 `plan_pages` 中
  `probed = _probe_pages(...)` 之后的全部分配逻辑（两趟配额 + 第三趟兜底 + `_log_overview`）原样搬入，
  入参改为已探测好的 `probed`。`plan_pages` 改为薄封装：`_assign_from_probe(grade, sorted(pages...), _probe_pages(...))`，
  保证旧调用零行为变化（验收：`.venv/bin/python -m pytest tests/test_grade_planner.py`）。
- [3] core/grade_planner.py 新增 `_apply_crop_downgrade(probed, pages, layout_by_index, canvas_size) -> dict`：
  复制一份 `probed`，对每个有框页 idx，取 `layout_by_index[idx]`（本套该页布局实例），读该页截图原尺寸
  `(W,H)`（用 PIL 打开 `page["screenshot"]`；打开失败/无路径 → 跳过降级，保守保留原框），调
  `core.layouts.is_replace_box_cropped(layout, canvas_size, (W,H), box)`；命中冲突 → 把该页 `probed[idx]` 置
  `None`（等价「无框」，让分配阶段走 corner/none）。返回降级后的 probed 副本。记 INFO 日志说明哪页因布局裁切放弃换图。
- [4] core/grade_planner.py 新增按套入口
  `plan_pages_for_variant(grade, pages, client, layout_by_index, canvas_size=None) -> dict[int, PagePlan]`：
  `canvas_size` 缺省用 `(config.CANVAS_WIDTH, config.CANVAS_HEIGHT)`；先 `_probe_pages`（或接收外部传入的
  已探测结果——见 [5]），再 `_apply_crop_downgrade`，最后 `_assign_from_probe`。`layout_by_index` 为
  `{page_index: Layout 实例}`。这是 plan 121 接线要调的入口。
- [5] core/grade_planner.py 为避免多套重复调 VLM，`plan_pages_for_variant` 增加可选参数
  `probed: dict | None = None`：非 None 则直接复用（跳过 `_probe_pages`），None 则自己探测。plan 121 会在
  项目级探测一次、按套复用（探测结果与布局无关，可安全共享）。同时导出一个显式探测入口
  `probe_pages(grade, pages, client)`（对 `_probe_pages` 的公开薄封装），供 app.py 调用。
- [6] tests/test_grade_planner.py 新增按套降级用例（验收：`.venv/bin/python -m pytest tests/test_grade_planner.py`）：
  用 monkeypatch 掉 `core.layouts.is_replace_box_cropped`（或传入受控的 fake layout_by_index + 打桩裁切函数），
  覆盖：
  - 某有框页在本套布局下被判裁切 → 该页降级为 corner/none（依级别），未被裁的框页仍 replace。
  - 6 级：整套唯一大图换图页被判裁切 → `_apply_crop_downgrade` 后无大图 replace → 第三趟兜底把首页 none
    升为 corner（验证你担心的「6 级整套没换图、首图应外放模特」正确触发）。
  - `probed` 复用：传入预置 probed 时不调 `_probe_pages`（用 spy 确认 VLM 探测函数未被调用）。
  - 打开截图失败/无 screenshot 路径 → 保守保留原框（不误降级），不抛异常。

## 验收标准
- `.venv/bin/python -m pytest tests/test_grade_planner.py` 全绿（旧 13 用例零回归 + 新增按套降级用例）。
- 无回归：`.venv/bin/python -m pytest tests/test_grade_planner.py tests/test_grade.py tests/test_layouts.py` 全绿
  （grade_planner 依赖 grade 规则与 layouts 几何）。
- `.venv/bin/python -c "from core.grade_planner import plan_pages_for_variant, probe_pages, plan_pages; print('ok')"`
  能正常导入打印 ok。

## 执行摘要
（由 Claude 在执行完成后回写，初始留空）
