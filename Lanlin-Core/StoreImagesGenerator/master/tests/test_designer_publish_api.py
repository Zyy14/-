"""发布接口把 Prompt 检查结果交回前端，并接受「仍要发布」。"""
from __future__ import annotations

from flask import Flask
from PIL import Image

import config
from core.designer import draft_store, publisher
from web.designer import bp


def _client(tmp_path, monkeypatch):
    monkeypatch.setattr(draft_store, "_DRAFTS_ROOT", tmp_path / "designer_drafts")
    monkeypatch.setattr(config, "BASE_DIR", tmp_path)
    demo_root = tmp_path / "demo" / "collage_poster"
    monkeypatch.setattr(publisher, "_TEMPLATES_DIR", demo_root / "templates")
    monkeypatch.setattr(publisher, "_DEMO_ROOT", demo_root)
    app = Flask(__name__)
    app.register_blueprint(bp)
    app.config["TESTING"] = True
    return app.test_client(), demo_root / "templates"


def _draft():
    draft = draft_store.create_draft("发布接口")
    asset_dir = draft_store.assets_dir(draft["id"])
    Image.new("RGBA", (8, 8), (1, 2, 3, 255)).save(asset_dir / "ref.png")
    draft["pages"] = [{
        "index": 0,
        "ref_image": "ref.png",
        "config": {"prompt": "layout", "bg_prompt": "open center"},
    }]
    draft_store.save_draft(draft["id"], draft, draft["version"])
    return draft_store.load_draft(draft["id"])


def test_publish_returns_prompt_locked_without_writing(tmp_path, monkeypatch):
    client, templates_dir = _client(tmp_path, monkeypatch)
    draft = _draft()
    monkeypatch.setattr(
        "core.designer.prompt_audit.audit_pages",
        lambda _pages: {
            "issues": [{
                "page_index": 0,
                "field": "bg_prompt",
                "label": "背景 Prompt",
                "quote": "coffee shop",
                "kind": "theme",
                "reason": "背景被写成咖啡店",
            }],
            "skipped": False,
        },
    )

    res = client.post(
        f"/api/designer/drafts/{draft['id']}/publish",
        json={"template_id": "locked-api", "label": "拦住"},
    )

    assert res.status_code == 409
    body = res.get_json()
    assert body["error"] == "prompt_locked"
    assert body["issues"][0]["reason"] == "背景被写成咖啡店"
    assert not (templates_dir / "locked-api.json").exists()


def test_publish_acknowledge_skips_the_check(tmp_path, monkeypatch):
    client, templates_dir = _client(tmp_path, monkeypatch)
    draft = _draft()

    def boom(_pages):
        raise AssertionError("仍要发布时不应再检查")

    monkeypatch.setattr("core.designer.prompt_audit.audit_pages", boom)

    res = client.post(
        f"/api/designer/drafts/{draft['id']}/publish",
        json={"template_id": "force-api", "label": "仍要发布", "acknowledge": True},
    )

    assert res.status_code == 200, res.get_json()
    assert res.get_json()["prompt_check"] == "acknowledged"
    assert (templates_dir / "force-api.json").is_file()
