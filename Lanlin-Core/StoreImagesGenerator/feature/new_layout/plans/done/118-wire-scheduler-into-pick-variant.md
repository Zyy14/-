---
id: 118-wire-scheduler-into-pick-variant
title: 把 scheduler 接入 _pick_variant_styles（布局池+各维度候选子集，保 UI 显式优先）
depends_on: [117-scheduler-config-and-registry]
max_retries: 3
---

## 背景 / 目标

plan 117 已产出 `core/scheduler.py` 的纯决策函数。本 plan 把它接进 `app.py` 的
批量参数分配点 `_pick_variant_styles`，让随机发生在「好看的子集」内，同时严格保住
既有不变式：**UI 显式选择永远最优先**，未指定维度才交调度器，调度器无偏好时回落
到现有 `_dedup_picker` 随机去重（零行为漂移的默认路径）。

设计见 `docs/superpowers/specs/2026-07-14-批量参数调度器-design.md`。决策链：
```
入口1(手动): UI 显式 > grade 偏好 > 布局偏好 > 兜底随机
入口2(批量):  —      > grade 偏好 > 布局偏好 > 兜底随机
```
布局偏好键 = 当页最终确定的 layout_id，故各维度需在**逐页 layout 确定之后**解析。
`_pick_variant_styles` 现在是「按套」选一次布局 + 各维度；布局套铺页后同一套内不同页
layout 可能不同——本 plan 保持现有「套级选维度」的粒度（维度仍按套定，不细化到页级），
仅把布局池来源与维度候选子集换成 scheduler 产出，避免过度扩大改动面。布局偏好的
layout_id 取该套的代表 layout（`layout_id`，即 tuple 首成员或单布局本身），与现有
「套级一套维度」语义一致。

## 具体改动点

- [1] 改 `app.py` `_run_batch_job`（约 app.py:1014-1023）与 `_run_job` 单项目分支
  （约 app.py:940-946）里构造 `layout_choices` 的地方：布局候选池从硬编码
  `layout_ids + BATCH_LAYOUT_PAIRS` 改为 `scheduler.resolve_layout_pool(grade_id)`
  （grade_id 取该任务已解析的 grade；单项目分支若无 grade 传 None）。
  `BATCH_LAYOUT_PAIRS` 常量保留定义（117 已把数据迁进 config，此处常量可留作兼容/
  测试引用，不再作为池来源）。传入 `_pick_variant_styles` 的 `layout_choices` 即此池。

- [2] 改 `app.py` `_pick_variant_styles`（app.py:658-729）：新增可选参数
  `grade_id: str | None = None`。在每个自由维度（text_style / font / bg_prompt /
  palette / frame_style）取值处，改为「先问 scheduler 收窄池，再随机」：
  - 对该维度调 `scheduler.resolve_dimension(dim, layout_id, grade_id)`；返回非 None
    子集 → 用它建一个临时 `_dedup_picker` 抽；返回 None → 用原全池 picker（现状）。
  - **UI 显式优先不变**：`forced_text_style` / `forced_font` / `forced_frame_style`
    非空时仍全套沿用，早于 scheduler；`color_family` 非 auto 时 palette 仍走
    `resolve_palette_index`，早于 scheduler。即显式 > scheduler > 兜底随机。
  - frame_style 现状固定 "auto"：改为「forced 优先 → 否则 scheduler 有偏好则用其子集
    抽 → 否则维持 "auto"」（无偏好时零漂移）。
  - layout_id 用该套已抽定的代表布局（tuple 则首成员），作为 resolve_dimension 的键。
  - 维度键名与 117 config 对齐：`text_style`/`font`/`frame_style`/`bg_prompt`/`palette`。

- [3] `_pick_variant_styles` 的两个调用点（app.py:952、app.py:1082）传入 `grade_id`。

- [4] 更新/新增 `tests/test_batch_generate.py` 用例：
  - 保留并确认既有不变式测试仍绿（explicit_text_style_uniform / explicit_color_family
    _uniform / auto_distinct_across_variants / alternates_layout_pair_per_page 等）。
  - 新增：scheduler 有 grade 偏好时该维度只在偏好子集内取值；scheduler 无偏好时
    退回全池随机（monkeypatch `scheduler.resolve_dimension` 返回 None → 行为同现状）；
    `resolve_layout_pool` 被排除的布局不出现在结果 layout_id 里。
  - 用 monkeypatch 打桩 `app.scheduler` 的两个 resolve 函数，隔离 117 的真实 config。
  （验收：`.venv/bin/python -m pytest tests/test_batch_generate.py tests/test_batch_grade.py`）

## 验收标准

- `.venv/bin/python -m pytest tests/test_batch_generate.py tests/test_batch_grade.py tests/test_scheduler.py` 全绿
- 无回归（`_pick_variant_styles` 与批量布局分配的直接上游）：
  `.venv/bin/python -m pytest tests/test_batch_generate.py tests/test_batch_grade.py tests/test_layouts.py tests/test_generate_single_page_plan.py` 全绿
- 空配置（117 初始 config 无 prefs）下 `_pick_variant_styles` 行为与改动前一致：
  既有 explicit / distinct / pair 交替用例全绿即为证

> 注：本 plan 完成即达成「框架搭好 + 默认无偏好（等价现状）」的目标。真实搭配偏好
> **不在 plan 内填**，将来按需直接改 `core/scheduler_config.json` 数据即可（填写
> 示例见 design 文档），无需新 plan。

## 执行摘要
All steps complete and verified.

## 执行摘要

按 plan 118「把调度器接进 `_pick_variant_styles`」完整实现，严格保住既有不变式：UI 显式最优先、调度器无偏好时零行为漂移。

**改动文件：**
- `app.py`：
  - 顶部新增 `from core import scheduler`。
  - `_run_batch_job`（批量分支）：`layout_choices` 从硬编码 `layout_ids + BATCH_LAYOUT_PAIRS` 改为 `scheduler.resolve_layout_pool(job_grade_id)`。`BATCH_LAYOUT_PAIRS` 常量保留作兼容/测试引用。
  - `_run_job` 单项目分支：非显式布局时 `layout_choices` 改为 `scheduler.resolve_layout_pool(None)`；显式 layout 仍收窄成 `[layout_id]`。
  - `_pick_variant_styles`：新增可选参数 `grade_id`。各自由维度（text_style/font/frame_style/bg_prompt/palette）改为三级决策链「显式(forced_*/命名色系) > `scheduler.resolve_dimension(dim, layout_id, grade_id)` 收窄子集 > 兜底全池随机」。frame_style 无偏好时回落 "auto"（零漂移）；palette 子集 id 是索引字符串，转 int 后供 picker。layout_id 用该套代表布局（tuple 首成员）作键。
  - 两个调用点分别传 `grade_id=job_grade_id`（批量）/ `grade_id=None`（单项目）。
- `tests/test_batch_generate.py`：新增 5 个用例——grade 偏好收窄子集内取值、所有维度 None 回落全池随机（含 frame_style 回 "auto"）、palette 子集索引转换、forced 优先于调度器、`resolve_layout_pool` 排除的布局不出现在批量结果。均用 monkeypatch 打桩隔离真实 config。

**验收结果：**
- `test_batch_generate + test_batch_grade + test_scheduler`：47 passed
- 无回归 `test_batch_generate + test_batch_grade + test_layouts + test_generate_single_page_plan`：77 passed
- `import app` 无报错；空配置下 `resolve_dimension` 所有维度返回 None，证明零漂移；既有 explicit/distinct/pair 交替用例全绿。
