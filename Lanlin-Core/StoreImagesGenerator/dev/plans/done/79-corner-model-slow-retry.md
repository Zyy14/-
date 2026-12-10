---
id: 79-corner-model-slow-retry
title: 角落模特 ChatGPT 网关类错误慢重试，3 轮间隔 180 秒
depends_on: [78-model-ref-blacklist]
max_retries: 3
---

## 背景 / 目标
角落模特 ChatGPT 后端的失败分两类：`moderation_blocked` 是确定性内容问题（重试无意义，现状已立即停并触发黑名单计数），网关类（HTTP 524 / HTTP 503 auth_unavailable / RemoteProtocolError / SSL EOF / 超时 / 连接失败）是瞬时/上游问题，值得慢重试。目标：给 `_openai_generate_corner_model` 外层包一层慢重试（最多 3 轮，每轮间隔 180 秒），moderation 立即返回不重试。依赖 78：78 已把 moderation 计数落入该函数，79 在其上包慢重试循环，避免两次改动冲突。仅改角落模特 ChatGPT 后端，gemini / replace 路径不动。

## 具体改动点
- [1] 改 `config.py`：新增 `CORNER_MODEL_SLOW_RETRY`（默认 3）与 `CORNER_MODEL_SLOW_RETRY_WAIT`（默认 180 秒）两个常量，支持环境变量覆盖。
- [2] 改 `core/openai_image_client.py::_openai_generate_corner_model`：外层包慢重试循环（最多 `CORNER_MODEL_SLOW_RETRY` 轮），每轮调用现有生成逻辑（含内层秒级重试）。错误分类：moderation_blocked → 立即返回 None（并保持 78 的 picked[0] 计数）不重试；网关类（524/503 auth_unavailable/RemoteProtocolError/SSL EOF/TimeoutException/ConnectError）→ 等 `CORNER_MODEL_SLOW_RETRY_WAIT` 秒进下一轮；其他未知错误保守归入网关类慢重试。末轮失败返回 None（上游回退 model_ref + BFS）。
- [3] 加/改测试 `tests/test_openai_corner_slow_retry.py`：mock 网关错误验证按 wait 等待且最多 3 轮后返回 None（把 sleep 打桩避免真等 180s）；mock moderation 验证立即返回、不进入等待、picked[0] 计数一次；mock 首轮网关失败次轮成功验证能返回图（验收：`.venv/bin/python -m pytest tests/test_openai_corner_slow_retry.py`）。

## 验收标准
- `.venv/bin/python -m pytest tests/test_openai_corner_slow_retry.py` 全绿
- moderation 命中不触发慢重试等待；网关错误按 180s×最多3轮重试
- 与 78 的黑名单计数共存不冲突，`.venv/bin/python -m pytest tests/test_model_blacklist.py` 仍全绿

## 执行摘要
All three change points are implemented and self-checked.


## 执行摘要

按 plan 79 全部三个改动点落地，给角落模特 ChatGPT 后端加了「网关类错误慢重试」外层循环，moderation 立即返回不重试。

**改了哪些文件**
- `config.py`：新增 `CORNER_MODEL_SLOW_RETRY`（默认 3）与 `CORNER_MODEL_SLOW_RETRY_WAIT`（默认 180.0 秒），走 `_env_float` 支持 .env 覆盖。
- `core/openai_image_client.py`：把原秒级快重试循环抽成 `_corner_model_fast_retry(...)`，返回 `(路径|None, 是否值得慢重试)`。成功 → `(路径, False)`；moderation_blocked → 保持 78 的 `picked[0]` 计数、返回 `(None, False)` 不慢重试；快重试耗尽的超时/连接失败/524/503 auth_unavailable/RemoteProtocolError/SSL EOF/未知错误统一归为 `(None, True)`。`_openai_generate_corner_model` 改为外层慢重试循环（最多 `CORNER_MODEL_SLOW_RETRY` 轮、轮间 `time.sleep(CORNER_MODEL_SLOW_RETRY_WAIT)`），moderation/确定性停止立即返回，末轮失败返回 None 交上游回退。仅改角落模特路径，gemini/replace/模特工坊不动。
- 新增 `tests/test_openai_corner_slow_retry.py`（4 用例，mock `_request_once` + 打桩 `time.sleep`）。

**验收结果**
- `tests/test_openai_corner_slow_retry.py` → 4 passed
- `tests/test_model_blacklist.py` → 9 passed（与 78 共存不冲突）
- config 常量与模块导入自检通过（`SLOW_RETRY=3`、`WAIT=180.0`）
