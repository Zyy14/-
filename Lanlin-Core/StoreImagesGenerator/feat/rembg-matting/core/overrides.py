"""元素级显隐控制与人物图覆盖的纯解析逻辑。

把「页 override → 四个生成判定」与「人物图三级解析的前两级」集中到这里，
不依赖网络与 PIL，便于单元测试。orchestrator 依赖本模块（方向单一，无循环 import）。

约定（见 docs/superpowers/specs/2026-06-11-element-control-design.md）：
- headline / stickers：on / off，缺省 on。
- corner_model / screen_replace：auto / on / off，缺省 auto（保持现有启发式判定）。
- 非法值一律按缺省处理。
"""

from __future__ import annotations

from pathlib import Path

from .prompt_builder import PERSON_MODE_REPLACE, PERSON_MODE_OVERLAY


def resolve_toggle(value, default: bool = True) -> bool:
    """headline / stickers 的纯开关：on→True, off→False, 其余→default。"""
    if value == "on":
        return True
    if value == "off":
        return False
    return default


def resolve_tristate(value, auto_value: bool) -> bool:
    """corner_model 三态：on→True, off→False, auto/非法→auto_value（启发式结果）。"""
    if value == "on":
        return True
    if value == "off":
        return False
    return auto_value


def resolve_person_mode_override(value, auto_mode: str) -> str:
    """screen_replace 三态：on→replace, off→overlay, auto/非法→auto_mode。"""
    if value == "on":
        return PERSON_MODE_REPLACE
    if value == "off":
        return PERSON_MODE_OVERLAY
    return auto_mode


def resolve_model_override(page: dict, product: dict) -> tuple[str | None, bool]:
    """人物图三级解析的前两级：页（model_override）→ 项目全局（model_global）。

    返回 (绝对路径, True) 表示命中用户上传；(None, False) 表示回落系统自动挑
    （上层用 _pick_model_ref / livia 特例）。路径不存在按未命中处理。
    """
    cand = page.get("model_override") or product.get("model_global")
    if cand and Path(cand).exists():
        return cand, True
    return None, False


_MODEL_SIDES = ("left", "center", "right")


def resolve_model_side_scale(override: dict) -> dict:
    """从一页 override 解析模特位置/大小覆盖，返回 {"side":..., "scale":...}。

    每页可选：只把合法字段放进结果，全缺省/非法 → 空 dict（表示不覆盖全局
    所选 model_spec，零漂移守卫点）。
    - model_side：left/center/right，其余忽略。
    - model_scale：可转 float 的字符串/数值，其余忽略。
    """
    out: dict = {}
    side = override.get("model_side")
    if side in _MODEL_SIDES:
        out["side"] = side
    raw_scale = override.get("model_scale")
    if raw_scale is not None:
        try:
            out["scale"] = float(raw_scale)
        except (TypeError, ValueError):
            pass
    return out


def apply_page_override(
    auto_person_mode: str,
    auto_force_corner: bool,
    override: dict | None,
) -> tuple[str, bool, bool, bool, bool, dict]:
    """把一页的 override 应用到生成判定。

    返回 (person_mode, force_corner_overlay, show_headline, show_stickers,
          show_subtitle, model_override)。
    override 为 None/{} 时返回 auto 值 + (True, True, True, {})——这是「一键全量
    生成零漂移」的回归守卫点。
    """
    ov = override or {}
    return (
        resolve_person_mode_override(ov.get("screen_replace"), auto_person_mode),
        resolve_tristate(ov.get("corner_model"), auto_force_corner),
        resolve_toggle(ov.get("headline"), True),
        resolve_toggle(ov.get("stickers"), True),
        resolve_toggle(ov.get("subtitle"), True),
        resolve_model_side_scale(ov),
    )
