"""设计台逐页分析 API：全部页分析成功后草稿必须升为 analyzed，前端才能进配置页。"""
from __future__ import annotations

import json

import pytest
from flask import Flask
from PIL import Image

from core.designer import draft_store, task_store
from web.designer import bp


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


def _draft_split_pages(page_count=2, analysis=None):
    draft = draft_store.create_draft("分析跳转")
    asset_dir = draft_store.assets_dir(draft["id"])
    pages = []
    for i in range(page_count):
        ref = f"ref_p{i}.png"
        Image.new("RGBA", (8, 8), (200, 100, 50, 255)).save(asset_dir / ref)
        page = {
            "index": i,
            "ref_image": ref,
            "analysis": None if analysis is None else dict(analysis),
            "config": {"prompt": "", "has_screenshot": True, "has_model": False},
        }
        pages.append(page)
    draft["pages"] = pages
    draft["status"] = "split"
    draft_store.save_draft(draft["id"], draft, draft["version"])
    return draft_store.load_draft(draft["id"])


def test_get_draft_promotes_split_to_analyzed_when_every_page_has_analysis(ctx):
    """分析成功后 status 仍停在 split 时，拉草稿应升为 analyzed，配置页才进得去。"""
    draft = _draft_split_pages(analysis={"initial_prompt": "layout"})
    assert draft["status"] == "split"

    res = ctx.get(f"/api/designer/drafts/{draft['id']}")
    assert res.status_code == 200
    body = res.get_json()
    assert body["status"] == "analyzed"
    assert draft_store.load_draft(draft["id"])["status"] == "analyzed"


def test_get_draft_keeps_split_when_a_page_still_has_analysis_error(ctx):
    draft = _draft_split_pages(analysis={"initial_prompt": "ok"})
    draft["pages"][1]["analysis"] = {"error": "模型失败"}
    draft_store.save_draft(draft["id"], draft, draft["version"])

    res = ctx.get(f"/api/designer/drafts/{draft['id']}")
    assert res.status_code == 200
    assert res.get_json()["status"] == "split"
    assert draft_store.load_draft(draft["id"])["status"] == "split"


def test_get_draft_does_not_promote_empty_analysis(ctx):
    """空 {} 不是成功分析，status 必须继续停在 split。"""
    draft = _draft_split_pages(analysis={})
    res = ctx.get(f"/api/designer/drafts/{draft['id']}")
    assert res.status_code == 200
    assert res.get_json()["status"] == "split"
    assert draft_store.load_draft(draft["id"])["status"] == "split"


def test_get_draft_demotes_analyzed_when_analysis_is_empty(ctx):
    """曾经误把空分析标成 analyzed 的草稿，拉详情时应退回 split。"""
    draft = _draft_split_pages(analysis={})
    draft["status"] = "analyzed"
    draft_store.save_draft(draft["id"], draft, draft["version"])

    res = ctx.get(f"/api/designer/drafts/{draft['id']}")
    assert res.status_code == 200
    assert res.get_json()["status"] == "split"
    assert draft_store.load_draft(draft["id"])["status"] == "split"


def test_analyze_page_rejects_empty_analysis(ctx, monkeypatch):
    """模型返回空对象时，该页必须失败，不能写成成功分析。"""
    draft = _draft_split_pages(page_count=1)
    monkeypatch.setattr("web.designer.analyzer.analyze_reference_image", lambda _img: {})

    res = ctx.post(f"/api/designer/drafts/{draft['id']}/analyze/0")
    assert res.status_code == 500
    body = res.get_json()
    assert body["status"] == "error"
    saved = draft_store.load_draft(draft["id"])
    assert not saved["pages"][0].get("analysis")
    assert saved["status"] == "split"


def test_analyze_page_stores_nested_prompt_object_as_text(ctx, monkeypatch):
    """initial_prompt 是 {prompt, size} 时，草稿里只存 prompt 正文。缺的键不覆盖旧值。"""
    draft = _draft_split_pages(page_count=1)
    draft["pages"][0]["config"]["prompt"] = "旧文案"
    draft["pages"][0]["config"]["decor_prompt"] = "保留装饰"
    draft_store.save_draft(draft["id"], draft, draft["version"])
    monkeypatch.setattr(
        "web.designer.analyzer.analyze_reference_image",
        lambda _img: {
            "initial_prompt": {
                "prompt": "正文",
                "size": "1290x2796",
                "negative_prompt": "no logo",
            },
            "bg_prompt": {"prompt": "粉色色块", "background": "studio"},
        },
    )

    res = ctx.post(f"/api/designer/drafts/{draft['id']}/analyze/0")

    assert res.status_code == 200
    cfg = draft_store.load_draft(draft["id"])["pages"][0]["config"]
    assert cfg["prompt"] == "正文"
    assert cfg["bg_prompt"] == "粉色色块"
    assert cfg["decor_prompt"] == "保留装饰"


