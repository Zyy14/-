"""Context：一次跑图的「黑板」。

engine 对具体业务零感知，只把这块黑板递给每个 handler：
- shared：只读的 ProjectInput（业务事实）
- products：step 产物表，id → 真值，**只增不改**（重复 id 报错），保证黑板可追溯
- ai：口子1，注入的 AI 能力（文生图/图生图等），engine 不关心其形状
- resolve_asset：口子2，路径解析回调（相对资源名 → 可用路径/字节），engine 不关心其实现
- seed：run-level 随机种子，供 handler 派生确定性行为
- options：口子3，本次跑图的运行期选项（前端开关等），engine 不解释其含义，
  只透传给 handler 自取（如 card-fan 的「模特网格」开关）。缺省空 dict。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from .project_input import ProjectInput


@dataclass
class Context:
    """跑图黑板。products 只增不改，其余字段构造后不变。"""

    shared: ProjectInput
    ai: Any
    resolve_asset: Callable[[str], Any]
    seed: int
    options: dict[str, Any] = field(default_factory=dict)
    products: dict[str, Any] = field(default_factory=dict)
    quality_reports: dict[str, dict[str, Any]] = field(default_factory=dict)
    timings: list[dict[str, Any]] = field(default_factory=list)

    def put(self, step_id: str, value: Any) -> None:
        """写入一个 step 产物；同一 id 重复写入报错（黑板只增不改）。"""
        if step_id in self.products:
            raise ValueError(f"products 已存在 id={step_id!r}，黑板只增不改")
        self.products[step_id] = value

    def get(self, step_id: str) -> Any:
        """按 id 取产物；缺失报错并点名。"""
        if step_id not in self.products:
            raise ValueError(f"products 缺少 id={step_id!r}")
        return self.products[step_id]
