"""core.review_sync 单测：map_status 判定 / 包名归一化匹配 / sync_all 统计。

全程不打真实飞书：用构造假 records monkeypatch client.list_records，
本地项目/selection 用临时 OUTPUT_DIR + UPLOADS_DIR。
"""
import pytest

from core import review_sync
from core import project_store


# ── map_store_image：是 / 否 / 打回独立 / 未知兜 pending ───────────────────────

def test_map_store_image_yes_and_no():
    assert review_sync.map_store_image("是", "") == ("approved", "是", False)
    assert review_sync.map_store_image("否", "") == ("rejected", "否", False)


def test_map_store_image_returned_is_independent():
    assert review_sync.map_store_image("是", "是") == ("approved", "是", True)
    assert review_sync.map_store_image("否", "是") == ("rejected", "否", True)
    assert review_sync.map_store_image("", "是") == ("pending", "", True)


def test_map_store_image_unknown_warns(caplog):
    with caplog.at_level("WARNING"):
        status, raw, returned = review_sync.map_store_image("也许", "")
    assert (status, raw, returned) == ("pending", "也许", False)
    assert any("未知商店图过审文案" in r.message for r in caplog.records)


def test_map_store_image_empty_no_warning(caplog):
    with caplog.at_level("WARNING"):
        assert review_sync.map_store_image("  ", "  ") == ("pending", "", False)
    assert not caplog.records


def test_map_store_image_strips():
    assert review_sync.map_store_image("  是  ", " 是 ") == ("approved", "是", True)


# ── _review_app_token：必须显式配置，不回落导入表 ────────────────────────────

def test_review_app_token_uses_env(monkeypatch):
    monkeypatch.setenv("FEISHU_REVIEW_APP_TOKEN", "  bascnReview  ")
    # 即便配了导入表 token 也走 REVIEW 的，且 strip
    monkeypatch.setenv("FEISHU_BITABLE_APP_TOKEN", "bascnImport")
    assert review_sync._review_app_token() == "bascnReview"


def test_review_app_token_missing_raises_not_fallback(monkeypatch):
    # 未配 REVIEW，即使导入表 token 存在也不回落，直接抛清晰配置错误
    monkeypatch.delenv("FEISHU_REVIEW_APP_TOKEN", raising=False)
    monkeypatch.setenv("FEISHU_BITABLE_APP_TOKEN", "bascnImport")
    with pytest.raises(review_sync.client.FeishuError) as ei:
        review_sync._review_app_token()
    assert "FEISHU_REVIEW_APP_TOKEN" in str(ei.value)


# ── fetch_review_map：包名归一化匹配 + 缺字段容错 ─────────────────────────────

def _records(*rows):
    """构造假记录：rows 为 (pkg, passed, returned)，returned 可省。"""
    out = []
    for i, row in enumerate(rows):
        pkg, passed = row[0], row[1]
        returned = row[2] if len(row) > 2 else None
        scenes = row[3] if len(row) > 3 else None
        fields = {}
        if pkg is not None:
            fields["包名"] = pkg
        if passed is not None:
            fields["商店图是否过审"] = passed
        if returned is not None:
            fields["商店图是否被打回"] = returned
        if scenes is not None:
            fields["对抗场景"] = scenes
        out.append({"record_id": f"rec{i}", "fields": fields})
    return out


def test_fetch_review_map_normalizes_and_matches(monkeypatch):
    monkeypatch.setenv("FEISHU_REVIEW_APP_TOKEN", "appReview")
    monkeypatch.setattr(
        review_sync.client, "list_records",
        lambda *a, **k: _records(
            ("com.Foo.Bar ", "是", "是", ["4.3", "常规对抗问题"]),
            ("com.multi", [{"text": "否"}], None),
        ),
    )
    m = review_sync.fetch_review_map()
    assert m["com.foo.bar"]["status"] == "approved"
    assert m["com.foo.bar"]["returned"] is True
    assert m["com.foo.bar"]["scenes"] == ["4.3", "常规对抗问题"]
    assert m["com.multi"]["status"] == "rejected"
    assert m["com.multi"]["returned"] is False


def test_fetch_review_map_skips_missing_package(monkeypatch):
    monkeypatch.setenv("FEISHU_REVIEW_APP_TOKEN", "appReview")
    monkeypatch.setattr(
        review_sync.client, "list_records",
        lambda *a, **k: _records(
            (None, "是", ""),
            ("", "否", ""),
            ("com.ok", "否", ""),
        ),
    )
    m = review_sync.fetch_review_map()
    assert list(m.keys()) == ["com.ok"]


def test_fetch_review_map_bad_fields_tolerated(monkeypatch):
    monkeypatch.setenv("FEISHU_REVIEW_APP_TOKEN", "appReview")
    monkeypatch.setattr(
        review_sync.client, "list_records",
        lambda *a, **k: [
            {"record_id": "r0"},                 # 无 fields
            {"record_id": "r1", "fields": None}, # fields 非 dict
            {"record_id": "r2", "fields": {"包名": "com.good", "商店图是否过审": "是"}},
        ],
    )
    m = review_sync.fetch_review_map()
    assert m["com.good"]["status"] == "approved"
    assert m["com.good"]["raw"] == "是"
    assert m["com.good"]["scenes"] == []


