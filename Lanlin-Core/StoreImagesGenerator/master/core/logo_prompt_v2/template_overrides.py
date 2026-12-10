"""维度模板可见性覆盖：记录设计师在某个主题下手动隐藏的预设模板 ID。

`dimension_templates.py` 里的模板是纯 Python 常量，本身没有运行状态，也没有
"删除"的概念——同一个模板 ID（比如 "style_direction"）往往被多个主题共享。
这里落一个持久化的"隐藏名单"，思路和仓库里已有的 `assets/model_blacklist.json`
（模特参考图黑名单）是同一套模式：不改动源码里的模板定义，只记录"以后在这个
主题下别再推荐这个 ID 了"，读取模板列表时按主题过滤掉。

按主题隔离：同一个模板 ID 在 A 主题下被隐藏，不影响它在 B 主题下的推荐——
用户在设计台里点删除时只针对当前正在编辑的主题生效。

数据结构（单文件，按主题分组）：
    {"hidden_by_theme": {"word": ["style_direction"], "cartoon": []}}
"""
from __future__ import annotations

from .store import PromptDataStore

_PATH = ("dimension-template-overrides.json",)


def _load(store: PromptDataStore) -> dict:
    try:
        data = store.read_json(_PATH)
    except FileNotFoundError:
        data = {}
    if not isinstance(data.get("hidden_by_theme"), dict):
        data["hidden_by_theme"] = {}
    return data


def hidden_template_ids(store: PromptDataStore, theme: str) -> set[str]:
    """获取某主题下已被隐藏的模板 ID 集合。从未隐藏过时返回空集。"""
    data = _load(store)
    return set(data["hidden_by_theme"].get(theme) or [])


def hide_template(store: PromptDataStore, theme: str, template_id: str) -> set[str]:
    """把 template_id 加入 theme 的隐藏名单（幂等）。返回该主题最新的隐藏集合。"""
    data = _load(store)
    hidden = set(data["hidden_by_theme"].get(theme) or [])
    hidden.add(template_id)
    data["hidden_by_theme"][theme] = sorted(hidden)
    store.write_json(_PATH, data)
    return hidden


def unhide_template(store: PromptDataStore, theme: str, template_id: str) -> set[str]:
    """把 template_id 从 theme 的隐藏名单里移除。

    逃生门：当前没有对应的 UI 入口，供人工排查或脚本调用时手动恢复。
    """
    data = _load(store)
    hidden = set(data["hidden_by_theme"].get(theme) or [])
    hidden.discard(template_id)
    data["hidden_by_theme"][theme] = sorted(hidden)
    store.write_json(_PATH, data)
    return hidden
