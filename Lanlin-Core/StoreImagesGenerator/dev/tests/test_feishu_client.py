"""飞书只读客户端 core.feishu_import.client 的单测（全程 mock，无真实网络）。"""

import json

import pytest
import requests

from core.feishu_import import client


@pytest.fixture(autouse=True)
def _reset_token_cache(monkeypatch):
    """每个用例前清空 token 缓存，并注入固定凭证 / bitable 定位。"""
    client._token_cache.clear()
    monkeypatch.setenv("FEISHU_APP_ID", "cli_test")
    monkeypatch.setenv("FEISHU_APP_SECRET", "secret_test")
    monkeypatch.setenv("FEISHU_BITABLE_APP_TOKEN", "appTokenEnv")
    monkeypatch.setenv("FEISHU_BITABLE_TABLE_ID", "tblEnv")
    yield
    client._token_cache.clear()


class _Resp:
    """极简 requests.Response 替身。"""

    def __init__(self, json_data=None, *, content=b"", headers=None):
        self._json = json_data if json_data is not None else {}
        self.content = content
        self.headers = headers or {}

    def json(self):
        return self._json


# ── 鉴权 ────────────────────────────────────────────────────────────────────

def test_get_token_success_and_cache(monkeypatch):
    calls = {"post": 0}

    def fake_post(url, json=None, timeout=None):
        calls["post"] += 1
        assert url.endswith("/auth/v3/tenant_access_token/internal")
        assert json == {"app_id": "cli_test", "app_secret": "secret_test"}
        return _Resp({"code": 0, "tenant_access_token": "tok-123", "expire": 7200})

    monkeypatch.setattr(client.requests, "post", fake_post)

    assert client.get_token() == "tok-123"
    # 第二次命中缓存，不再发请求
    assert client.get_token() == "tok-123"
    assert calls["post"] == 1


def test_get_token_missing_field_raises(monkeypatch):
    monkeypatch.setattr(
        client.requests, "post",
        lambda *a, **k: _Resp({"code": 99991663, "msg": "bad app"}),
    )
    with pytest.raises(client.FeishuError):
        client.get_token()


# ── list_records 分页聚合 ─────────────────────────────────────────────────────

def test_list_records_paginates_and_parses(monkeypatch):
    # 鉴权直接给 token
    monkeypatch.setattr(client, "get_token", lambda: "tok")
    # 字段名是模块级常量（import 时从 .env 读取），这里固定为 mock 数据用的列名，
    # 避免本机 .env 配了 FEISHU_FIELD_DOCX/ATTACH 覆盖默认值导致取不到字段。
    monkeypatch.setattr(client, "_DOCX_FIELD", "APP文档")
    monkeypatch.setattr(client, "_ATTACH_FIELD", "截图")

    page1 = {
        "code": 0,
        "data": {
            "has_more": True,
            "page_token": "pt2",
            "items": [
                {
                    "record_id": "rec1",
                    "fields": {
                        "APP文档": {"link": "https://x.feishu.cn/docx/Doc1"},
                        "截图": [
                            {"file_token": "ft1", "name": "a.png"},
                            {"file_token": "ft2", "name": "b.png"},
                        ],
                    },
                },
            ],
        },
    }
    page2 = {
        "code": 0,
        "data": {
            "has_more": False,
            "items": [
                {
                    "record_id": "rec2",
                    "fields": {
                        "APP文档": [{"text": "https://x.feishu.cn/docx/Doc2"}],
                        "截图": [{"file_token": "ft3", "name": "c.png"}],
                    },
                },
            ],
        },
    }
    seq = [page1, page2]
    seen_tokens = []

    def fake_get(url, headers=None, params=None, timeout=None):
        seen_tokens.append((params or {}).get("page_token"))
        return _Resp(seq.pop(0))

    monkeypatch.setattr(client.requests, "get", fake_get)

    records = client.list_records()
    assert seen_tokens == [None, "pt2"]  # 第二页带上 page_token
    assert len(records) == 2
    assert records[0]["record_id"] == "rec1"
    assert records[0]["docx_url"] == "https://x.feishu.cn/docx/Doc1"
    assert records[0]["attachments"] == [
        {"file_token": "ft1", "name": "a.png"},
        {"file_token": "ft2", "name": "b.png"},
    ]
    assert records[1]["docx_url"] == "https://x.feishu.cn/docx/Doc2"
    assert records[1]["attachments"] == [{"file_token": "ft3", "name": "c.png"}]


def test_list_records_uses_param_over_env(monkeypatch):
    monkeypatch.setattr(client, "get_token", lambda: "tok")
    captured = {}

    def fake_get(url, headers=None, params=None, timeout=None):
        captured["url"] = url
        return _Resp({"code": 0, "data": {"has_more": False, "items": []}})

    monkeypatch.setattr(client.requests, "get", fake_get)
    client.list_records("appExplicit", "tblExplicit")
    assert "apps/appExplicit/tables/tblExplicit/records" in captured["url"]


