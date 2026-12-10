import json
from pathlib import Path

import pytest

from core.logo_prompt_v2.contracts import PromptContractError, validate_id
from core.logo_prompt_v2.store import PromptDataStore


def test_store_round_trips_json_and_rejects_path_escape(tmp_path: Path):
    store = PromptDataStore(tmp_path)
    store.write_json(("seeds", "seed_one.json"), {"id": "seed_one"})
    assert store.read_json(("seeds", "seed_one.json")) == {"id": "seed_one"}
    with pytest.raises(PromptContractError, match="identifier"):
        validate_id("../escape", "seed_id")


def test_store_writes_valid_json_atomically(tmp_path: Path):
    store = PromptDataStore(tmp_path)
    store.write_json(("nested", "value.json"), {"text": "中文", "items": [1, 2]})
    target = tmp_path / "nested" / "value.json"
    assert json.loads(target.read_text(encoding="utf-8")) == {"text": "中文", "items": [1, 2]}
    assert not list(target.parent.glob(".value.json.*.tmp"))
