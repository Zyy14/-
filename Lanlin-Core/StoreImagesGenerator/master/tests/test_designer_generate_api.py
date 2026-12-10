"""设计台生成 API：全套可一次上传多张截图并按需截图页顺序映射；缺一张不阻断整单。"""
from __future__ import annotations

import io

import pytest
from flask import Flask
from PIL import Image

from core.designer import draft_store, task_store
from web import designer as designer_module
from web.designer import bp


def _png_bytes(color=(20, 40, 60)):
    buf = io.BytesIO()
    Image.new("RGBA", (8, 8), color + (255,)).save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture
def ctx(tmp_path, monkeypatch):
    root = tmp_path / "designer_drafts"
    monkeypatch.setattr(draft_store, "_DRAFTS_ROOT", root)
    monkeypatch.setattr(task_store, "_TASKS_DIR", root / "tasks")
    monkeypatch.setattr("core.designer.task_worker.enqueue", lambda *_a, **_k: None)
    app = Flask(__name__)
    app.register_blueprint(bp)
    app.config["TESTING"] = True
    return app.test_client()


def _draft_with_pages():
    draft = draft_store.create_draft("全套截图")
    asset_dir = draft_store.assets_dir(draft["id"])
    pages = []
    for i in range(3):
        ref = f"ref_p{i}.png"
        Image.new("RGBA", (8, 8), (200, 100, 50, 255)).save(asset_dir / ref)
        pages.append({
            "index": i,
            "ref_image": ref,
            "config": {
                "prompt": f"page {i}",
                "has_screenshot": i != 0,
                "has_model": False,
                "screenshot": "",
                "slogan": "",
            },
        })
    draft["pages"] = pages
    draft_store.save_draft(draft["id"], draft, draft["version"])
    return draft_store.load_draft(draft["id"])


def test_generate_all_maps_multiple_screenshots_to_pages_that_need_them(ctx):
    """全套上传 2 张截图 → 按 has_screenshot 页顺序落到 screenshot_p1 / screenshot_p2。"""
    draft = _draft_with_pages()
    res = ctx.post(
        f"/api/designer/drafts/{draft['id']}/generate",
        data={
            "screenshots[]": [
                (io.BytesIO(_png_bytes((11, 22, 33))), "a.png"),
                (io.BytesIO(_png_bytes((44, 55, 66))), "b.png"),
            ],
        },
    )
    assert res.status_code == 200, res.get_json()
    saved = draft_store.load_draft(draft["id"])
    assert saved["pages"][0]["config"]["screenshot"] == ""
    assert saved["pages"][1]["config"]["screenshot"] == "screenshot_p1.png"
    assert saved["pages"][2]["config"]["screenshot"] == "screenshot_p2.png"
    asset_dir = draft_store.assets_dir(draft["id"])
    assert Image.open(asset_dir / "screenshot_p1.png").getpixel((0, 0))[:3] == (11, 22, 33)
    assert Image.open(asset_dir / "screenshot_p2.png").getpixel((0, 0))[:3] == (44, 55, 66)


def test_generate_all_hides_a_page_and_gives_its_screenshot_slot_to_the_next(ctx):
    """藏起 P2 后，第 2 张截图写到 P3，P2 自己的截图不动。"""
    draft = _draft_with_pages()
    draft["pages"][0]["config"]["has_screenshot"] = True
    draft["pages"][1]["hidden"] = True
    draft_store.save_draft(draft["id"], draft, draft["version"])

    res = ctx.post(
        f"/api/designer/drafts/{draft['id']}/generate",
        data={
            "screenshots[]": [
                (io.BytesIO(_png_bytes((11, 22, 33))), "a.png"),
                (io.BytesIO(_png_bytes((44, 55, 66))), "b.png"),
            ],
        },
    )
    assert res.status_code == 200, res.get_json()
    saved = draft_store.load_draft(draft["id"])
    assert saved["pages"][0]["config"]["screenshot"] == "screenshot_p0.png"
    assert saved["pages"][1]["config"]["screenshot"] == ""
    assert saved["pages"][1]["hidden"] is True
    assert saved["pages"][2]["config"]["screenshot"] == "screenshot_p2.png"
    task = task_store.load_task(res.get_json()["task_id"])
    assert task["page_indices"] == [0, 2]


def test_hide_page_keeps_the_rest_and_refuses_the_last_visible_page(ctx):
    draft = _draft_with_pages()
    res = ctx.put(
        f"/api/designer/drafts/{draft['id']}/pages/1/hidden",
        json={"hidden": True},
    )
    assert res.status_code == 200, res.get_json()
    saved = draft_store.load_draft(draft["id"])
    assert saved["pages"][1]["hidden"] is True
    assert saved["pages"][1]["config"]["prompt"] == "page 1"

    res = ctx.put(
        f"/api/designer/drafts/{draft['id']}/pages/0/hidden",
        json={"hidden": True},
    )
    assert res.status_code == 200, res.get_json()
    res = ctx.put(
        f"/api/designer/drafts/{draft['id']}/pages/2/hidden",
        json={"hidden": True},
    )
    assert res.status_code == 400
    again = draft_store.load_draft(draft["id"])
    assert again["pages"][2].get("hidden") is not True