def test_list_records_default_timeout_stays_15(monkeypatch):
    monkeypatch.setattr(client, "get_token", lambda: "tok")
    seen = {}

    def fake_get(url, headers=None, params=None, timeout=None):
        seen["timeout"] = timeout
        seen["params"] = params
        return _Resp({"code": 0, "data": {"has_more": False, "items": []}})

    monkeypatch.setattr(client.requests, "get", fake_get)
    client.list_records("app", "tbl")
    assert seen["timeout"] == 15
    assert "field_names" not in (seen["params"] or {})


def test_list_records_sends_field_names_and_retries_read_timeout(monkeypatch):
    monkeypatch.setattr(client, "get_token", lambda: "tok")
    calls = {"n": 0}

    def fake_get(url, headers=None, params=None, timeout=None):
        calls["n"] += 1
        calls["timeout"] = timeout
        calls["params"] = params
        if calls["n"] < 3:
            raise requests.ReadTimeout("Read timed out. (read timeout=60)")
        return _Resp({"code": 0, "data": {"has_more": False, "items": []}})

    monkeypatch.setattr(client.requests, "get", fake_get)
    client.list_records(
        "app", "tbl",
        page_size=500,
        field_names=["包名", "包状态", "下架状态"],
        timeout=60,
        retries=2,
    )
    assert calls["n"] == 3
    assert calls["timeout"] == 60
    assert calls["params"]["page_size"] == 500
    assert json.loads(calls["params"]["field_names"]) == ["包名", "包状态", "下架状态"]


def test_list_records_timeout_without_retry_raises(monkeypatch):
    monkeypatch.setattr(client, "get_token", lambda: "tok")
    calls = {"n": 0}

    def fake_get(url, headers=None, params=None, timeout=None):
        calls["n"] += 1
        raise requests.ReadTimeout("Read timed out. (read timeout=15)")

    monkeypatch.setattr(client.requests, "get", fake_get)
    with pytest.raises(client.FeishuError, match="timed out"):
        client.list_records("app", "tbl")
    assert calls["n"] == 1


def test_list_records_does_not_retry_non_timeout(monkeypatch):
    monkeypatch.setattr(client, "get_token", lambda: "tok")
    calls = {"n": 0}

    def fake_get(url, headers=None, params=None, timeout=None):
        calls["n"] += 1
        raise requests.ConnectionError("connection reset")

    monkeypatch.setattr(client.requests, "get", fake_get)
    with pytest.raises(client.FeishuError, match="connection reset"):
        client.list_records("app", "tbl", timeout=60, retries=2)
    assert calls["n"] == 1


# ── read_docx 解析 document_id + 分页 ─────────────────────────────────────────

def test_read_docx_resolves_id_and_paginates(monkeypatch):
    monkeypatch.setattr(client, "get_token", lambda: "tok")
    page1 = {
        "code": 0,
        "data": {
            "has_more": True,
            "page_token": "bpt2",
            "items": [{"block_type": 3, "heading1": {"elements": []}}],
        },
    }
    page2 = {
        "code": 0,
        "data": {
            "has_more": False,
            "items": [{"block_type": 2, "text": {"elements": []}}],
        },
    }
    seq = [page1, page2]
    seen_urls = []

    def fake_get(url, headers=None, params=None, timeout=None):
        seen_urls.append(url)
        return _Resp(seq.pop(0))

    monkeypatch.setattr(client.requests, "get", fake_get)

    blocks = client.read_docx("https://x.feishu.cn/docx/DocABC?from=space")
    # URL 里解析出 document_id=DocABC
    assert all("/docx/v1/documents/DocABC/blocks" in u for u in seen_urls)
    assert len(blocks) == 2
    assert blocks[0]["block_type"] == 3
    assert blocks[1]["block_type"] == 2


def test_read_docx_bad_url_raises(monkeypatch):
    monkeypatch.setattr(client, "get_token", lambda: "tok")
    with pytest.raises(client.FeishuError):
        client.read_docx("")


# ── download_attachment 带 extra ─────────────────────────────────────────────

def test_download_attachment_with_extra(monkeypatch):
    monkeypatch.setattr(client, "get_token", lambda: "tok")
    captured = {}

    def fake_get(url, headers=None, params=None, timeout=None):
        captured["url"] = url
        captured["params"] = params
        return _Resp(content=b"\x89PNG-bytes", headers={"Content-Type": "image/png"})

    monkeypatch.setattr(client.requests, "get", fake_get)

    extra = {"bitablePerm": {"tableId": "tblEnv", "rev": 1}}
    data = client.download_attachment("ftXYZ", extra=extra)
    assert data == b"\x89PNG-bytes"
    assert "/drive/v1/medias/ftXYZ/download" in captured["url"]
    # extra 被 JSON 序列化进 params
    assert "tableId" in captured["params"]["extra"]


def test_download_attachment_json_error_raises(monkeypatch):
    monkeypatch.setattr(client, "get_token", lambda: "tok")

    def fake_get(url, headers=None, params=None, timeout=None):
        return _Resp(
            {"code": 1254044, "msg": "no perm"},
            headers={"Content-Type": "application/json"},
        )

    monkeypatch.setattr(client.requests, "get", fake_get)
    with pytest.raises(client.FeishuError):
        client.download_attachment("ftBad")


