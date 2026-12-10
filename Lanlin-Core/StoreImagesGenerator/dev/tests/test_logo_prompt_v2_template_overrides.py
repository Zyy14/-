from core.logo_prompt_v2.store import PromptDataStore
from core.logo_prompt_v2.template_overrides import (
    hidden_template_ids,
    hide_template,
    unhide_template,
)


def test_hide_template_adds_to_theme_hidden_set(tmp_path):
    store = PromptDataStore(tmp_path)
    hide_template(store, "word", "style_direction")
    assert hidden_template_ids(store, "word") == {"style_direction"}


def test_hide_template_is_idempotent(tmp_path):
    store = PromptDataStore(tmp_path)
    hide_template(store, "word", "style_direction")
    hide_template(store, "word", "style_direction")
    assert hidden_template_ids(store, "word") == {"style_direction"}


def test_hidden_template_ids_isolated_per_theme(tmp_path):
    # 用户选择的是「仅当前主题隐藏」，不能全局生效——同一个模板 ID 在别的主题
    # 下必须继续正常推荐。
    store = PromptDataStore(tmp_path)
    hide_template(store, "word", "style_direction")
    assert hidden_template_ids(store, "cartoon") == set()


def test_unhide_template_removes_from_hidden_set(tmp_path):
    # 逃生门：暂无 UI 入口，供人工排查/脚本调用恢复。
    store = PromptDataStore(tmp_path)
    hide_template(store, "word", "style_direction")
    unhide_template(store, "word", "style_direction")
    assert hidden_template_ids(store, "word") == set()


def test_hidden_template_ids_defaults_to_empty_when_never_hidden(tmp_path):
    store = PromptDataStore(tmp_path)
    assert hidden_template_ids(store, "word") == set()
