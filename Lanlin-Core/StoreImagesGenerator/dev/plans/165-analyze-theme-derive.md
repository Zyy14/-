---
id: 165-analyze-theme-derive
title: analyze_theme 支持 params.derive 模板级派生字段
depends_on: []
max_retries: 3
---

## 背景 / 目标

**当前限制**：`analyze_theme` 的 `_THEME_SCHEMA` 硬编码 6 个字段（primary_color / accent_color / title_text_color / font_style / icon_motif / vibe_words）全 required，`_ANALYZE_PROMPT` 也钉死这 6 项。模板无法让 theme 分析产出**模板专属的派生字段**（如背景场景 `background_style`、装饰母题群 `decoration_style`、相框造型 `frame_style`）——这些个性化皮肤既不能写死进模板（违背品类替换铁律），也没有字段承载，只能靠出图模型自由脑补，每次都要手动调。

**目标**：给 `analyze_theme` 加 `params.derive`（可选 dict，key=模板作者自定的字段名、value=一句话「槽位+角色」）。运行时：
- 把 derive 的 key **动态并入** schema（STRING + required），与 6 基础字段重名则跳过；
- 把「产出具体、详细、紧贴品类、可直接入画」的**引擎级总要求** + 逐字段角色句**追加进**分析 prompt（方案 B：详细度由引擎保证，不靠模板作者写厚）；
- 派生字段兜底为空串（方案 A：AI 挂→中性兜底只给 6 基础字段，派生字段空串，下游占位符负责移除）。
- `derive` 缺省 / 非 dict → 完全走现有 6 字段行为，**零回归**（现有 7 个模板不受影响）。

## 具体改动点

- [1] 改 `demo/collage_poster/handlers/analyze_theme.py`：拆出基础字段常量，新增动态拼 schema。
  - 把现有 `_THEME_SCHEMA` 的 6 个 properties 抽成模块级常量 `_BASE_PROPERTIES`（dict，6 项 `{"type": "STRING"}`，其中 vibe_words 为 `{"type": "ARRAY", "items": {"type": "STRING"}}`，与原 schema 完全一致）和 `_BASE_REQUIRED`（list，6 个 key）。
  - 新增函数 `_build_schema(derive)`：
    ```python
    def _build_schema(derive) -> dict:
        """按 derive（模板声明的派生字段）动态拼 schema：基础 6 字段 + 派生字段（STRING+required）。
        与基础字段重名的派生 key 跳过（基础字段优先）。derive 缺省/非 dict → 只返回基础 6 字段。"""
        props = dict(_BASE_PROPERTIES)
        required = list(_BASE_REQUIRED)
        if isinstance(derive, dict):
            for name in derive:
                if name in props:
                    continue
                props[str(name)] = {"type": "STRING"}
                required.append(str(name))
        return {"type": "OBJECT", "properties": props, "required": required}
    ```
  - 保留 `_THEME_SCHEMA = _build_schema(None)` 供不传 derive 的调用与旧测试兼容。

- [2] 改 `analyze_theme.py`：分析 prompt 追加派生字段要求。
  - 新增函数 `_build_prompt(app_desc, derive)`：
    ```python
    _DERIVE_PREAMBLE = (
        "\n此外，请针对本模板额外需要的以下派生字段，各产出一段"
        "【具体、详细、紧贴这款App真实品类、可直接用于生图】的描述——"
        "要有场景/材质/光线/道具这类可落地的细节，不要泛泛而谈、不要只给抽象形容词：\n"
    )
    def _build_prompt(app_desc, derive) -> str:
        prompt = _ANALYZE_PROMPT.format(app_desc=app_desc)
        if isinstance(derive, dict) and derive:
            bullets = "\n".join(f"- {name}：{role}" for name, role in derive.items())
            prompt += _DERIVE_PREAMBLE + bullets
        return prompt
    ```

- [3] 改 `analyze_theme.py`：`_coerce_theme` 归一派生字段 + `handle_analyze_theme` 串起来。
  - `_coerce_theme(raw, derive)` 加第二参数：在现有 6 字段处理后，遍历 `derive`（若 dict），对每个非基础字段 key 取 `raw.get(key)`：是非空 str → strip 存入；否则存空串 `""`。
  - `handle_analyze_theme`：
    ```python
    derive = params.get("derive")
    schema = _build_schema(derive)
    prompt = _build_prompt(app_desc, derive)
    try:
        raw = ctx.ai.analyze_images(imgs, prompt, schema)
    except Exception:
        return _apply_override(dict(_FALLBACK_THEME), override)   # 派生字段不进兜底 = 空缺
    if not isinstance(raw, dict):
        return _apply_override(dict(_FALLBACK_THEME), override)
    return _apply_override(_coerce_theme(raw, derive), override)
    ```
  - `_FALLBACK_THEME` 不动（只含 6 基础字段 + `_fallback`）——AI 挂时派生字段自然缺席，下游 build_prompt 占位符负责移除（见 plan 166）。
  - 更新模块 docstring：在 params 说明处补 `params.derive`（可选 dict：模板声明的派生字段，key=字段名 value=一句话角色，动态并入 schema + 追加进分析 prompt）。

