def test_production_page_requires_v2_rollout_flag(monkeypatch):
    import app
    import config

    app.app.config.update(TESTING=True)
    monkeypatch.setattr(config, "LOGO_PRODUCTION_V2_ENABLED", False)
    response = app.app.test_client().get("/logo-production")
    assert response.status_code == 404


def test_designer_page_requires_v2_rollout_flag(monkeypatch):
    import app
    import config

    app.app.config.update(TESTING=True)
    monkeypatch.setattr(config, "LOGO_PROMPT_V2_ENABLED", False)
    response = app.app.test_client().get("/logo-prompt-designer")
    assert response.status_code == 404
