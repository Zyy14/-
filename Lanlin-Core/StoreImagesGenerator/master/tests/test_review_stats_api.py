"""GET /api/review_stats 只读统计端点测试。"""
from __future__ import annotations

import json

import pytest

import app as appmod
import config
from core import review_stats


@pytest.fixture
def dirs(tmp_path, monkeypatch):
    """隔离 OUTPUT_DIR / UPLOADS_DIR，与 test_review_stats 一致。"""
    out = tmp_path / "outputs"
    up = tmp_path / "uploads"
    out.mkdir()
    up.mkdir()
    monkeypatch.setattr(config, "OUTPUT_DIR", out)
    monkeypatch.setattr(config, "UPLOADS_DIR", up)
    return out, up


def _write_project(uploads, pid: str, *, name="App", package_name="com.test.app"):
    d = uploads / pid
    d.mkdir(parents=True, exist_ok=True)
    (d / "meta.json").write_text(
        json.dumps({"id": pid, "name": name, "package_name": package_name}, ensure_ascii=False),
        encoding="utf-8",
    )


def _write_selection(outputs, pid: str, batch: str, variant: int, **extra):
    sel = {
        "engine": extra.pop("engine", "standard"),
        "batch": batch,
        "variant": variant,
        "submit_date": extra.pop("submit_date", "2026-10-01"),
        "done": True,
        **extra,
    }
    p = outputs / pid
    p.mkdir(parents=True, exist_ok=True)
    (p / "selection.json").write_text(json.dumps(sel, ensure_ascii=False), encoding="utf-8")
    return sel


def test_review_stats_empty_returns_structure(dirs):
    """无选套时 200，groups 空，standard_dims 含 7 个 key。"""
    c = appmod.app.test_client()
    r = c.get("/api/review_stats")
    assert r.status_code == 200
    body = r.get_json()
    assert body["ok"] is True
    assert body["groups"] == []
    assert body["total"] == 0
    assert body["skipped"] == 0
    assert set(body["standard_dims"].keys()) == set(review_stats.STANDARD_DIM_KEYS)
    for key in review_stats.STANDARD_DIM_KEYS:
        assert body["standard_dims"][key] == []
    assert isinstance(body["generated_at"], str)
    assert len(body["generated_at"]) >= 19


@pytest.mark.parametrize(
    "query",
    [
        "?from=2026-13-01",
        "?to=not-a-date",
        "?from=2026/10/01",
        "?from=20261001",
        "?to=10-01-2026",
    ],
)
def test_review_stats_invalid_date_returns_400(query):
    c = appmod.app.test_client()
    r = c.get(f"/api/review_stats{query}")
    assert r.status_code == 400
    body = r.get_json()
    assert "error" in body


def test_review_stats_from_after_to_returns_400():
    c = appmod.app.test_client()
    r = c.get("/api/review_stats?from=2026-10-20&to=2026-10-01")
    assert r.status_code == 400
    assert "error" in r.get_json()


def test_review_stats_with_fixture_data(dirs):
    """真造本地选套，端点返回 groups / total / skipped。"""
    outputs, uploads = dirs
    _write_project(uploads, "app1", name="Alpha")
    _write_selection(
        outputs,
        "app1",
        "20261001_120000",
        1,
        engine="collage",
        review={"status": "approved", "raw": "是"},
    )
    _write_project(uploads, "app2")
    _write_selection(outputs, "app2", "20261001_120000", 1, submit_date="2026-09-01")

    c = appmod.app.test_client()
    r = c.get("/api/review_stats?from=2026-10-01&to=2026-10-31")
    assert r.status_code == 200
    body = r.get_json()
    assert body["ok"] is True
    assert body["total"] == 1
    assert body["skipped"] == 0
    assert isinstance(body["groups"], list)
    assert len(body["groups"]) >= 1
    assert set(body["standard_dims"].keys()) == set(review_stats.STANDARD_DIM_KEYS)
    assert "generated_at" in body


def test_review_stats_passes_date_params_to_collect(monkeypatch):
    """from / to 合法时传给 collect_samples。"""
    calls: list[tuple] = []

    def _fake_collect(date_from=None, date_to=None):
        calls.append((date_from, date_to))
        samples = [
            {
                "product_id": "x",
                "name": "X",
                "package_name": "",
                "submit_date": "2026-10-05",
                "status": "approved",
                "raw": "",
                "attribution": {"kind": "unknown", "reason": "layers_missing"},
            }
        ]
        return samples, 2

    monkeypatch.setattr(review_stats, "collect_samples", _fake_collect)

    c = appmod.app.test_client()
    r = c.get("/api/review_stats?from=2026-10-01&to=2026-10-15")
    assert r.status_code == 200
    body = r.get_json()
    assert calls == [("2026-10-01", "2026-10-15")]
    assert body["total"] == 1
    assert body["skipped"] == 2
    unk = next(g for g in body["groups"] if g["key"] == "unknown")
    assert unk["counts"]["approved"] == 1
