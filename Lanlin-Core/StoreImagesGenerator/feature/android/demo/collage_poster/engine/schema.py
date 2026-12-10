"""模板 schema：读 JSON + 结构校验。

模板形如：
    {
      "steps": [
        {"id": "bg", "type": "text_to_image", "inputs": [], "params": {...}},
        {"id": "phone", "type": "compose_phone", "inputs": "bg", "params": {...}},
        {"id": "final", "type": "decorate", "inputs": ["bg", "phone"]}
      ],
      "outputs": ["final"]
    }

校验规则（任一不满足抛 ValueError，带 step id / 位置定位）：
- 每个 step 有唯一 id（字符串、非空、不重复）
- step.type 落在传入的 known_types 集合内
- step.inputs 引用的 id 必须在**它之前**的 step 已出现（禁前向引用与自引用，天然禁环）
- outputs 每项点名的 id 必须存在
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable


def _as_input_ids(inputs: Any, step_id: str) -> list[str]:
    """把 step.inputs 归一化成 id 列表；支持缺省 / 单 str / str 列表三态。"""
    if inputs is None:
        return []
    if isinstance(inputs, str):
        return [inputs]
    if isinstance(inputs, (list, tuple)):
        ids: list[str] = []
        for i, ref in enumerate(inputs):
            if not isinstance(ref, str) or not ref.strip():
                raise ValueError(
                    f"step {step_id!r} 的 inputs[{i}] 必须为非空字符串，得到 {ref!r}"
                )
            ids.append(ref)
        return ids
    raise ValueError(
        f"step {step_id!r} 的 inputs 必须为字符串或字符串列表，得到 {type(inputs).__name__}"
    )


def validate_template(template: Any, known_types: Iterable[str]) -> dict:
    """对内存中的模板 dict 做结构校验，通过则原样返回。"""
    known = set(known_types)
    if not isinstance(template, dict):
        raise ValueError("模板顶层必须是对象")

    steps = template.get("steps")
    if not isinstance(steps, list) or not steps:
        raise ValueError("模板 steps 必须为非空列表")

    seen: set[str] = set()
    for pos, step in enumerate(steps):
        if not isinstance(step, dict):
            raise ValueError(f"steps[{pos}] 必须是对象")

        step_id = step.get("id")
        if not isinstance(step_id, str) or not step_id.strip():
            raise ValueError(f"steps[{pos}] 的 id 必须为非空字符串，得到 {step_id!r}")
        if step_id in seen:
            raise ValueError(f"step id 重复：{step_id!r}")

        step_type = step.get("type")
        if step_type not in known:
            raise ValueError(
                f"step {step_id!r} 的 type={step_type!r} 未注册（已知：{sorted(known)}）"
            )

        for ref in _as_input_ids(step.get("inputs"), step_id):
            if ref not in seen:
                raise ValueError(
                    f"step {step_id!r} 的 inputs 引用了未在其之前出现的 id={ref!r}"
                    "（禁前向/自/环引用）"
                )

        seen.add(step_id)

    outputs = template.get("outputs")
    if not isinstance(outputs, list) or not outputs:
        raise ValueError("模板 outputs 必须为非空列表")
    for i, ref in enumerate(outputs):
        if not isinstance(ref, str) or ref not in seen:
            raise ValueError(f"outputs[{i}]={ref!r} 点名的 step id 不存在")

    return template


def load_template(path: str | Path, known_types: Iterable[str]) -> dict:
    """读模板 JSON 文件并做 validate_template 校验，返回模板 dict。"""
    p = Path(path)
    with p.open("r", encoding="utf-8") as f:
        template = json.load(f)
    return validate_template(template, known_types)
