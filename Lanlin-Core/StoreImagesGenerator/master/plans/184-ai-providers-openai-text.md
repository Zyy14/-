---
id: 184-ai-providers-openai-text
title: 新增 OpenAI 文本/视觉理解 provider（Structured Outputs + schema 转译）
depends_on: [178-ai-providers-errors, 179-ai-providers-relay-pool]
max_retries: 3
---

## 背景 / 目标
新增 OpenAI 文本/视觉理解 provider，对外契约与 183 完全一致
（`analyze(images, prompt, response_schema, *, model=None) -> dict`），内部用 OpenAI Chat
Completions 的 Structured Outputs（`response_format={"type":"json_schema",
"json_schema":{...}}`）承接同一份 Gemini 风格 `response_schema`，需要一层 schema 转译。

## 具体改动点
- [1] 改 `config.py`：新增 `OPENAI_TEXT_API_KEY`/`_API_BASE`/`_API_KEY_2`/`_API_BASE_2`
  （无默认值）；`OPENAI_TEXT_MODEL = os.environ.get("OPENAI_TEXT_MODEL", "").strip()`
  （**无默认模型名**，未配置时 `analyze()` 直接抛 `AIGenerationError("未配置
  OPENAI_TEXT_MODEL")`，仿现有 `OPENAI_IMAGE_API_KEY` 未配即报错的处理方式，不虚构默认
  模型名）。
- [2] 新增 `core/ai_providers/openai_text.py`：
  - `def _translate_schema(schema: dict) -> dict`：把 Gemini 风格（`{"type":"OBJECT",
    "properties":{...},"required":[...]}`，`type` 值大写如 `OBJECT`/`STRING`/`ARRAY`/
    `NUMBER`/`BOOLEAN`）递归转成 OpenAI JSON Schema 风格（小写 `object`/`string`/
    `array`/`number`/`boolean`；`properties`/`required`/`items` 字段名不变，递归处理
    嵌套 `properties`/`items`）。未知 `type` 值原样小写透传（容错，不因新类型中断）。
  - `def _image_to_data_url(im: Image.Image) -> str`：`buf = io.BytesIO();
    im.convert("RGB").save(buf, format="JPEG", quality=90); return
    f"data:image/jpeg;base64,{base64.b64encode(buf.getvalue()).decode('ascii')}"`
    （OpenAI 多模态输入走 `image_url` + data URL，与 Gemini 直传 `Image.Image` 对象不同，
    这是两供应商协议差异，本函数是唯一转译点）。
  - `def _is_moderation_blocked(err: str) -> bool`：与 183 同款精简判据（独立定义，不
    互相 import）。
  - `_request_once(cred, prompt, images, response_schema, model)`：组 `messages`（一条
    `user` message，`content` 是 `[{"type":"text","text":prompt},
    *[{"type":"image_url","image_url":{"url":_image_to_data_url(im)}} for im in images]]`），
    `POST {cred.api_base}/chat/completions`（`httpx.Client`，超时对齐现有
    `_TIMEOUT = httpx.Timeout(300.0, connect=180.0)`），
    `json={"model":model,"messages":messages,"response_format":{"type":"json_schema",
    "json_schema":{"name":"result","schema":_translate_schema(response_schema),
    "strict":True}}}`，`headers={"Authorization": f"Bearer {cred.api_key}"}`。非 200
    且响应文本命中 `_is_moderation_blocked` 抛 `ModerationBlocked`，否则抛普通
    `Exception`。200 时取 `resp.json()["choices"][0]["message"]["content"]` 做
    `json.loads`，非 dict 或解析失败抛 `AIGenerationError`。
  - `def analyze(images, prompt, response_schema, *, model=None) -> dict`：
    `use_model = model or config.OPENAI_TEXT_MODEL`，为空抛
    `AIGenerationError("未配置 OPENAI_TEXT_MODEL")`；`imgs` 归一化同 183；
    `return _pool().run(lambda cred: _request_once(cred, prompt, imgs, response_schema, use_model))`。
- [3] 新增 `tests/test_ai_providers_openai_text.py`：覆盖——
  1. `_translate_schema` 转译（`{"type":"OBJECT","properties":{"x":{"type":"STRING"}},
     "required":["x"]}` → 对应小写结构，含嵌套 `ARRAY`/`items` 场景）。
  2. 假 httpx 响应成功解析。
  3. `OPENAI_TEXT_MODEL` 未配置直接抛 `AIGenerationError`（不发请求）。
  4. 站内轮换与 moderation 短路（与 183 对称的用例）。
  5. 多图输入时 `messages` 里 `image_url` 条目数与传入图片数一致。

## 验收标准
- `.venv/bin/python -m pytest tests/test_ai_providers_openai_text.py` 全绿
- `.venv/bin/python -m pytest tests/test_ai_providers_errors.py tests/test_ai_providers_relay_pool.py tests/test_ai_providers_openai_text.py` 全绿

## 执行摘要
`config.py`：新增 `OPENAI_TEXT_API_KEY[_2]`/`_API_BASE[_2]`（无默认值）、
`OPENAI_TEXT_MODEL`（默认空字符串，不虚构模型名）。

新增 `core/ai_providers/openai_text.py`：`_translate_schema`（递归把 Gemini
大写 `type` 转 OpenAI 小写，`properties`/`items` 递归处理，未知类型原样小写
透传）、`_image_to_data_url`（PIL 转 JPEG data URL）、`_is_moderation_blocked`
（独立精简判据）、`_request_once`（组 `messages`（text + N 张 `image_url`）→
`POST {base}/chat/completions`，`response_format={"type":"json_schema",...,
"strict":True}`；非 200 且命中 moderation 抛 `ModerationBlocked`，否则
`RuntimeError`；200 时解析
`choices[0].message.content` 为 JSON，失败/非 dict 抛 `AIGenerationError`）、
`analyze(images, prompt, response_schema, *, model=None)`（`model` 未配置时
不发请求直接抛 `AIGenerationError`）。

新增 `tests/test_ai_providers_openai_text.py`（6 例：schema 转译含嵌套
`ARRAY`/`items`、成功解析、`OPENAI_TEXT_MODEL` 未配直接抛错不发请求、站内轮换
+moderation 短路、多图 `image_url` 条目数与输入一致）。

验收结果：`tests/test_ai_providers_openai_text.py` 6 passed；无回归三件套合计
19 passed。
