from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from feishu_bot import ChabaoBot  # noqa: E402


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


def test_send_chat_card_payload() -> None:
    opener = QueueOpener(
        [
            {"code": 0, "tenant_access_token": "token"},
            {"code": 0, "data": {"message_id": "om_test"}},
        ]
    )
    bot = ChabaoBot("app", "secret", opener=opener)

    message_id = bot.send_chat_card("oc_test", {"elements": [{"tag": "div"}]})

    assert message_id == "om_test"
    assert "receive_id_type=chat_id" in opener.requests[1].full_url
    body = json.loads(opener.requests[1].data.decode("utf-8"))
    assert body["receive_id"] == "oc_test"
    assert body["msg_type"] == "interactive"
    assert json.loads(body["content"]) == {"elements": [{"tag": "div"}]}


def test_update_chat_card_payload() -> None:
    opener = QueueOpener(
        [
            {"code": 0, "tenant_access_token": "token"},
            {"code": 0, "data": {}},
        ]
    )
    bot = ChabaoBot("app", "secret", opener=opener)

    bot.update_chat_card("om_test", {"config": {"update_multi": True}})

    assert opener.requests[1].method == "PATCH"
    assert opener.requests[1].full_url.endswith("/im/v1/messages/om_test")
    body = json.loads(opener.requests[1].data.decode("utf-8"))
    assert json.loads(body["content"]) == {"config": {"update_multi": True}}
