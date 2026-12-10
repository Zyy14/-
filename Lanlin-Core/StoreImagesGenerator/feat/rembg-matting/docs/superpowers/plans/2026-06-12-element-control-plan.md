# 实现计划：生成时元素级控制 + 人物图本地覆盖

- 日期：2026-06-12
- 对应设计：`docs/superpowers/specs/2026-06-11-element-control-design.md`
- 分支基线：`feat/multi-layout`
- 约束：一键全量生成行为零漂移（无 `page_overrides` + 无人物图 ≡ 当前输出逐像素一致）

## 事实校准（实现前已逐行核对）

读码确认的若干关键点，直接决定下面的写法：

1. **`should_force_corner_model` 当前恒返回 `True`**（`core/image_utils.py:85-89`，已被改成「所有图强制贴角落模特」）。
   因此三态里 `auto` 的语义 = 调用该函数 = 当前恒为 True。`on`/`off` 显式覆盖。
2. **`model_ref` 在 step 2（屏内换人）与 step 4c（角落模特）共用**（`orchestrator.py:164-176, 235, 352`）。
   覆盖一次即两处生效，与设计 B 一致。
3. **livia 走特例**（`orchestrator.py:166-172`）：硬编码 `model_ref` + `PERSON_MODE_OVERLAY`。
   人物图覆盖必须凌驾于 livia 特例之上（用户上传优先），无上传时保持 livia 现状。
4. **角落模特 AI 生成在 step A**（`orchestrator.py:337-347`），产物 `generated_corner` 传给
   `_finalize_composite(corner_model_path=...)`。`_finalize_composite` 内：
   - 优先 `corner_model_path`（AI 白底）→ `_paste_corner_model(use_white_removal=True)`
   - 回退 `model_ref` → `_paste_corner_model(use_white_removal=False)`（BFS 抠图 `_extract_model_subject`）
   （`image_utils.py:1077-1085`）
5. **贴纸在 `_finalize_composite` 内调 `_overlay_foreground_elements`**，门控是 `product/page is not None`
   （`image_utils.py:1086-1090`）。要做开关需新增显式参数，不能靠传 None（语义不清）。
6. **文案在 `orchestrator.py:364-383` 调 `text_overlay.add_headline`**，门控是 try 块恒执行。
7. **背景上传链路已存在**，可逐字仿写：
   - 存储：`app.py::_save_or_keep_bg` + `api_upload`（`bg_1..4` / `bg_global`），写 `meta.json`。
   - 解析：`_project_to_product` 把文件名转绝对路径（`page["background"]` / `product["background_global"]`）。
   - 透传：`/api/generate`→`_run_job`→`generate_single(background_source=...)`；`/api/retry`→`_run_retry_job`。
   - 前端：`saveProject()` FormData 追加 `bg_*`；payload 带 `background_source`；`syncBgSourceUI()` 联动显隐。
8. **`generate_single` 现有签名止于 `background_source`**（`orchestrator.py:142-149`）。
9. `_paste_corner_model` 当前两种模式：`use_white_removal=True`（`_remove_white_background`）/
   `False`（`_extract_model_subject`）。两者都会动 alpha；上传图「不抠图」需要**第三条不处理**的分支。

## 总体数据流

两条独立链路（与设计 C 一致）：

- **显隐开关**：前端收集 `page_overrides = {页号: {headline, stickers, corner_model, screen_replace}}`
  → `/api/generate` JSON → job dict → `_run_job` → 按页取 `generate_single(overrides=本页dict)`。
- **人物图**：`/api/upload` 落盘 `uploads/<pid>/model_<i>.<ext>` / `model_global.<ext>` → `meta.json`
  → `_project_to_product` 转绝对路径（`page["model_override"]` / `product["model_global"]`）
  → `generate_single` 内三级解析为最终 `model_ref`。