- [4] 在 `tests/test_handler_analyze_theme.py` 补测试（用现有的 fake ai / mock 范式，先读该文件既有用例的写法再照抄）：
  - `test_derive_fields_added_to_schema_and_output`：给 `params={"derive": {"background_style": "背景场景环境"}}`，fake ai 返回含 background_style 的 dict → 产物含该字段且值正确；断言传给 `analyze_images` 的 schema 的 required 含 "background_style"。
  - `test_derive_missing_field_coerced_to_empty`：fake ai 返回的 dict **不含** background_style（模拟模型漏给）→ 产物里 background_style == ""（而非 KeyError）。
  - `test_derive_fallback_omits_derived_fields`：fake ai 抛错 → 产物为中性兜底、**不含** background_style 键（走 _FALLBACK_THEME）。
  - `test_no_derive_is_backward_compatible`：不给 derive → schema/产物与改动前一致（6 字段），旧行为零回归。
  - 验收命令：`.venv/bin/python -m pytest tests/test_handler_analyze_theme.py -v`

- [5] 无回归：跑 analyze_theme 及其直接上游测试。
  - `grep -rln "analyze_theme\|analyze_images" tests/` 反查引用方，把命中的纳入。
  - 至少含：`tests/test_handler_analyze_theme.py`、`tests/test_handler_build_prompt.py`（build_prompt 消费 theme dict）、`tests/test_ai_client.py`（analyze_images 口子）。
  - 验收命令：`.venv/bin/python -m pytest tests/test_handler_analyze_theme.py tests/test_handler_build_prompt.py tests/test_ai_client.py -v`

## 验收标准

<!-- 只列改动模块 + 直接上游，禁止裸全量 pytest。 -->
- `analyze_theme.py`：`_build_schema` / `_build_prompt` / `_coerce_theme(raw, derive)` 三处到位，`handle_analyze_theme` 读 `params.derive` 并串起来；`_FALLBACK_THEME` 仍只含 6 基础字段。
- `.venv/bin/python -m pytest tests/test_handler_analyze_theme.py -v` 全绿（含 4 个新增用例）。
- 无回归：`.venv/bin/python -m pytest tests/test_handler_analyze_theme.py tests/test_handler_build_prompt.py tests/test_ai_client.py -v` 全绿。
- 不传 derive 时 schema 与产物与改动前完全一致（旧模板零回归）。

## 执行摘要
All steps complete and verified. `core/` untouched.


## 执行摘要

给 `analyze_theme` 加了 `params.derive`（可选 dict），让模板能声明模板专属的派生字段（如 `background_style`），运行时动态并入 schema + 追加进分析 prompt，AI 挂时派生字段不进中性兜底。`core/` 零改动，现有 7 个模板行为完全不变。

**改了 2 个文件：**

- `demo/collage_poster/handlers/analyze_theme.py`：
  - 把 `_THEME_SCHEMA` 的 6 个 properties 抽成模块级常量 `_BASE_PROPERTIES` / `_BASE_REQUIRED`（与原 schema 逐字一致，vibe_words 仍为 STRING 数组）。
  - 新增 `_build_schema(derive)`——基础 6 字段 + 派生字段（STRING+required），重名跳过，非 dict 只返回基础；`_THEME_SCHEMA = _build_schema(None)` 保留供旧调用兼容。
  - 新增 `_build_prompt(app_desc, derive)`——非空 dict 时追加引擎级总要求 `_DERIVE_PREAMBLE`（方案 B：详细度由引擎保证）+ 逐字段角色句。
  - `_coerce_theme(raw, derive)` 加第二参数：派生字段非空 str → strip 存入，否则空串（方案 A）。
  - `handle_analyze_theme` 读 `params.derive`，串起 `_build_schema` / `_build_prompt` / `_coerce_theme`；`_FALLBACK_THEME` 不动（AI 挂时派生字段自然缺席）。docstring 补 `params.derive` 说明。
- `demo/collage_poster/tests/test_handler_analyze_theme.py`：补 4 个用例（schema+输出含派生字段、模型漏给→空串、AI 挂→兜底不含派生键、不传 derive 完全零回归）。

**验收结果（全部实跑通过）：**

- `test_handler_analyze_theme.py` — 15 passed（含 4 新增）。
- 无回归 `test_handler_analyze_theme.py + test_handler_build_prompt.py + test_ai_client.py` — 98 passed。
- 另按 grep 反查补跑 `test_ai_client_analyze.py + test_handler_gen_badge.py + test_engine.py + test_template_card_fan.py` — 101 passed。
- `git diff` 本 plan 只碰上述两个文件，`git diff core/` 为空。
