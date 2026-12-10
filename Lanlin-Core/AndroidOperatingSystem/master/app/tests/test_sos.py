from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app
from app.routers import sos


def _client(tmp_path: Path, monkeypatch) -> TestClient:
    monkeypatch.setenv("SOS_STORE_PATH", str(tmp_path / "sos.json"))
    monkeypatch.delenv("FEISHU_SOS_WEBHOOK", raising=False)
    monkeypatch.setattr("app.feishu_sos.WEBHOOK_FILE", tmp_path / "no_webhook.txt")
    sos.clear_messages()
    return TestClient(create_app())


def test_list_messages_empty(tmp_path: Path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    r = client.get("/api/sos/messages")
    assert r.status_code == 200
    assert r.json() == []


def test_create_and_list_message(tmp_path: Path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    monkeypatch.setattr(
        "app.feishu_sos.push_text",
        lambda text, title="SOS 支援": {"ok": True, "detail": "ok"},
    )
    monkeypatch.setattr("app.feishu_sos.webhook_url", lambda: "https://example.com/hook")
    r = client.post("/api/sos/messages", json={"text": "需要支援"})
    assert r.status_code == 200
    body = r.json()
    assert body["text"] == "需要支援"
    assert body["source"] == "ui"

    listed = client.get("/api/sos/messages")
    items = listed.json()
    assert len(items) == 2
    assert items[0] == body
    assert items[1]["source"] == "ops"
    assert "飞书群" in items[1]["text"]


def test_messages_append_in_order(tmp_path: Path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    monkeypatch.setattr(
        "app.feishu_sos.push_text",
        lambda text, title="SOS 支援": {"ok": False, "detail": "skip"},
    )
    first = client.post("/api/sos/messages", json={"text": "第一条"}).json()
    second = client.post("/api/sos/messages", json={"text": "第二条"}).json()

    items = client.get("/api/sos/messages").json()
    ui_texts = [m["text"] for m in items if m["source"] == "ui"]
    assert ui_texts == ["第一条", "第二条"]
    assert first["id"] != second["id"]
    assert len(items) == 4


def test_reject_empty_text(tmp_path: Path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    r = client.post("/api/sos/messages", json={"text": "   "})
    assert r.status_code == 400


def test_sos_status(tmp_path: Path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    r = client.get("/api/sos/status")
    assert r.status_code == 200
    assert r.json()["feishu_webhook"] is False
