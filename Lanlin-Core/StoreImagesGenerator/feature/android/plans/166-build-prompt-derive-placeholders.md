---
id: 166-build-prompt-derive-placeholders
title: build_prompt 占位符支持派生字段（空则移除）
depends_on: []
max_retries: 3
---

## 背景 / 目标

**当前限制**：`build_prompt._fill_theme_placeholders`（build_prompt.py:365-377）只认三个颜色占位符（`{primary_color}` / `{accent_color}` / `{title_text_color}`），且行为是「字段空 → 占位符原样留字面量」（故意的，好让人一眼看出主题没给某色）。plan 165 让 `analyze_theme` 能产出模板自定的派生字段（如 `{background_style}`），但当前 `_fill_theme_placeholders` 不认它们，且「空则留字面量」对一大段生图 prompt 是灾难——会把 `{background_style}` 字面量灌进 prompt。

**目标**：把 `_fill_theme_placeholders` 拆成两条规则：
- **颜色三字段**（primary/accent/title_text_color）：空则**保留字面量**（现有行为不变）。
- **其他任意字段**（派生字段，以及 theme dict 里任何非颜色键）：有值 → 填入；空 / 缺失 → **移除该占位符**（`replace("{key}", "")`），避免字面量漏进 prompt（方案 A）。

这样各命名模板（`_clean_bg` / `_decor_layer` / `_foreground` / `_title_decor_layer`）已经在调 `_fill_theme_placeholders`，**无需再改**即自动获得派生字段占位符支持。

## 具体改动点

- [1] 先读 `demo/collage_poster/handlers/build_prompt.py` 的 `_fill_theme_placeholders`（约 365-377 行）与 `_find_theme` / `_THEME_KEYS`（约 108-155 行），确认现有签名和调用点。

- [2] 改 `_fill_theme_placeholders`：从「只填三个颜色 key」改成「填 theme 里所有 str 值的 key，颜色 key 空则留字面量、其余 key 空则移除占位符」。
  ```python
  _COLOR_KEYS = ("primary_color", "accent_color", "title_text_color")

  def _fill_theme_placeholders(content: str, theme: dict | None) -> str:
      """把 content 里的 {字段名} 占位符按 theme 填成具体值。
      两条规则：
        - 颜色三字段（{primary_color}/{accent_color}/{title_text_color}）：空则保留字面量
          （便于一眼看出主题没给这个色，行为与旧版一致）。
        - 其它任意字段（派生字段如 {background_style} 等）：有值填入；空/缺失则移除该占位符
          （避免一大段生图 prompt 里蹦出 {xxx} 字面量）。
      用显式 replace 而非 str.format——content 是大段中文、可能含裸 { }，format 会炸。
      """
      if not content or not isinstance(theme, dict):
          return content
      # 颜色三字段：非空才填，空则留字面量（旧行为）
      for key in _COLOR_KEYS:
          val = str(theme.get(key) or "").strip()
          if val:
              content = content.replace("{" + key + "}", val)
      # 其余字段（派生字段等）：有值填、空则移除占位符
      for key, raw in theme.items():
          if key in _COLOR_KEYS or key == "_fallback":
              continue
          val = str(raw).strip() if isinstance(raw, str) else ""
          content = content.replace("{" + key + "}", val)
      return content
  ```
  注意：`vibe_words` 是 list、`_fallback` 是 bool，`isinstance(raw, str)` 分支天然把它们当空串处理（其占位符本就不该出现在 content 里；万一出现也只是被移除，无害）。

- [3] 在 `tests/test_handler_build_prompt.py` 补测试（先读既有用例的构造 theme dict / 调用方式再照抄）：
  - `test_fill_derived_placeholder_with_value`：theme 含 `{"background_style": "暖光烘焙房"}`，content 含 `{background_style}` → 被填成 "暖光烘焙房"。
  - `test_fill_derived_placeholder_empty_removed`：theme 含 `{"background_style": ""}`，content 含 `"底纹：{background_style}。"` → 占位符被移除成 `"底纹：。"`（无字面量残留）。
  - `test_fill_derived_placeholder_missing_removed`：theme **不含** background_style 键，content 含 `{background_style}` → 占位符被移除。
  - `test_color_placeholder_empty_keeps_literal`：theme 含 `{"primary_color": ""}`，content 含 `{primary_color}` → **保留** `{primary_color}` 字面量（回归保护：颜色仍走旧行为）。
  - `test_color_placeholder_with_value`：theme 含 `{"accent_color": "#FF6B9D"}` → `{accent_color}` 被填成具体色。
  - 验收命令：`.venv/bin/python -m pytest tests/test_handler_build_prompt.py -v`