**显隐三态持久化**（本次新增决策，覆盖设计文档「不持久化」的初版取舍）：
四个开关随 `saveProject()` 以 `page_overrides`（JSON 字符串）一并经 `/api/upload` 落盘到
`meta.json` 每页的 `page["overrides"]`。precedence：生成/重试请求里的 `page_overrides`（实时 UI）优先；
该页请求缺省时回落已持久化的 `page["overrides"]`。因 UI 会先用持久化值回填再编辑，二者通常一致；
回落仅作兜底。重新打开项目时 `fillUploadForm` 从 `pg.overrides` 恢复四个 select。

一键生成 ≡ `page_overrides` 缺省/空 + 无持久化 override + 无人物图覆盖 ⇒ 所有解析函数返回「auto/默认」 ⇒ 与现状一致。

---

## 第 1 步：纯函数模块 + 测试（先测试）

新建 `core/overrides.py`，集中所有可纯测的解析/映射逻辑（无网络、无 PIL，只依赖 `pathlib`）。

```python
# core/overrides.py
from __future__ import annotations
from pathlib import Path
from .prompt_builder import PERSON_MODE_REPLACE, PERSON_MODE_OVERLAY

# 合法枚举；越界值一律按缺省处理（设计「错误处理」第 4 条）
def resolve_toggle(value, default: bool = True) -> bool:
    """headline / stickers：on/off，缺省 default。"""
    if value == "on":  return True
    if value == "off": return False
    return default

def resolve_tristate(value, auto_value: bool) -> bool:
    """corner_model：auto/on/off。auto 返回启发式 auto_value。"""
    if value == "on":  return True
    if value == "off": return False
    return auto_value  # "auto" 或非法

def resolve_person_mode_override(value, auto_mode: str) -> str:
    """screen_replace：on→replace, off→overlay, auto/非法→auto_mode。"""
    if value == "on":  return PERSON_MODE_REPLACE
    if value == "off": return PERSON_MODE_OVERLAY
    return auto_mode

def resolve_model_override(page: dict, product: dict) -> tuple[str | None, bool]:
    """人物图三级解析的前两级：页 → 全局。
    返回 (绝对路径, True) 命中上传；(None, False) 表示回落系统自动挑。
    路径不存在/损坏（不可读）按未命中处理 → 上层回落 _pick_model_ref。"""
    cand = page.get("model_override") or product.get("model_global")
    if cand and Path(cand).exists():
        return cand, True
    return None, False

def apply_page_override(auto_person_mode: str, auto_force_corner: bool,
                        override: dict | None) -> tuple[str, bool, bool, bool]:
    """把一页的 override 应用到四个判定，返回
    (person_mode, force_corner_overlay, show_headline, show_stickers)。
    override 为 None/{} 时原样返回 auto 值——这是「一键零漂移」的回归守卫点。"""
    ov = override or {}
    return (
        resolve_person_mode_override(ov.get("screen_replace"), auto_person_mode),
        resolve_tristate(ov.get("corner_model"), auto_force_corner),
        resolve_toggle(ov.get("headline"), True),
        resolve_toggle(ov.get("stickers"), True),
    )
```

新建 `tests/test_overrides.py`（与 `tests/test_layouts.py` 同风格，pytest 函数式）：

- `resolve_toggle`：on→True、off→False、None/缺省→default、非法值→default。
- `resolve_tristate`：on/off 显式；auto 与非法值都回 `auto_value`（两种 auto_value 各测）。
- `resolve_person_mode_override`：on→replace、off→overlay、auto/非法→auto_mode。
- `resolve_model_override`：用 `tmp_path` 造真文件——页命中、页缺省回落全局、两者皆无→`(None, False)`、
  指向不存在路径→`(None, False)`。
- `apply_page_override`：
  - **回归守卫**：`override=None` 与 `override={}` 时，四元组 == 传入的 (auto_person_mode, auto_force_corner, True, True)。
  - 部分覆盖：只给 `headline:"off"`，其余保持 auto。
  - 全覆盖：四个字段都给，逐一生效。

运行 `pytest tests/test_overrides.py -q` 通过后再动主流程。

---

## 第 2 步：`_paste_corner_model` 新增「不抠图」分支

`core/image_utils.py::_paste_corner_model`（当前 328-386）。新增形参 `preserve_alpha: bool = False`，
插在抠图分支之前：

