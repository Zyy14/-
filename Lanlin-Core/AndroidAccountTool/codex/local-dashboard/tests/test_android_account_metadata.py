from __future__ import annotations

import json
from pathlib import Path

import pytest

from android_account.metadata import (
    collect_metadata,
    extract_wiki_token,
    load_metadata,
    refresh_metadata,
)


class MetadataClient:
    def get_wiki_node(self, token: str) -> dict:
        assert token == "wiki-token"
        return {
            "space_id": "space-1",
            "node_token": token,
            "obj_token": "base-1",
            "obj_type": "bitable",
            "title": "安卓火箭",
        }

    def list_bitable_tables(self, app_token: str) -> list[dict]:
        assert app_token == "base-1"
        return [{"table_id": "table-1", "name": "账号表"}]

    def list_bitable_fields(self, app_token: str, table_id: str) -> list[dict]:
        return [{"field_id": "field-1", "field_name": "账号", "type": 1}]

    def list_bitable_views(self, app_token: str, table_id: str) -> list[dict]:
        return [{"view_id": "view-1", "view_name": "表格"}]


def test_extract_wiki_token_from_url_or_token() -> None:
    assert extract_wiki_token("wiki-token") == "wiki-token"
    assert (
        extract_wiki_token("https://example.feishu.cn/wiki/wiki-token?from=copy")
        == "wiki-token"
    )


def test_collect_and_persist_metadata(tmp_path: Path) -> None:
    client = MetadataClient()
    metadata = collect_metadata(client, "wiki-token")  # type: ignore[arg-type]

    assert metadata["statistics"] == {
        "table_count": 1,
        "field_count": 1,
        "view_count": 1,
    }
    assert metadata["tables"][0]["fields"][0]["field_name"] == "账号"

    output = tmp_path / "metadata.json"
    refresh_metadata(client, "wiki-token", output)  # type: ignore[arg-type]
    assert load_metadata(output)["source"]["title"] == "安卓火箭"
    assert json.loads(output.read_text(encoding="utf-8"))["schema_version"] == 1


def test_rejects_non_bitable_wiki_node() -> None:
    client = MetadataClient()
    client.get_wiki_node = lambda _: {"obj_type": "docx"}  # type: ignore[method-assign]

    with pytest.raises(ValueError, match="不是多维表格"):
        collect_metadata(client, "wiki-token")  # type: ignore[arg-type]
