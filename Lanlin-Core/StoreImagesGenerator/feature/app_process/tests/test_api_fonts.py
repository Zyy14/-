"""/api/fonts 端点 + 生成入口 font override 透传测试（plan 30）。

覆盖：
  - GET /api/fonts 返回 {fonts: [...]}，每项含 id/label（空库返回 []）。
  - POST /api/generate 传 font_id=<id> → 注册的 job 收到该 override。
  - 传空串 / 缺省 → job 的 font_id 为 None（回落随机 / AI 链路）。

不真正起线程跑 AI：monkeypatch threading.Thread 为 no-op，只检查 _register_job
写进 JOBS 的 font_id 快照（plan 28 已把 font_id 接进单图生成入口与 job 字段）。
"""

from __future__ import annotations

import app as appmod


class _NoopThread:
    """替身：吞掉 target/args，start() 不做事，避免后台真跑生成。"""

    def __init__(self, *args, **kwargs):
        pass

    def start(self):
        pass


def _fake_product(pid="prod1"):
    return {
        "id": pid,
        "name": pid,
        "pages": [{"index": 1}, {"index": 2}],
    }


# ---------------------------------------------------------------------------
# GET /api/fonts
# ---------------------------------------------------------------------------

def test_api_fonts_structure(monkeypatch):
    # 注入一个非空字体列表，验证端点结构（id/label）。
    monkeypatch.setattr(
        "core.fonts.list_fonts",
        lambda: [{"id": "my_font", "label": "my_font"}],
    )
    c = appmod.app.test_client()
    r = c.get("/api/fonts")
    assert r.status_code == 200
    data = r.get_json()
    assert isinstance(data["fonts"], list)
    assert data["fonts"][0]["id"] == "my_font"
    assert "label" in data["fonts"][0]


def test_api_fonts_empty(monkeypatch):
    monkeypatch.setattr("core.fonts.list_fonts", lambda: [])
    c = appmod.app.test_client()
    r = c.get("/api/fonts")
    assert r.status_code == 200
    assert r.get_json()["fonts"] == []


# ---------------------------------------------------------------------------
# POST /api/generate font override 透传
# ---------------------------------------------------------------------------

def _post_generate(monkeypatch, body_extra):
    """提交一次 /api/generate（线程被替身吞掉），返回注册的 job dict。"""
    monkeypatch.setattr(appmod, "_resolve_product", lambda pid: _fake_product())
    monkeypatch.setattr(appmod.threading, "Thread", _NoopThread)
    before = set(appmod.JOBS.keys())
    c = appmod.app.test_client()
    body = {"product_id": "prod1"}
    body.update(body_extra)
    r = c.post("/api/generate", json=body)
    assert r.status_code == 200
    job_id = r.get_json()["job_id"]
    assert job_id not in before
    return appmod.JOBS[job_id]


def test_generate_font_override_passed(monkeypatch):
    job = _post_generate(monkeypatch, {"font_id": "picked_font"})
    assert job["font_id"] == "picked_font"


def test_generate_font_empty_is_none(monkeypatch):
    job = _post_generate(monkeypatch, {"font_id": ""})
    assert job["font_id"] is None


def test_generate_font_missing_is_none(monkeypatch):
    job = _post_generate(monkeypatch, {})
    assert job["font_id"] is None
