---
id: 183-ai-providers-gemini-text
title: Gemini 文本/视觉理解 provider（中转站池化）
depends_on: [178-ai-providers-errors, 179-ai-providers-relay-pool]
max_retries: 3
---

## 背景 / 目标
文本/视觉理解 provider，中转站池化 Gemini（同 181 的客户端构造方式），统一现有 7+ 处硬
编码 `"gemini-3.5-flash"` 的 JSON 模式调用契约为一个函数：喂图（可选）+ prompt +
`response_schema` → 结构化 `dict`。

## 具体改动点
- [1] 改 `config.py`：新增 `GEMINI_TEXT_API_KEY`/`_API_BASE`/`_API_KEY_2`/`_API_BASE_2`
  （无默认值）；`GEMINI_TEXT_MODEL = os.environ.get("GEMINI_TEXT_MODEL",
  "gemini-3.5-flash").strip()`。
- [2] 新增 `core/ai_providers/gemini_text.py`：
  - `_client_for(cred)`：与 181 相同的中转构造方式（`vertexai=False` +
    `api_key`/`base_url`）。
  - `_pool()`：`RelayPool(load_credentials_from_env("GEMINI_TEXT"))`。
  - `def _is_moderation_blocked(err: str) -> bool`：本模块自带一份精简版判据（关键词
    `"safety"`/`"blocked"`/`"moderation"`，不 import collage 私有函数），供内部异常
    分类使用。
  - `def analyze(images: Image.Image | list[Image.Image] | None, prompt: str,
    response_schema: dict, *, model: str | None = None) -> dict`：
    - `imgs = [] if images is None else ([images] if isinstance(images, Image.Image)
      else list(images))`；`rgb_imgs = [im.convert("RGB") for im in imgs]`；
      `contents = [prompt, *rgb_imgs]`。
    - `use_model = model or config.GEMINI_TEXT_MODEL`。
    - `_attempt(cred)`：`client = _client_for(cred)`；
      `resp = client.models.generate_content(model=use_model, contents=contents,
      config=types.GenerateContentConfig(thinking_config=types.ThinkingConfig(
      thinking_level="low"), response_mime_type="application/json",
      response_schema=response_schema))`；`text = getattr(resp, "text", None)`；
      无 `text` 抛 `AIGenerationError("AI 分析无有效返回（可能被安全策略拦截）")`；
      捕获异常字符串命中 `_is_moderation_blocked` 时包成 `ModerationBlocked` 再抛；
      `data = json.loads(text)`（`ValueError`/`TypeError` 包成
      `AIGenerationError(f"AI 分析返回非合法 JSON：{e}")`）；非 `dict` 抛
      `AIGenerationError("AI 分析返回结构异常（非 JSON 对象）")`；返回 `data`。
    - `return _pool().run(_attempt)`。

- [3] 新增 `tests/test_ai_providers_gemini_text.py`：覆盖——
  1. 假 client 返回合法 JSON，`analyze()` 正确解析。
  2. 无 `resp.text` 抛 `AIGenerationError`。
  3. 非法 JSON 文本抛 `AIGenerationError`。
  4. 命中 moderation 关键词抛 `ModerationBlocked`。
  5. 站内多凭据轮换（第 1 凭据超时切第 2 凭据成功）。
  6. `model` 参数覆盖默认值。

## 验收标准
- `.venv/bin/python -m pytest tests/test_ai_providers_gemini_text.py` 全绿
- `.venv/bin/python -m pytest tests/test_ai_providers_errors.py tests/test_ai_providers_relay_pool.py tests/test_ai_providers_gemini_text.py` 全绿

## 执行摘要
`config.py`：新增 `GEMINI_TEXT_API_KEY[_2]`/`_API_BASE[_2]`（无默认值）、
`GEMINI_TEXT_MODEL`（默认 `gemini-3.5-flash`）。

新增 `core/ai_providers/gemini_text.py`：`_client_for`（与 `gemini_image` 相同的中转
构造方式）、`_pool()`（懒加载 `RelayPool`）、`_is_moderation_blocked`（精简关键词
判据，独立于其它模块）、`_attempt`（单次调用：`GenerateContentConfig` 用
`thinking_level="low"` + `response_mime_type="application/json"` +
`response_schema`，仿 `core/bg_prompt_infer.py` 已验证的调用形态；客户端异常先判
moderation 再原样 re-raise 交 `RelayPool`；无 `resp.text`/JSON 解析失败/非 dict
均抛 `AIGenerationError`）、`analyze(images, prompt, response_schema, *, model=None)`
（`images` 归一化 `None`/单图/列表三态，`contents=[prompt, *imgs]`）。

新增 `tests/test_ai_providers_gemini_text.py`（6 例：成功解析、无 text 抛错、非法
JSON 抛错、moderation 命中抛 `ModerationBlocked`、站内多凭据轮换、`model` 覆盖
默认值）。

验收结果：`tests/test_ai_providers_gemini_text.py` 6 passed；无回归三件套合计
19 passed。
