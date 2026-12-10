"""把已落在 logo_prompt_data/assets/ 根目录的生成图挪到 assets/generated/。"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

_SCRIPT_PATH = Path(__file__).resolve().parent.parent / "scripts" / "migrate_logo_prompt_generated_assets.py"
_spec = importlib.util.spec_from_file_location("migrate_logo_prompt_generated_assets", _SCRIPT_PATH)
migrate_mod = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = migrate_mod
_spec.loader.exec_module(migrate_mod)


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def _touch_asset(directory: Path, asset_id: str) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{asset_id}.png").write_bytes(b"png")
    _write_json(directory / f"{asset_id}.json", {"asset_id": asset_id, "extension": "png"})


def test_keeps_analysis_and_reference_assets_in_place(tmp_path: Path):
    root = tmp_path / "logo_prompt_data"
    assets = root / "assets"
    _touch_asset(assets, "asset_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa")
    _touch_asset(assets, "asset_bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb")
    _touch_asset(assets, "asset_cccccccccccccccccccccccccccccccc")
    _write_json(root / "analyses" / "analysis_1.json", {
        "asset_id": "asset_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    })
    _write_json(root / "generation-jobs" / "gen_1.json", {
        "reference_asset_ids": ["asset_bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"],
        "outputs": [{"asset_id": "asset_cccccccccccccccccccccccccccccccc"}],
    })

    report = migrate_mod.plan_moves(root)

    kept = {item["asset_id"] for item in report["keep"]}
    moved = {item["asset_id"] for item in report["move"]}
    assert "asset_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa" in kept
    assert "asset_bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb" in kept
    assert "asset_cccccccccccccccccccccccccccccccc" in moved


def test_orphans_are_treated_as_generated(tmp_path: Path):
    root = tmp_path / "logo_prompt_data"
    _touch_asset(root / "assets", "asset_dddddddddddddddddddddddddddddddd")

    report = migrate_mod.plan_moves(root)

    assert report["move"][0]["asset_id"] == "asset_dddddddddddddddddddddddddddddddd"


def test_apply_moves_files_and_is_idempotent(tmp_path: Path):
    root = tmp_path / "logo_prompt_data"
    asset_id = "asset_eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee"
    _touch_asset(root / "assets", asset_id)

    first = migrate_mod.apply_moves(migrate_mod.plan_moves(root))
    assert first["moved"] == 1
    assert (root / "assets" / "generated" / f"{asset_id}.png").is_file()
    assert not (root / "assets" / f"{asset_id}.png").exists()

    second = migrate_mod.apply_moves(migrate_mod.plan_moves(root))
    assert second["moved"] == 0
