"""AI provider 统一异常定义。

全仓库所有 AI 调用（生图 / 文本理解，Gemini / OpenAI，官方或中转站）共用这三个类，
不再各子系统各自定义同名异常。语义：

- `AIClientError`：统一基类，继承 `RuntimeError` 保持向后兼容——上游可用
  `except Exception` 兜底，也可用子类区分失败性质。
- `ModerationBlocked`：内容安全策略拦截——确定性失败，重试/换站/换供应商都无意义。
- `AIGenerationError`：技术性失败——重试耗尽或全部站点/供应商均失败。
"""
from __future__ import annotations


class AIClientError(RuntimeError):
    """AI provider 统一异常基类，上游可用 `except Exception` 兜底，也可用子类区分失败性质。"""


class ModerationBlocked(AIClientError):
    """内容安全策略拦截——确定性失败，重试/换站/换供应商都无意义，直接抛。"""


class AIGenerationError(AIClientError):
    """技术性失败：重试耗尽或全部站点/供应商均失败（网关/瞬时/网络类错误）。"""
