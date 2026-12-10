---
id: 147-ai-client-llm-analyze
title: ai_client 新增 LLM 多模态分析能力（图+文 → 结构化 JSON），供 handler 调用
depends_on: [143-ai-client-core-robustness]
max_retries: 3
---

## 背景 / 目标

当前 demo 的 `ai_client.py` 只有出图能力（`text_to_image`/`image_to_image`/`phone_screen_replace`，
后端 OpenAI gpt-image）。要让「后续步骤读取统一信息」成立，得先给适配层加一项**通用的 LLM
多模态分析能力**：喂若干图 + 一段 prompt + 一个 JSON schema，拿回结构化 dict。这是口子1（AI 能力）
的扩充，**业务无关**——具体分析什么（主题色/字体/母题）、字段含义与 prompt 措辞不在这里，
留给上层 handler（148）注入。

后端沿用主工具已验证的 gemini 多模态 JSON 模式（见 `core/bg_prompt_infer.py`：
`config.get_client()` + `client.models.generate_content(contents=[prompt, *imgs], config=...)`
+ `response_mime_type="application/json"` + `response_schema`）。守住隔离：只 import demo 自有
`config`（`config.get_client()` 是公开入口）+ `google.genai.types` + `PIL`，**不 import core 私有
函数、不改 core**。对外既有三出图函数签名与行为完全不变，本 plan 只**新增**一个函数。

## 具体改动点

- [1] 改 `demo/collage_poster/ai_client.py`：新增 `analyze_images(images, prompt, response_schema, *, model=None) -> dict`。
  - `images`：单张或多张 `PIL.Image`（内部统一成 list、`convert("RGB")`）；`prompt`：调用方给全的分析指令（本函数不拼词）；`response_schema`：gemini 风格 schema dict（如 `{"type":"OBJECT","properties":{...},"required":[...]}`），由调用方给。
  - 后端走 `config.get_client()` → `client.models.generate_content(model=..., contents=[prompt, *imgs], config=types.GenerateContentConfig(response_mime_type="application/json", response_schema=response_schema, thinking_config=types.ThinkingConfig(thinking_level="low")))`，取 `resp.text` → `json.loads`。
  - `model` 缺省取 demo 自有配置的文本/推理模型（读 `config`，仿 bg_prompt_infer 的 `gemini-3.5-flash` 档；用 `getattr(config, ..., 默认)` 兜底，不硬耦合具体常量名）。
  - 失败语义与既有出图函数对齐：拦截 → `ModerationBlocked`；无返回/JSON 解析失败/字段缺失/客户端异常 → `AIGenerationError`（均继承 `AIClientError(RuntimeError)`，上层可区分）。**本函数只保证「调通 + 返回 dict 或抛可识别异常」，是否降级由上层 handler 决定**。
  - 隔离：只 import `config` / `google.genai.types` / `PIL` / `json`；不 import core 私有函数。
- [2] 新增 `demo/collage_poster/tests/test_ai_client_analyze.py`（或并入 `test_ai_client.py` 新增用例）：monkeypatch `config.get_client` 返回假 client，**不打真实 LLM**。覆盖确定性逻辑——
  - 正常路径：假 client 返回合法 JSON 文本 → `analyze_images` 返回对应 dict；断言 `contents` 里 prompt 在首、图片被 `convert("RGB")` 后随后传入；`response_schema` 与 `response_mime_type="application/json"` 确被透传。
  - 单图/多图两种入参都归一为 list。
  - 失败：`resp.text` 为 None/空、非法 JSON → 抛 `AIGenerationError`；moderation 命中 → 抛 `ModerationBlocked`；client 抛异常 → 抛 `AIGenerationError`。
  - 隔离：`grep -nE "from core|import core" demo/collage_poster/ai_client.py` 无新增 core 私有耦合。

## 验收标准

<!-- 只改 demo 的 ai_client.py 适配层（新增函数），不碰 core/app.py；既有出图函数与其单测不受影响。 -->

- `.venv/bin/python -m pytest demo/collage_poster/tests/test_ai_client_analyze.py` 全绿（若并入则跑 `test_ai_client.py`）
- 无回归：`.venv/bin/python -m pytest demo/collage_poster/tests/test_ai_client.py`（既有出图函数签名/行为未变应全绿）
- 隔离不破：`grep -nE "from core|import core" demo/collage_poster/ai_client.py` 仅剩 docstring/注释提及，无实际 core 私有导入
- 新增函数不打真实 AI 即可跑（全 monkeypatch）

## 执行摘要
全部通过。grep 命中的 4 处均为 docstring/注释里的文字提及（"不 import core 私有函数"、"仿写 core/.."），无实际 core 导入，隔离未破。

---

## 执行摘要

本 plan 在 demo 适配层 `demo/collage_poster/ai_client.py` **新增**一个业务无关的通用多模态 LM 分析能力（口子1扩充），既有三出图函数签名与行为完全不变。

改动文件：
- **`demo/collage_poster/ai_client.py`** [1]
  - 顶部新增 `import json`、`from google.genai import types` 两个导入，以及缺省模型常量 `_ANALYZE_MODEL = "gemini-3.5-flash"`（仿 `core/bg_prompt_infer` 已验证的文本/JSON 档）。
  - 新增 `analyze_images(images, prompt, response_schema, *, model=None) -> dict`：`images` 单张或多张 PIL 图统一成 list 并逐张 `convert("RGB")`；prompt 由调用方给全（本函数不拼词、不追约束）；后端走 `config.get_client()` → `client.models.generate_content(model, contents=[prompt, *imgs], config=GenerateContentConfig(response_mime_type="application/json", response_schema=.., thinking_config=ThinkingConfig(thinking_level="low")))`，取 `resp.text` → `json.loads`。缺省模型按 `getattr(config, "COLAGE_ANALYZE_MODEL", None) or _ANALYZE_MODEL` 兜底，不硬耦合具体常量名。失败语义与出图函数对齐：moderation 命中 → `ModerationBlocked`；无返回/JSON 解析失败/非 dict 结构/客户端异常 → `AIGenerationError`（均继承 `AIClientError(RuntimeError)`）。隔离：只 import `config`/`google.genai.types`/`PIL`/`json`。

- **`demo/collage_poster/tests/test_ai_client_analyze.py`**（新增，[2]，9 用例）：全 monkeypatch `config.get_client` 返回假 client，不打真实 LLM。覆盖——正常路径返回 dict + 断言 prompt 在 contents 首位/图片经 `convert("RGB")`/`response_schema` 与 `response_mime_type` 透传；单图与多图（RGBA/RGB/L 三种模式）都归一为 list 且全转 RGB；`model` 显式覆盖与缺省走 `_ANALYZE_MODEL`；失败路径 `resp.text` 为 None/空、非法 JSON、非 dict、client 抛异常 → `AIGenerationError`，moderation 命中 → `ModerationBlocked`。

验收结果：
- `test_ai_client_analyze.py` → **9 passed**
- 无回归 `test_ai_client.py` → **14 passed**（既有出图函数签名/行为未变）
- 隔离不破：`grep -nE "from core|import core" ai_client.py` 仅剩 4 处 docstring/注释提及，无实际 core 私有导入
- 新增函数全 monkeypatch 即可跑，不打真实 AI
