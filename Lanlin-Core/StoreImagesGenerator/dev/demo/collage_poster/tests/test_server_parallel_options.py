from __future__ import annotations

from demo.collage_poster import server


def test_generate_options_default_to_parallel(monkeypatch):
    captured = {}

    monkeypatch.setattr(server, "load_template", lambda *args: {
        "id": "x", "steps": [], "outputs": [],
    })
    monkeypatch.setattr(server, "_template_path", lambda _id: server._HERE / "dummy.json")
    monkeypatch.setattr(server.Path, "exists", lambda self: True)
    monkeypatch.setattr(server, "_project_path", lambda _id: server._HERE / "project.json")
    monkeypatch.setattr(server, "_load_project", lambda _id: {"screenshots": []})
    monkeypatch.setattr(server, "_template_need", lambda _tpl: 0)
    def run_batch(*args):
        captured["options"] = args[-1]
    monkeypatch.setattr(server, "_run_batch", run_batch)
    with server.app.test_client() as client:
        response = client.post("/generate", json={"template_id": "x", "project_id": "p", "screenshots": []})
    assert response.status_code == 200
    assert captured["options"]["parallel"] is True
    assert captured["options"]["max_workers"] == 10


def test_generate_options_can_disable_parallel(monkeypatch):
    captured = {}
    monkeypatch.setattr(server, "load_template", lambda *args: {"id": "x", "steps": [], "outputs": []})
    monkeypatch.setattr(server, "_template_path", lambda _id: server._HERE / "dummy.json")
    monkeypatch.setattr(server.Path, "exists", lambda self: True)
    monkeypatch.setattr(server, "_project_path", lambda _id: server._HERE / "project.json")
    monkeypatch.setattr(server, "_load_project", lambda _id: {"screenshots": []})
    monkeypatch.setattr(server, "_template_need", lambda _tpl: 0)
    monkeypatch.setattr(server, "_run_batch", lambda *args: captured.setdefault("options", args[-1]))
    with server.app.test_client() as client:
        response = client.post("/generate", json={
            "template_id": "x", "project_id": "p", "screenshots": [],
            "parallel_screen_replace": False,
        })
    assert response.status_code == 200
    assert captured["options"]["parallel"] is False


def test_generate_options_clamp_workers_and_enable_parallel(monkeypatch):
    captured = {}
    monkeypatch.setattr(server, "load_template", lambda *args: {"id": "x", "steps": [], "outputs": []})
    monkeypatch.setattr(server, "_template_path", lambda _id: server._HERE / "dummy.json")
    monkeypatch.setattr(server.Path, "exists", lambda self: True)
    monkeypatch.setattr(server, "_project_path", lambda _id: server._HERE / "project.json")
    monkeypatch.setattr(server, "_load_project", lambda _id: {"screenshots": []})
    monkeypatch.setattr(server, "_template_need", lambda _tpl: 0)
    monkeypatch.setattr(server, "_run_batch", lambda *args: captured.setdefault("options", args[-1]))
    with server.app.test_client() as client:
        response = client.post("/generate", json={"template_id": "x", "project_id": "p",
                                                   "screenshots": [], "parallel_screen_replace": True,
                                                   "max_workers": 99})
    assert response.status_code == 200
    assert captured["options"] == {"person_grid": False, "parallel": True, "max_workers": 10}
