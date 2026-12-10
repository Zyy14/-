"""/api/upload 更新项目时的字段保留回归测试。

/api/upload 每次都重建整个 meta 并整体覆盖写盘。历史上它不回落由
/api/project/<pid>/profile 端点单独持久化的 grade / package_name / profile，
于是「保存信息」或生成前的一次 upload 会静默清空级别、包名与产品画像。
这里验证：更新已有项目（仅改名称/描述、不重传截图）后，这三个字段仍在。
"""
from __future__ import annotations

import io
import json

from PIL import Image
import pytest

import config
import app as appmod
from core import project_store


@pytest.fixture
def tmp_dirs(tmp_path, monkeypatch):
    out = tmp_path / "outputs"
    up = tmp_path / "uploads"
    out.mkdir()
    up.mkdir()
    monkeypatch.setattr(config, "OUTPUT_DIR", out)
    monkeypatch.setattr(config, "UPLOADS_DIR", up)
    return out, up


def _png_bytes():
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), (10, 20, 30)).save(buf, format="PNG")
    buf.seek(0)
    return buf


def test_upload_update_preserves_grade_package_profile(tmp_dirs):
    c = appmod.app.test_client()

    # 1) 首次创建：带 1 张截图。
    r = c.post(
        "/api/upload",
        data={
            "name": "美妆相机",
            "titles": json.dumps(["Hello"]),
            "file_1": (_png_bytes(), "src.png"),
        },
        content_type="multipart/form-data",
    )
    assert r.status_code == 200
    pid = r.get_json()["project"]["id"]

    # 2) 经 profile 端点单独落 grade / package_name / profile（各自持久化）。
    proj = project_store._load_project(pid)
    proj["grade"] = "5"
    proj["package_name"] = "com.example.beauty"
    proj["profile"] = {"positioning": "可爱相机"}
    project_store._save_project(proj)

    # 3) 只改名称/描述、不重传截图（模拟「保存信息」按钮）。
    r2 = c.post(
        "/api/upload",
        data={
            "name": "美妆相机 Pro",
            "description": "一款可爱的美妆相机",
            "titles": json.dumps(["Hi"]),
            "project_id": pid,
        },
        content_type="multipart/form-data",
    )
    assert r2.status_code == 200
    p = r2.get_json()["project"]
    assert p["name"] == "美妆相机 Pro"
    assert p["description"] == "一款可爱的美妆相机"

    # 关键：grade / package_name / profile 未被覆盖清空。
    saved = project_store._load_project(pid)
    assert saved["grade"] == "5"
    assert saved["package_name"] == "com.example.beauty"
    assert saved["profile"] == {"positioning": "可爱相机"}
