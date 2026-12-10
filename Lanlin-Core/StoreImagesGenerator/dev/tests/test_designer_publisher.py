"""发布：草稿 -> engine="designer_ai" 模板 JSON + references/<id>/evidence 资产。

preview_images 必须指向真实存在的文件，否则发布出的模板不会出现在主工具模板列表里
（collage_adapter.list_templates() 要求 require_toolflow_template() 通过）。
"""
from __future__ import annotations

import json

from PIL import Image

import config
from core.designer import draft_store, publisher


def _isolate(tmp_path, monkeypatch):
    drafts_root = tmp_path / "designer_drafts"
    monkeypatch.setattr(draft_store, "_DRAFTS_ROOT", drafts_root)
    # publish_draft() 内部用 config.BASE_DIR 计算返回的相对 path，一并隔离，
    # 否则 tmp_path 不在真实 BASE_DIR 下会导致 relative_to() 抛错。
    monkeypatch.setattr(config, "BASE_DIR", tmp_path)
    demo_root = tmp_path / "demo" / "collage_poster"
    templates_dir = demo_root / "templates"
    monkeypatch.setattr(publisher, "_TEMPLATES_DIR", templates_dir)
    monkeypatch.setattr(publisher, "_DEMO_ROOT", demo_root)
    monkeypatch.setattr(
        "core.designer.prompt_audit.audit_pages",
        lambda _pages: {"issues": [], "skipped": False},
    )
    return templates_dir, demo_root


def _draft_with_pages(n=2, page_overrides=None):
    """page_overrides：{page_index: {config 覆盖字段}}，供 text_source/style_source 场景测试用。"""
    draft = draft_store.create_draft("发布测试")
    asset_dir = draft_store.assets_dir(draft["id"])
    pages = []
    for i in range(n):
        ref_name = f"ref_p{i}.png"
        Image.new("RGBA", (16, 16), (10 * i, 20, 30, 255)).save(asset_dir / ref_name)
        cfg = {
            "prompt": f"page {i} skeleton",
            "has_model": i == 0,
            "has_screenshot": True,
            "bg_prompt": f"bg {i}",
            "title_mode": "separate",
            "title_style": "random",
            "title_x": 1,
            "title_y": 2,
        }
        cfg.update((page_overrides or {}).get(i, {}))
        pages.append({"index": i, "ref_image": ref_name, "config": cfg})
    draft["pages"] = pages
    draft_store.save_draft(draft["id"], draft, draft["version"])
    return draft_store.load_draft(draft["id"])


def test_publish_skips_hidden_page_and_keeps_original_indexes(tmp_path, monkeypatch):
    templates_dir, _demo_root = _isolate(tmp_path, monkeypatch)
    draft = _draft_with_pages(3)
    draft["pages"][1]["hidden"] = True
    draft_store.save_draft(draft["id"], draft, draft["version"])

    result = publisher.publish_draft(draft["id"], "hide-middle", "藏起中间页")

    assert result["ok"] is True
    data = json.loads((templates_dir / "hide-middle.json").read_text(encoding="utf-8"))
    assert data["tiles"] == 2
    assert [page["index"] for page in data["pages"]] == [0, 2]
    assert [item["label"] for item in data["preview_images"]] == ["效果图 1", "效果图 2"]


