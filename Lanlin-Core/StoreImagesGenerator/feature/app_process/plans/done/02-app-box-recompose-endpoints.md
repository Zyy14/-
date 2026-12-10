---
id: 02-app-box-recompose-endpoints
title: recompose 解析 app_box + 单张端点 + 批量套用端点
depends_on: [01-app-box-geometry]
max_retries: 3
---

## 背景 / 目标
在 01 提供的几何能力上，让「即时调整」真正能用截图自由框：`recompose_single` 解析并持久化 `app_box`（请求优先→回落 meta→显式选布局则清框，与模特「选预设清框」同构），新增「读当前框」端点、`/api/recompose` 接 `app_box`，并新增**批量套用端点**把一个框一键应用到用户勾选的多张图。全程纯 PIL、零 AI。

## 具体改动点
- 改 `core/orchestrator.py` `recompose_single(rel_path, product_id, params)`：
  - 解析 `app_box`（仿 `model_box` 的 L952-969 写法）：`app_box = params.get("app_box")`；`app_box is None and not params.get("layout_id")` 时回落 `meta.get("app_box")`；三个 `*_frac` 齐全且可转 float 才保留，否则置 None。
  - **关键对称**：请求显式带了 `layout_id`（用户选了布局预设）→ 视为「回到布局默认」，清掉 `app_box`（否则拖过一次后布局下拉被 meta.app_box 永久压制）。这与模特「选 model_spec_id 清 model_box」一致。
  - 把 `app_box`（dict 或 None）透传进 `_finalize_composite(... , app_box=app_box)`（L1019 那处调用）。
  - meta 回写加 `"app_box": app_box`（仿 L1067 的 model_box 回写）：用了框则存、走布局默认则 None。
- 改 `app.py`：
  - `POST /api/recompose`（`api_recompose`）：在解析 `model_box` 之后，多收 `app_box`——`ab = data.get("app_box")`，`isinstance(ab, dict)` 时 `params["app_box"] = ab`（仿 L1537-1539）。
  - 新增 `GET /api/recompose/app_box`（仿 `api_recompose_model_box` L1593）：入参 `product_id` / `rel_path`，越权防护沿用 `rel.startswith(pid/)` + `_safe_output_path`。逻辑：
    - 读 `__app.png` 图层（`ls.app_path`）；不存在 → `{"ok":True,"has_app":False}`。
    - 读 meta；若 `meta.app_box` 三 frac 齐全 → 直接用它当 box（复原上次拖拽），否则用 `app_box_from_dims(config.CANVAS_WIDTH, config.CANVAS_HEIGHT, aw, ah, get_layout(meta.layout_id))` 算当前布局默认框（`aw,ah` 来自 `Image.open(app_path).size`）。
    - 返回 `{"ok":True,"has_app":True,"box":{x_frac,y_frac,w_frac,app_ar},"app_rel":"<pid>/_layers/<stem>__app.png","canvas_w":CANVAS_WIDTH,"canvas_h":CANVAS_HEIGHT}`。截图层直接给前端显示（无需抠图预览，比模特简单）。
  - 新增 `POST /api/recompose/app_box_apply`（JSON）：批量套用。入参 `product_id` / `rel_paths`(list) / `app_box`(dict)。
    - 校验：`product_id` 非空、`rel_paths` 为非空 list、`app_box` 为含三 frac 的 dict，否则 400。
    - 逐个 rel_path **独立越权校验**（`startswith(pid/)` + `_safe_output_path`，任一非法 → 整体 403 或跳过该张并在结果标错，二选一，推荐：非法的标 `{rel_path, ok:False, error:"非法路径"}` 不中断其余）。
    - 每张调 `generator.recompose_single(rel_path, product_id, {"app_box": app_box})`（其余参数缺省回落各自 meta，模特/文字/贴纸原样保留）。
    - 返回 `{"ok":True,"results":[{rel_path, ok, error?, mtime?}...]}`；`mtime` 取重画后文件 mtime 作 cache-buster。
    - 同步执行（纯 PIL，多张也快），不开 job。
- `core/__init__.py` / `generator.py`：`app_box_from_dims` 若需在 app.py 直接 import，从 `core.image_utils` 取即可（已是公开函数），无需额外 re-export；确认 import 路径可用。

## 验收标准
- 起服务后 `GET /api/recompose/app_box?product_id=<pid>&rel_path=<pid>/<file>.png` 返回 `has_app:true` + 合理 `box`（x/y/w_frac 在 0~1 区间、app_ar>0）。无 `__app.png` 的图返回 `has_app:false`。
- `POST /api/recompose` 带 `app_box:{x_frac,y_frac,w_frac}` → 该图截图位置/大小按框变化；meta.app_box 被写入；再 `GET app_box` 返回的 box ≈ 刚提交的值。
- `POST /api/recompose` 带 `layout`（布局 id）不带 app_box → meta.app_box 被清为 null，截图回到布局默认位。
- `POST /api/recompose/app_box_apply` 带 `rel_paths:[A,B]` + `app_box` → A、B 两图截图都按该框重画，返回两条 `ok:true` + 各自 mtime。
- 越权：`app_box_apply` 里混入不属于该 pid 的 rel_path → 该条 `ok:false`，其余正常。
- 全程无 AI 调用（recompose 零 AI 契约不破）：可临时在 AI client import 处加断点或检查日志无生成请求。

## 执行摘要
Plan 02 已完整实现并通过验收。

## 执行摘要

按 plan「具体改动点」全部落地，改动 3 个文件：

**`core/orchestrator.py`（`recompose_single`）**
- 在 model_box 块后新增 `app_box` 解析，与 model_box 完全同构：请求优先 → 缺省回落 `meta.app_box` → 三 `*_frac` 齐全才规范保留，否则 None。
- 对称清框：请求显式带 `layout_id` → 清掉 app_box，回到布局默认。
- 透传 `app_box` 进 `_finalize_composite`（01 已备好形参），meta 回写新增 `"app_box"`。

**`app.py`**
- `POST /api/recompose` 多收 `app_box`。
- 新增 `GET /api/recompose/app_box`（读当前框，无 `__app.png` 返回 `has_app:false`，否则复原 meta 框或算布局默认框）。
- 新增 `POST /api/recompose/app_box_apply`（批量套用，逐张独立越权校验、非法标 false 不中断，返回各自 mtime，纯同步）。

**`tests/test_recompose.py`**：新增 10 个用例覆盖全部验收点。

**验收**：GET 端点 test client 实跑符合契约；10 个新测试 + `test_recompose.py` 共 60 passed，其余套件 309 passed，全程零 AI（`get_client=_boom` 守卫）。唯一的 7 个失败全在 `tests/test_layouts.py`，是工作树里早于本次的 `core/layouts/*` 未提交 WIP（布局预设重命名），与 plan 02 无关、本次未触碰 layouts。