def test_quality_gate_flag_is_only_kept_for_single_page(ctx):
    draft = _draft_with_pages()
    on = ctx.post(
        f"/api/designer/drafts/{draft['id']}/generate",
        data={"page_index": "0", "quality_gate": "1"},
    )
    assert on.status_code == 200, on.get_json()
    assert task_store.load_task(on.get_json()["task_id"])["quality_gate"] is True

    off = ctx.post(
        f"/api/designer/drafts/{draft['id']}/generate",
        data={"page_index": "0"},
    )
    assert task_store.load_task(off.get_json()["task_id"])["quality_gate"] is False

    whole = ctx.post(
        f"/api/designer/drafts/{draft['id']}/generate",
        data={"quality_gate": "1"},
    )
    assert task_store.load_task(whole.get_json()["task_id"])["quality_gate"] is False


def test_generate_all_does_not_400_when_one_page_is_missing_screenshot(ctx):
    """全套里只有部分页有截图时仍创建任务，缺截图的页交给 worker 记错误，不整单 400。"""
    draft = _draft_with_pages()
    asset_dir = draft_store.assets_dir(draft["id"])
    Image.new("RGBA", (8, 8), (1, 2, 3, 255)).save(asset_dir / "screenshot_p1.png")
    draft["pages"][1]["config"]["screenshot"] = "screenshot_p1.png"
    draft_store.save_draft(draft["id"], draft, draft["version"])

    res = ctx.post(f"/api/designer/drafts/{draft['id']}/generate")
    assert res.status_code == 200, res.get_json()
    body = res.get_json()
    assert body["ok"] is True
    task = task_store.load_task(body["task_id"])
    assert task["scope"] == "all"
    assert task["page_indices"] == [0, 1, 2]


def test_generate_single_still_400_when_that_page_missing_screenshot(ctx):
    """单页生成仍在缺截图时 400，避免默默提交一个必失败的任务。"""
    draft = _draft_with_pages()
    res = ctx.post(
        f"/api/designer/drafts/{draft['id']}/generate",
        data={"page_index": "1"},
    )
    assert res.status_code == 400
    assert "缺少截图" in (res.get_json() or {}).get("error", "")


def test_generate_uses_persisted_product_doc_not_form_data(ctx, monkeypatch):
    """product_doc 改为常驻面板独立编辑保存（见 api_update_product_doc）；
    /generate 只读草稿上已持久化的值，不再从表单读取/覆盖。"""
    draft = _draft_with_pages()
    draft["product_doc"] = "草稿上已保存的主题信息"
    draft_store.save_draft(draft["id"], draft, draft["version"])

    def _must_not_call(_url):
        raise AssertionError("/generate 不应再读取飞书链接表单字段")

    monkeypatch.setattr(designer_module, "read_product_doc_text", _must_not_call)

    res = ctx.post(
        f"/api/designer/drafts/{draft['id']}/generate",
        # 即便表单里塞了这两个字段，也应被忽略——不再是 /generate 的输入契约。
        data={"product_doc": "表单里的旧字段（应被忽略）", "product_doc_url": "https://feishu.cn/x"},
    )
    assert res.status_code == 200, res.get_json()

    task = task_store.load_task(res.get_json()["task_id"])
    assert task["product_doc"] == "草稿上已保存的主题信息"

    # 草稿本身的 product_doc 也不应被表单值覆盖。
    saved = draft_store.load_draft(draft["id"])
    assert saved["product_doc"] == "草稿上已保存的主题信息"


def test_screenshot_pool_skips_hidden_pages(tmp_path):
    from core.designer.task_worker import _load_screenshot_pool

    Image.new("RGBA", (2, 2), (1, 0, 0, 255)).save(tmp_path / "a.png")
    Image.new("RGBA", (2, 2), (0, 2, 0, 255)).save(tmp_path / "b.png")
    pages = [
        {"index": 0, "config": {"screenshot": "a.png"}},
        {"index": 1, "hidden": True, "config": {"screenshot": "b.png"}},
        {"index": 2, "config": {"screenshot": "a.png"}},
    ]
    shots = _load_screenshot_pool(pages, tmp_path, None)
    assert len(shots) == 2
    assert shots[0].getpixel((0, 0))[:3] == (1, 0, 0)
    assert shots[1].getpixel((0, 0))[:3] == (1, 0, 0)