```python
def _paste_corner_model(image_path, model_path, pi=0, use_white_removal=True,
                        layout=None, preserve_alpha=False):
    ...
    if preserve_alpha:
        model = raw                       # 尊重自带 alpha；透明 PNG 干净贴，不透明图贴成矩形
    elif use_white_removal:
        model = _remove_white_background(raw)
    else:
        model = _extract_model_subject(raw)
    # 后续 bbox 裁剪、缩放、底边硬切、投影、锚点逻辑全部不变
```

`raw` 已是 `.convert("RGBA")`，`preserve_alpha=True` 时不调用任何去背函数即满足设计「程序绝不自动去背」。
`getbbox()` 裁掉透明边、底边硬切对透明/不透明图都安全，保持现有视觉一致。

---

## 第 3 步：`_finalize_composite` 接显隐 + 上传图标记

`core/image_utils.py::_finalize_composite`（当前 1037-1090）。新增两个形参（均带安全默认，确保旧调用不变）：

```python
def _finalize_composite(..., layout=None,
                        show_stickers: bool = True,
                        model_is_user_upload: bool = False) -> None:
```

改两处：

1. **角落模特粘贴**（1077-1085）增加最高优先级分支——上传图直贴不抠图：
   ```python
   if force_corner_overlay:
       if model_is_user_upload and model_ref and Path(model_ref).exists():
           logger.info("使用本地上传人物图直接贴角落（保留 alpha，不抠图）")
           _paste_corner_model(image_path, model_ref, pi=pi, preserve_alpha=True, layout=layout)
       elif corner_model_path and Path(corner_model_path).exists():
           _paste_corner_model(image_path, corner_model_path, pi=pi, use_white_removal=True, layout=layout)
       elif model_ref and Path(model_ref).exists():
           _paste_corner_model(image_path, model_ref, pi=pi, use_white_removal=False, layout=layout)
   ```
2. **贴纸**（1086）门控加 `show_stickers`：
   ```python
   if show_stickers and product is not None and page is not None:
       _overlay_foreground_elements(...)
   ```

---

## 第 4 步：`generate_single` 接 `overrides` + 人物图覆盖

`core/orchestrator.py::generate_single`。

1. 签名追加 `overrides: dict | None = None`（放在 `background_source` 后）。
2. 顶部 import：`from .overrides import apply_page_override, resolve_model_override`。
3. **人物图三级解析**——紧跟现有 `model_ref`/`person_mode` 计算块（166-176）之后：
   ```python
   mo_path, model_is_user_upload = resolve_model_override(page, product)
   if mo_path:
       model_ref = mo_path          # 凌驾 livia 特例与 _pick_model_ref
   ```
   （未命中时 `model_is_user_upload=False`，`model_ref` 保持原逻辑——livia 特例或 `_pick_model_ref`。）
4. **应用显隐/三态**——在 `force_corner_overlay = should_force_corner_model(...)`（177）之后：
   ```python
   person_mode, force_corner_overlay, show_headline, show_stickers = apply_page_override(
       person_mode, force_corner_overlay, overrides,
   )
   ```
   这覆盖了 corner（三态）与 screen_replace（三态），并算出 headline/stickers 开关。
   注意：必须在 replace 预处理块（202-243）与 `input_meta`（257-271）**之前**完成，
   使后续 `person_mode == PERSON_MODE_REPLACE` 判断读到覆盖后的值。
   → 实际落点：把上面两段都移到第 177 行之后、第 199 行（`app_layer_path = shot`）之前。
5. **跳过 AI 角落模特生成**（337-347）——上传图直贴时无需 AI 生成：
   ```python
   generated_corner = None
   if force_corner_overlay and not model_is_user_upload:
       try: ... _ai_generate_corner_model(...) ...
   ```
6. **`_finalize_composite` 调用**（351-360）透传新参数：
   ```python
   _finalize_composite(..., layout=layout_obj,
                        show_stickers=show_stickers,
                        model_is_user_upload=model_is_user_upload)
   ```
7. **文案开关**（364-383）：整个 try 块外包 `if show_headline:`。
8. （可选但建议）`input_meta` 增加 `"model_is_user_upload"`、`"overrides"` 字段，便于失败快照排查。

