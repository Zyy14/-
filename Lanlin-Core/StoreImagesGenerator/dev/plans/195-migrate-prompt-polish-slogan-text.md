---
id: 195-migrate-prompt-polish-slogan-text
title: prompt 润色（prompt_polish）+ slogan 生成接入统一文本入口
depends_on: [185-ai-providers-text-fallback]
max_retries: 3
---

## 背景 / 目标
`core/prompt_polish.py`（模特工坊 prompt 中译英润色）与
`core/feishu_import/slogan.py::generate`（slogan 生成，多模态）迁移到
`analyze_with_fallback`。

## 具体改动点
- [1] 改 `core/prompt_polish.py`（~line 70-100）：调用改为
  `analyze_with_fallback(None, user_prompt, response_schema, model=config.PROMPT_POLISH_MODEL,
  prefer="gemini")`（183 的 `gemini_text.analyze` 支持 `model` 覆盖形参，用它保留"润色
  用 `PROMPT_POLISH_MODEL`、其它分析用 `GEMINI_TEXT_MODEL`"的差异化模型选择）。**保留**
  `config.PROMPT_POLISH_MODEL` 配置项不删除，只改调用方式。`PolishUnavailable` 异常
  （原"未配置 GCP_PROJECT_ID 时抛"）改为"未配置任何 `GEMINI_TEXT_*`/`OPENAI_TEXT_*`
  凭据时抛"：`except AIClientError as e: raise PolishUnavailable(str(e)) from e`。
- [2] 改 `core/feishu_import/slogan.py::generate`（line 236，模型调用在 ~277）：
  `client = config.get_client()` 删除，改为
  `analyze_with_fallback(img_parts_as_list, prompt, response_schema, prefer="gemini")`
  （多模态输入，`img_parts` 现有列表直接作为 `images` 传入）。现有"拿不到 client 返回
  占位（绝不抛、不阻塞导入）"的软失败原则保留：
  `except AIClientError: logger.warning(...); return [占位 slogan]`。

## 验收标准
- `.venv/bin/python -m pytest tests/test_prompt_polish.py tests/test_feishu_slogan.py` 全绿

## 执行摘要

### 改动
- `core/prompt_polish.py::_generate_text`：删掉 `config.GCP_PROJECT_ID` 前置判断、
  `google.genai.types`/`core.prompt_builder._loosest_safety_settings`/
  `core.ai_resilience.generate_content_resilient` 的直连逻辑与手工重试循环
  （`max_retries` 形参一并删除——重试已在 provider/RelayPool 层做），改为
  `analyze_with_fallback(None, prompt, _TEXT_SCHEMA, model=config.PROMPT_POLISH_MODEL,
  prefer="gemini")`。
  - 偏离点：`gemini_text.analyze`/`openai_text.analyze` 统一走
    `response_mime_type=application/json` + `response_schema` 的结构化输出，没有
    独立的 `system_instruction` 字段——把原来的 `system` + `user` 拼成一段 prompt
    字符串传入；产物用新增的 `_TEXT_SCHEMA = {"text": STRING}` 包一层（纯自由文本
    场景复用统一 JSON 结构化入口的必然代价），取出 `data["text"]` 后去空白。
  - `PolishUnavailable` 语义按 plan 明确扩大：`except AIClientError`（覆盖
    `AIGenerationError` 全站失败与 `ModerationBlocked` 内容拦截）统一转
    `PolishUnavailable`，不再区分"未配置凭据"与"调用异常"（原实现只有前置的
    "未配置 GCP_PROJECT_ID"走 `PolishUnavailable`，模型调用异常走通用
    `RuntimeError`）。下游 `web/model_studio.py::api_model_polish` 因此对"模型调用
    异常/被拦截"这类场景的响应码由 502 变为 400——按 plan 字面指示实现，未额外改
    该路由（`polish_enabled` GET 探活标志仍读 `config.GCP_PROJECT_ID`，与本次改动
    范围无关，未触碰）。
- `core/feishu_import/slogan.py::generate`：删掉 `config.get_client()` 前置探活、
  `types.Part.from_bytes` 多模态图片封装、`core.ai_resilience.generate_content_resilient`
  调用，改为把截图字节解码成 `PIL.Image` 列表后调
  `analyze_with_fallback(imgs, prompt, _SLOGAN_SCHEMA, prefer="gemini")`。
  - 偏离点：`response_schema` 从原来的 `{type: ARRAY, items: STRING}`
    （模型直接吐数组）改为 `{"slogans": [STRING]}`（object 包一层）——同
    `prompt_polish` 的原因，统一入口只接受 JSON object 输出。`n`（截图张数，
    每次调用可变）不写进 schema 的 `minItems`/`maxItems`，靠新增
    `_coerce_slogans(items, n)` 客户端裁/补到恰好 n 条（行为与原 `_parse_slogans`
    的裁补逻辑一致）。
  - 删除 `_parse_slogans`（原本兼容"markdown fence 包裹的 JSON 数组"/"按行切"两种
    脏文本解析路径——迁移后模型响应已由 `response_schema` 强制结构化，两条脏解析
    路径成为死代码，一并清理；无独立测试覆盖它，只通过 `generate()` 间接测）。
  - "无可用后端"不再单独前置探活——现在与"调用超时/限流"共用同一条
    `except Exception` 重试→占位回路（`analyze_with_fallback` 在凭据全部缺失/
    全站失败时同样抛异常，被统一兜住），行为对外一致（仍是"重试耗尽→占位，不抛"）。

### 新增/改动测试
- `tests/test_prompt_polish.py`：全量改写为 monkeypatch `pp.analyze_with_fallback`
  （不再模拟 `config.get_client()`），新增 `test_polish_unavailable_when_moderation_blocked`
  覆盖 `ModerationBlocked` 同样转 `PolishUnavailable` 的新语义，
  `test_polish_raises_when_no_text_returned` 覆盖"调用成功但空文本"仍是普通
  `RuntimeError`（非 `PolishUnavailable`）。
- `tests/test_feishu_slogan.py`：`generate()` 相关用例全量改写为 monkeypatch
  `slogan.analyze_with_fallback`（返回 `{"slogans": [...]}` 而非原始 JSON 文本），
  新增 `test_generate_passes_pil_images_and_schema` 校验截图被解码成 PIL Image
  列表、`schema`/`prefer` 透传正确。

### 验收结果
- `.venv/bin/python -m pytest tests/test_prompt_polish.py tests/test_feishu_slogan.py` → 31 passed。
- 无回归：`.venv/bin/python -m pytest tests/test_model_studio_api.py tests/test_corner_model_theme.py
  tests/test_slogan_api.py tests/test_feishu_import_template_flag.py
  tests/test_feishu_import_empty_title.py demo/collage_poster/tests/test_server_create_project.py`
  → 全绿（这些文件均直接 mock `polish_theme`/`polish_base`/`expand_scene_from_theme`/
  `slogan.generate` 本身，未触达内部实现，不受本次改动影响）。
