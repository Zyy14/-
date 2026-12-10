"""GET /api/usage_stats：打开统计时同步，并按日期过滤。"""
from __future__ import annotations

import app as appmod
import config
from core import usage_stats


def _isolate(tmp_path, monkeypatch):
    log_dir = tmp_path / "logs"
    out = tmp_path / "outputs"
    drafts = tmp_path / "drafts"
    log_dir.mkdir()
    out.mkdir()
    drafts.mkdir()
    monkeypatch.setattr(config, "LOG_DIR", log_dir)
    monkeypatch.setattr(config, "OUTPUT_DIR", out)
    monkeypatch.setattr(usage_stats, "drafts_dir", lambda: drafts)
    return log_dir


def test_usage_stats_empty(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    r = appmod.app.test_client().get("/api/usage_stats")
    assert r.status_code == 200
    body = r.get_json()
    assert body["ok"] is True
    assert body["calls"] == []
    assert body["sets"]["designer"] == {"sets": 0, "images": 0}
    assert body["sets"]["formal"] == {"sets": 0, "images": 0}
    assert isinstance(body["synced_at"], str)


def test_usage_stats_filters_and_rejects_bad_range(tmp_path, monkeypatch):
    log_dir = _isolate(tmp_path, monkeypatch)
    (log_dir / "app.log").write_text(
        '[2026-11-01 10:00:00,000] [INFO] [httpx:1025] - '
        'HTTP Request: POST https://api.aaai.vip/v1beta/models/gemini-3.5-flash:generateContent '
        '"HTTP/1.1 200 OK"\n',
        encoding="utf-8",
    )
    client = appmod.app.test_client()
    ok = client.get("/api/usage_stats?from=2026-11-01&to=2026-11-01")
    assert ok.status_code == 200
    assert ok.get_json()["calls"][0]["ok"] == 1

    outside = client.get("/api/usage_stats?from=2026-11-02&to=2026-11-03")
    assert outside.get_json()["calls"] == []

    bad = client.get("/api/usage_stats?from=2026-11-03&to=2026-11-01")
    assert bad.status_code == 400
    assert "error" in bad.get_json()
