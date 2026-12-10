"""中转站配置页接口：掩码、保留 Key、校验、按组恢复。"""
import json

import pytest

import config
import core.ai_providers.relay_overrides as ro


@pytest.fixture
def api(monkeypatch, tmp_path):
    import os

    path = tmp_path / "relay_overrides.json"
    monkeypatch.setattr(ro, "overrides_path", lambda: path)
    saved_env = {name: os.environ.get(name) for name in ro.managed_names()}
    saved_cfg = {name: getattr(config, name, "") for name in ro.managed_names()}
    ro.reset_for_tests()
    import app as app_module

    client = app_module.app.test_client()
    yield client, path
    ro.reset_for_tests()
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


def test_get_masks_full_key(api, monkeypatch):
    client, _path = api
    _clear_name(monkeypatch, "GEMINI_IMAGE_API_KEY")
    _clear_name(monkeypatch, "GEMINI_IMAGE_API_BASE")
    _assign(monkeypatch, "GEMINI_IMAGE_API_KEY", "super-secret-wxyz")
    _assign(monkeypatch, "GEMINI_IMAGE_API_BASE", "https://env.example")
    ro.take_snapshot()
    response = client.get("/api/relay-settings")
    assert response.status_code == 200
    text = response.get_data(as_text=True)
    assert "super-secret-wxyz" not in text
    hints = [
        row["key_hint"]
        for row in response.get_json()["groups"]["gemini_image"]["credentials"]
    ]
    assert "wxyz" in hints


def test_keep_does_not_replace_stored_key(api, monkeypatch):
    client, path = api
    _clear_name(monkeypatch, "GEMINI_IMAGE_API_KEY")
    _clear_name(monkeypatch, "GEMINI_IMAGE_API_BASE")
    ro.take_snapshot()
    created = client.put(
        "/api/relay-settings",
        json={
            "groups": {
                "gemini_image": {
                    "credentials": [
                        {"api_key": "stored-key-abcd", "api_base": "https://old.example"},
                    ],
                    "model": "",
                }
            }
        },
    )
    assert created.status_code == 200
    assert "stored-key-abcd" not in created.get_data(as_text=True)

    updated = client.put(
        "/api/relay-settings",
        json={
            "groups": {
                "gemini_image": {
                    "credentials": [
                        {"api_key": "", "api_base": "https://new.example", "keep": True},
                    ],
                    "model": "",
                }
            }
        },
    )
    assert updated.status_code == 200
    saved = json.loads(path.read_text(encoding="utf-8"))
    cred = saved["groups"]["gemini_image"]["credentials"][0]
    assert cred["api_key"] == "stored-key-abcd"
    assert cred["api_base"] == "https://new.example"
    assert "stored-key-abcd" not in updated.get_data(as_text=True)


def test_base_only_on_env_group_does_not_copy_key(api, monkeypatch):
    import os

    client, path = api
    _clear_name(monkeypatch, "OPENAI_TEXT_API_KEY")
    _clear_name(monkeypatch, "OPENAI_TEXT_API_BASE")
    _assign(monkeypatch, "OPENAI_TEXT_API_KEY", "env-text-wxyz")
    _assign(monkeypatch, "OPENAI_TEXT_API_BASE", "https://text.example/v1")
    ro.take_snapshot()
    response = client.put(
        "/api/relay-settings",
        json={
            "groups": {
                "openai_text": {
                    "credentials": [
                        {"api_key": "", "api_base": "https://new.example/v1", "keep": True},
                    ],
                    "model": "",
                }
            }
        },
    )
    assert response.status_code == 200
    saved = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    assert "openai_text" not in saved.get("groups", {})
    assert os.environ["OPENAI_TEXT_API_BASE"] == "https://text.example/v1"


