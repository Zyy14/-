---
id: 179-ai-providers-relay-pool
title: 抽出 RelayPool 公共骨架（多凭据轮换 + 退避 + moderation 短路）
depends_on: [178-ai-providers-errors]
max_retries: 3
---

## 背景 / 目标
全仓库至少 4 处（`core/openai_image_client.py`、`demo/collage_poster/providers/openai_image.py`
及其两个复用方）各自重复实现了"多凭据轮换 + 指数退避 + moderation 短路"的逻辑。本 plan
抽出一个通用 `RelayPool`，把这套骨架逻辑写一次，后续 180/181/183/184 四个 provider 都基于
它构造，不再各写各的轮换循环。

## 具体改动点
- [1] 新增 `core/ai_providers/relay_pool.py`：
  - `@dataclass(frozen=True) class RelayCredential`：字段 `api_key: str`、`api_base: str`、
    `label: str = ""`（供日志用，如 `"凭据1/3"`）。
  - `def load_credentials_from_env(prefix: str) -> list[RelayCredential]`：仿现有
    `core/openai_image_client._resolve_credentials` 的读取形态——读 `{prefix}_API_KEY`/
    `{prefix}_API_BASE`（第 1 对，`os.environ.get(..., "").strip()`，未配 key 整体返回空
    列表）、`{prefix}_API_KEY_2`/`{prefix}_API_BASE_2`、`{prefix}_API_KEY_3`/
    `{prefix}_API_BASE_3`（第 2/3 对仅在 `KEY_N` 非空时纳入；`BASE_N` 为空则沿用第 1 对
    base）。每次调用都直接读 `os.environ`（不做模块级缓存），便于测试
    `monkeypatch.setenv`/`delenv`。`label` 填 `f"凭据{i}/{总数}"`。
  - `class RelayPool`：构造签名 `__init__(self, credentials: list[RelayCredential], *,
    max_retries: int = 2, backoff_base: float = 1.5)`。
  - `RelayPool.run(self, attempt: Callable[[RelayCredential], T]) -> T`：无凭据直接抛
    `AIGenerationError("未配置任何中转站凭据")`；否则按 `credentials` 顺序逐个尝试，每个
    凭据内部做 `max_retries + 1` 次尝试（指数退避 `backoff_base * (2 ** attempt) +
    random.uniform(0.1, 0.5)` 秒），捕获 `ModerationBlocked` 立即重新 `raise`（不重试不换
    凭据），其余异常记录 `last_err = f"{type(e).__name__}: {str(e)[:200]}"` 后继续
    重试/换凭据；全部凭据耗尽抛 `AIGenerationError(f"AI 生成失败：{last_err}")`。
- [2] 新增 `tests/test_ai_providers_relay_pool.py`：覆盖——
  1. `load_credentials_from_env` 三对凭据的读取/缺省沿用主 base/未配返回空列表
     （`monkeypatch.setenv`/`delenv`）。
  2. `RelayPool.run` 单凭据成功直接返回。
  3. 单凭据前 N 次失败第 N+1 次成功（验证重试）。
  4. 第 1 凭据耗尽后切第 2 凭据成功。
  5. 全部凭据耗尽抛 `AIGenerationError`。
  6. 任意时刻抛 `ModerationBlocked` 立即向上抛，不再调用后续凭据（用调用计数器验证
     `attempt` 只被调用 1 次）。
  7. 无凭据列表直接抛 `AIGenerationError`。

## 验收标准
- `.venv/bin/python -m pytest tests/test_ai_providers_relay_pool.py` 全绿
- `.venv/bin/python -m pytest tests/test_ai_providers_errors.py tests/test_ai_providers_relay_pool.py` 全绿（无回归）

## 执行摘要
新增 `core/ai_providers/relay_pool.py`：`RelayCredential`（frozen dataclass，
`api_key`/`api_base`/`label`）、`load_credentials_from_env(prefix)`（每次调用直读
`os.environ`，第 1 对未配 key 返回空列表，第 2/3 对仅 `KEY_N` 非空时纳入、`BASE_N`
为空沿用第 1 对 base，`label` 形如 `"凭据i/总数"`）、`RelayPool`（构造
`max_retries=2`/`backoff_base=1.5`，`run(attempt)` 按凭据顺序逐个尝试，每个凭据内
`max_retries+1` 次快重试 + 指数退避，`ModerationBlocked` 立即上抛不重试不换凭据，
其余异常记 `last_err` 摘要继续，全部耗尽抛 `AIGenerationError`；无凭据直接抛）。
新增 `tests/test_ai_providers_relay_pool.py`（10 例：三对凭据读取/缺省沿用 base/
未配返回空/仅配第 1 对、单凭据成功、单凭据重试后成功、首凭据耗尽切第二个成功、
全部耗尽抛 `AIGenerationError`、moderation 立即短路只调用 1 次、无凭据列表抛错）。

验收结果：`tests/test_ai_providers_relay_pool.py` 与 `tests/test_ai_providers_errors.py`
合计 13 passed（无回归）。