# ── URL 解析工具 ─────────────────────────────────────────────────────────────

def test_parse_bitable_url_and_fallback():
    app, table = client.parse_bitable_url(
        "https://x.feishu.cn/base/AppTok123?table=tblQ&view=vw"
    )
    assert app == "AppTok123"
    assert table == "tblQ"
    # 解析不出时回落环境变量
    app2, table2 = client.parse_bitable_url("")
    assert app2 == "appTokenEnv"
    assert table2 == "tblEnv"


def test_parse_docx_url():
    assert client.parse_docx_url("https://x.feishu.cn/docx/DocAbc?x=1") == "DocAbc"
    assert client.parse_docx_url("https://x.feishu.cn/wiki/WikiTok") == "WikiTok"
    assert client.parse_docx_url("") == ""


# ── wiki / sheet 接口 ─────────────────────────────────────────────────────────

def test_parse_wiki_url():
    assert client.parse_wiki_url("https://x.feishu.cn/wiki/NodeTok?from=copy") == "NodeTok"
    # URL-encoded 链接先 unquote 再解析
    assert client.parse_wiki_url("https%3A%2F%2Fx.feishu.cn%2Fwiki%2FEncTok") == "EncTok"
    assert client.parse_wiki_url("https://x.feishu.cn/base/AppTok") == ""
    assert client.parse_wiki_url("") == ""


def test_resolve_wiki_node(monkeypatch):
    monkeypatch.setattr(client, "get_token", lambda: "tok")

    def fake_get(url, headers=None, params=None, timeout=None):
        assert url.endswith("/wiki/v2/spaces/get_node")
        assert params == {"token": "Node1"}
        return _Resp({"code": 0, "data": {"node": {
            "obj_type": "sheet", "obj_token": "ShTok", "title": "上架图"}}})

    monkeypatch.setattr(client.requests, "get", fake_get)
    assert client.resolve_wiki_node("Node1") == ("sheet", "ShTok")


def test_resolve_wiki_node_missing_token_raises(monkeypatch):
    monkeypatch.setattr(client, "get_token", lambda: "tok")
    monkeypatch.setattr(
        client.requests, "get",
        lambda *a, **k: _Resp({"code": 0, "data": {"node": {"obj_type": "docx"}}}),
    )
    with pytest.raises(client.FeishuError):
        client.resolve_wiki_node("Node1")


def test_list_sheets(monkeypatch):
    monkeypatch.setattr(client, "get_token", lambda: "tok")

    def fake_get(url, headers=None, params=None, timeout=None):
        assert url.endswith("/sheets/v3/spreadsheets/ShTok/sheets/query")
        return _Resp({"code": 0, "data": {"sheets": [
            {"sheet_id": "s1", "title": "Sheet1",
             "grid_properties": {"row_count": 200, "column_count": 2}},
        ]}})

    monkeypatch.setattr(client.requests, "get", fake_get)
    sheets = client.list_sheets("ShTok")
    assert sheets == [{"sheet_id": "s1", "title": "Sheet1",
                       "row_count": 200, "col_count": 2}]


def test_read_sheet_values(monkeypatch):
    monkeypatch.setattr(client, "get_token", lambda: "tok")

    def fake_get(url, headers=None, params=None, timeout=None):
        assert "/sheets/v2/spreadsheets/ShTok/values/s1" in url
        # 必须带 FormattedValue 才能取到富文本 / 附件结构
        assert params == {"valueRenderOption": "FormattedValue"}
        return _Resp({"code": 0, "data": {"valueRange": {"values": [
            ["APP 文档", "APP截图"],
            [[{"type": "url", "link": "https://x/wiki/D1", "text": "甲"}],
             [{"type": "attachment", "fileToken": "z1", "text": "a.zip"}]],
        ]}}})

    monkeypatch.setattr(client.requests, "get", fake_get)
    values = client.read_sheet_values("ShTok", "s1")
    assert values[0] == ["APP 文档", "APP截图"]
    assert values[1][1][0]["fileToken"] == "z1"


def test_download_media(monkeypatch):
    monkeypatch.setattr(client, "get_token", lambda: "tok")

    def fake_get(url, headers=None, params=None, timeout=None):
        assert url.endswith("/drive/v1/medias/z1/download")
        return _Resp(content=b"PKzip-bytes", headers={"Content-Type": "application/zip"})

    monkeypatch.setattr(client.requests, "get", fake_get)
    assert client.download_media("z1") == b"PKzip-bytes"


def test_download_media_json_error_raises(monkeypatch):
    monkeypatch.setattr(client, "get_token", lambda: "tok")
    monkeypatch.setattr(
        client.requests, "get",
        lambda *a, **k: _Resp(
            {"code": 1254005, "msg": "not found"},
            headers={"Content-Type": "application/json"},
        ),
    )
    with pytest.raises(client.FeishuError):
        client.download_media("zBad")
