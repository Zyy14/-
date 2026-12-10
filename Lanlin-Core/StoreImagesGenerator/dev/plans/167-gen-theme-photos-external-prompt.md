---
id: 167-gen-theme-photos-external-prompt
title: gen_theme_photos 主题模式可选吃外部 prompt + build_prompt 加 theme_photo 模板
depends_on: [166-build-prompt-derive-placeholders]
max_retries: 3
---

## 背景 / 目标

**当前限制**：`gen_theme_photos` 主题模式的出图 prompt 由内部 `_PHOTO_PROMPT`（gen_theme_photos.py:39）写死拼接（app_desc + vibe），无法让模板通过派生字段（如 `{photo_subject}` 情境照题材）驱动照片题材。与 `gen_badge` 不同——gen_theme_photos 内部**没有** LLM 调用，只是套模板拼字符串，完全可以搬到 `build_prompt` 去拼、成品喂进来，跟 `ai_image` 吃 build_prompt 产出同一范式。

**为何不直接用通用 text_to_image 替掉 gen_theme_photos**：它产出 **list 不是单图**（photo_collage 要一批铺 4×3 网格）；**一个请求出 n 张**（text_to_images 复数，省额度）；有**模特模式**（person_grid 开关，本地池挑真人像、零 AI）。这三件通用出图 handler 干不了，故保留它，只让它**可选吃外部 prompt**。

**目标**：
- `build_prompt` 加命名模板 `theme_photo`：拼「主题照片」prompt（迁 `_PHOTO_PROMPT` 逻辑过来），支持 `{photo_subject}` 等占位符（靠 plan 166 的 `_fill_theme_placeholders`）。
- `gen_theme_photos` 主题模式：inputs 里若有 prompt 字符串就用它，没有则退回内部 `_PHOTO_PROMPT`（**零回归**）；模特模式忽略 prompt（不出 AI 图）。
- 结果：四个派生字段（背景/装饰/相框/情境照）全走 build_prompt 占位符、**零例外**。

## 具体改动点

- [1] 改 `demo/collage_poster/handlers/build_prompt.py`：新增 `_theme_photo` 命名模板并注册。
  - 先读现有 `_PHOTO_PROMPT`（gen_theme_photos.py:39-44）的措辞，迁到 build_prompt 里作缺省骨架，保持措辞一致。
  - 新增函数：
    ```python
    _THEME_PHOTO_BASE = (
        "生成一张与这款 App 主题相符的真实感生活照片，用作宣传拼贴背景的一格素材。"
        "App 描述：{app_desc}。{vibe}"
        "要求：真实摄影质感、自然光线、居中主体、构图干净；"
        "画面中不得出现任何文字、水印、UI 界面、logo 或手机；单张独立成图，不要拼贴或分格。"
    )

    def _theme_photo(ctx, inputs, params):
        """主题照片 prompt：app_desc + vibe + 可选 params.instruction（可含 {photo_subject} 等
        派生占位符）。theme dict（inputs）用于填占位符。供 gen_theme_photos 主题模式吃。"""
        app_desc = str(ctx.shared.app_desc or "").strip()
        theme = _find_theme(inputs)
        vibe = ""
        if isinstance(theme, dict):
            words = theme.get("vibe_words")
            if isinstance(words, (list, tuple)) and words:
                vibe = "整体氛围关键词：" + "、".join(str(w) for w in words) + "。"
        base = _THEME_PHOTO_BASE.format(app_desc=app_desc, vibe=vibe)
        parts = [base]
        instruction = str(params.get("instruction", "")).strip()
        if instruction:
            parts.append(instruction)
        content = "\n".join(parts)
        return _fill_theme_placeholders(content, theme)
    ```
  - 注册进 `_TEMPLATES`：加一行 `"theme_photo": _theme_photo,`。

- [2] 在 `tests/test_handler_build_prompt.py` 补 theme_photo 测试：
  - `test_theme_photo_fills_photo_subject`：theme 含 `{"vibe_words":["温暖"], "photo_subject":"刚出炉的面包"}`，params `{"template":"theme_photo","instruction":"题材聚焦：{photo_subject}"}` → 产物含 "刚出炉的面包" 且含 app_desc / vibe。
  - `test_theme_photo_no_instruction_falls_back_base`：不给 instruction → 产物就是 base（app_desc+vibe），不报错。
  - 验收命令：`.venv/bin/python -m pytest tests/test_handler_build_prompt.py -k theme_photo -v`

- [3] 改 `demo/collage_poster/handlers/gen_theme_photos.py`：主题模式可选吃外部 prompt。
  - 先读 `handle_gen_theme_photos`（:112-132）与 `_gen_theme`（:86-109）确认 inputs 拆分方式。
  - inputs 契约扩展：除现有 theme dict，可选再收一个 **str**（build_prompt 产出的 prompt）。新增 `_split_inputs(inputs)` 或复用现成拆分，产出 `(theme_dict, prompt_or_None)`：遍历 inputs，dict → theme，str → prompt（多个 str 报错）。
  - `_gen_theme` 加参数 `prompt_override: str | None`：
    ```python
    if prompt_override and prompt_override.strip():
        prompt = prompt_override.strip()
    else:
        prompt = _PHOTO_PROMPT.format(app_desc=ctx.shared.app_desc, vibe=vibe)
    ```
    （其余逻辑不动：仍 `ctx.ai.text_to_images(prompt, ..., n, ...)`）
  - `handle_gen_theme_photos`：主题模式分支把拆出的 prompt 传给 `_gen_theme`；模特模式分支**忽略** prompt（保持现状）。
  - 更新模块 docstring inputs 契约：注明可选收一个 str（外部 prompt，主题模式用、模特模式忽略；不给退回内部 _PHOTO_PROMPT）。

