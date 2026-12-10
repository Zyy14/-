"""全局模特池增删列：隔离到 tmp assets，不碰仓库真实 female_models/male_models。"""
from __future__ import annotations

import hashlib
import io
import json
import os

import pytest
from PIL import Image

import config
import core.model_blacklist as bl
import core.model_usage as usage
import core.prompt_builder as pb
from core import model_pool as mp


def _png_bytes(color=(200, 120, 140), size=(24, 24)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture
def assets(tmp_path, monkeypatch):
    """把模特池、黑名单、采用计数全部指到 tmp。"""
    monkeypatch.setattr(config, "ASSETS_DIR", tmp_path)
    monkeypatch.setattr(mp.config, "ASSETS_DIR", tmp_path, raising=False)
    bl_path = tmp_path / "model_blacklist.json"
    usage_path = tmp_path / "model_usage.json"
    monkeypatch.setattr(bl, "_path", lambda: bl_path)
    monkeypatch.setattr(usage, "_path", lambda: usage_path)
    pb._model_refs.cache_clear()
    yield tmp_path
    pb._model_refs.cache_clear()


def test_list_empty_pool(assets):
    listed = mp.list_pool()
    assert listed == {"female": [], "male": []}


def test_list_pool_orders_models_by_latest_upload_time(assets):
    older = mp.add_image("female", _png_bytes((20, 30, 40)), ".png")
    newer = mp.add_image("female", _png_bytes((50, 60, 70)), ".png")
    older_path = assets / "female_models" / older["filename"]
    newer_path = assets / "female_models" / newer["filename"]
    os.utime(older_path, (100, 100))
    os.utime(newer_path, (200, 200))

    listed = mp.list_pool()

    assert [item["filename"] for item in listed["female"]] == [
        newer["filename"],
        older["filename"],
    ]


def test_add_writes_md5_named_file(assets):
    data = _png_bytes()
    item = mp.add_image("female", data, ".png")
    digest = hashlib.md5(data).hexdigest()
    assert item["filename"] == f"{digest}.png"
    assert item["gender"] == "female"
    assert item["skipped"] is False
    dest = assets / "female_models" / item["filename"]
    assert dest.is_file()
    assert dest.read_bytes() == data


def test_add_same_content_is_idempotent(assets):
    data = _png_bytes((10, 20, 30))
    first = mp.add_image("male", data, ".png")
    second = mp.add_image("male", data, ".PNG")
    assert first["filename"] == second["filename"]
    assert second["skipped"] is True
    files = list((assets / "male_models").iterdir())
    assert len(files) == 1


def test_invalid_gender_raises(assets):
    with pytest.raises(ValueError, match="gender"):
        mp.add_image("unknown", _png_bytes(), ".png")
    with pytest.raises(ValueError, match="gender"):
        mp.list_pool("kid")
    with pytest.raises(ValueError, match="gender"):
        mp.delete_image("female ", "a.png")


def test_reject_unsupported_ext_and_traversal(assets):
    with pytest.raises(ValueError, match="格式"):
        mp.add_image("female", b"x", ".gif")
    with pytest.raises(ValueError, match="文件名"):
        mp.delete_image("female", "../etc/passwd")
    with pytest.raises(ValueError, match="文件名"):
        mp.delete_image("female", "a/b.png")


def test_delete_missing_returns_false(assets):
    assert mp.delete_image("female", "deadbeef.png") is False


def test_delete_removes_file_and_sidecar_keys(assets):
    data = _png_bytes((1, 2, 3))
    item = mp.add_image("female", data, ".png")
    dest = assets / "female_models" / item["filename"]
    ref = str(dest.resolve())
    bl.record_moderation_hit(ref)
    usage.record_adoption([ref])
    assert mp.delete_image("female", item["filename"]) is True
    assert not dest.exists()
    assert ref not in json.loads((assets / "model_blacklist.json").read_text())
    usage_data = json.loads((assets / "model_usage.json").read_text())
    assert ref not in usage_data


def test_add_clears_model_refs_cache(assets):
    pb._model_refs.cache_clear()
    assert pb._model_refs("female") == []
    data = _png_bytes((9, 9, 9))
    item = mp.add_image("female", data, ".png")
    refs = pb._model_refs("female")
    assert any(item["filename"] in p for p in refs)
