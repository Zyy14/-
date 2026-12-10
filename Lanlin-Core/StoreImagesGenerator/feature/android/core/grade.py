"""上架图人像策略分级：按项目设定不同「级别」，每级是一个命名的策略包。

级别本质是「维度 → 预设值」的配置表——不同级别对人像的呈现策略不同（是否外放
右下角模特、是否屏内换人、放几页、人物占比、prompt 尺度偏好）。

与 core/model_spec.py / core/model_backend.py / core/text_style.py 同构：frozen
dataclass + 预设字典 + get_/list_ 查找。加级别 = 改 grade_config.json 数据，不改
代码；加维度 = 给 Grade 加一个字段。extras 承接某级别特有、暂未升为正式维度的配置。

字段语义约定：
- max_personages: 0=不放人像、-1=无上限、正数=允许放人像的页数上限。
- corner_overflow_frac: None 表示沿用各 model_spec 预设的默认出血，不覆盖。

本模块只依赖标准库（json / pathlib / dataclasses），不 import PIL / 任何生图客户端，
保持纯数据抽象、可独立单测。本 plan 只建注册表，不接管线。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

_CONFIG_PATH = Path(__file__).resolve().parent / "grade_config.json"


@dataclass(frozen=True)
class Grade:
    """一个命名的人像策略级别。字段与 grade_config.json 的键一一对应。"""

    id: str
    label: str
    allow_corner: bool
    allow_replace: bool
    max_personages: int  # 0=不放、-1=无上限、正数=页数上限
    prefer_replace: bool
    corner_scale_mul: float
    corner_overflow_frac: float | None  # None=沿用 model_spec 默认出血
    model_prompt_hint: str
    # 突破式内嵌相关维度（带默认值，兼容旧配置）
    replace_style: str = "in_frame"  # in_frame=框内换人 / breakout=突破式冲出框
    breakout_overshoot: float = 0.30  # 突破式冲出框顶的比例
    breakout_h_align: str = "center"  # 突破人像水平对齐
    breakout_scale_mul: float = 1.0  # 突破人像缩放系数
    # 整套兜底外放：为 True 的级别（如 6 级），当整套图里没有任何一页存在「大图内嵌照」
    # （占比 >= UI_PHOTO_QUOTA_THRESHOLD，即计配额档）可换时，给整套补一个角落外放美女
    # （全套仅 1 个）。小图（免配额档）虽照样内嵌，但不算「大图可换」，仍会触发本兜底。
    corner_fallback_when_no_big_photo: bool = False
    extras: dict = field(default_factory=dict)


def _build_registry() -> dict[str, Grade]:
    """启动时读一次 grade_config.json，构建 id -> Grade（保序）。"""
    raw = json.loads(_CONFIG_PATH.read_text(encoding="utf-8"))
    registry: dict[str, Grade] = {}
    for item in raw.get("grades", []):
        gid = str(item["id"])
        registry[gid] = Grade(
            id=gid,
            label=item["label"],
            allow_corner=bool(item["allow_corner"]),
            allow_replace=bool(item["allow_replace"]),
            max_personages=int(item["max_personages"]),
            prefer_replace=bool(item["prefer_replace"]),
            corner_scale_mul=float(item["corner_scale_mul"]),
            corner_overflow_frac=(
                None
                if item.get("corner_overflow_frac") is None
                else float(item["corner_overflow_frac"])
            ),
            model_prompt_hint=item.get("model_prompt_hint", ""),
            replace_style=item.get("replace_style", "in_frame"),
            breakout_overshoot=float(item.get("breakout_overshoot", 0.30)),
            breakout_h_align=item.get("breakout_h_align", "center"),
            breakout_scale_mul=float(item.get("breakout_scale_mul", 1.0)),
            corner_fallback_when_no_big_photo=bool(
                item.get("corner_fallback_when_no_big_photo", False)
            ),
            extras=dict(item.get("extras", {})),
        )
    return registry


_GRADES: dict[str, Grade] = _build_registry()

DEFAULT_GRADE_ID = "8"


def get_grade(grade_id: str | None) -> Grade:
    """按 id 取级别；None / 空 / 未知一律回落默认级（仿 get_model_spec）。"""
    gid = (grade_id or "").strip() or DEFAULT_GRADE_ID
    return _GRADES.get(gid, _GRADES[DEFAULT_GRADE_ID])


def list_grades() -> list[dict[str, str]]:
    """返回 [{id, label}, ...]，顺序即 JSON 声明顺序（前端下拉顺序）。"""
    return [{"id": g.id, "label": g.label} for g in _GRADES.values()]
