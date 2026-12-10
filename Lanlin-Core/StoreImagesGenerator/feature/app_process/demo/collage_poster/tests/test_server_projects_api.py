"""server 请求侧的项目/截图 API 单测：用 Flask test client，不起真实 HTTP、不跑 engine。

盯 plan 171 的请求侧契约：
    - GET /projects 列项目库（含截图池，供前端出缩略图）。
    - GET /templates 每条附 need（本模板需几张截图）与 tiles。
    - _template_need 按 steps 里 load_asset(screenshots) 的 max index + 1 算张数。
    - POST /generate 校验：截图张数须恰等于 need、须属该项目池，否则 400（挡 IndexError）。
    - GET /assets 只读 demo 根内资源、挡目录穿越。

运行：.venv/bin/python -m pytest demo/collage_poster/tests/test_server_projects_api.py
"""
from __future__ import annotations

from pathlib import Path
from unittest import mock

import pytest
from PIL import Image

from demo.collage_poster import server
from demo.collage_poster.engine import load_template
from demo.collage_poster.handlers import HANDLERS


@pytest.fixture
def client():
    return server.app.test_client()


def _load(name: str) -> dict:
    return load_template(server._template_path(name), HANDLERS.keys())


# ---- _template_need ----

def test_template_need_dating_is_4():
    assert server._template_need(_load("dating")) == 4


def test_template_need_pixelart_is_1():
    assert server._template_need(_load("pixelart-cards")) == 1


def test_template_need_no_screenshots_is_0():
    assert server._template_need({"steps": [{"id": "x", "type": "gen_title", "params": {}}]}) == 0


def test_template_need_ignores_bool_index():
    # index 为 bool 不算合法下标（与 Canvas 校验同源思路）。
    tpl = {"steps": [{"id": "s", "type": "load_asset", "params": {"from": "screenshots", "index": True}}]}
    assert server._template_need(tpl) == 0


# ---- GET /projects ----

def test_projects_returns_id_label_screenshots(client):
    r = client.get("/projects")
    assert r.status_code == 200
    projects = r.get_json()["projects"]
    assert projects, "应至少有一套项目"
    one = projects[0]
    assert "id" in one and "label" in one
    assert isinstance(one["screenshots"], list)


# ---- GET /templates ----

def test_templates_each_has_need(client):
    r = client.get("/templates")
    assert r.status_code == 200
    tpls = r.get_json()["templates"]
    assert tpls
    for t in tpls:
        assert "need" in t and isinstance(t["need"], int)
        assert "tiles" in t
        assert "preview_images" in t and isinstance(t["preview_images"], list)


def test_templates_do_not_filter_unopened_templates(client):
    templates = client.get("/templates").get_json()["templates"]

    assert "pixelart-cards" in {item["id"] for item in templates}


def test_template_preview_endpoint_serves_resolved_image(client, tmp_path, monkeypatch):
    preview = tmp_path / "preview.png"
    Image.new("RGB", (2, 3), "red").save(preview)
    monkeypatch.setattr(
        server, "_resolve_preview_file", lambda template_id, index: preview,
    )

    response = client.get("/templates/pixelart-cards/previews/0")

    assert response.status_code == 200
    assert response.mimetype == "image/png"


def test_dream_vision_board_preview_serves_the_fixed_effect_image(client):
    templates = client.get("/templates").get_json()["templates"]
    template = next(item for item in templates if item["id"] == "dream-vision-board")

    assert template["preview_images"] == [{
        "label": "整体效果",
        "url": "/templates/dream-vision-board/previews/0",
    }]
    response = client.get(template["preview_images"][0]["url"])
    expected = (
        Path(__file__).resolve().parents[1]
        / "references" / "dream-vision-board" / "preview.jpeg"
    ).read_bytes()

    assert response.status_code == 200
    assert response.mimetype == "image/jpeg"
    assert response.data == expected


def test_demo_template_preview_ui_is_accessible_and_keeps_unopened_templates(client):
    response = client.get("/")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert 'id="templatePreviewTrigger"' in html
    assert 'id="templatePreviewModal"' in html
    assert 'role="dialog"' in html
    assert 'aria-modal="true"' in html
    assert 'id="templatePreviewImage"' in html
    assert 'id="templatePreviewCount"' in html
    assert "pixelart-cards" in {
        item["id"] for item in client.get("/templates").get_json()["templates"]
    }


# ---- POST /generate 校验 ----

def _no_thread():
    """挡住后台线程真跑 engine：patch Thread 使 start() 空转。"""
    return mock.patch.object(server.threading, "Thread")


def test_generate_wrong_count_returns_400(client):
    with _no_thread():
        r = client.post("/generate", json={
            "template_id": "dating",
            "project_id": "glow-board",
            "screenshots": ["screenshots/dating_1.png"],  # dating 需 4 张
        })
    assert r.status_code == 400
    assert "4" in r.get_json()["error"]


def test_generate_screenshot_out_of_pool_returns_400(client):
    with _no_thread():
        r = client.post("/generate", json={
            "template_id": "pixelart-cards",
            "project_id": "pixel-meetup",
            "screenshots": ["screenshots/not_in_pool.png"],  # 池外
        })
    assert r.status_code == 400
    assert "非该项目截图" in r.get_json()["error"]


def test_generate_unknown_project_returns_400(client):
    with _no_thread():
        r = client.post("/generate", json={
            "template_id": "dating",
            "project_id": "no-such-project",
            "screenshots": [],
        })
    assert r.status_code == 400


def test_generate_valid_request_starts_batch(client):
    with _no_thread() as thread:
        r = client.post("/generate", json={
            "template_id": "pixelart-cards",
            "project_id": "pixel-meetup",
            "screenshots": ["screenshots/pixelart_1.png"],
        })
    assert r.status_code == 200
    assert r.get_json()["ok"] is True
    thread.assert_called_once()


# ---- GET /assets 目录穿越 ----

def test_assets_directory_traversal_blocked(client):
    r = client.get("/assets/../../etc/passwd")
    assert r.status_code in (403, 404)
    # 不应把系统文件内容送出去。
    assert b"root:" not in r.data
