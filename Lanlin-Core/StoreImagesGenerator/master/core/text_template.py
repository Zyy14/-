"""外置 JSON 文字模板加载器（把硬编码预设搬成「丢一个文件即生效」）。

`templates/text_styles/*.json` 每个文件描述一套文字样式，反序列化为
`core.text_style.TextStyle`（含 PillStyle 嵌套与声明式 effects 列表）。加预设 =
新增一个 JSON 文件，零改码（被 core.text_style 扫描合并进 _PRESETS）。

约定：
- 只依赖标准库（json / pathlib / logging / dataclasses）+ core.text_style 的数据类，
  不 import PIL / image_utils；与 core.text_style 的纯数据约定一致。
- 容错优先（声明式数据不应炸掉服务）：
    * 模板级错误（非法 JSON / 缺 id）→ 跳过该模板 + warning；
    * 单个 effect 非法（非 dict / 缺 type / 未知 type）→ 丢弃该 effect + warning，
      模板其余部分照常加载；
    * 未知顶层字段 → 跳过该字段 + warning，不影响已知字段。
- **`title_mode` 已废弃**（plan 18 删除）：其 first_word/block 语义由 TextStyle 的
  `emphasis_mode`(+`emphasis_n`) 取代。仍写 `title_mode` 的旧模板不会报错——它会走
  "未知顶层字段跳过 + warning" 分支被安全忽略（建议改写为 `emphasis_mode`）。
- **颜色语义值不在加载期解析**：effects 列表里的颜色（`[r,g,b]` / `"accent"` /
  `"readable_on_white"`）原样保留，渲染期由 core.text_effects 的 Palette 解析。
"""

from __future__ import annotations

import json
import logging
from dataclasses import fields
from pathlib import Path

logger = logging.getLogger(__name__)

# core/text_template.py → core → 仓库根 → templates/text_styles
_TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates" / "text_styles"

# 已知 effect type（core.text_effects 注册表的真源镜像）。加载期用它判定「未知 type」；
# 优先采信运行时注册表（见 _known_effect_types），注册表不可用时回落到此常量。
# 新增 effect handler 时同步在此登记。
_FALLBACK_EFFECT_TYPES = frozenset(
    {"fill", "stroke", "glow", "decor", "long_shadow", "shadow"}
)

# TextStyle 中需把 JSON 数组转成元组的颜色/系数字段（嵌套数组递归转元组）。
_STYLE_TUPLE_FIELDS = frozenset({
    "font_candidates",
    "main_stroke_rgba",
    "shadow_offsets",
    "main_fill_gradient",
    "main_glow_rgba",
    "sub_color_rgb",
    "sub_stroke_rgba",
})
# PillStyle 中需转元组的颜色/系数字段。alpha_gradient 是 dict（不转元组），故不列入。
_PILL_TUPLE_FIELDS = frozenset({
    "fill_rgba",
    "fill_gradient",
    "bevel_highlight_rgba",
    "corner_radii",
})


def _known_effect_types() -> set[str]:
    """已注册的 effect type 集合（优先运行时注册表，回落常量镜像）。

    注意 core.text_style → core.text_template → core.text_effects → core.text_style
    存在潜在循环：text_style 首次构建 _PRESETS 期间注册表尚未就绪，import 会失败。
    这里捕获并回落到 _FALLBACK_EFFECT_TYPES（已覆盖全部已知 type），保证「未知 type」
    判定始终可用、且不会因循环 import 把 text_style 的导入炸掉。
    """
    try:
        from core.text_effects import _HANDLERS  # 延迟 import 打破潜在循环

        if _HANDLERS:
            return set(_HANDLERS.keys())
    except Exception:
        pass
    return set(_FALLBACK_EFFECT_TYPES)


def _coerce_tuples(value):
    """把 JSON 数组递归转成元组（字符串/数字/None 等原样返回）。"""
    if isinstance(value, list):
        return tuple(_coerce_tuples(v) for v in value)
    return value


def _deserialize_pill(data: dict, template_id: str):
    """把 dict 反序列化为 PillStyle；未知字段跳过 + warning。"""
    from core.text_style import PillStyle

    valid = {f.name for f in fields(PillStyle)}
    kwargs = {}
    for k, v in data.items():
        if k not in valid:
            logger.warning("模板 %s 的 pill 含未知字段 %r，跳过", template_id, k)
            continue
        kwargs[k] = _coerce_tuples(v) if k in _PILL_TUPLE_FIELDS else v
    return PillStyle(**kwargs)


