---
id: 117-scheduler-config-and-registry
title: 新建 scheduler 配置 + 注册表模块（布局套/布局标记/锚点偏好，含启动校验）
depends_on: []
max_retries: 3
---

## 背景 / 目标

批量生成的参数分配（`app.py` 的 `_pick_variant_styles`）当前各维度互相独立随机，
没有「搭配」约束，纯随机不够美观。本 plan 只做**纯后端新增模块**（零改动现有
调用方，零行为漂移），产出调度器的「大脑」：给定锚点（布局 / grade）返回候选池 /
候选子集的纯决策函数。接线到 `_pick_variant_styles` 留到 plan 118。

设计见 `docs/superpowers/specs/2026-07-14-批量参数调度器-design.md`。核心约定：

- 锚点键 = 布局（layout_id）+ 分级（grade）。锚点间优先级 grade > 布局。
- **稀疏覆盖**：配置只写「需要偏离默认」的项；未提及的布局正常参与混抽、无偏好。
- 布局候选池**从 `list_layouts()` 动态拉**，不在配置里写死布局清单。
- **布局套**：任意成员数命名布局组，按页顺序循环铺开（现有 `BATCH_LAYOUT_PAIRS` 的推广）。
- **set_only 布局**：不作为单布局候选，只能作为套成员出现。
- **grade exclude_layouts**：整套排除（套里含一个被禁布局则整套不参与）。
- **单一真源 / 防腐**：启动校验配置引用的 id 是否真实存在，失效则 WARNING 并忽略该条。

## 具体改动点

- [1] 新增 `core/scheduler_config.json`：纯数据配置，含四块——
  `layout_sets`（数组，每项 `{"id":..., "members":[layout_id,...]}`，把 `app.py`
  的 `BATCH_LAYOUT_PAIRS` 三对迁移进来作为初始 layout_sets）、
  `layout_flags`（`{layout_id: {"set_only": bool}}`，初始可留空对象）、
  `grade_prefs`（`{grade_id: {"exclude_layouts":[...], "<dim>":[...]}}`，初始留空对象）、
  `layout_prefs`（`{layout_id: {"<dim>":[...]}}`，初始留空对象）。维度键名固定为
  `text_style` / `font` / `frame_style` / `bg_prompt` / `palette`。

- [2] 新增 `core/scheduler.py`，启动读一次 config 构建注册表 + 纯决策函数（照
  `core/grade.py` 的 `_CONFIG_PATH` + `_build_registry` 范式；用 `logging` 记 WARNING）：
  - `_load_config()`：读 `scheduler_config.json`；文件缺失 / 解析失败 → WARNING +
    退化为空配置 `{}`（等价现状纯随机），不抛。
  - `_build_registry()`：解析 config 成内部结构，并做**启动校验**——
    校验 `layout_sets` 成员、`layout_flags` 键、`grade_prefs` 的 `exclude_layouts`
    与键、`layout_prefs` 键引用的 layout_id 是否在 `core.layouts.list_layouts()` 中；
    `grade_prefs` 键是否在 `core.grade` 注册表中。失效 id → WARNING 并**忽略该条**
    （layout_sets 若含失效成员则丢弃整个 set；prefs 里失效维度 id 逐个 grep 各维度
    `list_*` 校验，失效则从子集剔除）。校验不崩溃。
  - `resolve_layout_pool(grade_id) -> list`：返回过滤后的候选池（str + tuple 混合，
    tuple = 布局套成员元组）。构造顺序严格按 design「候选池构造逻辑」：
    `[所有单布局(list_layouts())] + [所有布局套(tuple)]`
    → 剔除 `set_only` 单布局（套成员保留）
    → 按该 grade 的 `exclude_layouts` 剔除命中单布局 + **整套排除**含被禁成员的套
    → 若结果为空（极端配置）→ WARNING 且回退「不按 grade 排除」的全池，保证能出图。
    `grade_id` 为 None → 不做 grade 排除。
  - `resolve_dimension(dim, layout_id, grade_id) -> list | None`：按决策链
    `grade 偏好 > 布局偏好` 返回候选子集；两者都无 → 返回 None（= 无偏好，交回兜底
    随机）。返回的子集里失效 id 已在 build 期剔除。
  - `list_layout_sets() -> list`：返回注册的布局套（供 118 / 调试用）。
  - 说明：本模块不做任何 IO（除启动读 config）、不生成图片、不 import app。

