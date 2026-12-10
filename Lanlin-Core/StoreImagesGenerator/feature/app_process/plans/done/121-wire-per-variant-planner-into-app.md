---
id: 121-wire-per-variant-planner-into-app
title: app.py 三路径接线——按套喂布局给 planner、按套取 page_plans
depends_on: [120-planner-per-variant-crop-downgrade]
max_retries: 3
---

## 背景 / 目标
plan 120 已让 planner 能按套（给定本套各页 layout）做冲突降级 + 配额兜底重算。本 plan 把它
接进 app.py 的三条生成路径，使「换图被布局裁切」在整套层面正确处理（含 6 级首图外放兜底）。

核心变化：产物从**按页** `page_plans`（`{page_index: PagePlan}`）变为**按套** `page_plans_by_variant`
（`{variant: {page_index: PagePlan}}`），因为不同套布局不同、planner 结果不同。探测（VLM）在项目级
只做一次、按套复用（探测与布局无关）。planner 任何异常仍回落旧逻辑（`page_plans_by_variant=None`，
generate_single 不传 page_plan → 走旧启发式），保证零回归、不中断整批。

关键前置事实（已核实）：
- 每套各页的 layout 由 `variant_styles[v]` 决定：`page_layout_id = (v_layout_by_page or {}).get(page_index, v_layout_id)`
  （见 `_generate_product_images` 内 `_do_one` 的 app.py:841）。构造 `layout_by_index` 要复用同一回落规则。
- 画布尺寸 = `(config.CANVAS_WIDTH, config.CANVAS_HEIGHT)`（1290×2796）。
- 批量路径 app.py:1146、单项目路径 app.py:1719 现各调一次 `plan_pages`；重试路径 app.py:1227 走
  `generator.generate_single` 但**不传 page_plan**（重试是单张显式参数，本就无 planner）——本 plan 不给重试
  加 planner（单张重试保持旧行为），只需确认其调用不受签名变更影响。

## 具体改动点
- [1] app.py `_generate_product_images`：签名把 `page_plans: dict | None = None` 改为
  `page_plans_by_variant: dict | None = None`（`{variant: {page_index: PagePlan}}`）。在 `_do_one` 里按当前
  task 的 variant 取本套 plan：`vplan = (page_plans_by_variant or {}).get(variant)`，再
  `page_plan=(vplan or {}).get(page["index"])` 传给 `generate_single`（替换现 app.py:858 的按页取法）。
  task 元组已含 variant（app.py:834 解包首元素），无需改 task 结构。
- [2] app.py 批量路径（约 app.py:1142-1169 那段 try）：把「项目级跑一次 planner」改为
  「项目级探测一次 + 逐套分配」。具体：
  - `probed = grade_planner.probe_pages(eff_grade, product["pages"], config.get_client())`（每项目一次 VLM）。
  - 对每个 variant v：用 `variant_styles[v]` 按 [4] 的 helper 构造 `layout_by_index`，调
    `grade_planner.plan_pages_for_variant(eff_grade, product["pages"], client, layout_by_index, probed=probed)`，
    汇成 `page_plans_by_variant[v]`。`variant_styles` 为 None（无按套维度）时，用统一 layout 构造单一
    `layout_by_index` 并对所有 variant 复用同一 plan（退化为旧「全套同 plan」）。
  - 异常整体 try 包住，失败则 `page_plans_by_variant=None` + WARNING（沿用现有回落语义）。
  - 传参从 `page_plans=page_plans` 改为 `page_plans_by_variant=page_plans_by_variant`。
- [3] app.py 单项目路径（约 app.py:1711-1737）：同 [2] 的改造——探测一次 + 逐套 `plan_pages_for_variant`，
  产出 `page_plans_by_variant`，传给 `_generate_product_images`（此路径若也走 `_generate_product_images`）
  或按其实际调用形态对齐。若该路径是单套/单张直调 `generate_single`（app.py:1731 `page_plan=`），则构造该套
  `layout_by_index` 调 `plan_pages_for_variant` 取回按页 plan、按 page_index 取用（保持单路径语义）。
  执行时先读这段实际代码确认调用形态再改。
- [4] app.py 新增内部 helper `_layout_by_index_for_variant(vs, pages, fallback_layout_id) -> dict`：
  复用 `_do_one` 里的回落规则，对每页算 `page_layout_id`，用 `core.layouts.get_layout(page_layout_id)` 转成
  Layout 实例，返回 `{page_index: Layout}`。`vs` 为 None 时全页用 `get_layout(fallback_layout_id)`。
- [5] tests/test_batch_generate.py / test_batch_grade.py 新增/调整用例
  （验收：`.venv/bin/python -m pytest tests/test_batch_generate.py tests/test_batch_grade.py`）：
  - `_generate_product_images` 接收 `page_plans_by_variant` 时，按 variant 正确取到各套 plan 并透传给
    generate_single（可 monkeypatch generate_single 记录收到的 page_plan，断言按套区分）。
  - 6 级端到端（打桩探测 + 打桩裁切）：某套里唯一大图换图页被判裁切 → 该套 planner 产出里首页升为 corner
    （验证按套兜底在接线后仍成立）。
  - 回归：`page_plans_by_variant=None`（planner 失败回落）时，generate_single 收到 `page_plan=None`，
    行为同旧启发式路径。
  - 单项目/重试路径：确认签名变更后仍可正常调用、重试路径不因改动报错（重试不带 planner，page_plan 仍 None）。

## 验收标准
- `.venv/bin/python -m pytest tests/test_batch_generate.py tests/test_batch_grade.py` 全绿。
- 无回归：`.venv/bin/python -m pytest tests/test_batch_generate.py tests/test_batch_grade.py tests/test_grade_planner.py tests/test_grade.py` 全绿。
- `.venv/bin/python -c "import app; print('import ok')"` 无语法/导入错误。

## 执行摘要
（由 Claude 在执行完成后回写，初始留空）
