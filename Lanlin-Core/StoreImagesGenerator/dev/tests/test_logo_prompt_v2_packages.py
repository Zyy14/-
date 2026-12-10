from core.logo_prompt_v2.packages import PromptPackageService
from core.logo_prompt_v2.store import PromptDataStore


def test_publish_creates_active_immutable_revision(tmp_path):
    service = PromptPackageService(PromptDataStore(tmp_path))
    draft = service.create_draft("word", None)
    package = {"theme": "word", "dimensions": [], "template": ["product_context"]}
    saved = service.save_draft("word", draft["version"], package)
    revision = service.publish("word", saved["version"], "designer", "new word system")
    assert service.active("word")["revision_id"] == revision["revision_id"]


def test_list_published_returns_active_themes_sorted(tmp_path):
    store = PromptDataStore(tmp_path)
    service = PromptPackageService(store)
    assert service.list_published() == []

    for theme, note in (("word", "first"), ("beauty", "second")):
        draft = service.create_draft(theme, None)
        saved = service.save_draft(theme, draft["version"], {
            "theme": theme, "base_prompt": "logo", "dimensions": [],
            "template": ["base_prompt"],
        })
        service.publish(theme, saved["version"], "designer", note)

    published = service.list_published()
    assert [item["theme"] for item in published] == ["beauty", "word"]
    assert published[0]["revision_id"].startswith("rev_")
