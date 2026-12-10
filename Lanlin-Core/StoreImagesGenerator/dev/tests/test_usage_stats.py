"""用量统计：从现有日志和产物汇总调用与套图，未改动的文件跳过。"""
from __future__ import annotations

import json
import os

import pytest

import config
from core import usage_stats


@pytest.fixture
def roots(tmp_path, monkeypatch):
    log_dir = tmp_path / "logs"
    out = tmp_path / "outputs"
    drafts = tmp_path / "designer_drafts"
    log_dir.mkdir()
    out.mkdir()
    drafts.mkdir()
    monkeypatch.setattr(config, "LOG_DIR", log_dir)
    monkeypatch.setattr(config, "OUTPUT_DIR", out)
    monkeypatch.setattr(usage_stats, "drafts_dir", lambda: drafts)
    return log_dir, out, drafts


def _http(ts: str, url: str, status: int, reason: str = "OK") -> str:
    return (
        f"[{ts},000] [INFO] [httpx:1025] - "
        f'HTTP Request: POST {url} "HTTP/1.1 {status} {reason}"\n'
    )


def test_sync_counts_relay_model_and_ignores_downloads(roots):
    log_dir, _, _ = roots
    (log_dir / "app.log").write_text(
        _http(
            "2026-11-01 10:00:00",
            "https://api.aaai.vip/v1beta/models/gemini-3.5-flash:generateContent",
            200,
        )
        + _http(
            "2026-11-01 10:01:00",
            "https://api.llmvalet.com/v1/images/edits",
            200,
        )
        + _http(
            "2026-11-01 10:02:00",
            "https://portdan.com/v1/images/generations",
            404,
            "Not Found",
        )
        + _http(
            "2026-11-01 10:03:00",
            "https://api.sudocode.chat/v1/chat/completions",
            200,
        )
        + _http(
            "2026-11-01 10:04:00",
            "https://storage.googleapis.com/bucket/file.png",
            200,
        ),
        encoding="utf-8",
    )

    report = usage_stats.sync()
    body = usage_stats.query()

    assert report["parsed"] == 1
    assert report["skipped"] == 0
    calls = {(c["host"], c["model"]): c for c in body["calls"]}
    assert calls[("api.aaai.vip", "gemini-3.5-flash")] == {
        "host": "api.aaai.vip",
        "model": "gemini-3.5-flash",
        "ok": 1,
        "fail": 0,
    }
    assert calls[("api.llmvalet.com", usage_stats.IMAGE_MODEL_UNNAMED)]["ok"] == 1
    assert calls[("portdan.com", usage_stats.IMAGE_MODEL_UNNAMED)]["fail"] == 1
    assert calls[("api.sudocode.chat", usage_stats.TEXT_MODEL_UNNAMED)]["ok"] == 1
    assert "storage.googleapis.com" not in {c["host"] for c in body["calls"]}


def test_unchanged_file_is_not_reread(roots, monkeypatch):
    log_dir, _, _ = roots
    (log_dir / "app.log").write_text(
        _http(
            "2026-11-02 09:00:00",
            "https://api.aaai.vip/v1beta/models/gemini-3.1-flash-image:generateContent",
            200,
        ),
        encoding="utf-8",
    )
    usage_stats.sync()

    reads = {"n": 0}
    real = usage_stats._load_bytes

    def counting(path):
        reads["n"] += 1
        return real(path)

    monkeypatch.setattr(usage_stats, "_load_bytes", counting)
    report = usage_stats.sync()
    assert report["parsed"] == 0
    assert report["skipped"] == 1
    assert reads["n"] == 0
    body = usage_stats.query()
    assert body["calls"][0]["ok"] == 1


def test_renamed_log_is_not_double_counted(roots):
    log_dir, _, _ = roots
    src = log_dir / "app.log"
    text = _http(
        "2026-09-22 18:00:00",
        "https://api.aaai.vip/v1beta/models/gemini-3.5-flash:generateContent",
        200,
    )
    src.write_text(text, encoding="utf-8")
    usage_stats.sync()

    rotated = log_dir / "app.log.1"
    rotated.write_text(text, encoding="utf-8")
    os.utime(rotated, (1_700_000_000, 1_700_000_000))
    src.unlink()

    usage_stats.sync()
    body = usage_stats.query()
    assert sum(c["ok"] for c in body["calls"]) == 1


def test_deleted_log_keeps_already_synced_counts(roots):
    log_dir, _, _ = roots
    path = log_dir / "app.log.5"
    path.write_text(
        _http(
            "2026-09-01 08:00:00",
            "https://www.dmxapi.com/v1beta/models/gemini-3-pro-image:generateContent",
            200,
        ),
        encoding="utf-8",
    )
    usage_stats.sync()
    path.unlink()
    usage_stats.sync()
    usage_stats.sync()
    body = usage_stats.query()
    assert body["calls"] == [{
        "host": "www.dmxapi.com",
        "model": "gemini-3-pro-image",
        "ok": 1,
        "fail": 0,
    }]