错误处理对齐设计：
- 人物图损坏 → step 4c 的 paste 在 `_finalize_composite` 已被 try 包裹（350-362），失败仅记日志、不中断。
- `corner_model="on"` 但无上传图 → `model_is_user_upload=False`，走 AI 生成；AI 失败回退 `model_ref` BFS；
  仍无则该 `if` 三分支都不命中、跳过，符合「跳过该步并记日志」。
- `screen_replace="on"` 但无人物/AI 失败 → 现有 `_ai_replace_in_screenshot` 失败回退原图（242 行），不变。

---

## 第 5 步：`app.py` 持久化与透传

1. **`_save_or_keep_bg` 泛化**（917-932）：逻辑已通用，仅把报错文案 `f"{field} 背景格式不支持"`
   改为 `f"{field} 格式不支持"`，并可重命名为 `_save_or_keep_upload`（同步改 bg 调用点）。
2. **`api_upload`**（895-979）：在每页循环内仿 `bg_<i>` 增 `model_<i>`；循环外仿 `bg_global` 增 `model_global`；
   并接收 `page_overrides`（JSON 字符串）持久化进每页：
   ```python
   try:
       page_overrides_in = json.loads(request.form.get("page_overrides") or "{}")
   except ValueError:
       page_overrides_in = {}
   ...
   model_name = _save_or_keep_upload(f"model_{i}", f"model_{i}")
   if page_entry is not None:
       if bg_name: page_entry["background"] = bg_name
       if model_name: page_entry["model_override"] = model_name
       ov = page_overrides_in.get(str(i))
       if ov: page_entry["overrides"] = ov   # 只存非空（全默认页省略）
       pages.append(page_entry)
   ...
   global_model = _save_or_keep_upload("model_global", "model_global")
   ...
   if global_model: proj["model_global"] = global_model
   ```
   注意：更新已有项目而本次未传某页 override 时，应保留旧值——`_save_or_keep_upload` 对文件天然如此；
   对 `overrides` 需显式：`page_overrides_in.get(str(i))` 缺省时回落 `existing` 项目里该页的 `overrides`
   （从 `_load_project` 取，按 index 匹配），避免静默丢失已存设置。
3. **`_project_to_product`**（441-475）：每页解析 `model_override`、项目级解析 `model_global` 为绝对路径
   （逐字仿 `background` / `background_global` 的 `pdir / name` + `.exists()` 校验）；
   并把每页持久化的 `pg.get("overrides")` 原样带进 `page["overrides"]`（dict，不需转路径），
   供 `_run_job`/`_run_retry_job` 作为请求缺省时的回落值。
4. **`/api/generate`**（687-732）：
   ```python
   page_overrides = data.get("page_overrides") or {}
   ```
   存入 job dict（便于调试），传给 `_run_job`。
5. **`_run_job`**（478-524）：签名加 `page_overrides: dict | None = None`；逐页解析 override，
   **请求优先、持久化回落**：
   ```python
   req_ov = (page_overrides or {}).get(str(page["index"]))
   eff_ov = req_ov if req_ov is not None else page.get("overrides")
   res = generator.generate_single(..., overrides=eff_ov)
   ```
6. **`/api/retry`**（782-861）：读取 `page_overrides`（前端重试时只发该页一项即可），传给 `_run_retry_job`。
7. **`_run_retry_job`**（527-570）：签名加 `page_overrides`；同样请求优先、持久化回落：
   ```python
   req_ov = (page_overrides or {}).get(str(page_index))
   eff_ov = req_ov if req_ov is not None else page.get("overrides")
   ```
8. `meta.json` 形态自然得到 `page["model_override"]`、`page["overrides"]` 与 `proj["model_global"]`，
   与设计「数据结构」+ 本次持久化决策一致。

> 取舍：人物图走 `/api/upload` 落盘（Plan B），生成/重试请求保持纯 JSON、不带文件，重试可复用已落盘图。

---

## 第 6 步：前端（`static/app.js` + `templates/index.html`）