def test_fetch_review_map_requests_narrow_columns(monkeypatch):
    """只拉四列、页大小 500、读超时 60 秒并重试 2 次。"""
    monkeypatch.setenv("FEISHU_REVIEW_APP_TOKEN", "appReview")
    monkeypatch.delenv("FEISHU_REVIEW_FIELD_PACKAGE", raising=False)
    monkeypatch.delenv("FEISHU_REVIEW_FIELD_PASSED", raising=False)
    monkeypatch.delenv("FEISHU_REVIEW_FIELD_RETURNED", raising=False)
    monkeypatch.delenv("FEISHU_REVIEW_FIELD_SCENE", raising=False)
    captured = {}

    def fake(*args, **kwargs):
        captured["args"] = args
        captured["kwargs"] = kwargs
        return []

    monkeypatch.setattr(review_sync.client, "list_records", fake)
    assert review_sync.fetch_review_map() == {}
    assert captured["args"] == ("appReview", review_sync._review_table_id())
    assert captured["kwargs"]["page_size"] == 500
    assert captured["kwargs"]["timeout"] == 60
    assert captured["kwargs"]["retries"] == 2
    assert captured["kwargs"]["field_names"] == [
        "包名", "商店图是否过审", "商店图是否被打回", "对抗场景",
    ]


def test_fetch_review_map_field_names_follow_env(monkeypatch):
    monkeypatch.setenv("FEISHU_REVIEW_APP_TOKEN", "appReview")
    monkeypatch.setenv("FEISHU_REVIEW_FIELD_PASSED", "自定义过审")
    captured = {}

    def fake(*args, **kwargs):
        captured.update(kwargs)
        return []

    monkeypatch.setattr(review_sync.client, "list_records", fake)
    review_sync.fetch_review_map()
    assert captured["field_names"][1] == "自定义过审"


# ── sync_all：命中无 selection 计 skipped、有 selection 计 updated ─────────────

@pytest.fixture
def _isolated_store(tmp_path, monkeypatch):
    """把 UPLOADS_DIR / OUTPUT_DIR 指向临时目录，隔离项目与 selection。"""
    up = tmp_path / "uploads"
    out = tmp_path / "outputs"
    up.mkdir()
    out.mkdir()
    monkeypatch.setattr(review_sync.config if hasattr(review_sync, "config") else project_store.config,
                        "UPLOADS_DIR", up)
    monkeypatch.setattr(project_store.config, "UPLOADS_DIR", up)
    monkeypatch.setattr(project_store.config, "OUTPUT_DIR", out)
    return up, out


def _make_project(pid, package_name):
    proj = {"id": pid, "name": pid, "type": "App", "pages": []}
    if package_name is not None:
        proj["package_name"] = package_name
    project_store._save_project(proj)
    return proj


def test_sync_all_matched_with_selection_updates(_isolated_store, monkeypatch):
    _make_project("p1", "com.hit")
    project_store.save_selection("p1", batch="b1", variant=0)

    monkeypatch.setattr(
        review_sync, "fetch_review_map",
        lambda: {"com.hit": {"status": "approved", "raw": "彻底OK"}},
    )
    stats = review_sync.sync_all()
    assert stats["matched"] == 1
    assert stats["updated"] == 1
    assert stats["skipped"] == 0

    sel = project_store.load_selection("p1")
    assert sel["review"]["status"] == "approved"
    assert sel["review"]["raw"] == "彻底OK"
    assert sel["review"]["source"] == "feishu"
    assert "synced_at" in sel["review"]


def test_sync_all_matched_without_selection_writes_review_only(_isolated_store, monkeypatch):
    _make_project("p2", "com.nosel")  # 有包名命中，但无选套

    monkeypatch.setattr(
        review_sync, "fetch_review_map",
        lambda: {"com.nosel": {"status": "rejected", "raw": "否", "returned": False, "scenes": []}},
    )
    stats = review_sync.sync_all()
    assert stats["matched"] == 1
    assert stats["updated"] == 1
    assert stats["skipped"] == 0
    sel = project_store.load_selection("p2")
    assert sel.get("done") is not True
    assert "batch" not in sel
    assert sel["review"]["status"] == "rejected"


def test_sync_all_no_package_skips(_isolated_store, monkeypatch):
    _make_project("p3", None)  # 无包名

    monkeypatch.setattr(review_sync, "fetch_review_map", lambda: {})
    stats = review_sync.sync_all()
    assert stats["skipped"] == 1
    assert stats["matched"] == 0
    assert stats["updated"] == 0


def test_sync_all_normalizes_local_package(_isolated_store, monkeypatch):
    _make_project("p4", "COM.Case ")  # 本地包名带大小写/空格
    project_store.save_selection("p4", batch="b1", variant=1)

    monkeypatch.setattr(
        review_sync, "fetch_review_map",
        lambda: {"com.case": {"status": "closed", "raw": "已结束"}},
    )
    stats = review_sync.sync_all()
    assert stats["updated"] == 1
    assert project_store.load_selection("p4")["review"]["status"] == "closed"
