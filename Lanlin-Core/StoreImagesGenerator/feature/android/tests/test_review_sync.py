"""core.review_sync 单测：map_status 判定 / 包名归一化匹配 / sync_all 统计。

全程不打真实飞书：用构造假 records monkeypatch client.list_records，
本地项目/selection 用临时 OUTPUT_DIR + UPLOADS_DIR。
"""
import pytest

from core import review_sync
from core import project_store


# ── map_status 五枚举 + 下架优先 + 未知兜 pending + 空不 WARNING ────────────────

def test_map_status_approved():
    assert review_sync.map_status("彻底OK", "") == ("approved", "彻底OK")
    assert review_sync.map_status("B面代码过审", "") == ("approved", "B面代码过审")


def test_map_status_closed():
    for v in ("已结束", "放弃治疗", "停止提审", "不重用"):
        assert review_sync.map_status(v, "")[0] == "closed"


def test_map_status_reviewing():
    for v in ("待提审", "已提审", "待重用", "已重用", "已囤积",
              "待对抗", "已对抗", "延迟审核", "已迭图", "A面已过审", "回滚A面成功"):
        assert review_sync.map_status(v, "")[0] == "reviewing"


def test_map_status_delisted_takes_priority():
    # 下架状态命中即最高优先级，覆盖过审状态（哪怕过审是 approved）
    assert review_sync.map_status("彻底OK", "已下架") == ("delisted", "彻底OK")
    assert review_sync.map_status("待提审", "已下架")[0] == "delisted"


def test_map_status_unknown_falls_pending_and_warns(caplog):
    with caplog.at_level("WARNING"):
        status, raw = review_sync.map_status("某种全新文案", "")
    assert status == "pending"
    assert raw == "某种全新文案"
    assert any("未知过审文案" in r.message for r in caplog.records)


def test_map_status_empty_pending_no_warning(caplog):
    with caplog.at_level("WARNING"):
        status, raw = review_sync.map_status("", "")
    assert (status, raw) == ("pending", "")
    assert not any("未知过审文案" in r.message for r in caplog.records)


def test_map_status_strips_whitespace():
    assert review_sync.map_status("  彻底OK  ", "  ")[0] == "approved"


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
    """构造 client.list_records 形状的假记录：rows 为 (pkg, status, delisted)。"""
    out = []
    for i, (pkg, status, delisted) in enumerate(rows):
        fields = {}
        if pkg is not None:
            fields["包名"] = pkg
        if status is not None:
            fields["过审状态"] = status
        if delisted is not None:
            fields["下架状态"] = delisted
        out.append({"record_id": f"rec{i}", "fields": fields})
    return out


def test_fetch_review_map_normalizes_and_matches(monkeypatch):
    monkeypatch.setattr(
        review_sync.client, "list_records",
        lambda *a, **k: _records(
            ("com.Foo.Bar ", "彻底OK", ""),
            ("com.multi", [{"text": "待"}, {"text": "提审"}], None),
        ),
    )
    m = review_sync.fetch_review_map()
    # 归一化键：strip + lower
    assert m["com.foo.bar"] == {"status": "approved", "raw": "彻底OK"}
    # 多行文本 list 拼接
    assert m["com.multi"]["status"] == "reviewing"


def test_fetch_review_map_skips_missing_package(monkeypatch):
    monkeypatch.setattr(
        review_sync.client, "list_records",
        lambda *a, **k: _records(
            (None, "彻底OK", ""),   # 无包名 → 跳过
            ("", "已结束", ""),      # 空包名 → 跳过
            ("com.ok", "已结束", ""),
        ),
    )
    m = review_sync.fetch_review_map()
    assert list(m.keys()) == ["com.ok"]


def test_fetch_review_map_bad_fields_tolerated(monkeypatch):
    monkeypatch.setattr(
        review_sync.client, "list_records",
        lambda *a, **k: [
            {"record_id": "r0"},                 # 无 fields
            {"record_id": "r1", "fields": None}, # fields 非 dict
            {"record_id": "r2", "fields": {"包名": "com.good", "过审状态": "彻底OK"}},
        ],
    )
    m = review_sync.fetch_review_map()
    assert m == {"com.good": {"status": "approved", "raw": "彻底OK"}}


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


def test_sync_all_matched_without_selection_skips(_isolated_store, monkeypatch):
    _make_project("p2", "com.nosel")  # 有包名命中，但无 selection

    monkeypatch.setattr(
        review_sync, "fetch_review_map",
        lambda: {"com.nosel": {"status": "reviewing", "raw": "待提审"}},
    )
    stats = review_sync.sync_all()
    assert stats["matched"] == 1
    assert stats["updated"] == 0
    assert stats["skipped"] == 1
    assert project_store.load_selection("p2") is None  # 未建空壳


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
