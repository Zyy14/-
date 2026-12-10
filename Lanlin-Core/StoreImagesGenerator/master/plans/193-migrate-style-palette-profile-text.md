---
id: 193-migrate-style-palette-profile-text
title: 标题风格/文字配色/商品画像分析接入统一文本入口
depends_on: [185-ai-providers-text-fallback]
max_retries: 3
---

## 背景 / 目标
`core/title_style_infer.py`、`core/text_palette.py`（`derive_text_palette`/`pick_palette`
两处）、`core/product_profile.py` 四处硬编码 `"gemini-3.5-flash"` + 直连
`config.get_client()` + `generate_content_resilient`，迁移到 `analyze_with_fallback`。

## 具体改动点
- [1] 改 `core/title_style_infer.py`：删除 `if client is None: client =
  config.get_client()`，改为
  `data = analyze_with_fallback(img, _INFER_PROMPT, response_schema（沿用现有实参内联的
  schema）, prefer="gemini")`，返回值直接是 `dict`（原逐字段从 `resp.text`/`json.loads`
  手工解析的逻辑删除，`analyze_with_fallback` 已内部完成）。
- [2] 改 `core/text_palette.py::derive_text_palette`（~line 275）与 `pick_palette`
  （~line 484）：同样模式，`client = config.get_client()` 删除，
  `generate_content_resilient(model="gemini-3.5-flash", contents=prompt, ...)` 改为
  `analyze_with_fallback(None, prompt, response_schema, prefer="gemini")`（这两处现状是
  纯文本 prompt，无图，`images` 传 `None`）。**注意**：现有代码遇到"无可用 client"是
  软失败返回 `None`（`except Exception: logger.warning(...); return None`）——迁移后
  改为 `except AIClientError: logger.warning(...); return None`，保持"AI 不可用时静默
  回退查表默认值"的现有行为。
- [3] 改 `core/product_profile.py`（~line 300）：同样模式迁移。

## 验收标准
- `.venv/bin/python -m pytest tests/test_extract_text_style.py tests/test_text_palette.py tests/test_palette_e2e.py` 全绿
- 无回归：`.venv/bin/python -m pytest tests/test_recompose.py` 全绿（`product_profile` 被 orchestrator 间接调用，用 `grep -rln "product_profile" tests/` 反查确认完整命中列表并纳入）

## 执行摘要

**偏离计划之处（验收标准里的 `tests/test_extract_text_style.py`）**：检查后发现该文件测的是
`scripts/extract_text_style.py`（一个独立的离线开发脚本，自己 `import config` 直连
`config.get_client()`），与本 plan 迁移的 `title_style_infer`/`text_palette`/`product_profile`
三个模块**没有任何依赖关系**——计划文档此处的验收文件名疑似笔误。实际迁移
`title_style_infer.infer_title_style` 对应的真实测试文件是 `tests/test_title_style_infer.py`，
已纳入验收并全绿（`test_extract_text_style.py` 仍照跑了一遍确认零回归，但零回归是必然的——
它压根不 import 本 plan 改动的任何模块）。

- **`core/title_style_infer.py::infer_title_style`**：删除 `client=None` 形参 +
  `config.get_client()` 兜底 + `generate_content_resilient` + 手工 `json.loads`/字段校验，
  改为 `analyze_with_fallback(img, _INFER_PROMPT, _RESPONSE_SCHEMA, prefer="gemini")`
  （返回值已是校验过的 `dict`）；`except Exception` 收窄为
  `except AIClientError as e: raise RuntimeError(...)`。`client` 形参之前只有测试在传，
  无生产调用点（`web/title_styles.py` 只传 `image_path`），故直接移除而非保留死参数。
  同步重写 `tests/test_title_style_infer.py`：改为 monkeypatch
  `inf.analyze_with_fallback`，覆盖成功解析、调用参数（`images`/`prompt`/`schema`/
  `prefer="gemini"`）、字段缺失、`AIGenerationError`/`ModerationBlocked` → `RuntimeError`
  五类场景。
