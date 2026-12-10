"""AssetStore 按用途分目录：示例图进 git 路径，生成图进 generated/。"""
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

from core.logo_prompt_v2.assets import AssetStore
from core.logo_prompt_v2.store import PromptDataStore


def _png_bytes(color="white") -> bytes:
    stream = BytesIO()
    Image.new("RGB", (4, 4), color).save(stream, format="PNG")
    return stream.getvalue()


def test_example_ingest_stays_in_assets_root(tmp_path: Path):
    store = PromptDataStore(tmp_path)
    assets = AssetStore(store)
    meta = assets.ingest(_png_bytes("red"), "image/png", kind="example")

    png = tmp_path / "assets" / f"{meta['asset_id']}.png"
    json_path = tmp_path / "assets" / f"{meta['asset_id']}.json"
    assert png.is_file()
    assert json_path.is_file()
    assert not (tmp_path / "assets" / "generated" / f"{meta['asset_id']}.png").exists()
    assert meta["kind"] == "example"


def test_generated_ingest_goes_under_generated(tmp_path: Path):
    store = PromptDataStore(tmp_path)
    assets = AssetStore(store)
    meta = assets.ingest(_png_bytes("blue"), "image/png", kind="generated")

    png = tmp_path / "assets" / "generated" / f"{meta['asset_id']}.png"
    json_path = tmp_path / "assets" / "generated" / f"{meta['asset_id']}.json"
    assert png.is_file()
    assert json_path.is_file()
    assert not (tmp_path / "assets" / f"{meta['asset_id']}.png").exists()
    assert meta["kind"] == "generated"


def test_resolve_finds_generated_asset(tmp_path: Path):
    store = PromptDataStore(tmp_path)
    assets = AssetStore(store)
    data = _png_bytes("green")
    meta = assets.ingest(data, "image/png", kind="generated")

    found, payload = assets.resolve(meta["asset_id"])
    assert found["asset_id"] == meta["asset_id"]
    assert payload == data


def test_locate_returns_generated_path(tmp_path: Path):
    store = PromptDataStore(tmp_path)
    assets = AssetStore(store)
    meta = assets.ingest(_png_bytes("yellow"), "image/png", kind="generated")

    found, path = assets.locate(meta["asset_id"])
    assert found["asset_id"] == meta["asset_id"]
    assert path == tmp_path / "assets" / "generated" / f"{meta['asset_id']}.png"


def test_example_ingest_of_existing_generated_promotes_to_shared_path(tmp_path: Path):
    """同一内容先作为生成图、再作为示例图上传时，必须在 git 跟踪路径落下副本。"""
    store = PromptDataStore(tmp_path)
    assets = AssetStore(store)
    data = _png_bytes("purple")
    generated = assets.ingest(data, "image/png", kind="generated")
    example = assets.ingest(data, "image/png", kind="example")

    assert example["asset_id"] == generated["asset_id"]
    assert (tmp_path / "assets" / f"{example['asset_id']}.png").is_file()
    _, path = assets.locate(example["asset_id"])
    assert path == tmp_path / "assets" / f"{example['asset_id']}.png"


def test_unknown_kind_is_rejected(tmp_path: Path):
    store = PromptDataStore(tmp_path)
    assets = AssetStore(store)
    with pytest.raises(ValueError):
        assets.ingest(_png_bytes("black"), "image/png", kind="scratch")
