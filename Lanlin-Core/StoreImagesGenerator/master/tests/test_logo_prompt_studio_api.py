"""HTTP contract tests for the StoreImagesGenerator Prompt Studio Blueprint."""

from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from flask import Flask
from PIL import Image

import config
from core.logo_prompt_bridge_client import LogoPromptBridgeError
from web import logo_prompt_studio


@dataclass(frozen=True)
class FakeJobRecord:
    job_id: str
    operation_id: str
    kind: str
    status: str
    progress: dict[str, Any]
    partial_result: dict[str, Any]
    error: dict[str, Any] | None = None


class FakeBridge:
    def __init__(self, asset_path: Path) -> None:
        self.asset_path = asset_path
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.last_payload: dict[str, Any] | None = None
        self.ingested_path: Path | None = None
        self.error: LogoPromptBridgeError | None = None
        self.ingest_result: dict[str, Any] | None = None
        self.resolve_result: dict[str, Any] | None = None

    def call(self, action: str, payload: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((action, dict(payload)))
        self.last_payload = dict(payload)
        if self.error is not None:
            raise self.error
        if action == "catalog":
            return {"themes": [{"id": "cartoon", "active_revision_id": "cartoon-r1"}]}
        if action == "resolve_asset":
            if self.resolve_result is not None:
                return dict(self.resolve_result)
            return {
                "asset_id": payload["asset_id"],
                "media_type": "image/png",
                "path": str(self.asset_path),
                "size_bytes": self.asset_path.stat().st_size,
            }
        return {"action": action, "payload": dict(payload), "provider": "hidden"}

    def ingest_asset(self, source_path: Path, media_type: str) -> dict[str, Any]:
        self.ingested_path = Path(source_path)
        raw = self.ingested_path.read_bytes()
        if self.ingest_result is not None:
            return dict(self.ingest_result)
        return {
            "asset_id": "sha256:" + hashlib.sha256(raw).hexdigest(),
            "media_type": media_type,
            "size_bytes": len(raw),
            "usage": "analysis_only",
        }


class FakeJobs:
    def __init__(self) -> None:
        self.last_payload: dict[str, Any] | None = None
        self.last_step: str | None = None
        self.cancelled_job_id: str | None = None
        self.exposed_error: dict[str, Any] | None = None

    def _record(self, kind: str = "analysis", status: str = "queued") -> FakeJobRecord:
        return FakeJobRecord(
            job_id="job-1",
            operation_id="operation-secret",
            kind=kind,
            status=status,
            progress={"completed": 0, "total": 0, "stage": status},
            partial_result={"path": "/secret/result", "provider": "hidden"},
            error=self.exposed_error,
        )

    def start_analysis(self, payload: dict[str, Any]) -> FakeJobRecord:
        self.last_payload = dict(payload)
        return self._record()

    def start_comparison(self, payload: dict[str, Any]) -> FakeJobRecord:
        self.last_payload = dict(payload)
        return self._record(kind="comparison")

    def get_job(self, job_id: str) -> FakeJobRecord:
        if job_id != "job-1":
            raise KeyError(job_id)
        return self._record(status="running")

    def cancel(self, job_id: str) -> FakeJobRecord:
        if job_id != "job-1":
            raise KeyError(job_id)
        self.cancelled_job_id = job_id
        return self._record(status="cancelling")

    def retry_failed(self, job_id: str, step: str) -> FakeJobRecord:
        if job_id != "job-1":
            raise KeyError(job_id)
        self.last_step = step
        return self._record(status="queued")


@pytest.fixture()
def fake_bridge(tmp_path) -> FakeBridge:
    raw = make_png_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    asset_path = tmp_path / f"{digest}.png"
    asset_path.write_bytes(raw)
    return FakeBridge(asset_path)


@pytest.fixture()
def fake_jobs() -> FakeJobs:
    return FakeJobs()


@pytest.fixture()
def client(tmp_path, monkeypatch, fake_bridge, fake_jobs):
    monkeypatch.setattr(config, "LOGO_PROMPT_STUDIO_READ_ENABLED", True)
    monkeypatch.setattr(config, "LOGO_PROMPT_STUDIO_WRITE_ENABLED", True)
    monkeypatch.setattr(config, "LOGO_PROMPT_STUDIO_JOB_DIR", tmp_path / "jobs")
    monkeypatch.setattr(logo_prompt_studio, "bridge_client", fake_bridge)
    monkeypatch.setattr(logo_prompt_studio, "job_store", fake_jobs)
    app = Flask(__name__)
    app.config["TESTING"] = True
    app.register_blueprint(logo_prompt_studio.bp)
    return app.test_client()


def make_png_bytes() -> bytes:
    output = io.BytesIO()
    Image.new("RGB", (8, 8), (24, 120, 210)).save(output, format="PNG")
    return output.getvalue()


def make_gif_bytes() -> bytes:
    output = io.BytesIO()
    Image.new("RGB", (8, 8), (24, 120, 210)).save(output, format="GIF")
    return output.getvalue()


def upload(client, data: bytes, filename: str):
    return client.post(
        "/api/logo-prompt/assets",
        data={"file": (io.BytesIO(data), filename)},
        content_type="multipart/form-data",
    )


def valid_compare_payload() -> dict[str, Any]:
    return {
        "left": {"theme": "word"},
        "right": {"theme": "word"},
        "compile_input": {"theme": "word", "mode": "direct", "app_name": "Momo"},
        "selection_policy": "per_snapshot_defaults",
        "count_per_side": 1,
        "size": "1024x1024",
    }


def test_page_and_catalog_work_in_read_mode(client, fake_bridge, monkeypatch):
    monkeypatch.setattr(config, "LOGO_PROMPT_STUDIO_READ_ENABLED", True)
    response = client.get("/logo-prompt-studio")
    assert response.status_code == 200
    assert b'"asset_limit_bytes":10485760' in response.data
    catalog = client.get("/api/logo-prompt/catalog").get_json()
    assert catalog["themes"][0]["id"] == "cartoon"


def test_write_endpoint_is_blocked_when_write_mode_disabled(client, monkeypatch):
    monkeypatch.setattr(config, "LOGO_PROMPT_STUDIO_WRITE_ENABLED", False)
    response = client.post("/api/logo-prompt/drafts", json={"theme": "word"})
    assert response.status_code == 403
    assert response.get_json()["error"]["code"] == "write_disabled"


def test_upload_rejects_oversize_bad_decode_and_filename_traversal(client, fake_bridge):
    assert upload(client, b"x" * (10 * 1024 * 1024 + 1), "big.png").status_code == 413
    assert upload(client, b"not-image", "fake.png").status_code == 400
    response = upload(client, make_png_bytes(), "../../escape.png")
    assert response.status_code == 201
    body = response.get_json()
    assert body["asset_id"].startswith("sha256:")
    assert body["media_type"] == "image/png"
    assert body["size_bytes"] == len(make_png_bytes())
    assert "upload_path" not in body
    assert "path" not in body
    assert "provider" not in body
    assert "model" not in body
    assert fake_bridge.ingested_path is not None
    assert fake_bridge.ingested_path.parent.name == "uploads"
    assert not fake_bridge.ingested_path.exists()


def test_upload_rejects_format_not_supported_by_sibling(client, fake_bridge):
    response = upload(client, make_gif_bytes(), "valid.gif")

    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "invalid_media_type"
    assert fake_bridge.ingested_path is None


@pytest.mark.parametrize(
    "changes",
    [
        {"asset_id": "asset-1"},
        {"asset_id": "sha256:" + "b" * 64},
        {"media_type": "image/gif"},
        {"size_bytes": -1},
        {"size_bytes": 1},
        {"path": "/sibling/private/asset.png"},
    ],
)
def test_upload_rejects_untrusted_bridge_asset_metadata(
    client, fake_bridge, changes
):
    raw = make_png_bytes()
    fake_bridge.ingest_result = {
        "asset_id": "sha256:" + hashlib.sha256(raw).hexdigest(),
        "media_type": "image/png",
        "size_bytes": len(raw),
        "usage": "analysis_only",
        **changes,
    }

    response = upload(client, raw, "logo.png")

    assert response.status_code == 503
    assert response.get_json()["error"]["code"] == "bridge_protocol_error"
    assert fake_bridge.ingested_path is not None
    assert not fake_bridge.ingested_path.exists()


def test_analysis_accepts_project_context_but_queues_only_bridge_schema(
    client, fake_jobs, monkeypatch
):
    monkeypatch.setattr(logo_prompt_studio, "_list_projects", lambda: [{
        "id": "p1", "name": "Momo", "description": "社交工具", "logo_requirement": "友好"
    }])
    response = client.post("/api/logo-prompt/analyze", json={
        "theme": "word", "asset_id": "sha256:" + "a" * 64, "project_id": "p1",
        "app_name": "caller context", "description": "caller context",
        "logo_requirement": "caller context",
    })
    assert response.status_code == 202
    assert fake_jobs.last_payload == {
        "theme_ref": {"theme": "word"},
        "asset_id": "sha256:" + "a" * 64,
    }


@pytest.mark.parametrize(
    "body",
    [
        {"theme": "word", "asset_id": "asset-1"},
        {
            "theme": "word",
            "asset_id": "sha256:" + "a" * 64,
            "revision_id": "not-a-revision",
        },
        {
            "theme": "word",
            "asset_id": "sha256:" + "a" * 64,
            "revision_id": "word-r000001-deadbeef",
            "draft_id": "draft_word_" + "a" * 32,
        },
    ],
)
def test_analysis_rejects_invalid_bridge_payload_before_queue(client, fake_jobs, body):
    response = client.post("/api/logo-prompt/analyze", json=body)

    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "invalid_request"
    assert fake_jobs.last_payload is None


def _invalid_compare_cases() -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []

    left_unknown = valid_compare_payload()
    left_unknown["left"]["provider"] = "unsafe"
    cases.append(left_unknown)

    bad_revision = valid_compare_payload()
    bad_revision["right"]["revision_id"] = "bad"
    cases.append(bad_revision)

    nested_routing = valid_compare_payload()
    nested_routing["compile_input"]["model"] = "unsafe"
    cases.append(nested_routing)

    missing_compile_field = valid_compare_payload()
    missing_compile_field["compile_input"].pop("app_name")
    cases.append(missing_compile_field)

    bad_seed = valid_compare_payload()
    bad_seed["compile_input"]["seed"] = True
    cases.append(bad_seed)

    bad_fixed_option = valid_compare_payload()
    bad_fixed_option["compile_input"]["fixed_options"] = {"Letter Style": "bubble"}
    cases.append(bad_fixed_option)

    theme_mismatch = valid_compare_payload()
    theme_mismatch["right"]["theme"] = "fruit"
    cases.append(theme_mismatch)

    invalid_defaults_selection = valid_compare_payload()
    invalid_defaults_selection["compile_input"]["fixed_options"] = {
        "letter_style": "bubble"
    }
    cases.append(invalid_defaults_selection)

    invalid_evaluation = valid_compare_payload()
    invalid_evaluation["evaluation"] = {"left_score": 11}
    cases.append(invalid_evaluation)

    return cases


@pytest.mark.parametrize("body", _invalid_compare_cases())
def test_compare_rejects_nested_schema_and_relations_before_queue(
    client, fake_jobs, body
):
    response = client.post("/api/logo-prompt/compare", json=body)

    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "invalid_request"
    assert fake_jobs.last_payload is None


def test_compare_rejects_null_fixed_options_before_queue(client, fake_jobs):
    body = valid_compare_payload()
    body["selection_policy"] = "fixed_common"
    body["compile_input"]["fixed_options"] = None

    response = client.post("/api/logo-prompt/compare", json=body)

    assert response.status_code == 400
    assert response.get_json()["error"]["details"]["fields"] == [
        "payload.compile_input.fixed_options"
    ]
    assert fake_jobs.last_payload is None


@pytest.mark.parametrize(
    "body",
    [
        {"theme": "word", "mode": "direct", "app_name": "Momo", "provider": "x"},
        {"theme": "word", "mode": "unsafe", "app_name": "Momo"},
        {"theme": "word", "mode": "direct", "app_name": "Momo", "seed": True},
        {
            "theme": "word",
            "mode": "direct",
            "app_name": "Momo",
            "fixed_options": {"Letter Style": "bubble"},
        },
    ],
)
def test_compile_rejects_complete_request_schema_before_bridge(client, fake_bridge, body):
    response = client.post("/api/logo-prompt/compile", json=body)

    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "invalid_request"
    assert fake_bridge.calls == []


@pytest.mark.parametrize(
    ("method", "url", "body", "action", "payload"),
    [
        ("get", "/api/logo-prompt/themes/word", None, "get_theme", {"theme": "word"}),
        ("get", "/api/logo-prompt/revisions?theme=word", None, "list_revisions", {"theme": "word"}),
        ("get", "/api/logo-prompt/revisions/word-r000001-deadbeef", None, "get_revision", {"revision_id": "word-r000001-deadbeef"}),
        ("post", "/api/logo-prompt/diff", {"left": {"theme": "word"}, "right": {"theme": "word"}}, "diff_revisions", {"left": {"theme": "word"}, "right": {"theme": "word"}}),
        ("post", "/api/logo-prompt/compile", {"theme": "word", "mode": "direct", "app_name": "Momo", "seed": 7}, "compile_prompt", {"theme": "word", "mode": "direct", "app_name": "Momo", "seed": 7}),
        ("post", "/api/logo-prompt/drafts", {"theme": "word"}, "create_draft", {"theme": "word"}),
        ("get", "/api/logo-prompt/drafts/draft_word", None, "get_draft", {"draft_id": "draft_word"}),
        ("patch", "/api/logo-prompt/drafts/draft_word/modules", {"module_key": "rules", "module": {"module_type": "rules"}, "expected_version": 2}, "update_module", {"draft_id": "draft_word", "module_key": "rules", "module": {"module_type": "rules"}, "expected_version": 2}),
        ("delete", "/api/logo-prompt/drafts/draft_word", None, "discard_draft", {"draft_id": "draft_word"}),
        ("post", "/api/logo-prompt/prompt-fragment", {"description_zh": "圆润", "asset_ids": ["asset-1"]}, "suggest_prompt_fragment", {"description_zh": "圆润", "asset_ids": ["asset-1"]}),
        ("post", "/api/logo-prompt/comparisons/cmp_1_word/evaluation", {"evaluation": {"winner": "tie"}}, "record_comparison_evaluation", {"comparison_id": "cmp_1_word", "evaluation": {"winner": "tie"}}),
        ("post", "/api/logo-prompt/drafts/draft_word/validate", {}, "validate_draft", {"draft_id": "draft_word"}),
        ("post", "/api/logo-prompt/drafts/draft_word/publish", {"validation_token": "a" * 64, "publisher_name": "Lin", "change_note": "update"}, "publish_draft", {"draft_id": "draft_word", "validation_token": "a" * 64, "publisher_name": "Lin", "change_note": "update", "evidence_ids": []}),
        ("post", "/api/logo-prompt/restore", {"theme": "word", "source_revision_id": "word-r000001-deadbeef", "restore_all": True}, "restore_to_draft", {"theme": "word", "source_revision_id": "word-r000001-deadbeef"}),
    ],
)
def test_short_routes_forward_only_their_explicit_bridge_payload(
    client, fake_bridge, method, url, body, action, payload
):
    response = getattr(client, method)(url, json=body) if body is not None else getattr(client, method)(url)
    assert response.status_code in {200, 201}
    assert fake_bridge.calls[-1] == (action, payload)
    assert "provider" not in response.get_json()


def test_compare_starts_job_and_rejects_caller_generation_routing(client, fake_jobs):
    body = {
        "left": {"theme": "word"},
        "right": {"theme": "word"},
        "compile_input": {"theme": "word", "mode": "direct", "app_name": "Momo"},
        "selection_policy": "per_snapshot_defaults",
        "count_per_side": 1,
        "size": "1024x1024",
    }
    assert client.post("/api/logo-prompt/compare", json={**body, "provider": "unsafe"}).status_code == 400
    response = client.post("/api/logo-prompt/compare", json=body)
    assert response.status_code == 202
    assert fake_jobs.last_payload == body
    assert "operation_id" not in response.get_json()


def test_module_publish_and_restore_require_concurrency_and_audit_fields(client):
    assert client.patch(
        "/api/logo-prompt/drafts/draft_word/modules",
        json={"module_key": "rules", "module": {}},
    ).status_code == 400
    assert client.post(
        "/api/logo-prompt/drafts/draft_word/publish",
        json={"publisher_name": "Lin", "change_note": "update"},
    ).status_code == 400
    assert client.post(
        "/api/logo-prompt/restore",
        json={"theme": "word", "source_revision_id": "word-r000001-deadbeef"},
    ).status_code == 400
    assert client.post(
        "/api/logo-prompt/restore",
        json={
            "theme": "word",
            "source_revision_id": "word-r000001-deadbeef",
            "restore_all": True,
            "module_keys": ["rules"],
        },
    ).status_code == 400


def test_asset_proxy_serves_only_the_bridge_resolved_file(client, fake_bridge):
    asset_id = "sha256:" + fake_bridge.asset_path.stem
    response = client.get("/api/logo-prompt/assets/" + asset_id)
    assert response.status_code == 200
    assert response.data == fake_bridge.asset_path.read_bytes()
    assert fake_bridge.calls[-1] == (
        "resolve_asset", {"asset_id": asset_id}
    )

    calls_before = list(fake_bridge.calls)
    rejected = client.get("/api/logo-prompt/assets/not-an-asset")
    assert rejected.status_code == 400
    assert fake_bridge.calls == calls_before


@pytest.mark.parametrize(
    "corruption",
    [
        "asset_id",
        "media_type",
        "negative_size",
        "wrong_size",
        "unsafe_name",
        "wrong_extension",
        "content_hash",
    ],
)
def test_asset_proxy_rejects_untrusted_resolve_metadata_and_content(
    client, fake_bridge, tmp_path, corruption
):
    asset_id = "sha256:" + fake_bridge.asset_path.stem
    resolved = {
        "asset_id": asset_id,
        "media_type": "image/png",
        "path": str(fake_bridge.asset_path),
        "size_bytes": fake_bridge.asset_path.stat().st_size,
    }
    if corruption == "asset_id":
        resolved["asset_id"] = "sha256:" + "b" * 64
    elif corruption == "media_type":
        resolved["media_type"] = "application/octet-stream"
    elif corruption == "negative_size":
        resolved["size_bytes"] = -1
    elif corruption == "wrong_size":
        resolved["size_bytes"] += 1
    elif corruption == "unsafe_name":
        unsafe = tmp_path / "asset.png"
        unsafe.write_bytes(fake_bridge.asset_path.read_bytes())
        resolved["path"] = str(unsafe)
    elif corruption == "wrong_extension":
        wrong_extension = tmp_path / f"{fake_bridge.asset_path.stem}.txt"
        wrong_extension.write_bytes(fake_bridge.asset_path.read_bytes())
        resolved["path"] = str(wrong_extension)
    elif corruption == "content_hash":
        fake_bridge.asset_path.write_bytes(make_png_bytes() + b"tampered")
        resolved["size_bytes"] = fake_bridge.asset_path.stat().st_size
    fake_bridge.resolve_result = resolved

    response = client.get("/api/logo-prompt/assets/" + asset_id)

    assert response.status_code == 503
    assert response.get_json()["error"]["code"] == "bridge_protocol_error"


def test_bridge_errors_map_to_stable_http_without_sensitive_details(client, fake_bridge):
    fake_bridge.error = LogoPromptBridgeError(
        "draft_version_conflict",
        "Draft changed in /sibling/private/data using provider secret-model",
        False,
        {
            "path": "/sibling/private/data",
            "provider": "secret",
            "expected": 2,
            "actual": 3,
        },
    )
    response = client.get("/api/logo-prompt/catalog")
    assert response.status_code == 409
    assert response.get_json() == {
        "error": {
            "code": "draft_version_conflict",
            "message": "Prompt Studio request could not be completed.",
            "retryable": False,
            "details": {"expected": 2, "actual": 3},
        }
    }


def test_validation_stale_maps_to_conflict(client, fake_bridge):
    fake_bridge.error = LogoPromptBridgeError(
        "validation_stale", "草稿已变化，请重新校验", False
    )

    response = client.post(
        "/api/logo-prompt/drafts/draft_word/publish",
        json={
            "validation_token": "a" * 64,
            "publisher_name": "Lin",
            "change_note": "update",
        },
    )

    assert response.status_code == 409
    assert response.get_json()["error"]["code"] == "validation_stale"


def test_publish_endpoint_requires_current_validation_token(client, fake_bridge):
    fake_bridge.error = LogoPromptBridgeError(
        "validation_stale", "草稿已变化，请重新校验", False
    )
    response = client.post("/api/logo-prompt/drafts/d1/publish", json={
        "publisher_name": "小林", "change_note": "新增果冻字", "validation_token": "stale"})
    assert response.status_code == 409
    assert response.get_json()["error"]["code"] == "validation_stale"


def test_restore_dimension_forwards_exact_module_key(client, fake_bridge):
    response = client.post("/api/logo-prompt/restore", json={
        "theme": "word", "source_revision_id": "word-r000001-aaaa",
        "module_keys": ["dimension/letter_style"]})
    assert response.status_code == 201
    assert fake_bridge.last_payload["module_keys"] == ["dimension/letter_style"]


@pytest.mark.parametrize(
    ("method", "url"),
    [
        ("DELETE", "/api/logo-prompt/drafts/draft_word"),
        ("POST", "/api/logo-prompt/jobs/job-1/cancel"),
        ("POST", "/api/logo-prompt/drafts/draft_word/validate"),
    ],
)
@pytest.mark.parametrize(
    ("data", "content_type"),
    [
        ("{", "application/json"),
        ("[]", "application/json"),
        ("null", "application/json"),
        ('{"unknown": true}', "application/json"),
        ("not-json", "text/plain"),
    ],
)
def test_empty_payload_routes_reject_invalid_bodies_before_side_effects(
    client, fake_bridge, fake_jobs, method, url, data, content_type
):
    response = client.open(
        url,
        method=method,
        data=data,
        content_type=content_type,
    )

    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "invalid_request"
    assert fake_bridge.calls == []
    assert fake_jobs.cancelled_job_id is None


@pytest.mark.parametrize(
    ("method", "url", "expected_status"),
    [
        ("DELETE", "/api/logo-prompt/drafts/draft_word", 200),
        ("POST", "/api/logo-prompt/jobs/job-1/cancel", 202),
        ("POST", "/api/logo-prompt/drafts/draft_word/validate", 200),
    ],
)
@pytest.mark.parametrize("send_empty_object", [False, True])
def test_empty_payload_routes_accept_no_body_or_empty_object(
    client, method, url, expected_status, send_empty_object
):
    request_kwargs = {"json": {}} if send_empty_object else {}

    response = client.open(url, method=method, **request_kwargs)

    assert response.status_code == expected_status


def test_job_get_cancel_retry_and_not_found_are_structured(client, fake_jobs):
    running = client.get("/api/logo-prompt/jobs/job-1")
    assert running.status_code == 200
    assert running.get_json()["status"] == "running"
    assert "operation_id" not in running.get_json()
    assert "path" not in running.get_json()["partial_result"]
    assert client.post("/api/logo-prompt/jobs/job-1/cancel").status_code == 202
    retried = client.post("/api/logo-prompt/jobs/job-1/retry", json={"step": "analysis"})
    assert retried.status_code == 202
    assert fake_jobs.last_step == "analysis"
    missing = client.get("/api/logo-prompt/jobs/missing")
    assert missing.status_code == 404
    assert missing.get_json()["error"]["code"] == "job_not_found"


def test_job_error_message_cannot_expose_sibling_routing(client, fake_jobs):
    fake_jobs.exposed_error = {
        "code": "generation_failed",
        "message": "provider secret-model failed at /sibling/private/output.png",
        "retryable": True,
        "details": {"path": "/sibling/private/output.png", "model": "secret-model"},
    }

    error = client.get("/api/logo-prompt/jobs/job-1").get_json()["error"]

    assert error == {
        "code": "generation_failed",
        "message": "Prompt Studio request could not be completed.",
        "retryable": True,
        "details": {},
    }


def test_main_app_registers_page_and_links_from_logo_workbench(monkeypatch):
    monkeypatch.setattr(config, "LOGO_PROMPT_STUDIO_READ_ENABLED", True)
    import app as app_module

    response = app_module.app.test_client().get("/")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "Logo 主题调试" in html

    meta_start = html.index('<div class="meta">')
    tabs_start = html.index('<nav class="main-tabs"')
    tool_station = html[meta_start:tabs_start]
    assert 'href="/logo-prompt-studio"' in tool_station
    assert "Logo 主题工作台" in tool_station
