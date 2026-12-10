---
id: 05-batch-wire
title: 延伸布局接入批量/前端下拉，补跨页延伸的端到端测试
depends_on: [04-preview-script]
max_retries: 3
---

## 背景 / 目标

前面 plan 让延伸布局能渲染、能预览。本 plan 把它接入真实使用路径：批量导入能把延伸布局
配对到相邻页（1→2、3→4）、前端下拉能选到延伸布局，并补端到端测试锁定行为。

事实基线：
- 批量按页布局靠 `app.py::_pick_variant_styles` 产出 `layout_id_by_page` 映射；配对来源是
  `BATCH_LAYOUT_PAIRS`（tuple 交替）/ `BATCH_LAYOUT_SEQUENCES`（list 固定序列）。
- 前端布局下拉数据来自 `list_layouts()`，延伸布局在 plan 01 注册后已自动出现，需确认无副作用。

## 具体改动点

- [1] 改 `app.py`：把「延伸布局 → 接收布局」的相邻配对纳入批量按页布局来源。优先复用现有
  `BATCH_LAYOUT_SEQUENCES`/`layout_id_by_page` 机制（延伸对天然是「上一页延伸布局 + 下一页
  接收布局」的固定序列）；确认接收页能拿到「上一页 layout_id + 上一页 shot」（对接 plan 03
  的约定）。
- [2] 确认前端下拉：延伸布局在 `list_layouts()` 中正常出现、可选中；若延伸布局单独选（不成对）
  会导致无接续来源，给出合理回退（当作普通溢出布局，不报错）。
- [3] 新增/扩展端到端测试（`tests/test_batch_generate.py`）：断言批量抽中延伸序列时，
  `layout_id_by_page` 把延伸布局排到前页、接收布局排到相邻后页，且 generate_single 收到正确
  的按页布局。
- [4] 冒烟：用 plan 04 的预览脚本再看一遍最终配对效果无回退问题。

## 验收标准
- `.venv/bin/python -m pytest tests/test_batch_generate.py` 全绿（含新增的延伸配对端到端断言）
- 无回归：`.venv/bin/python -m pytest tests/test_batch_generate.py tests/test_layouts.py` 全绿
- 前端下拉能看到延伸布局；单独选延伸布局不报错（合理回退为普通溢出）

## 执行摘要
All steps complete and verified.

## 执行摘要

把方案 B 的延伸布局接入真实批量路径 + 前端下拉，并补齐端到端测试。

**改动文件**
- `app.py`：
  - `BATCH_LAYOUT_SEQUENCES` 新增跨页序列 `[phone_extend_right_tilt_left, phone_extend_receive_tilt_left]`（长 2），复用既有 list 序列机制，把延伸页排到 1/3、接收页排到相邻 2/4，形成 1→2、3→4 两组横跨。
  - `_generate_product_images`：建 `shot_by_index` 查表，`_do_one` 按 `index-1` 取上一页 layout_id + 截图，透传 `prev_extend_layout_id / prev_extend_shot / prev_extend_page_index`。并发安全，普通页零影响。
- `tests/test_batch_generate.py`：新增 `_find_extend_sequence()` 辅助 + 两条测试（批量端到端配对断言 + 截图按页透传单元断言）。

**验收结果**
- `pytest tests/test_batch_generate.py` → 28 passed（含新增延伸配对断言）
- 无回归 `tests/test_batch_generate.py tests/test_layouts.py` → 65 passed
- `/api/layouts` 实测四个延伸布局在下拉中；单独选接收布局实测不报错（回退普通溢出）
- 预览脚本冒烟 EXIT=0，量化确认跨页接续可见，临时产物已清理
