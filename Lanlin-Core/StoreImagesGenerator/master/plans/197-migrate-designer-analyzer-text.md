---
id: 197-migrate-designer-analyzer-text
title: 模板设计台分析（designer/analyzer.py）接入统一文本入口
depends_on: [185-ai-providers-text-fallback]
max_retries: 3
---

## 背景 / 目标
`core/designer/analyzer.py` 是现状唯一未接入降级重试的分析点（直连
`client.models.generate_content`，不走任何 resilience），本 plan 顺带补上这个缺口。

## 具体改动点
- [1] 改 `core/designer/analyzer.py`：删除 `client = config.get_client()` 直连与
  `client.models.generate_content(model=model_name, contents=[image_part,
  user_prompt])` 裸调，改为
  `analyze_with_fallback(image, user_prompt, response_schema=_ANALYZER_SCHEMA, model=model_name,
  prefer="gemini")`（现状分析走的是自由文本 JSON 输出而非严格 schema——若原实现没有
  现成 `response_schema` 变量，本 plan 需要按现有返回字段结构补一个宽松兜底 schema
  `{"type":"OBJECT"}`，具体处理方式记入执行摘要）。原有裸
  `except Exception as e: logger.error(...)` 改为区分 `ModerationBlocked`/
  `AIGenerationError` 分别给用户提示（现状缺失的错误分类，本 plan 顺带补上）。

## 验收标准
- 先 `grep -rln "designer.analyzer\|designer_analyzer" tests/` 反查确认实际测试文件名；有命中则对命中文件运行 `.venv/bin/python -m pytest <命中文件>` 全绿；无命中则在本 plan 内新增 `tests/test_designer_analyzer.py` 覆盖"分析成功解析 dict"与"AI 不可用时的错误提示分类"两个场景并跑绿

## 执行摘要

### 改动
- `core/designer/analyzer.py::analyze_reference_image`：删除 `config.get_client()`
  直连、`google.genai.types.Part.from_bytes`/`GenerateContentConfig` 手工装配、
  裸 `client.models.generate_content` 调用，改为
  `analyze_with_fallback(image, prompt, _ANALYZER_SCHEMA, model=model_name,
  prefer="gemini")`。删除 `_encode_image`（PIL→PNG 字节，统一入口直收 `PIL.Image`
  不再需要）与 `_parse_json_response`（手工 fence 剥离 + 正则抠 JSON 的脏文本解析，
  迁移后成为死代码）。
- **无现成 `response_schema`（plan 预判的情况）**：本模块的 JSON 输出形状由管理员
  在 `config/example_analysis_prompt.json` 的 `system_prompt` 里自由约定、无固定
  字段，按 plan 指示新增最宽松兜底 `_ANALYZER_SCHEMA = {"type": "OBJECT"}`（不设
  `properties`/`required`），放行任意 object 形状。已知限制：`openai_text.py` 对
  所有 schema 统一用 OpenAI Structured Outputs 的 `strict: true`，而 strict 模式
  官方要求显式枚举 `properties`/`additionalProperties: false`——这个宽松 schema
  退化到 OpenAI 分支时可能不被 OpenAI 侧接受；这是 `openai_text.py` 现有设计
  （180/184 引入，对所有调用方一视同仁）的既有约束，不在本 plan 改动范围内，仅记录
  风险。
- **错误分类补齐（plan 要求的"顺带补上"）**：原来的裸 `except Exception` 分两处
  各自写死"获取 Gemini 客户端失败"/"Gemini 分析调用失败"，现按异常类型拆成
  `except ModerationBlocked`（"AI 分析被内容安全策略拦截"）与
  `except AIGenerationError`（"AI 分析暂不可用"）两条，不再在错误文案里点名
  Gemini（因为失败前可能已经退化到了 OpenAI）。
- **偏离点**（均已在 `analyze_reference_image` 新 docstring 里注明）：
  - `system_instruction` 不再是独立字段（统一入口只接 prompt 字符串 + 可选图），
    改为把 `system_prompt` + 固定的 `user_prompt`（"请分析这张商店图并按指定格式
    输出 JSON。"）拼成一段 prompt。
  - `temperature` 配置项：统一入口不支持覆盖 temperature，读取后不再传给 AI
    调用；`load_analysis_config`/`save_analysis_config` 仍原样读写该字段（管理页
    展示/编辑不受影响），只是它不再影响实际生成温度。
  - JSON 解析失败的语义变化：原实现解析失败时静默降级返回
    `{"raw_response": text, "parse_error": True}`；迁移后 `response_schema` 已在
    provider 层强制结构化解析，"返回非合法 JSON" 现在会显式抛
    `AIGenerationError`（转 `RuntimeError`）而非静默返回劣质结果——`web/designer.py`
    的两处调用点本就用 `except Exception` 兜底转错误提示，对外行为一致（不再有
    "看似分析成功但内容是 parse_error 占位"的隐蔽状态）。

### 新增测试
`grep -rln "designer.analyzer\|designer_analyzer\|analyze_reference_image" tests/`
零命中——全模块此前无任何测试（是全仓库唯一未接入任何降级重试也未被测过的分析点）。
按 plan 指示新增 `tests/test_designer_analyzer.py`：
- 分析成功返回 `analyze_with_fallback` 给的 dict，且 prompt/schema/model/prefer
  透传正确（含 `config_override` 覆盖 `system_prompt`/`model` 的场景）。
- `ModerationBlocked` → `RuntimeError`（含"内容安全策略拦截"提示）。
- `AIGenerationError` → `RuntimeError`（含"暂不可用"提示）。
- 顺带补了 `load_analysis_config`/`save_analysis_config` 的默认值与读写回环
  （原本也无测试，本次一并补齐，不额外新开 plan）。

### 验收结果
- `.venv/bin/python -m pytest tests/test_designer_analyzer.py` → 6 passed。
- 无回归：`.venv/bin/python -m pytest tests/test_designer_generate_api.py
  tests/test_designer_task_worker.py` → 6 passed（未直接触达 `analyzer.py`，
  但同属 `core/designer`/`web/designer.py` 关联模块）。