1. **每页槽位高级区**（`initSlots`，app.js ~`#slots` 渲染）：在现有 `.slot-bg` 下追加一个默认折叠的
   `<details class="slot-advanced">`，含：
   - 文案 `<select class="slot-headline" data-idx>`：on/off（默认 on）
   - 贴纸 `<select class="slot-stickers" data-idx>`：on/off（默认 on）
   - 角落模特 `<select class="slot-corner" data-idx>`：auto/on/off（默认 auto）
   - 屏内换人 `<select class="slot-replace" data-idx>`：auto/on/off（默认 auto）
   - 人物图上传 `<input type="file" class="slot-model-input" data-idx>`（一处入口，供两步共用）+ 缩略图
   折叠默认收起，不打扰一键用户（设计 F 的 UI 约束）。
2. **项目级全局人物图**（index.html upload-panel）：仿 `#bg-global-input` 增 `#model-global-input`
   （放在高级/折叠区即可，无需与 bg-source 联动——人物图覆盖独立于背景来源）。
3. **`saveProject()`**（243-262）：FormData 追加 `model_<i>`（`.slot-model-input`）与 `model_global`
   （`#model-global-input`），逐字仿 `bg_*`。
4. **`saveProject()` 持久化三态/开关**：FormData 追加 `page_overrides`（JSON 字符串，仿 `titles`），
   `api_upload` 解析后写入每页 `page["overrides"]`（详见第 5 步）。这样刷新/重开项目后设置不丢。
5. **`fillUploadForm()`**（restore）：
   - 恢复人物图缩略图（`uploadSrcUrl(pid, pg.model_override)`）。
   - **恢复四个 select 的值**：读 `pg.overrides`（缺省字段回落默认 on/auto），逐一 `select.value = ...`。
     有任一非默认字段时自动展开该页 `<details>`，让用户看到已保存的精调。
6. **收集 `page_overrides`**：新增 `collectPageOverrides()`，遍历 4 页读四个 select；
   **全默认的页省略**（headline/stickers=on、corner/replace=auto 即跳过），减小载荷且等价于不传。
   返回形如 `{ "1": {headline:"off"}, "3": {corner_model:"on"} }`。
   `saveProject()`（持久化）与 `startGenerate`（生成）共用此函数。
7. **`startGenerate`**（692-701）payload 增 `page_overrides: collectPageOverrides()`。
8. **重试**（1163-1174）payload 增 `page_overrides: { [pageIndex]: collectPageOverride(pageIndex) }`
   （仅该页），保证重试与原图同参。

---

## 第 7 步：验证

1. **单元**：`pytest tests/test_overrides.py tests/test_layouts.py -q` 全绿
   （layouts 回归确保未碰布局；overrides 覆盖三态/开关/三级解析/`apply_page_override` 恒等守卫）。
2. **导入冒烟**：`python -c "import app, core, generator"`，确认无循环 import
   （`core/overrides.py` 仅依赖 `prompt_builder` 常量，`orchestrator` 依赖 `overrides`，方向单一）。
3. **一键零漂移核对**：构造合成截图，分别调 `generate_single`（不传 `overrides`、无人物图）
   与改动前对照判定值——`apply_page_override(p, c, None) == (p, c, True, True)` 已由单测守卫；
   `model_is_user_upload` 在无上传时恒 False，`model_ref` 解析回落 `_pick_model_ref`/livia 原路。
4. **端到端冒烟**（手动，需 Vertex 凭证；记为单独步骤，不在 CI）：合成一张截图，分别跑
   「文案关」「贴纸关」「角落模特强制关」「上传透明 PNG 贴角落不抠图」，确认不抛错、产物符合预期。
5. 清理任何临时生成物。

## 实现顺序小结

1 纯函数 + 测试 → 2 `_paste_corner_model` 不抠图分支 → 3 `_finalize_composite` 接参 →
4 `generate_single` 接 `overrides`/人物图 → 5 `app.py` 落盘+透传 → 6 前端 → 7 验证。

每步可独立提交；1–4 是后端闭环（可先用脚本验证），5–6 打通端到端，7 收尾。
