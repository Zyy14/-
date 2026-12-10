---
id: 86-grade-registry
title: 级别注册表 core/grade.py + grade_config.json（5/6/7/8 级策略包）
depends_on: []
max_retries: 3
---

## 背景 / 目标
上架图当前对「右下角外放模特 + 截图内嵌人像替换」采用固定策略（等价文档定义的
「8级」）。业务需要按项目设定不同**级别**——级别是一个命名的「策略包」，本质是
「维度→预设值」的配置表，不同级别对人像的呈现策略不同（是否放、放几页、外放/内嵌、
人物占比、prompt 尺度偏好）。

本 plan 只建**级别注册表**这一层数据抽象，仿项目已成熟的注册表范式
（`core/model_spec.py` / `core/model_backend.py` / `core/text_style.py`：frozen
dataclass + 预设字典 + `get_/list_`），落地 5/6/7/8 级的数值配置。不接管线（后续
plan 做），保证本步纯数据、可独立单测。

## 具体改动点
- [1] 新增 `core/grade_config.json`：级别配置数据（配置驱动，改级别不改代码）。
  含 5/6/7/8 四级，每级字段：`label` / `allow_corner` / `allow_replace` /
  `max_personages` / `prefer_replace` / `corner_scale_mul` / `corner_overflow_frac`
  / `model_prompt_hint` / `extras`。数值用设计文档「配置数据初稿」：
  - 5：`allow_corner=false, allow_replace=false, max_personages=0, prefer_replace=false, corner_scale_mul=1.0, corner_overflow_frac=null, model_prompt_hint="", extras={}`
  - 6：`allow_corner=false, allow_replace=true, max_personages=2, prefer_replace=true, corner_scale_mul=0.85, corner_overflow_frac=0.0, model_prompt_hint="", extras={}`
  - 7：`allow_corner=true, allow_replace=true, max_personages=3, prefer_replace=true, corner_scale_mul=1.0, corner_overflow_frac=null, model_prompt_hint="", extras={}`
  - 8：`allow_corner=true, allow_replace=false, max_personages=-1, prefer_replace=false, corner_scale_mul=1.0, corner_overflow_frac=null, model_prompt_hint="", extras={}`
  label 用中文（如「8级 — 每页外放（现状）」）。
- [2] 新增 `core/grade.py`：定义 `@dataclass(frozen=True) Grade`，字段与
  `grade_config.json` 键一一对应（`id` / `label` / `allow_corner` / `allow_replace`
  / `max_personages: int` / `prefer_replace` / `corner_scale_mul: float` /
  `corner_overflow_frac: float | None` / `model_prompt_hint: str` / `extras: dict`）。
  模块 docstring 说明「每字段=一个维度，加维度=加字段；extras 承接某级别特有配置；
  max_personages 语义：0=不放、-1=无上限、正数=页数上限」。模块只依赖标准库
  （`json` / `pathlib` / `dataclasses`），不 import PIL / 生图客户端。
- [3] 在 `core/grade.py` 内加载 `grade_config.json` 构建 `_GRADES: dict[str, Grade]`
  （启动时读一次），定义 `DEFAULT_GRADE_ID = "8"`；提供：
  - `get_grade(grade_id: str | None) -> Grade`：None/空/未知一律回落
    `DEFAULT_GRADE_ID`（仿 `get_model_spec` / `get_model_backend`），保证存量项目
    行为不变。
  - `list_grades() -> list[dict]`：`[{id, label}, ...]`，顺序即 JSON 声明顺序（前端
    下拉顺序），确保 `list` 保序（用 dict 插入序或按 "5","6","7","8" 排序）。
- [4] 新增 `tests/test_grade.py`：
  (a) `get_grade` 回落：`None` / `""` / `"9"`（未知）/ `"abc"` 均返回 `id=="8"` 的
      Grade；`get_grade("5")` / `"6"` / `"7"` 返回对应级别且字段数值与配置一致
      （断言 5 级 `max_personages==0 and not allow_corner and not allow_replace`、
      6 级 `corner_scale_mul==0.85 and corner_overflow_frac==0.0 and prefer_replace`、
      8 级 `max_personages==-1 and allow_corner and not allow_replace`）。
  (b) `list_grades()` 返回顺序为 `["5","6","7","8"]`，每项含 `id` 与 `label`。
  (c) `Grade` 为 frozen（尝试赋值抛 `FrozenInstanceError`）。
  （验收：`.venv/bin/python -m pytest tests/test_grade.py`）

## 验收标准
- `.venv/bin/python -m pytest tests/test_grade.py` 全绿
- `.venv/bin/python -c "from core.grade import get_grade, list_grades; print(get_grade(None).id, [g['id'] for g in list_grades()])"`
  输出 `8 ['5', '6', '7', '8']`
- `core/grade.py` 不 import PIL / 任何生图客户端（`grep -n "import" core/grade.py`
  仅见标准库）

## 执行摘要
全部完成，验收通过。

## 执行摘要

按 plan 86「具体改动点」全部落地，新增上架图人像策略分级注册表这一层纯数据抽象，仿项目成熟的注册表范式（`model_spec` / `model_backend` / `text_style`），新增 **3 个文件**，不接管线、纯数据可独立单测。

**改了哪些文件**

- **[1] 新增 `core/grade_config.json`**：配置驱动的级别数据，含 5/6/7/8 四级，每级 9 个字段，数值严格照设计文档「配置数据初稿」。label 用中文（如「8级 — 每页外放（现状）」）。5 级全关（`max_personages=0`）、6 级内嵌换人（`corner_scale_mul=0.85, corner_overflow_frac=0.0, prefer_replace`）、7 级外放+内嵌并存（限 3 页）、8 级现状每页外放（`max_personages=-1, allow_corner, 不 allow_replace`）。
- **[2] 新增 `core/grade.py`**：`@dataclass(frozen=True) Grade`，字段与 JSON 键一一对应（`corner_overflow_frac: float | None`、`extras: dict`）。模块 docstring 说明每字段=一个维度、`max_personages` 语义（0/-1/正数）与 `corner_overflow_frac=None` 沿用 model_spec 默认出血。**只依赖标准库**（json / dataclasses / pathlib），不 import PIL 或任何生图客户端。
- **[3] `core/grade.py` 内**：启动时读一次 `grade_config.json` 建 `_GRADES`（保序），`DEFAULT_GRADE_ID="8"`；`get_grade(None/空/未知 → 回落 8 级)`、`list_grades() → [{id,label}]` 保 JSON 声明顺序。
- **[4] 新增 `tests/test_grade.py`**：10 用例覆盖回落（None/""/"9"/"abc" → 8）、5/6/7/8 各级字段数值断言、`list_grades()` 顺序与结构、`Grade` frozen（FrozenInstanceError）。

**验收结果**

- `python -m pytest tests/test_grade.py` → **10 passed** ✅
- one-liner → 输出 `8 ['5', '6', '7', '8']` ✅
- `grep import core/grade.py` → 仅 `json` / `dataclasses` / `pathlib`（另一命中是 docstring 文字），无 PIL / 生图客户端 ✅