def test_growing_log_replaces_previous_counts(roots):
    """同一份 app.log 追加内容后，按日计数只保留最新一次，不把旧快照再加一遍。"""
    log_dir, _, _ = roots
    path = log_dir / "app.log"
    path.write_text(
        _http(
            "2026-11-01 10:00:00",
            "https://api.aaai.vip/v1beta/models/gemini-3.5-flash:generateContent",
            200,
        ),
        encoding="utf-8",
    )
    usage_stats.sync()
    path.write_text(
        path.read_text(encoding="utf-8")
        + _http(
            "2026-11-02 10:00:00",
            "https://api.aaai.vip/v1beta/models/gemini-3.5-flash:generateContent",
            200,
        ),
        encoding="utf-8",
    )
    usage_stats.sync()
    body = usage_stats.query()
    assert body["calls"][0]["ok"] == 2
    first_day = usage_stats.query(date_from="2026-11-01", date_to="2026-11-01")
    assert first_day["calls"][0]["ok"] == 1


def test_query_filters_by_day(roots):
    log_dir, _, _ = roots
    (log_dir / "app.log").write_text(
        _http(
            "2026-11-01 10:00:00",
            "https://api.aaai.vip/v1beta/models/gemini-3.5-flash:generateContent",
            200,
        )
        + _http(
            "2026-11-03 10:00:00",
            "https://api.aaai.vip/v1beta/models/gemini-3.5-flash:generateContent",
            200,
        ),
        encoding="utf-8",
    )
    usage_stats.sync()
    body = usage_stats.query(date_from="2026-11-01", date_to="2026-11-02")
    assert body["calls"][0]["ok"] == 1


def _done(ts: str, task: str = "task-1", page: int = 1) -> str:
    return (
        f"[{ts},000] [INFO] [core.designer.task_worker:649] - "
        f"任务 {task} P{page} 生成完成 耗时=1.2s\n"
    )


def test_designer_counts_each_successful_page_not_drafts(roots):
    """同一页多次生成各算一张；草稿里留下的成图和失败行都不计入。"""
    log_dir, _, drafts = roots
    (drafts / "draft-a.json").write_text(json.dumps({
        "created_at": "2026-11-02T07:24:03+00:00",
        "pages": [{"generated_image": "generated_0.png"}],
    }), encoding="utf-8")
    (log_dir / "app.log").write_text(
        _done("2026-11-01 10:00:00", "task-a", 1)
        + _done("2026-11-01 11:00:00", "task-b", 1)
        + (
            "[2026-11-01 12:00:00,000] [ERROR] [core.designer.task_worker:654] - "
            "任务 task-c P1 生成失败 耗时=0.4s：RuntimeError: boom\n"
        )
        + _done("2026-11-04 10:00:00", "task-d", 2),
        encoding="utf-8",
    )
    usage_stats.sync()
    body = usage_stats.query(date_from="2026-11-01", date_to="2026-11-01")
    assert body["sets"]["designer"] == {"sets": 0, "images": 2}


def test_sets_split_designer_and_formal(roots):
    log_dir, out, drafts = roots
    (drafts / "draft-a.json").write_text(json.dumps({
        "created_at": "2026-11-02T07:24:03+00:00",
        "pages": [
            {"generated_image": "generated_0.png"},
            {"generated_image": ""},
            {"index": 2},
        ],
    }), encoding="utf-8")
    (drafts / "empty.json").write_text("", encoding="utf-8")
    (log_dir / "app.log").write_text(_done("2026-11-02 08:00:00"), encoding="utf-8")
    variant = out / "pid" / "collage" / "20261103_143009845306" / "v1"
    variant.mkdir(parents=True)
    (variant / "meta.json").write_text(json.dumps({
        "batch_stamp": "20261103_143009845306",
        "status": "done",
        "artifacts": [
            {"rel_path": "pid/collage/20261103_143009845306/v1/01.png"},
            {"rel_path": "pid/collage/20261103_143009845306/v1/02.png"},
            {"path": "c.png"},
        ],
    }), encoding="utf-8")
    failed = out / "pid" / "collage" / "20261104_000000000000" / "v1"
    failed.mkdir(parents=True)
    (failed / "meta.json").write_text(json.dumps({
        "batch_stamp": "20261104_000000000000",
        "status": "error",
        "artifacts": [],
    }), encoding="utf-8")

    usage_stats.sync()
    body = usage_stats.query()
    assert body["sets"]["designer"] == {"sets": 0, "images": 1}
    assert body["sets"]["formal"] == {"sets": 1, "images": 3}

    only_formal = usage_stats.query(date_from="2026-11-03", date_to="2026-11-03")
    assert only_formal["sets"]["designer"] == {"sets": 0, "images": 0}
    assert only_formal["sets"]["formal"]["sets"] == 1