def test_analyze_page_stores_ai_prompt(ctx, monkeypatch):
    """分析返回的整图 Prompt 写入页面配置。"""
    draft = _draft_split_pages(page_count=1)
    draft["pages"][0]["config"]["ai_prompt"] = "旧的整图说明"
    draft_store.save_draft(draft["id"], draft, draft["version"])
    monkeypatch.setattr(
        "web.designer.analyzer.analyze_reference_image",
        lambda _img: {"ai_prompt": "Keep the phone. Change the background theme."},
    )

    res = ctx.post(f"/api/designer/drafts/{draft['id']}/analyze/0")

    assert res.status_code == 200
    cfg = draft_store.load_draft(draft["id"])["pages"][0]["config"]
    assert cfg["ai_prompt"] == "Keep the phone. Change the background theme."


def test_analyze_page_reads_uppercase_prompt_keys(ctx, monkeypatch):
    """INITIAL_PROMPT / BG_PROMPT / DECOR_PROMPT 与小写键一样写入配置。"""
    draft = _draft_split_pages(page_count=1)
    draft["pages"][0]["config"]["prompt"] = "旧文案"
    draft_store.save_draft(draft["id"], draft, draft["version"])
    monkeypatch.setattr(
        "web.designer.analyzer.analyze_reference_image",
        lambda _img: {
            "INITIAL_PROMPT": {"prompt": "正文", "size": "1290x2796"},
            "BG_PROMPT": "背景正文",
            "DECOR_PROMPT": {"prompt": "装饰正文", "size": "1x1"},
        },
    )

    res = ctx.post(f"/api/designer/drafts/{draft['id']}/analyze/0")

    assert res.status_code == 200
    cfg = draft_store.load_draft(draft["id"])["pages"][0]["config"]
    assert cfg["prompt"] == "正文"
    assert cfg["bg_prompt"] == "背景正文"
    assert cfg["decor_prompt"] == "装饰正文"


def test_get_draft_returns_prompt_text_without_rewriting_disk(ctx):
    """打开草稿时返回给前端的是正文，磁盘上的对象保持原样。"""
    draft = _draft_split_pages(page_count=1, analysis={"initial_prompt": "layout"})
    nested = {"prompt": "Create a premium portrait", "size": "1290x2796"}
    bg = {"prompt": "soft pink", "background": "ignore"}
    decor = {"prompt": "ribbon", "size": "1x1"}
    draft["status"] = "analyzed"
    draft["pages"][0]["config"]["prompt"] = nested
    draft["pages"][0]["config"]["bg_prompt"] = bg
    draft["pages"][0]["config"]["decor_prompt"] = decor
    draft_store.save_draft(draft["id"], draft, draft["version"])

    res = ctx.get(f"/api/designer/drafts/{draft['id']}")

    assert res.status_code == 200
    cfg = res.get_json()["pages"][0]["config"]
    assert cfg["prompt"] == "Create a premium portrait"
    assert cfg["bg_prompt"] == "soft pink"
    assert cfg["decor_prompt"] == "ribbon"
    disk = draft_store.load_draft(draft["id"])["pages"][0]["config"]
    assert disk["prompt"] == nested
    assert disk["bg_prompt"] == bg
    assert disk["decor_prompt"] == decor


def test_analyze_page_writes_female_model_and_returns_version_when_person_and_models_empty(ctx, monkeypatch):
    """有人且没有模特条目时，盘上写一条女模特，响应带回版本和名单。"""
    draft = _draft_split_pages(page_count=1)
    before = draft["version"]
    monkeypatch.setattr(
        "web.designer.analyzer.analyze_reference_image",
        lambda _img: {
            "initial_prompt": "portrait",
            "analysis": {"person_present": True, "phone_position": "center"},
        },
    )

    res = ctx.post(f"/api/designer/drafts/{draft['id']}/analyze/0")

    assert res.status_code == 200
    body = res.get_json()
    saved = draft_store.load_draft(draft["id"])
    cfg = saved["pages"][0]["config"]
    assert cfg["models"] == [{"gender": "female"}]
    assert cfg["has_model"] is True
    assert cfg["model_gender"] == "female"
    assert body["models"] == [{"gender": "female"}]
    assert body["version"] == saved["version"] == before + 1


def test_analyze_page_empty_models_list_still_becomes_one_female(ctx, monkeypatch):
    """models 键在但为空时，有人仍写成一条女模特，不回退旧的男模特标记。"""
    draft = _draft_split_pages(page_count=1)
    draft["pages"][0]["config"]["models"] = []
    draft["pages"][0]["config"]["has_model"] = True
    draft["pages"][0]["config"]["model_gender"] = "male"
    draft_store.save_draft(draft["id"], draft, draft["version"])
    monkeypatch.setattr(
        "web.designer.analyzer.analyze_reference_image",
        lambda _img: {"analysis": {"person_present": True}},
    )

    res = ctx.post(f"/api/designer/drafts/{draft['id']}/analyze/0")

    assert res.status_code == 200
    cfg = draft_store.load_draft(draft["id"])["pages"][0]["config"]
    assert cfg["models"] == [{"gender": "female"}]
    assert cfg["has_model"] is True
    assert cfg["model_gender"] == "female"
    assert res.get_json()["models"] == [{"gender": "female"}]