- [4] 在 `tests/test_handler_gen_theme_photos.py` 补测试（先读既有 fake ai / person_grid 开关的构造方式）：
  - `test_theme_mode_uses_external_prompt`：主题模式 + inputs 带一个 str prompt → fake `text_to_images` 收到的 prompt 等于外部 prompt（非内部 _PHOTO_PROMPT）。
  - `test_theme_mode_no_prompt_falls_back_internal`：主题模式 + inputs 只有 theme dict、无 str → fake 收到的 prompt 含 _PHOTO_PROMPT 的特征串（如"真实感生活照片"），零回归。
  - `test_person_grid_ignores_prompt`：模特模式（person_grid=True）+ inputs 带 str → 不调 text_to_images、走本地池（断言没触发 AI 出图）。
  - 验收命令：`.venv/bin/python -m pytest tests/test_handler_gen_theme_photos.py -v`

- [5] 无回归：`grep -rln "gen_theme_photos\|photo_collage" tests/` 反查。
  - 验收命令：`.venv/bin/python -m pytest tests/test_handler_gen_theme_photos.py tests/test_handler_build_prompt.py -v`
  - 范围理由：gen_theme_photos 直接改动；build_prompt 新增 theme_photo 模板；photo_collage 消费 gen_theme_photos 产出（若有其测试一并纳入）。

## 验收标准

- `build_prompt` 有 `theme_photo` 命名模板并注册进 `_TEMPLATES`，支持 `{photo_subject}` 等占位符。
- `gen_theme_photos` 主题模式：给外部 prompt 用之、不给退回内部；模特模式忽略 prompt。
- `.venv/bin/python -m pytest tests/test_handler_gen_theme_photos.py -v` 全绿（含 3 新增用例）。
- `.venv/bin/python -m pytest tests/test_handler_build_prompt.py -k theme_photo -v` 全绿（含 2 新增用例）。
- 无回归：`.venv/bin/python -m pytest tests/test_handler_gen_theme_photos.py tests/test_handler_build_prompt.py -v` 全绿；主题模式不给 prompt 时行为与改动前一致。

## 执行摘要
`core/` is clean. All acceptance criteria pass.


## 执行摘要

plan 167 完整实现：`gen_theme_photos` 主题模式现可选吃外部 prompt，四个派生字段全走 build_prompt 占位符、零例外。`core/` 零改动。

**改了 4 个文件：**

- `handlers/build_prompt.py` — 新增 `_theme_photo` 命名模板并注册进 `_TEMPLATES`。缺省骨架 `_THEME_PHOTO_BASE` 措辞逐字迁自 `gen_theme_photos._PHOTO_PROMPT`（保证不给 instruction 时产物等价、零回归）；`app_desc` + vibe 拼进 base，可选 `params.instruction` 追加（可含 `{photo_subject}` 等派生占位符），末尾经 plan 166 的 `_fill_theme_placeholders(content, theme)` 填占位符。模块头 docstring 补 `theme_photo` 条目。
- `handlers/gen_theme_photos.py` — 新增 `_prompt_override(inputs)`（取唯一 str，多个报错）；`_gen_theme` 加 `prompt_override` 参数（非空用它、否则退回内部 `_PHOTO_PROMPT`）；`handle_gen_theme_photos` 主题模式分支把拆出的 prompt 传下去，模特模式分支在其之前 return、自然忽略 str。inputs 契约 docstring 更新。
- `tests/test_handler_build_prompt.py` — 补 3 例（填 `{photo_subject}`、无 instruction 等价 base、无 theme 不炸）。
- `tests/test_handler_gen_theme_photos.py` — `_FakeAI` 加 `last_prompt` 记录，补 4 例（用外部 prompt、无 prompt 退回内部、模特模式忽略 prompt、多个 str 报错）。

**验收结果（全部实跑通过）：**

- `test_handler_gen_theme_photos.py -v` — **18 passed**（14 原 + 4 新）。
- `test_handler_build_prompt.py -k theme_photo -v` — **3 passed**。
- 无回归 `test_handler_gen_theme_photos.py + test_handler_build_prompt.py`（连同 `test_handler_photo_collage.py`）— **86 passed**；另跑真实全链 `test_template_card_fan.py` — **18 passed**。
- `git diff core/` 为空；本 plan 仅碰上述 4 个文件。

一点说明：`_prompt_override` 与 plan 建议的合并式 `_split_inputs` 等价，我拆成独立函数与既有 `_theme_dict` 对称、各司其职更清晰；另比 plan 多加了「多个 str 报错」和「无 theme 不炸」两条边界用例。
