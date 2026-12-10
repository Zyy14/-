import pytest


@pytest.fixture
def client(tmp_path, monkeypatch):
    import app as app_module
    import web.logo_prompt_v2 as v2
    from core.logo_prompt_v2.candidates import CandidateBatchService
    from core.logo_prompt_v2.packages import PromptPackageService
    from core.logo_prompt_v2.seeds import PromptSeedCatalog
    from core.logo_prompt_v2.store import PromptDataStore

    store = PromptDataStore(tmp_path / "data")
    monkeypatch.setattr(v2, "store", store)
    monkeypatch.setattr(v2, "seeds", PromptSeedCatalog(store))
    monkeypatch.setattr(v2, "packages", PromptPackageService(store))
    # candidates 是模块加载时用原 store 构造的服务实例，光换 v2.store 这个名字不会跟着
    # 换掉 candidates 内部已经持有的 store 引用，必须单独重新构造并替换。
    monkeypatch.setattr(v2, "candidates", CandidateBatchService(store))
    app_module.app.config.update(TESTING=True)
    return app_module.app.test_client()


def test_dimension_templates_endpoint_excludes_ids_hidden_for_that_theme(client):
    before = client.get("/api/logo-prompts/v2/dimension-templates?theme=word").get_json()
    ids_before = {d["id"] for d in before["recommended"] + before["extra"]}
    assert "style_direction" in ids_before

    hide = client.delete("/api/logo-prompts/v2/dimension-templates/style_direction?theme=word")
    assert hide.status_code == 200

    after = client.get("/api/logo-prompts/v2/dimension-templates?theme=word").get_json()
    ids_after = {d["id"] for d in after["recommended"] + after["extra"]}
    assert "style_direction" not in ids_after


def test_hide_dimension_template_only_affects_the_requested_theme(client):
    # 用户明确要求「仅当前主题隐藏」——同一个模板 ID 在别的主题下必须继续推荐。
    client.delete("/api/logo-prompts/v2/dimension-templates/style_direction?theme=word")

    cartoon = client.get("/api/logo-prompts/v2/dimension-templates?theme=cartoon").get_json()
    ids = {d["id"] for d in cartoon["recommended"] + cartoon["extra"]}
    assert "style_direction" in ids


def test_hide_dimension_template_requires_theme_query_param(client):
    response = client.delete("/api/logo-prompts/v2/dimension-templates/style_direction")
    assert response.status_code == 400


def test_production_compile_reads_only_active_revision(client):
    response = client.post("/api/logo-prompts/v2/compile", json={
        "theme": "word", "inputs": {"app_name": "Momo"}, "selections": {}
    })
    assert response.status_code == 404


def test_designer_page_exposes_the_three_step_wizard(client):
    html = client.get("/logo-prompt-designer").get_data(as_text=True)
    for label in ("上传 &amp; 分析", "编辑维度", "测试 &amp; 发布"):
        assert label in html


def test_promote_with_stale_expected_version_returns_409_not_400(client):
    # 回归测试：promote 路由曾把 save_draft 抛出的 version_conflict 统一映射成
    # 400 invalid_request，与 update_candidate/publish 等其它端点的 409 约定不一致。
    candidate = client.post("/api/logo-prompts/v2/candidates", json={
        "theme": "word",
        "analysis": {"analysis_id": "a1", "dimensions": [
            {"id": "text_form", "name_zh": "文字造型", "prompt_fragment": "rounded lettering", "sources": []},
        ]},
        "seed_ids": [],
    }).get_json()
    batch_id = candidate["batch_id"]

    draft = client.get("/api/logo-prompts/v2/themes/word/draft").get_json()
    first = client.post(f"/api/logo-prompts/v2/candidates/{batch_id}/promote", json={
        "option_ids": [], "expected_version": draft["version"],
    })
    assert first.status_code == 201

    # 用同一个（已经过期的）expected_version 再 promote 一次，模拟并发冲突。
    stale = client.post(f"/api/logo-prompts/v2/candidates/{batch_id}/promote", json={
        "option_ids": [], "expected_version": draft["version"],
    })
    assert stale.status_code == 409
    assert stale.get_json()["error"]["code"] == "version_conflict"