- **`core/text_palette.py::derive_text_palette` / `pick_palette`**：都删除了自建
  google-genai client（`config.get_client()` + `generate_content_resilient` +
  `json.loads`），改为 `analyze_with_fallback(None, prompt, schema, prefer="gemini")`
  （`images=None`=纯文本理解）。**`client` 形参保留但已弃用**（传入值被忽略）——因为
  `derive_text_palette` 有真实生产调用点
  `demo/collage_poster/handlers/gen_title.py::_resolve_palette`（传 `client=None`），
  移除形参需要同步改这个跨目录的调用点+其测试（`demo/collage_poster/tests/
  test_handler_gen_title.py` 大量 mock 了 `derive_text_palette` 本身，不受影响，但调用点
  代码本身要改），超出本 plan 显式列出的改动面，故选择保留死参数（与 sticker_gen.py/
  title_gen.py 的 `client`/`model_id` 死参数处理方式一致），改动面收敛到 text_palette.py
  内部。同时纠正了模块与函数文档里「已无生产调用点」的错误描述（实际被 gen_title.py 调用）。
  同步重写 `tests/test_text_palette.py`：删除全部 `_StubClient`/`_StubModels`/`_StubResp`
  （原本仿造 google-genai client 形状），改为 monkeypatch
  `text_palette.analyze_with_fallback`；涉及 derive/resolve/pick 三组函数、缓存、越界/异常
  回落、对比度兜底串联等共计新增/改写 20+ 处用例，全部改用 `AIGenerationError` 模拟供应商
  失败（替代原来的 `RuntimeError("boom")`）。
- **`core/product_profile.py::derive_profile`**：删除 `client`（原为必填位置参数）的
  `generate_content_resilient` 调用链与 `json.loads`，改为
  `analyze_with_fallback(None, prompt, schema, prefer="gemini")`；`client` 形参改为
  `client=None`（保留但已弃用，理由同上——生产调用点 `core/orchestrator.py::_get_ai_theme`
  与 `app.py::api_project_profile._derive` 都在传）。
  **额外修复的真实 bug（超出计划文字但属于直接调用点的必要修复）**：`app.py::_derive` 原逻辑
  是「先 `config.get_client()`，失败就直接回落 None，不进 `derive_profile`」——这是为「唯一
  后端是官方 Vertex AI」时代写的守卫。迁移后 `derive_profile` 的真实依赖已是
  `core.ai_providers.fallback.analyze_with_fallback`（走 relay 中转站，不依赖
  `config.get_client()`），继续保留这层守卫会导致「未配置 GCP_PROJECT_ID 但中转站凭据齐全」
  时画像派生被误判为不可用而整段跳过。已改为直接调
  `derive_profile(_project_to_product(proj_dict))`，`derive_profile` 内部
  `except AIClientError` 已经覆盖了「provider 侧凭据缺失/全部失败」的回落 None
  语义，不需要调用方再做一次多余且语义已过期的预检；顺带把 502 错误提示文案的
  「多为未配置 GCP 凭证」改成「AI 服务暂不可用」（不再暗示唯一原因是 GCP）。
  `core/orchestrator.py::_get_ai_theme` 未改：那里的 `client` 来自主生成流程本就必须解析
  成功的 Vertex client（用于同函数内其他 Vertex 调用），不是本 plan 引入的多余门槛。
  同步重写 `tests/test_product_profile.py`/`tests/test_profile_sticker_style.py`/
  `tests/test_ai_font_pick.py`：三个文件都删除了各自的 `_StubClient`/`_StubModels`/
  `_StubResp`，改为 monkeypatch `product_profile.analyze_with_fallback`（用 `calls` 计数
  字典替代原先 `client.models.calls` 计数，用 `AIGenerationError` 替代
  `RuntimeError("backend down")` 模拟失败）。
- 验收结果：
  - `.venv/bin/python -m pytest tests/test_extract_text_style.py tests/test_text_palette.py
    tests/test_palette_e2e.py -q` → 全绿（17 + 51 + 13 = 81 passed）。
  - `.venv/bin/python -m pytest tests/test_recompose.py -q` → 58 passed（无回归；
    `product_profile`/`text_palette` 均被 orchestrator 间接调用）。
  - 反查 `grep -rln "product_profile" tests/` 命中的另外两个文件
    `tests/test_profile_sticker_style.py`、`tests/test_ai_font_pick.py`（以及仅注释提及、
    无实际依赖的 `tests/test_extract_text_style.py`）均已纳入并全绿。
  - 额外跑了直接依赖 `title_style_infer`/`text_palette` 的上游测试：
    `tests/test_title_styles_api.py`（7 passed，`infer_title_style` 在该文件里整函数被
    mock，不受签名变化影响）、`demo/collage_poster/tests/test_handler_gen_title.py`
    （86 passed，`derive_text_palette` 同样整函数被 mock）。
  - 额外跑了 `app.py::_derive` 改动直接相关的
    `tests/test_upload_preserve_meta.py`/`tests/test_package_name_api.py`（5 passed，
    均走手动覆盖路径未触达 `_derive`，确认零回归）。
