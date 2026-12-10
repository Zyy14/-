"""包名录入接口测试（项目设置区 profile 端点）。

用 Flask test client 覆盖 POST /api/project/<pid>/profile 带 package_name 后，
GET 同端点返回体 package_name 一致；空串可清空；存量项目（meta 无该键）
GET 不报错、回落空串。UPLOADS_DIR 指向临时目录隔离落盘。
"""
from __future__ import annotations

import pytest

import config
import app as appmod
from core.project_store import create_project


@pytest.fixture
def tmp_uploads(tmp_path, monkeypatch):
    """把 UPLOADS_DIR 指向临时目录，隔离建项目落盘。"""
    root = tmp_path / "uploads"
    root.mkdir()
    monkeypatch.setattr(config, "UPLOADS_DIR", root)
    return root


def _make_project(package_name=None) -> str:
    """建一个最小上传项目，返回 pid。"""
    meta = create_project("测试App", [b"shot"], ["t"], package_name=package_name)
    return meta["id"]


def test_post_package_name_then_get(tmp_uploads):
    """POST package_name 后，GET 返回体 package_name 一致。"""
    pid = _make_project()
    c = appmod.app.test_client()
    r = c.post(f"/api/project/{pid}/profile", data={"package_name": "com.example.x"})
    assert r.status_code == 200

    g = c.get(f"/api/project/{pid}/profile")
    assert g.status_code == 200
    assert g.get_json()["package_name"] == "com.example.x"


def test_post_empty_package_name_clears(tmp_uploads):
    """POST 空串可清空已有包名。"""
    pid = _make_project(package_name="com.old")
    c = appmod.app.test_client()

    # 先确认存量值可读
    g0 = c.get(f"/api/project/{pid}/profile")
    assert g0.get_json()["package_name"] == "com.old"

    # 空串清空
    r = c.post(f"/api/project/{pid}/profile", data={"package_name": ""})
    assert r.status_code == 200
    g = c.get(f"/api/project/{pid}/profile")
    assert g.get_json()["package_name"] == ""


def test_get_legacy_project_defaults_empty(tmp_uploads):
    """存量项目（meta 无 package_name）GET 不报错、回落空串。"""
    pid = _make_project()  # 未传 package_name → meta 无该键
    c = appmod.app.test_client()
    g = c.get(f"/api/project/{pid}/profile")
    assert g.status_code == 200
    assert g.get_json()["package_name"] == ""


def test_post_package_name_strips(tmp_uploads):
    """POST 带首尾空白的包名，写入时 strip。"""
    pid = _make_project()
    c = appmod.app.test_client()
    c.post(f"/api/project/{pid}/profile", data={"package_name": "  com.trim  "})
    g = c.get(f"/api/project/{pid}/profile")
    assert g.get_json()["package_name"] == "com.trim"
