"""背景 prompt 池测试：守护内置/用户合并、默认回退、原子写、JSON 容错。

约定（仿 test_recompose）：用 tmp_path + monkeypatch config.OUTPUT_DIR，
避免污染真实 outputs。bg_prompt 模块读 config.OUTPUT_DIR 定位用户池 JSON。
"""

from __future__ import annotations

import json

import config
from core import bg_prompt as bp


def _patch_outputs(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(bp.config, "OUTPUT_DIR", tmp_path, raising=False)


# ---------- 列出：仅内置时 = _BUILTIN，第一条是默认 ----------

def test_list_builtin_only(tmp_path, monkeypatch):
    _patch_outputs(tmp_path, monkeypatch)
    items = bp.list_bg_prompts()
    assert len(items) == len(bp._BUILTIN)
    assert items[0]["id"] == bp._BUILTIN[0].id
    assert items[0]["id"] == bp.get_default_id()
    assert all(it["source"] == "builtin" for it in items)
    # 下拉不需要 fragment。
    assert all("fragment" not in it for it in items)


# ---------- get_bg_fragment：已知 / None / 空 / 未知 ----------

def test_get_fragment_known_id(tmp_path, monkeypatch):
    _patch_outputs(tmp_path, monkeypatch)
    assert bp.get_bg_fragment("clash_orange_pink") == bp._BUILTIN[0].fragment
    assert bp.get_bg_fragment(bp._BUILTIN[1].id) == bp._BUILTIN[1].fragment


def test_get_fragment_fallback_to_default(tmp_path, monkeypatch):
    _patch_outputs(tmp_path, monkeypatch)
    default = bp._BUILTIN[0].fragment
    assert bp.get_bg_fragment(None) == default
    assert bp.get_bg_fragment("") == default
    assert bp.get_bg_fragment("   ") == default
    assert bp.get_bg_fragment("no_such_id") == default


# ---------- add_user_bg_prompt：入池 + 原子落盘 + 唯一 id ----------

def test_add_user_appends_and_persists(tmp_path, monkeypatch):
    _patch_outputs(tmp_path, monkeypatch)
    item = bp.add_user_bg_prompt("暖粉测试", "warm pink soft glow gradient")
    assert item["source"] == "user"
    assert item["id"].startswith("user_")
    assert item["label"] == "暖粉测试"

    # list 含新条目且在内置之后。
    items = bp.list_bg_prompts()
    assert items[-1]["id"] == item["id"]
    assert items[-1]["source"] == "user"

    # JSON 文件原子落盘且可读回 fragment。
    p = tmp_path / "bg_prompts.json"
    assert p.exists()
    raw = json.loads(p.read_text(encoding="utf-8"))
    assert raw[-1]["fragment"] == "warm pink soft glow gradient"

    # 新条目 fragment 可按 id 取回。
    assert bp.get_bg_fragment(item["id"]) == "warm pink soft glow gradient"


def test_add_user_id_unique_not_builtin(tmp_path, monkeypatch):
    _patch_outputs(tmp_path, monkeypatch)
    a = bp.add_user_bg_prompt("A", "fragment a")
    b = bp.add_user_bg_prompt("B", "fragment b")
    assert a["id"] != b["id"]
    builtin_ids = {x.id for x in bp._BUILTIN}
    assert a["id"] not in builtin_ids
    assert b["id"] not in builtin_ids


def test_add_user_rejects_blank(tmp_path, monkeypatch):
    _patch_outputs(tmp_path, monkeypatch)
    import pytest
    with pytest.raises(ValueError):
        bp.add_user_bg_prompt("   ", "frag")
    with pytest.raises(ValueError):
        bp.add_user_bg_prompt("label", "   ")


def test_add_user_truncates_overlong_fragment(tmp_path, monkeypatch):
    _patch_outputs(tmp_path, monkeypatch)
    long_frag = "x" * 5000
    item = bp.add_user_bg_prompt("长片段", long_frag)
    assert len(bp.get_bg_fragment(item["id"])) == bp._MAX_FRAGMENT_LEN


# ---------- JSON 容错：损坏 / 非 list → 退化为仅内置，不抛 ----------

def test_corrupt_json_degrades_to_builtin(tmp_path, monkeypatch):
    _patch_outputs(tmp_path, monkeypatch)
    (tmp_path / "bg_prompts.json").write_text("{ not json", encoding="utf-8")
    items = bp.list_bg_prompts()
    assert len(items) == len(bp._BUILTIN)
    # get_bg_fragment 不抛、回退默认。
    assert bp.get_bg_fragment("clash_orange_pink") == bp._BUILTIN[0].fragment


def test_non_list_json_degrades_to_builtin(tmp_path, monkeypatch):
    _patch_outputs(tmp_path, monkeypatch)
    (tmp_path / "bg_prompts.json").write_text('{"a": 1}', encoding="utf-8")
    items = bp.list_bg_prompts()
    assert len(items) == len(bp._BUILTIN)


def test_malformed_entries_skipped(tmp_path, monkeypatch):
    _patch_outputs(tmp_path, monkeypatch)
    # 缺字段 / 非 dict 的条目应被跳过，合法条目保留。
    (tmp_path / "bg_prompts.json").write_text(json.dumps([
        {"id": "u1", "label": "好", "fragment": "ok"},
        {"id": "", "label": "缺id", "fragment": "x"},
        {"label": "缺id键", "fragment": "x"},
        "not a dict",
        {"id": "u2", "label": "缺片段", "fragment": "  "},
    ]), encoding="utf-8")
    items = bp.list_bg_prompts()
    user_items = [it for it in items if it["source"] == "user"]
    assert len(user_items) == 1
    assert user_items[0]["id"] == "u1"


# ---------- list_bg_prompts_full / get_bg_prompt：带 fragment ----------

def test_list_full_carries_fragment(tmp_path, monkeypatch):
    _patch_outputs(tmp_path, monkeypatch)
    full = bp.list_bg_prompts_full()
    assert len(full) == len(bp._BUILTIN)
    assert full[0]["fragment"] == bp._BUILTIN[0].fragment
    assert all("fragment" in it for it in full)


def test_get_bg_prompt_known_and_unknown(tmp_path, monkeypatch):
    _patch_outputs(tmp_path, monkeypatch)
    got = bp.get_bg_prompt("clash_orange_pink")
    assert got["fragment"] == bp._BUILTIN[0].fragment
    assert got["source"] == "builtin"
    assert bp.get_bg_prompt("no_such") is None
    assert bp.get_bg_prompt(None) is None


# ---------- update_user_bg_prompt ----------

def test_update_user_entry(tmp_path, monkeypatch):
    _patch_outputs(tmp_path, monkeypatch)
    item = bp.add_user_bg_prompt("旧名", "old fragment")
    updated = bp.update_user_bg_prompt(item["id"], "新名", "new fragment")
    assert updated["label"] == "新名"
    assert bp.get_bg_fragment(item["id"]) == "new fragment"
    # id 不变。
    assert updated["id"] == item["id"]


def test_update_builtin_rejected(tmp_path, monkeypatch):
    _patch_outputs(tmp_path, monkeypatch)
    import pytest
    with pytest.raises(ValueError):
        bp.update_user_bg_prompt("clash_orange_pink", "x", "y")


def test_update_missing_rejected(tmp_path, monkeypatch):
    _patch_outputs(tmp_path, monkeypatch)
    import pytest
    with pytest.raises(ValueError):
        bp.update_user_bg_prompt("user_nonexistent", "x", "y")


# ---------- delete_user_bg_prompt ----------

def test_delete_user_entry(tmp_path, monkeypatch):
    _patch_outputs(tmp_path, monkeypatch)
    item = bp.add_user_bg_prompt("待删", "frag to delete")
    assert bp.delete_user_bg_prompt(item["id"]) is True
    assert bp.get_bg_prompt(item["id"]) is None
    # 幂等：再删返回 False，不抛。
    assert bp.delete_user_bg_prompt(item["id"]) is False


def test_delete_builtin_rejected(tmp_path, monkeypatch):
    _patch_outputs(tmp_path, monkeypatch)
    import pytest
    with pytest.raises(ValueError):
        bp.delete_user_bg_prompt("clash_orange_pink")


# ---------- add_user_bg_prompts_bulk ----------

def test_bulk_add_filters_blank(tmp_path, monkeypatch):
    _patch_outputs(tmp_path, monkeypatch)
    created = bp.add_user_bg_prompts_bulk([
        {"label": "A", "fragment": "frag a"},
        {"label": "", "fragment": "缺名"},          # 跳过
        {"label": "C", "fragment": "  "},           # 跳过
        {"label": "D", "fragment": "frag d"},
    ])
    assert len(created) == 2
    assert {c["label"] for c in created} == {"A", "D"}
    # id 两两不同。
    assert created[0]["id"] != created[1]["id"]
    # 全部落盘可读回。
    user_items = [it for it in bp.list_bg_prompts() if it["source"] == "user"]
    assert len(user_items) == 2


# ---------- parse_bulk_text ----------

def test_parse_bulk_text(tmp_path, monkeypatch):
    _patch_outputs(tmp_path, monkeypatch)
    text = (
        "暖粉星芒 | A warm pink gradient\n"
        "\n"                                  # 空行跳过
        "无竖线行会被跳过\n"
        "冷调极简 | A cool minimal gradient | 多余竖线归入片段\n"
    )
    items = bp.parse_bulk_text(text)
    assert len(items) == 2
    assert items[0] == {"label": "暖粉星芒", "fragment": "A warm pink gradient"}
    # 首个竖线分隔，后续竖线留在 fragment。
    assert items[1]["label"] == "冷调极简"
    assert "多余竖线归入片段" in items[1]["fragment"]