def test_invalid_base_rejected_without_writing(api, monkeypatch):
    client, path = api
    ro.take_snapshot()
    response = client.put(
        "/api/relay-settings",
        json={
            "groups": {
                "gemini_image": {
                    "credentials": [{"api_key": "k-bad", "api_base": "ftp://nope.example"}],
                }
            }
        },
    )
    assert response.status_code == 400
    assert not path.exists()


def test_gemini_v1_base_warns_and_saves(api, monkeypatch):
    client, path = api
    ro.take_snapshot()
    response = client.put(
        "/api/relay-settings",
        json={
            "groups": {
                "gemini_image": {
                    "credentials": [
                        {"api_key": "gemini-key-1234", "api_base": "https://relay.example/v1"},
                    ],
                    "model": "gemini-from-page",
                }
            }
        },
    )
    assert response.status_code == 200
    assert any("/v1" in item for item in response.get_json()["warnings"])
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["groups"]["gemini_image"]["credentials"][0]["api_base"] == "https://relay.example/v1"
    assert config.GEMINI_IMAGE_MODEL == "gemini-from-page"


def test_reset_group_restores_snapshot(api, monkeypatch):
    import os

    client, path = api
    _clear_name(monkeypatch, "GEMINI_TEXT_API_KEY")
    _clear_name(monkeypatch, "GEMINI_TEXT_API_BASE")
    _assign(monkeypatch, "GEMINI_TEXT_API_KEY", "env-text-back")
    _assign(monkeypatch, "GEMINI_TEXT_API_BASE", "https://env-text.example")
    _assign(monkeypatch, "GEMINI_TEXT_MODEL", "env-text-model")
    ro.take_snapshot()
    client.put(
        "/api/relay-settings",
        json={
            "groups": {
                "gemini_text": {
                    "credentials": [
                        {"api_key": "page-text-9999", "api_base": "https://page-text.example"},
                    ],
                    "model": "page-text-model",
                }
            }
        },
    )
    response = client.post("/api/relay-settings/reset", json={"group": "gemini_text"})
    assert response.status_code == 200
    saved = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    assert "gemini_text" not in saved.get("groups", {})
    assert os.environ["GEMINI_TEXT_API_KEY"] == "env-text-back"
    assert config.GEMINI_TEXT_MODEL == "env-text-model"


def test_unknown_group_reset_is_400(api):
    client, _path = api
    ro.take_snapshot()
    response = client.post("/api/relay-settings/reset", json={"group": "nope"})
    assert response.status_code == 400


def test_reset_1k_keeps_shared_image_model(api, monkeypatch):
    client, path = api
    _assign(monkeypatch, "OPENAI_IMAGE_MODEL", "env-image-model")
    ro.take_snapshot()
    client.put(
        "/api/relay-settings",
        json={
            "openai_image_model": "page-image-model",
            "groups": {
                "openai_image_1k": {
                    "credentials": [
                        {"api_key": "k-1k-1234", "api_base": "https://1k.example/v1"},
                    ]
                }
            },
        },
    )
    response = client.post("/api/relay-settings/reset", json={"group": "openai_image_1k"})
    assert response.status_code == 200
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert "openai_image_1k" not in saved.get("groups", {})
    assert saved["openai_image_model"] == "page-image-model"
    assert config.OPENAI_IMAGE_MODEL == "page-image-model"


def test_corrupt_file_blocks_put(api):
    client, path = api
    path.write_text("{not json", encoding="utf-8")
    ro.take_snapshot()
    response = client.put(
        "/api/relay-settings",
        json={
            "groups": {
                "gemini_image": {
                    "credentials": [
                        {"api_key": "should-not-save", "api_base": "https://no.example"},
                    ]
                }
            }
        },
    )
    assert response.status_code == 500
    assert path.read_text(encoding="utf-8") == "{not json"
    assert "should-not-save" not in path.read_text(encoding="utf-8")


def test_settings_page_renders(api):
    client, _path = api
    response = client.get("/relay-settings")
    assert response.status_code == 200
    assert "中转站" in response.get_data(as_text=True)
