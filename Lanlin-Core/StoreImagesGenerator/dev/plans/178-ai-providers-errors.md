---
id: 178-ai-providers-errors
title: 提升 AI provider 异常为 core/ai_providers/errors.py 规范定义
depends_on: []
max_retries: 3
---

## 背景 / 目标
`ModerationBlocked`/`AIGenerationError` 目前定义在 `demo/collage_poster/ai_client.py`（继承
`AIClientError(RuntimeError)`），是 collage 子系统的私有产物，但其语义（moderation 确定性
失败 vs 技术性失败可重试）适用于全仓库所有 AI 调用。本 plan 把这三个类搬到新包
`core/ai_providers/errors.py` 作为规范定义，`demo/collage_poster/ai_client.py` 改为从新位置
`import` 再重导出，保证现有 `except ai_client.ModerationBlocked` 等写法零改动即可继续工作。
这是后续所有 provider（179 起每个 plan）共用的异常基座。

## 具体改动点
- [1] 新增 `core/ai_providers/__init__.py`（空包声明）。
- [2] 新增 `core/ai_providers/errors.py`：定义 `class AIClientError(RuntimeError)`
  （docstring："AI provider 统一异常基类，上游可用 `except Exception` 兜底，也可用子类区分
  失败性质"）、`class ModerationBlocked(AIClientError)`（"内容安全策略拦截——确定性失败，
  重试/换站/换供应商都无意义"）、`class AIGenerationError(AIClientError)`（"技术性失败：
  重试耗尽或全部站点/供应商均失败"）。三个类逐字对齐 `demo/collage_poster/ai_client.py`
  现有定义（docstring 可精简但语义不变）。
- [3] 改 `demo/collage_poster/ai_client.py`：删除本地 `AIClientError`/`ModerationBlocked`/
  `AIGenerationError` 三个类定义，改为在文件顶部 import 区（`from __future__ import
  annotations` 之后）加 `from core.ai_providers.errors import AIClientError,
  ModerationBlocked, AIGenerationError`。
- [4] 新增 `tests/test_ai_providers_errors.py`：验证三个类的继承关系
  （`issubclass(ModerationBlocked, AIClientError)`、`issubclass(AIGenerationError,
  AIClientError)`、`issubclass(AIClientError, RuntimeError)`）与可正常 `raise`/`except`。

## 验收标准
- `.venv/bin/python -m pytest tests/test_ai_providers_errors.py` 全绿
- 无回归：`.venv/bin/python -m pytest demo/collage_poster/tests/test_ai_client.py demo/collage_poster/tests/test_ai_client_analyze.py demo/collage_poster/tests/test_provider_gemini_image.py` 全绿（异常类改了来源，行为不变）
- `.venv/bin/python -c "from demo.collage_poster import ai_client; from core.ai_providers.errors import ModerationBlocked; assert ai_client.ModerationBlocked is ModerationBlocked"` 通过（确认是同一个类对象，不是重新定义的同名类）

## 执行摘要
新增 `core/ai_providers/__init__.py`（空包）与 `core/ai_providers/errors.py`（定义
`AIClientError(RuntimeError)`/`ModerationBlocked(AIClientError)`/
`AIGenerationError(AIClientError)`，docstring 精简但语义与原 collage 定义一致）。
`demo/collage_poster/ai_client.py` 删除本地三个类定义，改为
`from core.ai_providers.errors import AIClientError, ModerationBlocked,
AIGenerationError`，三个名字在模块命名空间保留，`providers/openai_image.py`/
`providers/gemini_image.py` 里 `ai_client.ModerationBlocked` 等属性访问写法不变即可继续
工作（验证过是同一个类对象，非重新定义）。新增 `tests/test_ai_providers_errors.py`
（4 例：继承关系、`raise`/`except` 两个子类、子类间互不可替换）。

验收结果：`tests/test_ai_providers_errors.py` 4 passed；无回归
`demo/collage_poster/tests/test_ai_client.py` + `test_ai_client_analyze.py` +
`test_provider_gemini_image.py` 合计 68 passed；身份断言
`ai_client.ModerationBlocked is core.ai_providers.errors.ModerationBlocked` 通过。
