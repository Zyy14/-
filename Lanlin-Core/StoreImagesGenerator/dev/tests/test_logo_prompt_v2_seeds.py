import json
from pathlib import Path

from core.logo_prompt_v2.seeds import PromptSeedCatalog, SeedFilters, import_seed_records
from core.logo_prompt_v2.store import PromptDataStore


def test_imported_seed_keeps_source_and_is_searchable(tmp_path: Path):
    source = tmp_path / "prompts.json"
    source.write_text(json.dumps([{"prompt": "rounded rubber letters", "theme": "word"}]), encoding="utf-8")
    records = import_seed_records([source])
    catalog = PromptSeedCatalog(PromptDataStore(tmp_path / "data"))
    saved = catalog.create(records[0])
    assert saved["source"]["kind"] == "legacy_local_prompt"
    assert catalog.list(SeedFilters(query="rubber", theme="word"))[0]["id"] == saved["id"]


def test_seed_disable_is_persisted(tmp_path: Path):
    catalog = PromptSeedCatalog(PromptDataStore(tmp_path))
    saved = catalog.create({"id": "seed_one", "name": "One", "prompt": "clean logo"})
    assert catalog.disable(saved["id"])["enabled"] is False
    assert catalog.list()[0]["enabled"] is False


def test_import_script_tags_missing_theme(tmp_path, monkeypatch, capsys):
    import config
    import scripts.import_logo_prompt_seeds as importer

    source = tmp_path / "prompts.json"
    source.write_text(json.dumps({"logos": [{"prompt": "rounded rubber letters"}]}))
    data_dir = tmp_path / "data"
    monkeypatch.setattr(config, "LOGO_PROMPT_DATA_DIR", data_dir)
    monkeypatch.setattr(importer.sys, "argv", [
        "import_logo_prompt_seeds.py", "--source", str(source), "--theme", "word",
    ])

    importer.main()

    catalog = PromptSeedCatalog(PromptDataStore(data_dir))
    seeds = catalog.list(SeedFilters(theme="word"))
    assert len(seeds) == 1
    assert seeds[0]["prompt"] == "rounded rubber letters"
