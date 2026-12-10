---
id: 28-random-font-baseline
title: 随机字体底座：font_id 接入选样式链路（批量 + 单项目逐项目随机 + replace 注入）
depends_on: ["27-font-style-library"]
max_retries: 3
---

## 背景 / 目标
有了字体描述库与 `resolve_font`（plan 27），把字体接成与 `text_style_id` / `layout_id` / `bg_prompt_id` 平级的独立维度，先打通「随机」这条路：批量生成时逐项目随机抽一个 `font_id`，透传到渲染入口，在 `text_style_obj = get_text_style(...)` 之后用 `dataclasses.replace(text_style_obj, font_id=...)` 注入。注入是「非空才覆盖」语义——选出 None（如当前空字体库）则完全不动 TextStyle，渲染期沿用模板自带 `font_candidates`，像素零漂移；模板显式写死的 `font_id` 在「本次没选出字体」时被保留。AI 抉择（plan 29）后续只需把选出的 id 喂给同一注入点。

## 具体改动点
- [1] 改 `core/orchestrator.py` `generate_single`：新增可选入参 `font_id: str | None = None`（放在现有命名维度入参附近）。在 `text_style_obj = get_text_style(text_style_id)` 之后追加：`font_id` 非空时 `import dataclasses; text_style_obj = dataclasses.replace(text_style_obj, font_id=font_id)`；为空则不动（零漂移）。确保该注入在 text_style_obj 被下传渲染之前。
- [2] 改 `core/orchestrator.py` recompose 路径（约 922 行解析参数处）：`font_id = params.get("font_id") or meta.get("font_id")`，在 `text_style_obj = get_text_style(text_style_id)` 后做同样的「非空 replace」注入；并把 `font_id` 写入该路径回填快照的字段（与 `text_style_id` 同处，约 1091 行 `"text_style_id": text_style_id,` 旁加 `"font_id": font_id,`），让 recompose 的下次下拉初值一致。
- [3] 改 `app.py` 批量执行函数（`text_style_pool` / `forced_text_style` 一带，约 859 行）：
  - 顶部仿 `text_style_pool` 取 `from core.fonts import valid_font_ids` 得 `font_pool = valid_font_ids()`；取 `forced_font = job.get("_font_id")`（请求显式指定则全批沿用）。
  - 逐项目随机处（约 920 行 `text_style_id = forced_text_style or ...` 旁）加：`font_id = forced_font or (random.choice(font_pool) if font_pool else None)`。空库 → `font_pool` 为 `[]` → `font_id` 为 None → 不注入，零漂移。
  - 把 `font_id=font_id` 透传进 `_generate_product_images(...)` 调用。
- [4] 改 `app.py` `_generate_product_images`（约 756 / 980 行签名）：新增 `font_id: str | None = None` 入参并透传给内部 `generate_single(...)` 调用。
- [5] 改 `app.py` 批量任务创建处：把请求体里的字体选择存进 job（仿 `_text_style` → `job["_font_id"] = (data.get("font_id") or "").strip() or None`，约 2591/2624 行 `_text_style` 一带）；单图 / 重组等 API 入口（约 1571/1695/1798 行 `text_style` 解析处）同样解析 `font_id = (data.get("font_id") or "").strip() or None` 并透传到对应 generate/recompose 调用与回填 meta。
- [6] 新增 / 补充测试 `tests/test_font_inject.py`：直接构造一个 TextStyle，验证「`font_id` 非空 → replace 后 `.font_id` 命中、其余字段不变」「`font_id` 为 None → 原对象不变（零漂移）」。若 orchestrator 注入逻辑难以单测，则抽一个纯函数 `_apply_font_id(style, font_id)` 到 `core/text_style.py` 或 `core/fonts.py` 承载该语义并对其单测。

## 验收标准
- `.venv/bin/python -m pytest tests/test_font_inject.py tests/test_fonts.py tests/test_font_styles.py` 全绿
- `.venv/bin/python -m pytest tests/test_text_style.py tests/test_layouts.py` 全绿（font_id 默认 None，旧行为零漂移）
- 基线快照测试（如 `tests/test_baseline*.py` / 既有渲染回归）全绿：当前空字体库下随机选出 None，输出与重构前像素一致
- `.venv/bin/python -c "import dataclasses; from core.text_style import get_text_style; s=get_text_style(None); print(dataclasses.replace(s, font_id='X').font_id)"` 打印 `X` 不抛异常

## 执行摘要
所有步骤完成，验收全过。

执行摘要：plan 28 把 `font_id` 接成与 `text_style_id` 平级的独立维度，打通「随机选字体」链路。改了 `core/orchestrator.py`（`generate_single` 加 `font_id` 入参 + `get_text_style` 后「非空才 `dataclasses.replace`」注入；recompose 路径解析 + 注入 + meta 回填快照）、`app.py`（批量逐项目随机抽 `font_id`，`_generate_product_images`/`_run_job`/`_run_retry_job` 透传，单图/重试/重组三入口解析 `font_id`，批量创建处落 `job["_font_id"]`），新增 `tests/test_font_inject.py`。

验收：

- `tests/test_font_inject.py + test_fonts.py + test_font_styles.py` → 33 passed
- `tests/test_text_style.py + test_layouts.py` → 70 passed（默认 None 零漂移）
- `tests/test_text_visual_regression.py` → 10 passed（空字体库选出 None，像素与重构前一致）
- one-liner 打印 `X` 不抛异常

```
```
```
```
```
```
```
