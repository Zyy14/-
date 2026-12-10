"""页面覆盖层：快照、整组替换、模型名、损坏文件。"""
import pytest

import config
import core.ai_providers.relay_overrides as ro


@pytest.fixture
def overrides(monkeypatch, tmp_path):
    path = tmp_path / "relay_overrides.json"
    monkeypatch.setattr(ro, "overrides_path", lambda: path)
    saved_env = {name: __import__("os").environ.get(name) for name in ro.managed_names()}
    saved_cfg = {name: getattr(config, name, "") for name in ro.managed_names()}
    ro.reset_for_tests()
    yield ro, path
    ro.reset_for_tests()
    import os

    for name, value in saved_env.items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value
    for name, value in saved_cfg.items():
        setattr(config, name, value)


def _assign(monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    monkeypatch.setattr(config, name, value)


def _clear_name(monkeypatch, name):
    monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(config, name, "")


def _clear_group(monkeypatch, prefix, slots, model=None):
    _clear_name(monkeypatch, f"{prefix}_API_KEY")
    _clear_name(monkeypatch, f"{prefix}_API_BASE")
    for n in range(2, slots + 1):
        _clear_name(monkeypatch, f"{prefix}_API_KEY_{n}")
        _clear_name(monkeypatch, f"{prefix}_API_BASE_{n}")
    if model:
        _clear_name(monkeypatch, model)


def test_override_replaces_group_and_clears_unused_slot(overrides, monkeypatch):
    ro, _path = overrides
    _clear_group(monkeypatch, "GEMINI_IMAGE", 3, "GEMINI_IMAGE_MODEL")
    _assign(monkeypatch, "GEMINI_IMAGE_API_KEY", "env-key-1111")
    _assign(monkeypatch, "GEMINI_IMAGE_API_BASE", "https://env.example")
    _assign(monkeypatch, "GEMINI_IMAGE_API_KEY_2", "env-key-2222")
    _assign(monkeypatch, "GEMINI_IMAGE_API_BASE_2", "https://env2.example")
    _assign(monkeypatch, "GEMINI_IMAGE_MODEL", "from-env")
    ro.take_snapshot()

    ro.apply_document({
        "groups": {
            "gemini_image": {
                "credentials": [
                    {"api_key": "page-key-abcd", "api_base": "https://page.example"},
                ],
            }
        }
    })

    import os

    assert os.environ["GEMINI_IMAGE_API_KEY"] == "page-key-abcd"
    assert config.GEMINI_IMAGE_API_KEY == "page-key-abcd"
    assert os.environ["GEMINI_IMAGE_API_BASE"] == "https://page.example"
    assert "GEMINI_IMAGE_API_KEY_2" not in os.environ
    assert config.GEMINI_IMAGE_API_KEY_2 == ""
    assert config.GEMINI_IMAGE_MODEL == "from-env"


def test_group_without_keys_keeps_snapshot(overrides, monkeypatch):
    ro, _path = overrides
    _clear_group(monkeypatch, "OPENAI_TEXT", 2, "OPENAI_TEXT_MODEL")
    _assign(monkeypatch, "OPENAI_TEXT_API_KEY", "env-text-wxyz")
    _assign(monkeypatch, "OPENAI_TEXT_API_BASE", "https://text.example/v1")
    ro.take_snapshot()
    ro.apply_document({"groups": {}})
    import os

    assert os.environ["OPENAI_TEXT_API_KEY"] == "env-text-wxyz"
    assert config.OPENAI_TEXT_API_KEY == "env-text-wxyz"
    assert os.environ["OPENAI_TEXT_API_BASE"] == "https://text.example/v1"


def test_blank_model_restores_snapshot_and_omit_keeps_override(overrides, monkeypatch):
    ro, _path = overrides
    _clear_group(monkeypatch, "GEMINI_TEXT", 2, "GEMINI_TEXT_MODEL")
    _assign(monkeypatch, "GEMINI_TEXT_MODEL", "from-env-model")
    ro.take_snapshot()
    ro.apply_document({"groups": {"gemini_text": {"model": "from-page"}}})
    assert config.GEMINI_TEXT_MODEL == "from-page"

    merged, _warnings = ro.merge_document(
        {"groups": {"gemini_text": {"model": "from-page"}}},
        {"groups": {"gemini_text": {}}},
    )
    assert merged["groups"]["gemini_text"]["model"] == "from-page"

    cleared, _warnings = ro.merge_document(merged, {"groups": {"gemini_text": {"model": ""}}})
    assert "model" not in (cleared.get("groups") or {}).get("gemini_text", {})
    ro.apply_document(cleared)
    assert config.GEMINI_TEXT_MODEL == "from-env-model"


def test_second_base_empty_inherits_first(overrides, monkeypatch):
    ro, _path = overrides
    _clear_group(monkeypatch, "OPENAI_IMAGE_1K", 3)
    ro.take_snapshot()
    doc, warnings = ro.merge_document({}, {
        "groups": {
            "openai_image_1k": {
                "credentials": [
                    {"api_key": "k-first-9999", "api_base": "https://one.example/v1"},
                    {"api_key": "k-second-8888", "api_base": ""},
                ]
            }
        }
    })
    assert warnings == []
    assert doc["groups"]["openai_image_1k"]["credentials"][1]["api_base"] == "https://one.example/v1"
    ro.apply_document(doc)
    import os
    assert os.environ["OPENAI_IMAGE_1K_API_BASE_2"] == "https://one.example/v1"


def test_first_base_empty_rejected(overrides, monkeypatch):
    ro, _path = overrides
    ro.take_snapshot()
    with pytest.raises(ro.OverridesError):
        ro.merge_document({}, {
            "groups": {
                "gemini_image": {
                    "credentials": [{"api_key": "k-only", "api_base": ""}]
                }
            }
        })


def test_keep_reuses_stored_key(overrides):
    ro, _path = overrides
    current = {
        "groups": {
            "gemini_image": {
                "credentials": [
                    {"api_key": "stored-key-abcd", "api_base": "https://old.example"},
                ]
            }
        }
    }
    doc, _warnings = ro.merge_document(current, {
        "groups": {
            "gemini_image": {
                "credentials": [
                    {"api_key": "", "api_base": "https://new.example", "keep": True},
                ]
            }
        }
    })
    cred = doc["groups"]["gemini_image"]["credentials"][0]
    assert cred["api_key"] == "stored-key-abcd"
    assert cred["api_base"] == "https://new.example"


def test_corrupt_file_does_not_change_process(overrides, monkeypatch):
    ro, path = overrides
    _clear_group(monkeypatch, "GEMINI_IMAGE", 3, "GEMINI_IMAGE_MODEL")
    _assign(monkeypatch, "GEMINI_IMAGE_API_KEY", "env-key-keep")
    _assign(monkeypatch, "GEMINI_IMAGE_API_BASE", "https://keep.example")
    ro.take_snapshot()
    path.write_text("{not json", encoding="utf-8")
    status = ro.read_document(path)
    assert status.ok is False
    import os
    assert os.environ["GEMINI_IMAGE_API_KEY"] == "env-key-keep"
    view = ro.view_state()
    assert view["groups"]["gemini_image"]["source"] == "unknown"
    assert view["warnings"]


def test_shared_image_model_is_independent_of_1k_reset(overrides, monkeypatch):
    ro, _path = overrides
    _assign(monkeypatch, "OPENAI_IMAGE_MODEL", "from-env-image")
    ro.take_snapshot()
    doc, _warnings = ro.merge_document({}, {
        "openai_image_model": "from-page-image",
        "groups": {
            "openai_image_1k": {
                "credentials": [
                    {"api_key": "k-1k-1234", "api_base": "https://1k.example/v1"},
                ]
            }
        },
    })
    ro.apply_document(doc)
    assert config.OPENAI_IMAGE_MODEL == "from-page-image"
    reset_doc = ro.drop_group(doc, "openai_image_1k")
    assert reset_doc.get("openai_image_model") == "from-page-image"
    assert "openai_image_1k" not in reset_doc.get("groups", {})