def _clean_effects(raw, template_id: str) -> tuple:
    """校验 effects 列表：每项须为带已知 type 的 dict，否则丢弃 + warning。

    颜色等参数原样保留（不在加载期解析），渲染期由 Palette 处理。
    """
    if not isinstance(raw, list):
        logger.warning("模板 %s 的 effects 不是列表，忽略", template_id)
        return ()
    known = _known_effect_types()
    cleaned = []
    for idx, eff in enumerate(raw):
        if not isinstance(eff, dict):
            logger.warning("模板 %s 第 %d 个 effect 不是对象，跳过", template_id, idx)
            continue
        etype = eff.get("type")
        if not isinstance(etype, str) or not etype.strip():
            logger.warning("模板 %s 第 %d 个 effect 缺 type，跳过", template_id, idx)
            continue
        if etype not in known:
            logger.warning(
                "模板 %s 第 %d 个 effect 为未知 type=%r，跳过", template_id, idx, etype
            )
            continue
        cleaned.append(dict(eff))  # 浅拷贝隔离，颜色语义值保持原样
    return tuple(cleaned)


def deserialize_style(data: dict, template_id: str):
    """把模板 dict 反序列化为 TextStyle（未知顶层字段跳过 + warning）。

    JSON 只需写偏离默认的字段，其余由 TextStyle 默认值兜底（与硬编码预设的写法一致）。
    """
    from core.text_style import TextStyle

    valid = {f.name for f in fields(TextStyle)}
    kwargs = {}
    for k, v in data.items():
        if k in ("id", "label", "enabled"):
            continue  # 注册表元信息 / 开关，不进 TextStyle
        if k not in valid:
            logger.warning("模板 %s 含未知字段 %r，跳过", template_id, k)
            continue
        if k == "pill":
            kwargs[k] = _deserialize_pill(v, template_id) if isinstance(v, dict) else v
        elif k == "main_pill":
            kwargs[k] = _deserialize_pill(v, template_id) if isinstance(v, dict) else None
        elif k == "effects":
            kwargs[k] = _clean_effects(v, template_id)
        elif k in _STYLE_TUPLE_FIELDS:
            kwargs[k] = _coerce_tuples(v)
        else:
            kwargs[k] = v
    return TextStyle(**kwargs)


def _load_one(path: Path):
    """加载单个模板文件 → (id, label, TextStyle)；模板级错误返回 None + warning。"""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        logger.warning("文字模板解析失败：%s，跳过", path, exc_info=True)
        return None
    if not isinstance(data, dict):
        logger.warning("文字模板 %s 顶层不是对象，跳过", path)
        return None
    tid = data.get("id")
    if not isinstance(tid, str) or not tid.strip():
        logger.warning("文字模板 %s 缺合法 id，跳过", path)
        return None
    tid = tid.strip()
    if data.get("enabled") is False:
        logger.info("文字模板 %s（id=%s）enabled=false，跳过注册", path.name, tid)
        return None
    label = data.get("label")
    if not isinstance(label, str) or not label.strip():
        label = tid
    try:
        style = deserialize_style(data, tid)
    except Exception:
        logger.warning("文字模板 %s 反序列化失败，跳过", path, exc_info=True)
        return None
    return tid, label, style


def load_templates() -> dict:
    """扫描 templates/text_styles/*.json，返回 {id: (label, TextStyle)}。

    按文件名排序加载（文件名可用数字前缀控制前端下拉顺序，id 取自 JSON 字段、与文件名
    解耦）。目录缺失返回空 dict（由 core.text_style 的内置兜底预设保证可用）。
    """
    out: dict = {}
    if not _TEMPLATES_DIR.is_dir():
        return out
    for path in sorted(_TEMPLATES_DIR.glob("*.json")):
        loaded = _load_one(path)
        if loaded is None:
            continue
        tid, label, style = loaded
        if tid in out:
            logger.warning("文字模板 id 重复：%s（%s），后者覆盖前者", tid, path)
        out[tid] = (label, style)
    return out
