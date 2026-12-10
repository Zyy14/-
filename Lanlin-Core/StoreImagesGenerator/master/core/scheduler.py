"""批量参数调度器（scheduler）：批量生成时「怎么搭配」的纯决策大脑。

批量生成把布局 / 文字样式 / 字体 / 边框 / 背景描述 / 配色等维度独立随机去重
（见 app.py `_pick_variant_styles`）。纯独立随机不够美观——某些搭配才好看、某些
级别下某些布局不该出现。本模块引入两个锚点键（**布局 layout_id** + **分级 grade**），
在保留随机性的前提下把随机限定在「好看的子集」内，并支持把好看的组合以「布局套 /
锚点偏好」固化。

与 core/grade.py 读 grade_config.json 同构：启动读一次 scheduler_config.json，
`_build_registry()` 构建注册表 + 启动校验，业务代码只调 `resolve_*()` 查询函数。

边界：本模块只做「给定锚点 → 产出候选池 / 候选子集」的纯决策，不做 IO（除启动读
config）、不生成图片、不 import app。最终随机抽取与去重仍由 `_pick_variant_styles`
负责。稀疏覆盖原则：配置只写「需要偏离默认」的项，未提及的布局正常混抽、无偏好。

只依赖标准库 + core.layouts / core.grade / 各维度 list_*，可独立单测。
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from . import bg_prompt, fonts, frame_style, grade, prompt_builder, text_style
from .layouts import list_layouts

logger = logging.getLogger(__name__)

_CONFIG_PATH = Path(__file__).resolve().parent / "scheduler_config.json"

# 偏好维度键名。palette 的合法 id 是配色索引（0..N-1）的字符串；bg_lightness 是
# 「明度基调」宏观轴（bright/dark_contrast/deep_moody），默认无 config 偏好 → 由
# _pick_variant_styles 等概率随机（bright 档零回归）。
_DIMENSIONS = ("text_style", "font", "frame_style", "bg_prompt", "palette", "bg_lightness", "bg_light_texture", "bg_pattern")


def _valid_layout_ids() -> set[str]:
    return {d["id"] for d in list_layouts()}


def _valid_grade_ids() -> set[str]:
    return {d["id"] for d in grade.list_grades()}


def _valid_dimension_ids(dim: str) -> set[str]:
    """某维度当前注册表里合法的 id 集合。"""
    if dim == "text_style":
        return {d["id"] for d in text_style.list_text_styles()}
    if dim == "font":
        return {d["id"] for d in fonts.list_fonts()}
    if dim == "frame_style":
        return {d["id"] for d in frame_style.list_frame_styles()}
    if dim == "bg_prompt":
        return {d["id"] for d in bg_prompt.list_bg_prompts()}
    if dim == "palette":
        return {str(i) for i in range(len(prompt_builder.BACKGROUND_PALETTES))}
    if dim == "bg_lightness":
        return set(prompt_builder.BG_LIGHTNESS_IDS)
    if dim == "bg_light_texture":
        return set(prompt_builder.BG_LIGHT_TEXTURE_IDS)
    if dim == "bg_pattern":
        return set(prompt_builder.BG_PATTERN_IDS)
    return set()


def _load_config() -> dict:
    """读 scheduler_config.json；缺失 / 解析失败 → WARNING + 退化空配置 {}（等价纯随机）。"""
    try:
        return json.loads(_CONFIG_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        logger.warning("scheduler_config.json 缺失，调度器退化为空配置（纯随机）")
        return {}
    except (json.JSONDecodeError, OSError) as exc:
        logger.warning("scheduler_config.json 解析失败（%s），调度器退化为空配置（纯随机）", exc)
        return {}


def _validate_pref(prefs: dict, *, where: str) -> dict:
    """校验一个偏好字典（grade_prefs / layout_prefs 的值里的维度子集）。

    只保留 _DIMENSIONS 里的维度键；每个维度逐个 id 校验，失效 id → WARNING 并剔除；
    某维度剔空 → 丢弃该维度（等价无偏好，回落下一级）。exclude_layouts 由调用方另行处理。
    """
    out: dict[str, list] = {}
    for dim in _DIMENSIONS:
        if dim not in prefs:
            continue
        raw = prefs[dim]
        if not isinstance(raw, list):
            logger.warning("scheduler_config：%s 的 %s 不是数组，忽略", where, dim)
            continue
        valid_ids = _valid_dimension_ids(dim)
        kept: list = []
        for value in raw:
            key = str(value)
            if key in valid_ids:
                kept.append(value)
            else:
                logger.warning("scheduler_config：%s 的 %s 引用了不存在的 id %r，忽略该项", where, dim, value)
        if kept:
            out[dim] = kept
    return out


def _build_registry(config: dict) -> dict:
    """把 config 解析成内部注册表，并做启动校验（失效 id 记 WARNING 并忽略该条，不崩）。

    返回 {"layout_sets": [(member,...), ...], "layout_sequences": [(member,...), ...],
          "set_only": set[str],
          "grade_prefs": {gid: {"exclude_layouts": set, <dim>: list}},
          "layout_prefs": {lid: {<dim>: list}}}。

    layout_sets 与 layout_sequences 都存 tuple，但语义不同：套=二元交替对（抽中按页
    i % 2 交替、起始随机翻转），序列=逐页固定顺序（抽中按 seq[i % len] 展开、不翻转）。
    进池时套以 tuple、序列以 list 表达，供 _pick_variant_styles 的 isinstance 分流。
    """
    valid_layouts = _valid_layout_ids()
    valid_grades = _valid_grade_ids()

    # ① 布局套：成员须全部合法，否则丢弃整个套。
    layout_sets: list[tuple[str, ...]] = []
    for item in config.get("layout_sets", []) or []:
        sid = item.get("id", "?")
        members = item.get("members", []) or []
        bad = [m for m in members if m not in valid_layouts]
        if bad:
            logger.warning("scheduler_config：布局套 %s 含不存在的成员 %s，丢弃整个套", sid, bad)
            continue
        if not members:
            logger.warning("scheduler_config：布局套 %s 成员为空，丢弃", sid)
            continue
        layout_sets.append(tuple(members))

    # ①' 布局序列：与套同构校验（成员全合法才纳入），存 tuple、进池转 list。
    layout_sequences: list[tuple[str, ...]] = []
    for item in config.get("layout_sequences", []) or []:
        sid = item.get("id", "?")
        members = item.get("members", []) or []
        bad = [m for m in members if m not in valid_layouts]
        if bad:
            logger.warning("scheduler_config：布局序列 %s 含不存在的成员 %s，丢弃整条序列", sid, bad)
            continue
        if not members:
            logger.warning("scheduler_config：布局序列 %s 成员为空，丢弃", sid)
            continue
        layout_sequences.append(tuple(members))

    # ② 布局标记：只保留合法布局 id 的 set_only。
    set_only: set[str] = set()
    for lid, flags in (config.get("layout_flags", {}) or {}).items():
        if lid not in valid_layouts:
            logger.warning("scheduler_config：layout_flags 引用了不存在的布局 %r，忽略", lid)
            continue
        if isinstance(flags, dict) and flags.get("set_only"):
            set_only.add(lid)

    # ③ grade 锚点偏好：键须为合法 grade；exclude_layouts 逐个校验；其他维度走 _validate_pref。
    grade_prefs: dict[str, dict] = {}
    for gid, prefs in (config.get("grade_prefs", {}) or {}).items():
        if gid not in valid_grades:
            logger.warning("scheduler_config：grade_prefs 引用了不存在的分级 %r，忽略", gid)
            continue
        if not isinstance(prefs, dict):
            logger.warning("scheduler_config：grade_prefs[%s] 不是对象，忽略", gid)
            continue
        entry: dict = {}
        excl_raw = prefs.get("exclude_layouts", []) or []
        excl: set[str] = set()
        for lid in excl_raw:
            if lid in valid_layouts:
                excl.add(lid)
            else:
                logger.warning("scheduler_config：grade_prefs[%s].exclude_layouts 引用了不存在的布局 %r，忽略该项", gid, lid)
        if excl:
            entry["exclude_layouts"] = excl
        entry.update(_validate_pref(prefs, where=f"grade_prefs[{gid}]"))
        if entry:
            grade_prefs[gid] = entry

    # ④ 布局锚点偏好：键须为合法布局；维度走 _validate_pref。
    layout_prefs: dict[str, dict] = {}
    for lid, prefs in (config.get("layout_prefs", {}) or {}).items():
        if lid not in valid_layouts:
            logger.warning("scheduler_config：layout_prefs 引用了不存在的布局 %r，忽略", lid)
            continue
        if not isinstance(prefs, dict):
            logger.warning("scheduler_config：layout_prefs[%s] 不是对象，忽略", lid)
            continue
        entry = _validate_pref(prefs, where=f"layout_prefs[{lid}]")
        if entry:
            layout_prefs[lid] = entry

    return {
        "layout_sets": layout_sets,
        "layout_sequences": layout_sequences,
        "set_only": set_only,
        "grade_prefs": grade_prefs,
        "layout_prefs": layout_prefs,
    }


_REGISTRY: dict = _build_registry(_load_config())


def _base_pool() -> list:
    """set_only 剔除后、grade 排除前的候选池：
    [非 set_only 单布局...] + [布局套 tuple...] + [布局序列 list...]。

    套存 tuple（二元交替）、序列进池转 list（逐页固定顺序），二者靠 isinstance 在
    _pick_variant_styles 分流。序列成员不受 set_only 影响（set_only 只约束单布局候选）。
    """
    singles = [d["id"] for d in list_layouts() if d["id"] not in _REGISTRY["set_only"]]
    sequences = [list(seq) for seq in _REGISTRY["layout_sequences"]]
    return singles + list(_REGISTRY["layout_sets"]) + sequences


def resolve_layout_pool(grade_id: str | None) -> list:
    """返回过滤后的布局候选池（str + tuple + list 混合）。

    元素语义：str=单布局；tuple=布局套（二元交替）；list=布局序列（逐页固定顺序）。
    构造顺序：[所有单布局] + [所有布局套(tuple)] + [所有布局序列(list)]
      → 剔除 set_only 单布局（套/序列成员保留）
      → 按该 grade 的 exclude_layouts 剔除命中单布局 + 整套/整条序列排除含被禁成员者
      → 结果为空（极端配置）→ WARNING + 回退「不按 grade 排除」的全池。
    grade_id 为 None → 不做 grade 排除。这是批量布局候选池的唯一真源，序列亦受 grade 约束。
    """
    base = _base_pool()
    if grade_id is None:
        return base
    excl = _REGISTRY["grade_prefs"].get(grade_id, {}).get("exclude_layouts")
    if not excl:
        return base

    filtered: list = []
    for item in base:
        if isinstance(item, (tuple, list)):
            # 整套/整条序列排除：含任一被禁成员则整个不参与（tuple=套，list=序列）。
            if any(m in excl for m in item):
                continue
        elif item in excl:
            continue
        filtered.append(item)

    if not filtered:
        logger.warning(
            "scheduler：grade %s 的 exclude_layouts 把候选池排空，回退到不排除的全池以保证出图",
            grade_id,
        )
        return base
    return filtered


def resolve_dimension(dim: str, layout_id: str | None, grade_id: str | None) -> list | None:
    """按决策链 grade 偏好 > 布局偏好 返回某维度的候选子集。

    两者都无偏好 → 返回 None（= 无偏好，交回 _pick_variant_styles 的兜底随机）。
    返回子集里的失效 id 已在 _build_registry 期剔除。
    """
    if grade_id is not None:
        vals = _REGISTRY["grade_prefs"].get(grade_id, {}).get(dim)
        if vals:
            return list(vals)
    if layout_id is not None:
        vals = _REGISTRY["layout_prefs"].get(layout_id, {}).get(dim)
        if vals:
            return list(vals)
    return None


def list_layout_sets() -> list:
    """返回注册的布局套成员元组列表（供接线 / 调试用）。"""
    return list(_REGISTRY["layout_sets"])


def list_layout_sequences() -> list:
    """返回注册的布局序列成员元组列表（供接线 / 调试用）。"""
    return list(_REGISTRY["layout_sequences"])