- [3] 新增 `tests/test_scheduler.py`：喂临时/monkeypatch 配置 + 锚点，断言——
  `resolve_layout_pool` 的 set_only 剔除（单布局候选无它、但它仍出现在某 tuple 里）、
  整套排除（grade 排除某成员 → 含它的 tuple 整个消失）、grade=None 不排除、
  空池回退（配置把所有单布局都排除+无套 → 回退全池并 WARNING）、
  失效 id 忽略（config 引用不存在的 layout_id → 该条被忽略且不崩）、
  `resolve_dimension` 的决策链（grade 偏好覆盖布局偏好、只有布局偏好时取布局、
  两者皆无返回 None）、缺失配置文件退化空配置。
  （验收：`.venv/bin/python -m pytest tests/test_scheduler.py`）

## 验收标准

- `.venv/bin/python -m pytest tests/test_scheduler.py` 全绿
- 无回归（本 plan 零改动现有调用方，验证现有布局/分级注册未被打断）：
  `.venv/bin/python -m pytest tests/test_scheduler.py tests/test_layouts.py tests/test_batch_grade.py` 全绿
- `.venv/bin/python -c "from core import scheduler; print(scheduler.resolve_layout_pool('8'))"`
  能打印出候选池（不报错），且 `python scripts/plan_runner.py lint` 通过

## 执行摘要
All steps complete and verified.

## 执行摘要

按 plan 117「批量参数调度器 - config 与注册表」完整实现，纯后端新增模块，零改动现有调用方、零行为漂移。

**改动文件（全部新增）：**
- `core/scheduler_config.json`：纯数据配置。`layout_sets` 迁入 app.py 的 3 对 `BATCH_LAYOUT_PAIRS`（命名为 top_bottom_bleed / tilt_left_pair / tilt_right_pair）；`layout_flags` / `grade_prefs` / `layout_prefs` 初始留空对象（等价现状纯随机）。
- `core/scheduler.py`：照 `core/grade.py` 的 `_CONFIG_PATH` + `_build_registry` 范式。含 `_load_config`（缺失/解析失败 → WARNING + 退化空配置不抛）、`_build_registry`（启动校验 layout_sets 成员/layout_flags 键/grade_prefs 键与 exclude_layouts/各维度 id，失效 → WARNING 并忽略该条，含失效成员的套整个丢弃）、`resolve_layout_pool`（set_only 剔除 + 整套排除 + 空池回退全池）、`resolve_dimension`（决策链 grade > 布局，皆无返回 None）、`list_layout_sets`。维度键固定 `text_style/font/frame_style/bg_prompt/palette`（palette 合法 id = 配色索引字符串，源自 `prompt_builder.BACKGROUND_PALETTES`）。不做 IO、不生图、不 import app。
- `tests/test_scheduler.py`：11 用例覆盖 set_only 剔除、整套排除、grade=None 不排除、空池回退、失效 id 忽略、决策链三态、缺失配置退化。

**验收结果：**
- `pytest tests/test_scheduler.py`：11 passed
- 无回归 `test_scheduler + test_layouts + test_batch_grade`：54 passed
- `python -c "from core import scheduler; print(scheduler.resolve_layout_pool('8'))"`：正常打印候选池（13 单布局 + 3 套 tuple）
- `python scripts/plan_runner.py lint`：3 个 plan 全部合规
