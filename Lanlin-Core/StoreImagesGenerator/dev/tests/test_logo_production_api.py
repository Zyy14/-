import pytest
from io import BytesIO
from PIL import Image


@pytest.fixture
def client():
    import app
    app.app.config.update(TESTING=True)
    return app.app.test_client()


def test_generation_rejects_draft_and_candidate_ids(client):
    response = client.post("/api/logo-production/jobs", json={"theme": "word", "app_name": "Momo", "draft_id": "draft_one"})
    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "invalid_request"


def test_production_page_does_not_expose_prompt_editing(client):
    html = client.get("/logo-production").get_data(as_text=True)
    assert "生成 Logo" in html
    assert "历史任务" in html
    assert "编辑 Prompt 模板" not in html


def test_upload_reference_and_unknown_generation_fields_are_rejected(client):
    stream = BytesIO()
    Image.new("RGB", (2, 2), "red").save(stream, format="PNG")
    upload = client.post(
        "/api/logo-prompts/v2/assets",
        data={"file": (BytesIO(stream.getvalue()), "reference.png")},
        content_type="multipart/form-data",
    )
    assert upload.status_code == 201
    asset = upload.get_json()
    assert asset["asset_id"].startswith("asset_")

    response = client.post(
        "/api/logo-production/jobs",
        json={"theme": "word", "app_name": "Momo", "filesystem_path": "/tmp/logo.png"},
    )
    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "invalid_request"


def test_generation_failure_response_includes_job_id_for_retry(client, monkeypatch):
    # 回归测试：生成失败时响应体必须带 job_id，否则前端拿不到 id，
    # POST .../retry 接口形同虚设（无法从 UI 触达）。
    import web.logo_prompt_v2 as module

    class BoomGeneration:
        def start(self, request):
            exc = RuntimeError("provider exploded")
            exc.job_id = "gen_deadbeef"
            raise exc

    monkeypatch.setattr(module, "generation", BoomGeneration())
    response = client.post("/api/logo-production/jobs", json={"theme": "word", "app_name": "Momo"})
    assert response.status_code == 502
    body = response.get_json()
    assert body["error"]["code"] == "generation_failed"
    assert body["job_id"] == "gen_deadbeef"


def test_job_control_routes_delegate_to_generation_service(client, monkeypatch):
    import web.logo_prompt_v2 as module

    class FakeGeneration:
        def cancel(self, job_id):
            return {"job_id": job_id, "status": "cancelled"}

        def retry(self, job_id, app_index=None):
            return {"job_id": "retry_1", "retry_of": job_id, "status": "completed"}

    monkeypatch.setattr(module, "generation", FakeGeneration())
    assert client.post("/api/logo-production/jobs/job_1/cancel").get_json()["status"] == "cancelled"
    assert client.post("/api/logo-production/jobs/job_1/retry").get_json()["retry_of"] == "job_1"


def test_production_lists_jobs(client, monkeypatch):
    import web.logo_prompt_v2 as module

    class FakeGeneration:
        def list(self):
            return [
                {
                    "job_id": "gen_newer",
                    "status": "completed",
                    "theme": "word",
                    "app_name": "Beta",
                    "count": 4,
                    "output_count": 4,
                    "created_at": "2026-09-20T08:00:00+00:00",
                }
            ]

    monkeypatch.setattr(module, "generation", FakeGeneration())
    response = client.get("/api/logo-production/jobs")
    assert response.status_code == 200
    body = response.get_json()
    assert body["jobs"][0]["job_id"] == "gen_newer"
    assert body["jobs"][0]["app_name"] == "Beta"


def test_production_accepts_batch_apps_and_mode(client, monkeypatch):
    import web.logo_prompt_v2 as module
    captured = {}

    class FakeGeneration:
        def start(self, request):
            captured["request"] = request
            return {"job_id": "gen_batch", "status": "queued", "apps": []}

    monkeypatch.setattr(module, "generation", FakeGeneration())
    response = client.post(
        "/api/logo-production/jobs",
        json={
            "mode": "llm",
            "count": 3,
            "apps": [
                {"theme": "word", "app_name": "Alpha", "description": "聊天"},
                {
                    "theme": "beauty",
                    "app_name": "Beta",
                    "product_doc_url": "https://example.feishu.cn/docx/abc",
                },
            ],
        },
    )
    assert response.status_code == 202
    request = captured["request"]
    assert request.mode == "llm"
    assert request.count == 3
    assert [app.app_name for app in request.apps] == ["Alpha", "Beta"]
    assert request.apps[1].product_doc_url.endswith("/docx/abc")
    assert request.apps[1].theme == "beauty"


def test_retry_forwards_app_index(client, monkeypatch):
    import web.logo_prompt_v2 as module
    captured = {}

    class FakeGeneration:
        def retry(self, job_id, app_index=None):
            captured["job_id"] = job_id
            captured["app_index"] = app_index
            return {"job_id": "retry_1", "retry_of": job_id, "status": "queued"}

    monkeypatch.setattr(module, "generation", FakeGeneration())
    response = client.post(
        "/api/logo-production/jobs/job_1/retry",
        json={"app_index": 1},
    )
    assert response.status_code == 202
    assert captured == {"job_id": "job_1", "app_index": 1}


def test_production_page_exposes_batch_controls(client):
    html = client.get("/logo-production").get_data(as_text=True)
    assert "添加 App" in html
    assert "生成模式" in html
    assert "生硬" in html
    assert "飞书" in html
    assert 'name="count"' in html
    assert 'value="3"' in html
    assert "一键下载" in html