def test_publish_draft_writes_designer_ai_template_with_preview_images(tmp_path, monkeypatch):
    templates_dir, demo_root = _isolate(tmp_path, monkeypatch)
    draft = _draft_with_pages(2)

    result = publisher.publish_draft(draft["id"], "my-template", "我的模板")

    assert result["ok"] is True
    data = json.loads((templates_dir / "my-template.json").read_text(encoding="utf-8"))

    assert data["engine"] == "designer_ai"
    assert data["toolflow_enabled"] is True
    assert data["tiles"] == 2
    assert "bg_mode" not in json.dumps(data)

    assert len(data["preview_images"]) == 2
    for entry in data["preview_images"]:
        path = demo_root / entry["path"]
        assert path.is_file()
        assert entry["path"].startswith("references/my-template/")

    assert len(data["pages"]) == 2
    for i, page in enumerate(data["pages"]):
        assert page["index"] == i
        assert page["prompt"] == f"page {i} skeleton"
        assert page["bg_prompt"] == f"bg {i}"
        assert page["lock_layout"] is False
        assert page["ref_image"].startswith("references/my-template/")
        assert (demo_root / page["ref_image"]).is_file()
    assert data["pages"][0]["has_person"] is True
    assert data["pages"][0]["model_gender"] == "female"
    assert data["pages"][1]["has_person"] is False
    # 默认 slogan_mode="manual" / title_style_source="library" 时，
    # 发布出的 title.text_source / title.style_source 也应是各自默认值。
    for page in data["pages"]:
        assert page["title"]["text_source"] == "manual"
        assert page["title"]["style_source"] == "library"


def test_publish_draft_writes_prompt_objects_as_text(tmp_path, monkeypatch):
    """发布进模板 JSON 的是正文。草稿磁盘上的对象不被这次发布改写。"""
    templates_dir, _demo = _isolate(tmp_path, monkeypatch)
    nested = {"prompt": "正文", "size": "1290x2796", "negative_prompt": "no logo"}
    bg = {"prompt": "背景正文", "background": "pink"}
    decor = {"prompt": "装饰正文", "size": "1x1"}
    draft = _draft_with_pages(1, page_overrides={
        0: {"prompt": nested, "bg_prompt": bg, "decor_prompt": decor},
    })

    publisher.publish_draft(draft["id"], "object-prompts", "对象文案")

    data = json.loads((templates_dir / "object-prompts.json").read_text(encoding="utf-8"))
    page = data["pages"][0]
    assert page["prompt"] == "正文"
    assert page["bg_prompt"] == "背景正文"
    assert page["decor_prompt"] == "装饰正文"
    disk = draft_store.load_draft(draft["id"])["pages"][0]["config"]
    assert disk["prompt"] == nested
    assert disk["bg_prompt"] == bg
    assert disk["decor_prompt"] == decor


def test_publish_draft_carries_ai_prompt(tmp_path, monkeypatch):
    templates_dir, _ = _isolate(tmp_path, monkeypatch)
    draft = _draft_with_pages(1, page_overrides={
        0: {"ai_prompt": {"prompt": "Keep the title area. Change the brand colors.", "size": "1290x2796"}},
    })

    publisher.publish_draft(draft["id"], "ai-prompt-template", "整图说明")
    data = json.loads((templates_dir / "ai-prompt-template.json").read_text(encoding="utf-8"))

    assert data["pages"][0]["ai_prompt"] == "Keep the title area. Change the brand colors."


def test_publish_draft_carries_lock_layout(tmp_path, monkeypatch):
    templates_dir, _ = _isolate(tmp_path, monkeypatch)
    draft = _draft_with_pages(1, page_overrides={0: {"lock_layout": True}})

    publisher.publish_draft(draft["id"], "locked-template", "锁定前景")
    data = json.loads((templates_dir / "locked-template.json").read_text(encoding="utf-8"))

    assert data["pages"][0]["lock_layout"] is True


def test_publish_ai_slogan_mode_overrides_filled_main_title(tmp_path, monkeypatch):
    """选了 AI 生成时，已填的主副标题不发布成手填文案。"""
    templates_dir, _ = _isolate(tmp_path, monkeypatch)
    draft = _draft_with_pages(1, page_overrides={
        0: {"slogan_mode": "ai", "main_title": "Keep", "subtitle": "Me"},
    })

    publisher.publish_draft(draft["id"], "ai-over-copy", "AI 优先")
    data = json.loads((templates_dir / "ai-over-copy.json").read_text(encoding="utf-8"))
    title = data["pages"][0]["title"]

    assert title["text_source"] == "ai"
    assert title["main_title"] == ""
    assert title["subtitle"] == ""


