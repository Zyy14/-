"""主题信息常驻面板的专用端点：PUT /api/designer/drafts/<id>/product-doc。

从 api_generate 里搬出来的「手填/飞书链接二选一，链接需要联网读正文」逻辑，这次
改为独立可编辑保存，不再绑定在「点生成」这个动作上。
"""
from __future__ import annotations

import pytest
from flask import Flask

from core.designer import draft_store
from core.logo_prompt_v2.product_theme import ProductDocError
from web import designer as designer_module
from web.designer import bp


@pytest.fixture
def ctx(tmp_path, monkeypatch):
    root = tmp_path / "designer_drafts"
    monkeypatch.setattr(draft_store, "_DRAFTS_ROOT", root)
    app = Flask(__name__)
    app.register_blueprint(bp)
    app.config["TESTING"] = True
    return app.test_client()


def _draft():
    draft = draft_store.create_draft("主题信息测试")
    return draft


def test_update_product_doc_manual_persists_text_and_clears_url(ctx):
    draft = _draft()

    res = ctx.put(
        f"/api/designer/drafts/{draft['id']}/product-doc",
        json={"source": "manual", "product_doc": "一个健身 App"},
    )
    assert res.status_code == 200, res.get_json()
    body = res.get_json()
    assert body["ok"] is True
    assert body["product_doc"] == "一个健身 App"
    assert body["product_doc_url"] == ""

    saved = draft_store.load_draft(draft["id"])
    assert saved["product_doc"] == "一个健身 App"
    assert saved["product_doc_url"] == ""
    assert saved["version"] == body["version"]


def test_update_product_doc_manual_strips_and_defaults_to_empty(ctx):
    draft = _draft()

    res = ctx.put(
        f"/api/designer/drafts/{draft['id']}/product-doc",
        json={"source": "manual", "product_doc": "   "},
    )
    assert res.status_code == 200, res.get_json()
    assert res.get_json()["product_doc"] == ""


def test_update_product_doc_feishu_reads_doc_and_persists_both_fields(ctx, monkeypatch):
    draft = _draft()

    monkeypatch.setattr(
        designer_module, "read_product_doc_text", lambda url: f"正文来自：{url}",
    )

    res = ctx.put(
        f"/api/designer/drafts/{draft['id']}/product-doc",
        json={"source": "feishu", "product_doc_url": "https://feishu.cn/docx/abc123"},
    )
    assert res.status_code == 200, res.get_json()
    body = res.get_json()
    assert body["product_doc_url"] == "https://feishu.cn/docx/abc123"
    assert body["product_doc"] == "正文来自：https://feishu.cn/docx/abc123"

    saved = draft_store.load_draft(draft["id"])
    assert saved["product_doc_url"] == "https://feishu.cn/docx/abc123"
    assert saved["product_doc"] == "正文来自：https://feishu.cn/docx/abc123"


def test_update_product_doc_feishu_missing_url_returns_400(ctx):
    draft = _draft()

    res = ctx.put(
        f"/api/designer/drafts/{draft['id']}/product-doc",
        json={"source": "feishu", "product_doc_url": "  "},
    )
    assert res.status_code == 400
    assert "缺少飞书文档链接" in res.get_json()["error"]


def test_update_product_doc_feishu_read_failure_returns_400_without_persisting(ctx, monkeypatch):
    draft = _draft()

    def _boom(_url):
        raise ProductDocError("产品文档必须是飞书云文档或知识库链接")

    monkeypatch.setattr(designer_module, "read_product_doc_text", _boom)

    res = ctx.put(
        f"/api/designer/drafts/{draft['id']}/product-doc",
        json={"source": "feishu", "product_doc_url": "https://example.com/not-feishu"},
    )
    assert res.status_code == 400
    assert "飞书文档读取失败" in res.get_json()["error"]

    saved = draft_store.load_draft(draft["id"])
    assert saved["product_doc"] == ""
    assert saved["product_doc_url"] == ""


def test_update_product_doc_missing_draft_returns_404(ctx):
    res = ctx.put(
        "/api/designer/drafts/no-such-draft/product-doc",
        json={"source": "manual", "product_doc": "x"},
    )
    assert res.status_code == 404


def test_update_product_doc_does_not_overwrite_other_draft_fields(ctx):
    """只改 product_doc / product_doc_url，不覆盖草稿其它字段（如 pages）。"""
    draft = _draft()
    draft["pages"] = [{"index": 0, "ref_image": "ref_p0.png", "config": {"prompt": "keep me"}}]
    draft_store.save_draft(draft["id"], draft, draft["version"])

    ctx.put(
        f"/api/designer/drafts/{draft['id']}/product-doc",
        json={"source": "manual", "product_doc": "新的主题信息"},
    )

    saved = draft_store.load_draft(draft["id"])
    assert saved["pages"][0]["config"]["prompt"] == "keep me"
    assert saved["product_doc"] == "新的主题信息"