def test_analyze_page_keeps_existing_model_entries(ctx, monkeypatch):
    """已有模特条目时不改性别和条数，只镜像 has_model / model_gender。"""
    draft = _draft_split_pages(page_count=1)
    draft["pages"][0]["config"]["models"] = [
        {"gender": "male"},
        {"gender": "female"},
    ]
    draft["pages"][0]["config"]["has_model"] = False
    draft["pages"][0]["config"]["model_gender"] = "female"
    draft_store.save_draft(draft["id"], draft, draft["version"])
    monkeypatch.setattr(
        "web.designer.analyzer.analyze_reference_image",
        lambda _img: {"analysis": {"person_present": True}},
    )

    res = ctx.post(f"/api/designer/drafts/{draft['id']}/analyze/0")

    assert res.status_code == 200
    cfg = draft_store.load_draft(draft["id"])["pages"][0]["config"]
    assert cfg["models"] == [{"gender": "male"}, {"gender": "female"}]
    assert cfg["has_model"] is True
    assert cfg["model_gender"] == "male"
    assert res.get_json()["models"] == cfg["models"]


def test_analyze_page_keeps_legacy_male_when_models_key_absent(ctx, monkeypatch):
    """没有 models 键但旧字段已是男模特时，有人只把这一条写进 models。"""
    draft = _draft_split_pages(page_count=1)
    draft["pages"][0]["config"]["has_model"] = True
    draft["pages"][0]["config"]["model_gender"] = "male"
    draft_store.save_draft(draft["id"], draft, draft["version"])
    monkeypatch.setattr(
        "web.designer.analyzer.analyze_reference_image",
        lambda _img: {"analysis": {"person_present": True}},
    )

    res = ctx.post(f"/api/designer/drafts/{draft['id']}/analyze/0")

    assert res.status_code == 200
    cfg = draft_store.load_draft(draft["id"])["pages"][0]["config"]
    assert cfg["models"] == [{"gender": "male"}]
    assert cfg["has_model"] is True
    assert cfg["model_gender"] == "male"


def test_analyze_page_clears_models_when_no_person(ctx, monkeypatch):
    """没人时写成空数组，并镜像 has_model 为假、model_gender 为 female。"""
    draft = _draft_split_pages(page_count=1)
    draft["pages"][0]["config"]["models"] = [{"gender": "male"}, {"gender": "female"}]
    draft["pages"][0]["config"]["has_model"] = True
    draft["pages"][0]["config"]["model_gender"] = "male"
    draft_store.save_draft(draft["id"], draft, draft["version"])
    monkeypatch.setattr(
        "web.designer.analyzer.analyze_reference_image",
        lambda _img: {"analysis": {"person_present": False, "phone_position": "无"}},
    )

    res = ctx.post(f"/api/designer/drafts/{draft['id']}/analyze/0")

    assert res.status_code == 200
    body = res.get_json()
    cfg = draft_store.load_draft(draft["id"])["pages"][0]["config"]
    assert cfg["models"] == []
    assert cfg["has_model"] is False
    assert cfg["model_gender"] == "female"
    assert body["models"] == []
    assert body["version"] == draft_store.load_draft(draft["id"])["version"]


def test_analyze_last_page_sets_status_analyzed_and_all_done(ctx, monkeypatch):
    draft = _draft_split_pages(page_count=2)
    monkeypatch.setattr(
        "web.designer.analyzer.analyze_reference_image",
        lambda _img: {"initial_prompt": "hello", "bg_prompt": "bg"},
    )

    first = ctx.post(f"/api/designer/drafts/{draft['id']}/analyze/0")
    assert first.status_code == 200
    assert first.get_json()["all_done"] is False
    assert draft_store.load_draft(draft["id"])["status"] == "split"

    last = ctx.post(f"/api/designer/drafts/{draft['id']}/analyze/1")
    assert last.status_code == 200
    body = last.get_json()
    assert body["all_done"] is True
    assert body["draft_status"] == "analyzed"
    assert draft_store.load_draft(draft["id"])["status"] == "analyzed"


def test_update_analysis_config_keeps_output_schema(ctx, tmp_path, monkeypatch):
    """设计台只提交 model 和 system_prompt 时，已有的 output_schema 还在。"""
    path = tmp_path / "example_analysis_prompt.json"
    path.write_text(
        '{"model":"old","system_prompt":"OLD","output_schema":{"initial_prompt":"string"}}',
        encoding="utf-8",
    )
    monkeypatch.setattr("web.designer.analyzer._CONFIG_PATH", path)

    res = ctx.put(
        "/api/designer/analysis-config",
        json={"model": "gpt-5.6-sol", "system_prompt": "NEW"},
    )

    assert res.status_code == 200
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["model"] == "gpt-5.6-sol"
    assert saved["system_prompt"] == "NEW"
    assert saved["output_schema"]["initial_prompt"] == "string"
