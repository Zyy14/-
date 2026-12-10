---
id: 100-grade-redefine-config
title: 分级配置重写——Grade 加 4 新字段 + 缺键兜底 + 重写 5/6/7/8 级数值
depends_on: []
max_retries: 3
---

## 背景 / 目标
按飞书业务口径重定义 5/6/7/8 级（不新增 9 级），并为后续「突破式内嵌接入 planner」铺路。给 `Grade` 加 4 个带默认值的新字段（`replace_style`/`breakout_overshoot`/`breakout_h_align`/`breakout_scale_mul`），`_build_registry` 对旧 JSON 缺键用默认值兜底，然后重写各级数值。注意 8 级 `max_personages` 由 -1 改为 2，是「前两张外放」的落地方式——这是已确认接受的行为变化，不是零回归。

## 具体改动点
- [1] 改 `core/grade.py`：给 `Grade` dataclass 尾部新增 4 个带默认值字段——`replace_style: str = "in_frame"`、`breakout_overshoot: float = 0.30`、`breakout_h_align: str = "center"`、`breakout_scale_mul: float = 1.0`。保持 dataclass 兼容旧构造（新字段都有默认值）。
- [2] 改 `core/grade.py` 的 `_build_registry()`：从 JSON item 读上述 4 个新键，缺键时回落默认值（`item.get("replace_style", "in_frame")`、`item.get("breakout_overshoot", 0.30)`、`item.get("breakout_h_align", "center")`、`item.get("breakout_scale_mul", 1.0)`），保证旧 `grade_config.json` 不炸。
- [3] 改 `core/grade_config.json`：按下表重写 5/6/7/8 级——5级(allow_corner=false, allow_replace=false, max_personages=0, prefer_replace=false, replace_style=in_frame)；6级(allow_corner=false, allow_replace=true, max_personages=2, prefer_replace=true, replace_style=in_frame)；7级(allow_corner=true, allow_replace=true, max_personages=3, prefer_replace=true, replace_style=breakout)；8级(allow_corner=true, allow_replace=false, max_personages=2, prefer_replace=false, replace_style=in_frame)。`DEFAULT_GRADE_ID` 仍为 "8"。6级 corner_scale_mul/corner_overflow_frac 维持现状不动。
- [4] 改 `core/grade_config.json`：各级 `model_prompt_hint` 填实际尺度文本（英文）——5级空串；6级 `"fully dressed, no skin exposure, smaller person footprint fully inside the frame, sunny gentle smile, strongly theme-relevant, no suggestive poses or body language"`；7级 `"fully dressed, no skin exposure, sunny gentle smile only, strongly theme-relevant, no suggestive expressions or body language"`；8级 `"modest theme-appropriate outfit, sunny smile, no suggestive expressions or body language, keep the figure small and not dominating the frame"`。
- [5] 更新/补充 `tests/test_grade.py`：断言 4 个新字段读取正确、缺键默认值兜底（构造一个缺新键的 registry 或 item 验证回落）、5/6/7/8 级数值与新 JSON 一致（含 8 级 max_personages==2、6级 replace_style=="in_frame"、7级 replace_style=="breakout"）（验收：`.venv/bin/python -m pytest tests/test_grade.py`）。

## 验收标准
- `.venv/bin/python -m pytest tests/test_grade.py` 全绿
- `.venv/bin/python -c "from core.grade import get_grade; g=get_grade('7'); print(g.replace_style, g.max_personages, g.model_prompt_hint[:20])"` 输出 7 级为 breakout、max_personages=3、hint 非空
- 缺新键的旧配置能被 `_build_registry` 正常加载并用默认值兜底（有测试覆盖）

## 执行摘要
All acceptance criteria pass. The output confirms `replace_style=breakout`, `max_personages=3`, and non-empty hint.


## 执行摘要

按 plan 100「分级重定义」全部落地，改动 3 个文件（2 源 + 1 测试）。

**改了哪些文件**

- **`core/grade.py`**（步骤 [1][2]）：`Grade` dataclass 尾部（`model_prompt_hint` 之后、`extras` 之前）新增 4 个带默认值的字段——`replace_style: str = "in_frame"`、`breakout_overshoot: float = 0.30`、`breakout_h_align: str = "center"`、`breakout_scale_mul: float = 1.0`。`_build_registry()` 用 `item.get(..., 默认值)` 读这 4 个新键，缺键回落默认值，`breakout_overshoot`/`breakout_scale_mul` 走 `float()` 规整，保证旧 JSON 不炸。

- **`core/grade_config.json`**（步骤 [3][4]）：按表重写四级——
  - 5级：全关，`replace_style=in_frame`，hint 空串。
  - 6级：`allow_replace=true`/`prefer_replace=true`/`max_personages=2`/`replace_style=in_frame`，`corner_scale_mul=0.85`/`corner_overflow_frac=0.0` 维持不动，hint 填 6 级尺度文本。
  - 7级：`allow_corner=true`/`allow_replace=true`/`prefer_replace=true`/`max_personages=3`/`replace_style=breakout`，hint 填 7 级尺度文本。
  - 8级：`allow_corner=true`/`allow_replace=false`/`prefer_replace=false`/`max_personages=2`（由 -1 改为 2，即「前两张外放」的行为变化）/`replace_style=in_frame`，hint 填 8 级尺度文本。
  - `DEFAULT_GRADE_ID` 仍为 "8"。

- **`tests/test_grade.py`**（步骤 [5]）：更新 `test_get_grade_7_both`（补 `replace_style=="breakout"`）、`test_get_grade_8_current_behavior`（`max_personages` 由 -1 改为 2、补 `replace_style=="in_frame"`）；新增 4 个用例——新字段默认值、各级 `replace_style`、各级 `model_prompt_hint` 非空/空、以及缺新键旧配置经 `_build_registry` 用默认值兜底（monkeypatch `_CONFIG_PATH` 到临时旧配置）。

**验收结果**

- `.venv/bin/python -m pytest tests/test_grade.py` → **14 passed**（8 旧 + 6 新/改）。
- one-liner 输出 `breakout 3 fully dressed, no sk`，确认 7 级 `replace_style=breakout`、`max_personages=3`、hint 非空。
- 缺新键旧配置兜底有 `test_build_registry_missing_new_keys_fallback` 覆盖并通过。