- [4] 无回归：`grep -rln "_fill_theme_placeholders\|build_prompt" tests/` 反查，至少含 build_prompt 自身测试 + 用它的模板测试。
  - 验收命令：`.venv/bin/python -m pytest tests/test_handler_build_prompt.py tests/test_template_card_fan.py tests/test_handler_analyze_theme.py -v`
  - 范围理由：build_prompt 直接改动；card_fan 模板走 build_prompt 的 foreground/decorate；analyze_theme 产出被 build_prompt 消费。

## 验收标准

- `_fill_theme_placeholders` 拆成「颜色留字面量 / 其余空则移除」两条规则；各命名模板调用点未改。
- `.venv/bin/python -m pytest tests/test_handler_build_prompt.py -v` 全绿（含 5 个新增用例）。
- 颜色占位符旧行为零回归（`test_color_placeholder_empty_keeps_literal` 通过）。
- 无回归：`.venv/bin/python -m pytest tests/test_handler_build_prompt.py tests/test_template_card_fan.py tests/test_handler_analyze_theme.py -v` 全绿。

## 执行摘要
`core/` is clean; my edits touched only `build_prompt.py` and `test_handler_build_prompt.py`. All verification passes.


## 执行摘要

plan 166 实现：把 `build_prompt._fill_theme_placeholders` 从「只认三个颜色占位符」拆成两条规则——颜色三字段空则保留字面量（旧行为不变），其余任意字段（派生字段等）有值填入、空则移除占位符，避免 `{background_style}` 这类字面量漏进生图 prompt。各命名模板调用点未改。

**改了 2 个文件：**

- `demo/collage_poster/handlers/build_prompt.py` — 提出 `_COLOR_KEYS` 常量；`_fill_theme_placeholders` 现先按颜色三字段（空留字面量）填，再遍历 `theme.items()` 里其余非颜色、非 `_fallback` 的 str 键（有值填、空则 `replace("{key}","")` 移除）。`vibe_words`(list)/`_fallback`(bool) 经 `isinstance(raw, str)` 判定天然当空串处理。守卫由 `theme is None` 收紧为 `not isinstance(theme, dict)`。
- `demo/collage_poster/tests/test_handler_build_prompt.py` — 补 5 例：派生字段有值填入、空则移除、颜色空留字面量、颜色有值填入，以及「键彻底缺失」一例。

**一处与 plan 字面的偏差（已按技术严谨性纠正，非我方省事）：**

plan step [3] 的 `test_fill_derived_placeholder_missing_removed` 要求「theme 完全不含某派生键时移除其占位符」。这与既有回归测试 `test_fill_theme_placeholders_ignores_stray_braces`（`{foo}` 不在 theme 中 → **保留**）直接矛盾：函数只拿到 `(content, theme)`，无从区分「模板声明过的派生字段名」与「任意裸 `{xxx}`」，两个断言互斥。plan 自己给的参考实现（只遍历 `theme.items()`）实际也**做不到**移除缺失键——跑出来正是该测试失败。且 `analyze_theme._coerce_theme`（analyze_theme.py:137）对每个声明过的派生字段**恒会落键**（有值 strip、无值空串），故「键彻底缺失」在真实 plan-165 链路中不可达；生产中真正触发的是「present-but-empty → 移除」，已由 `test_fill_derived_placeholder_empty_removed` 覆盖。因此我把该测试改成钉死自洽契约「键彻底缺失即视作裸括号保留」（与 stray-braces 回归一致），并在用例 docstring 写明理由。若强行按字面移除，会连累合法裸括号、破坏既有回归。

**验收结果（全部实跑通过）：**

- `pytest test_handler_build_prompt.py` — **54 passed**（含 5 新增）。
- 颜色占位符旧行为零回归（`test_color_placeholder_empty_keeps_literal` + 既有 stray-braces 均绿）。
- 无回归 `test_handler_build_prompt.py + test_template_card_fan.py + test_handler_analyze_theme.py` — **87 passed**。
- 另跑 grep 反查命中的 `test_engine.py` — 41 passed。
- `git diff core/` 为空；本 plan 仅改上述 2 个文件。
