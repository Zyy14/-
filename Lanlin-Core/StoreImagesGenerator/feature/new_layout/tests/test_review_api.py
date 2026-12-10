"""过审同步接口测试（POST /api/review/sync）。

用 Flask test client 覆盖：
- sync_all 返回假统计时，接口回显 updated / matched / skipped / unknown_raw
- sync_all 抛异常时，接口返回 502 + 明确错误信息，不 500

全程 monkeypatch core.review_sync.sync_all，无真实飞书网络请求。
"""
from __future__ import annotations

import app as appmod
from core import review_sync


def test_review_sync_returns_stats(monkeypatch):
    """sync_all 返回统计时，接口回显各字段。"""
    fake = {
        "updated": 3,
        "matched": 5,
        "skipped": 2,
        "unknown_raw": ["某未知文案", "另一个"],
    }
    monkeypatch.setattr(review_sync, "sync_all", lambda: fake)

    c = appmod.app.test_client()
    r = c.post("/api/review/sync")
    assert r.status_code == 200
    body = r.get_json()
    assert body["ok"] is True
    assert body["updated"] == 3
    assert body["matched"] == 5
    assert body["skipped"] == 2
    assert body["unknown_raw"] == ["某未知文案", "另一个"]


def test_review_sync_feishu_error_returns_502(monkeypatch):
    """sync_all 抛异常（飞书凭证 / 网络失败）时返回 502 + 错误信息，不 500。"""
    def _boom():
        raise RuntimeError("飞书鉴权失败")

    monkeypatch.setattr(review_sync, "sync_all", _boom)

    c = appmod.app.test_client()
    r = c.post("/api/review/sync")
    assert r.status_code == 502
    body = r.get_json()
    assert "error" in body
    assert "飞书鉴权失败" in body["error"]
