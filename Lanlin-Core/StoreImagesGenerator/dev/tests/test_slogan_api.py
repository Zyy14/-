"""一键生成标题接口测试（POST /api/project/<pid>/slogans）。

用 Flask test client 覆盖：据 App 描述 + 项目截图，复用飞书 slogan 生成链路一键
生成标题并回填各页 title（落盘）。monkeypatch slogan.generate 返回定值避开 LLM。
UPLOADS_DIR 指向临时目录隔离落盘。
"""
from __future__ import annotations

import pytest

import config
import app as appmod
from core.feishu_import import slogan
from core.project_store import create_project, _project_dir


@pytest.fixture
def tmp_uploads(tmp_path, monkeypatch):
    """把 UPLOADS_DIR 指向临时目录，隔离建项目落盘。"""
    root = tmp_path / "uploads"
    root.mkdir()
    monkeypatch.setattr(config, "UPLOADS_DIR", root)
    return root


def _make_project(*, description=None, n_shots=2) -> str:
    """建一个最小上传项目，返回 pid。n_shots 张截图、标题留空。"""
    shots = [b"shot" for _ in range(n_shots)]
    meta = create_project("测试App", shots, [""] * n_shots, description=description)
    return meta["id"]


def test_generate_titles_ok(tmp_uploads, monkeypatch):
    """有描述 + 截图 → 200，返回 pages 标题为生成值，且落盘可回读。"""
    monkeypatch.setattr(
        slogan, "generate", lambda desc, shots, n: ["Chase Rare Finds", "Dress Your Shape"]
    )
    pid = _make_project(description="一款二手淘衣与身材适配工具", n_shots=2)
    c = appmod.app.test_client()

    r = c.post(f"/api/project/{pid}/slogans")
    assert r.status_code == 200
    data = r.get_json()
    assert data["ok"] is True
    assert [p["title"] for p in data["pages"]] == ["Chase Rare Finds", "Dress Your Shape"]

    # 落盘校验：GET 项目回读 title 已更新。
    g = c.get(f"/api/project/{pid}")
    titles = {pg["index"]: pg["title"] for pg in g.get_json()["pages"]}
    assert titles[1] == "Chase Rare Finds"
    assert titles[2] == "Dress Your Shape"


def test_generate_titles_no_description(tmp_uploads, monkeypatch):
    """无 App 描述 → 400，错误含「App 描述」；不应调用 slogan.generate。"""
    called = {"n": 0}

    def _boom(*a, **k):
        called["n"] += 1
        return []

    monkeypatch.setattr(slogan, "generate", _boom)
    pid = _make_project(description=None, n_shots=2)
    c = appmod.app.test_client()

    r = c.post(f"/api/project/{pid}/slogans")
    assert r.status_code == 400
    assert "App 描述" in r.get_json()["error"]
    assert called["n"] == 0


def test_generate_titles_no_screenshot(tmp_uploads, monkeypatch):
    """有描述但盘上无截图 → 400，错误含「截图」。"""
    monkeypatch.setattr(slogan, "generate", lambda desc, shots, n: ["X X X"])
    pid = _make_project(description="一款工具 App", n_shots=1)
    # 删掉盘上截图，模拟"只填描述、无图"。
    for f in _project_dir(pid).glob("src_*"):
        f.unlink()
    c = appmod.app.test_client()

    r = c.post(f"/api/project/{pid}/slogans")
    assert r.status_code == 400
    assert "截图" in r.get_json()["error"]
