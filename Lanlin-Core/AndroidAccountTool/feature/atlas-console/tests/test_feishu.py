from __future__ import annotations

import json
from pathlib import Path

from feishu.bot import FeishuBot
from feishu.client import FeishuClient
from feishu.config import load_bot_channels


class FakeResponse:
    def __init__(self, payload: dict):
        self.payload = payload

    def read(self) -> bytes:
        return json.dumps(self.payload).encode("utf-8")

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *_: object) -> None:
        return None


class QueueOpener:
    def __init__(self, payloads: list[dict]):
        self.payloads = payloads
        self.requests = []

    def __call__(self, request, **_: object) -> FakeResponse:
        self.requests.append(request)
        return FakeResponse(self.payloads.pop(0))


def test_client_reuses_token_and_updates_bitable() -> None:
    opener = QueueOpener(
        [
            {"code": 0, "tenant_access_token": "token", "expire": 7200},
            {"code": 0, "data": {"records": [{"record_id": "rec1"}]}},
            {"code": 0, "data": {"items": []}},
        ]
    )
    client = FeishuClient("app", "secret", opener=opener)

    updated = client.update_bitable_records(
        "base", "table", [{"record_id": "rec1", "fields": {"状态": "完成"}}]
    )
    records = list(
        client.get_bitable_records("base", "table", field_names=["关联", "人员信息"])
    )

    assert updated == [{"record_id": "rec1"}]
    assert records == []
    assert len(opener.requests) == 3
    update_body = json.loads(opener.requests[1].data.decode("utf-8"))
    assert update_body["records"][0]["fields"] == {"状态": "完成"}
    assert "%E5%85%B3%E8%81%94" in opener.requests[2].full_url
    assert "%E4%BA%BA%E5%91%98%E4%BF%A1%E6%81%AF" in opener.requests[2].full_url


def test_update_sheet_values_payload() -> None:
    opener = QueueOpener(
        [
            {"code": 0, "tenant_access_token": "token"},
            {"code": 0, "data": {"updatedCells": 2}},
        ]
    )
    client = FeishuClient("app", "secret", opener=opener)

    result = client.update_sheet_values("sheet-token", "sheet-id!A1:B1", [["a", "b"]])

    assert result == {"updatedCells": 2}
    assert opener.requests[1].method == "PUT"
    body = json.loads(opener.requests[1].data.decode("utf-8"))
    assert body["valueRange"]["values"] == [["a", "b"]]


def test_client_reads_wiki_node_and_paginates_bitable_metadata() -> None:
    opener = QueueOpener(
        [
            {"code": 0, "tenant_access_token": "token"},
            {
                "code": 0,
                "data": {"node": {"obj_type": "bitable", "obj_token": "base"}},
            },
            {
                "code": 0,
                "data": {
                    "items": [{"table_id": "table-1"}],
                    "has_more": True,
                    "page_token": "next-page",
                },
            },
            {
                "code": 0,
                "data": {
                    "items": [{"table_id": "table-2"}],
                    "has_more": False,
                },
            },
            {
                "code": 0,
                "data": {"items": [{"view_id": "view-1"}], "has_more": False},
            },
        ]
    )
    client = FeishuClient("app", "secret", opener=opener)

    node = client.get_wiki_node("wiki-token")
    tables = client.list_bitable_tables("base")
    views = client.list_bitable_views("base", "table-1")

    assert node["obj_token"] == "base"
    assert [table["table_id"] for table in tables] == ["table-1", "table-2"]
    assert views == [{"view_id": "view-1"}]
    assert "token=wiki-token" in opener.requests[1].full_url
    assert "page_token=next-page" in opener.requests[3].full_url


def test_bot_channel_loading_deduplicates_env(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("FEISHU_WEBHOOK", "https://example.test/hook/1")
    config = tmp_path / "bots.json"
    config.write_text(
        json.dumps(
            {
                "channels": [
                    {"name": "duplicate", "webhook": "https://example.test/hook/1"},
                    {"name": "second", "webhook": "https://example.test/hook/2"},
                ]
            }
        ),
        encoding="utf-8",
    )

    channels = load_bot_channels(config, tmp_path / "missing.env")

    assert [channel.name for channel in channels] == ["duplicate", "second"]


def test_bot_sends_text() -> None:
    opener = QueueOpener([{"code": 0, "msg": "success"}])
    bot = FeishuBot("https://example.test/hook", opener=opener)

    result = bot.send_text("hello")

    assert result["code"] == 0
    body = json.loads(opener.requests[0].data.decode("utf-8"))
    assert body == {"msg_type": "text", "content": {"text": "hello"}}