def test_publish_draft_carries_ai_slogan_and_mimic_style_source_into_title_config(tmp_path, monkeypatch):
    """slogan_mode="ai" / title_style_source="ai_mimic_reference" 要原样发布进 title 子配置。"""
    templates_dir, _ = _isolate(tmp_path, monkeypatch)
    draft = _draft_with_pages(1, page_overrides={
        0: {"slogan_mode": "ai", "title_style_source": "ai_mimic_reference"},
    })

    publisher.publish_draft(draft["id"], "ai-title-template", "AI 标题模板")
    data = json.loads((templates_dir / "ai-title-template.json").read_text(encoding="utf-8"))

    assert data["pages"][0]["title"]["text_source"] == "ai"
    assert data["pages"][0]["title"]["style_source"] == "ai_mimic_reference"


def test_publish_draft_carries_outer_model_gender(tmp_path, monkeypatch):
    templates_dir, _ = _isolate(tmp_path, monkeypatch)
    draft = _draft_with_pages(1, page_overrides={0: {"model_gender": "male"}})

    publisher.publish_draft(draft["id"], "male-model-template", "男模特")
    data = json.loads((templates_dir / "male-model-template.json").read_text(encoding="utf-8"))

    assert data["pages"][0]["model_gender"] == "male"


def test_publish_draft_carries_layout_decorate_fields(tmp_path, monkeypatch):
    templates_dir, _ = _isolate(tmp_path, monkeypatch)
    draft = _draft_with_pages(1, page_overrides={
        0: {
            "render_mode": "layout_decorate",
            "layout_id": "centered_top",
            "frame_style_id": "white",
        },
    })

    publisher.publish_draft(draft["id"], "layout-template", "布局贴图")
    data = json.loads((templates_dir / "layout-template.json").read_text(encoding="utf-8"))
    page = data["pages"][0]

    assert page["render_mode"] == "layout_decorate"
    assert page["layout_id"] == "centered_top"
    assert page["frame_style_id"] == "white"


def test_publish_draft_defaults_missing_render_mode_to_ai_edit(tmp_path, monkeypatch):
    templates_dir, _ = _isolate(tmp_path, monkeypatch)
    draft = _draft_with_pages(1)

    publisher.publish_draft(draft["id"], "plain-template", "整图")
    page = json.loads((templates_dir / "plain-template.json").read_text(encoding="utf-8"))["pages"][0]

    assert page["render_mode"] == "ai_edit"
    assert page["layout_id"] == ""
    assert page["frame_style_id"] == "auto"


def test_publish_draft_rejects_duplicate_template_id(tmp_path, monkeypatch):
    templates_dir, _ = _isolate(tmp_path, monkeypatch)
    draft = _draft_with_pages(1)
    publisher.publish_draft(draft["id"], "dup-template", "标签")

    draft2 = _draft_with_pages(1)
    result = publisher.publish_draft(draft2["id"], "dup-template", "标签2")

    assert result.get("error") == "duplicate"


def test_publish_draft_overwrite_updates_own_template_and_clears_stale_pages(tmp_path, monkeypatch):
    """更新已发布模板：同 ID 原地覆盖，页数减少时旧参考图不残留。"""
    templates_dir, demo_root = _isolate(tmp_path, monkeypatch)
    draft = _draft_with_pages(3)
    publisher.publish_draft(draft["id"], "upd-template", "旧名称")
    evidence = demo_root / "references" / "upd-template" / "evidence"
    assert (evidence / "page_2.png").is_file()

    draft = draft_store.load_draft(draft["id"])
    draft["pages"] = draft["pages"][:2]
    draft["pages"][0]["config"]["prompt"] = "更新后的骨架"
    draft_store.save_draft(draft["id"], draft, draft["version"])

    result = publisher.publish_draft(draft["id"], "upd-template", "新名称", overwrite=True)

    assert result["ok"] is True
    assert result["updated"] is True
    data = json.loads((templates_dir / "upd-template.json").read_text(encoding="utf-8"))
    assert data["label"] == "新名称"
    assert data["tiles"] == 2
    assert data["pages"][0]["prompt"] == "更新后的骨架"
    assert len(data["preview_images"]) == 2
    assert not (evidence / "page_2.png").exists()
    assert not list(templates_dir.glob(".*.tmp"))


def test_publish_draft_overwrite_rejects_template_owned_by_other_draft(tmp_path, monkeypatch):
    templates_dir, _ = _isolate(tmp_path, monkeypatch)
    owner = _draft_with_pages(1)
    publisher.publish_draft(owner["id"], "owned-template", "原模板")
    before = (templates_dir / "owned-template.json").read_text(encoding="utf-8")

    other = _draft_with_pages(1)
    result = publisher.publish_draft(other["id"], "owned-template", "想盖掉", overwrite=True)

    assert result.get("error") == "not_owner"
    assert (templates_dir / "owned-template.json").read_text(encoding="utf-8") == before


def test_publish_draft_without_overwrite_still_rejects_own_template(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    draft = _draft_with_pages(1)
    publisher.publish_draft(draft["id"], "again-template", "标签")

    result = publisher.publish_draft(draft["id"], "again-template", "标签")

    assert result.get("error") == "duplicate"


def test_publish_draft_writes_model_slots_and_title_placements(tmp_path, monkeypatch):
    """发布写入多条模特和多处标题，并保留旧的单人、单点字段。不改草稿。"""
    templates_dir, _demo = _isolate(tmp_path, monkeypatch)
    models = [{"gender": "female"}, {"gender": "male"}]
    placements = [
        {"x": 10, "y": 20, "scale": 0.5},
        {"x": 30, "y": 40, "scale": 1},
    ]
    draft = _draft_with_pages(1, page_overrides={
        0: {
            "models": models,
            "main_title": "Track",
            "subtitle": "Daily",
            "title_placements": placements,
        },
    })

    publisher.publish_draft(draft["id"], "multi-slots", "多模特多标题")
    page = json.loads((templates_dir / "multi-slots.json").read_text(encoding="utf-8"))["pages"][0]

    assert page.get("models") == models
    assert page["has_person"] is True
    assert page["model_gender"] == "female"
    title = page["title"]
    assert title.get("placements") == placements
    assert title["x"] == 10
    assert title["y"] == 20
    assert title["text_source"] == "manual"
    assert title["titles"][0]["text"] == "Track\nDaily"
    assert title["titles"][1]["text"] == "Track\nDaily"
    assert title.get("main_title") == "Track\nDaily"
    assert title.get("subtitle") == ""
    # 发布不能就地镜像草稿，否则旧的空手填页会被改成 AI。
    disk = draft_store.load_draft(draft["id"])["pages"][0]["config"]
    assert disk["title_x"] == 1
    assert "slogan" not in disk


def test_publish_draft_writes_screenshot_count(tmp_path, monkeypatch):
    templates_dir, _demo = _isolate(tmp_path, monkeypatch)
    draft = _draft_with_pages(2, page_overrides={0: {"screenshot_count": 2}})

    publisher.publish_draft(draft["id"], "shot-count", "张数")

    data = json.loads((templates_dir / "shot-count.json").read_text(encoding="utf-8"))
    assert data["pages"][0]["screenshot_count"] == 2
    assert data["pages"][1]["screenshot_count"] == 1



def test_publish_draft_does_not_write_template_when_prompt_is_locked(tmp_path, monkeypatch):
    """写死的主题还在 Prompt 里时，不落盘。确认放行前模板文件不能出现。"""
    templates_dir, _demo = _isolate(tmp_path, monkeypatch)
    draft = _draft_with_pages(1)
    monkeypatch.setattr(
        "core.designer.prompt_audit.audit_pages",
        lambda _pages: {
            "issues": [{
                "page_index": 0,
                "field": "ai_prompt",
                "label": "整图 Prompt",
                "quote": "coffee shop",
                "kind": "theme",
                "reason": "背景被写成咖啡店",
            }],
            "skipped": False,
        },
    )

    result = publisher.publish_draft(draft["id"], "locked-theme", "写死主题")

    assert result["error"] == "prompt_locked"
    assert result["issues"][0]["quote"] == "coffee shop"
    assert not (templates_dir / "locked-theme.json").exists()


def test_publish_draft_acknowledge_skips_the_prompt_check(tmp_path, monkeypatch):
    """设计师确认仍要发布后，不再调用检查，模板照常落盘。"""
    templates_dir, _demo = _isolate(tmp_path, monkeypatch)
    draft = _draft_with_pages(1)

    def boom(_pages):
        raise AssertionError("仍要发布时不应再检查")

    monkeypatch.setattr("core.designer.prompt_audit.audit_pages", boom)

    result = publisher.publish_draft(
        draft["id"], "force-theme", "仍要发布", acknowledge=True,
    )

    assert result["ok"] is True
    assert result["prompt_check"] == "acknowledged"
    assert (templates_dir / "force-theme.json").is_file()


def test_publish_draft_writes_template_when_prompt_check_cannot_run(tmp_path, monkeypatch):
    """模型检查失败时不拦住发布，并在结果里标明这次没查成。"""
    templates_dir, _demo = _isolate(tmp_path, monkeypatch)
    draft = _draft_with_pages(1)
    monkeypatch.setattr(
        "core.designer.prompt_audit.audit_pages",
        lambda _pages: {"issues": [], "skipped": True},
    )

    result = publisher.publish_draft(draft["id"], "unchecked", "没查成")

    assert result["ok"] is True
    assert result["prompt_check"] == "skipped"
    assert (templates_dir / "unchecked.json").is_file()


def test_published_info_reflects_template_file(tmp_path, monkeypatch):
    templates_dir, _ = _isolate(tmp_path, monkeypatch)
    draft = _draft_with_pages(1)
    assert publisher.published_info(draft) == {"published_exists": False, "published_label": ""}

    publisher.publish_draft(draft["id"], "info-template", "信息模板")
    draft = draft_store.load_draft(draft["id"])
    assert publisher.published_info(draft) == {
        "published_exists": True, "published_label": "信息模板",
    }

    (templates_dir / "info-template.json").unlink()
    assert publisher.published_info(draft)["published_exists"] is False


def test_publish_spread_copies_merged_reference_and_blocks_stale(tmp_path, monkeypatch):
    templates_dir, demo_root = _isolate(tmp_path, monkeypatch)
    draft = _draft_with_pages(2)
    from core.designer import spread
    spread.assign_groups(draft["pages"], [[0, 1]])
    asset_dir = draft_store.assets_dir(draft["id"])
    Image.new("RGBA", (8, 8), (4, 5, 6, 255)).save(asset_dir / draft["pages"][0]["spread"]["ref"])
    draft_store.save_draft(draft["id"], draft, draft["version"])

    blocked = publisher.publish_draft(draft["id"], "spread-template", "连页")
    assert blocked["error"] == "analysis_stale"

    for page in draft["pages"]:
        page["analysis"] = {"ai_prompt": "panel"}
        page["analysis_for"] = page["spread"]["id"]
    draft_store.save_draft(draft["id"], draft, draft_store.load_draft(draft["id"])["version"])
    result = publisher.publish_draft(draft["id"], "spread-template", "连页", acknowledge_stale=True)
    assert result["ok"] is True
    data = json.loads((templates_dir / "spread-template.json").read_text(encoding="utf-8"))
    assert data["pages"][0]["spread"]["count"] == 2
    assert data["pages"][0]["spread"]["ref"] == data["pages"][1]["spread"]["ref"]
    assert (demo_root / data["pages"][0]["spread"]["ref"]).is_file()
