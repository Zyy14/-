"""layers_store 纯逻辑单测：meta 往返 + 图层存取 + 清理。无 AI、无合成。"""

from __future__ import annotations

import config
from core import layers_store as ls


def test_stem_strips_dir_and_ext():
    assert ls._stem("acme/acme_p1_v1_20260615.png") == "acme_p1_v1_20260615"
    assert ls._stem("acme_p1_v1_20260615.png") == "acme_p1_v1_20260615"
    assert ls._stem("acme_p1_v1_20260615") == "acme_p1_v1_20260615"


def test_pid_stem_splits():
    assert ls._pid_stem("acme/acme_p1_v1_x.png") == ("acme", "acme_p1_v1_x")


def test_meta_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path)
    meta = {
        "product_id": "acme", "page_index": 1, "variant": 1,
        "layout_id": "centered_top", "text_style_id": "neon_pill",
        "model_spec_id": "right_big",
        "title": "Hello World", "ai_theme": {"palette": "blue"},
    }
    ls.save_meta("acme", "acme_p1_v1_x", meta)
    got = ls.load_meta("acme", "acme_p1_v1_x")
    assert got["title"] == "Hello World"
    assert got["model_spec_id"] == "right_big"
    assert got["schema"] == ls.META_SCHEMA
    assert got["ai_theme"] == {"palette": "blue"}


def test_load_meta_missing_returns_none(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path)
    assert ls.load_meta("acme", "nope") is None


def test_load_meta_corrupt_returns_none(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path)
    ls.meta_path("acme", "bad").write_text("{not json", encoding="utf-8")
    assert ls.load_meta("acme", "bad") is None


def test_save_layer_bytes_and_copy(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path)
    ls.save_layer_bytes(ls.bg_path("acme", "s"), b"PNGDATA")
    assert ls.bg_path("acme", "s").read_bytes() == b"PNGDATA"

    src = tmp_path / "src.png"
    src.write_bytes(b"APPDATA")
    assert ls.save_layer_copy(ls.app_path("acme", "s"), src) is True
    assert ls.app_path("acme", "s").read_bytes() == b"APPDATA"
    assert ls.save_layer_copy(ls.model_path("acme", "s"), tmp_path / "missing.png") is False


def test_has_layers_and_clear(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path)
    assert ls.has_layers("acme", "s") is False
    ls.save_layer_bytes(ls.bg_path("acme", "s"), b"BG")
    ls.save_layer_bytes(ls.app_path("acme", "s"), b"APP")
    ls.save_meta("acme", "s", {"title": "x"})
    assert ls.has_layers("acme", "s") is True
    n = ls.clear_layers("acme", "s")
    assert n == 3  # bg + app + meta（无 model）
    assert ls.has_layers("acme", "s") is False


def test_bg_user_path_and_has_user_bg(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path)
    # 路径拼接：覆盖层独立于只读的 __bg.png。
    assert ls.bg_user_path("acme", "s").name == "s__bg_user.png"
    assert ls.bg_user_path("acme", "s") != ls.bg_path("acme", "s")
    # 存在性：未上传 → False，落盘后 → True。
    assert ls.has_user_bg("acme", "s") is False
    ls.save_layer_bytes(ls.bg_user_path("acme", "s"), b"USERBG")
    assert ls.has_user_bg("acme", "s") is True


def test_clear_layers_removes_user_bg(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path)
    ls.save_layer_bytes(ls.bg_path("acme", "s"), b"BG")
    ls.save_layer_bytes(ls.bg_user_path("acme", "s"), b"USERBG")
    ls.save_meta("acme", "s", {"title": "x"})
    n = ls.clear_layers("acme", "s")
    assert n == 3  # bg + bg_user + meta
    assert ls.has_user_bg("acme", "s") is False


def test_read_meta_and_delete_layers_by_rel_path(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path)
    rel = "demo/demo_p1_v1_20260615_000000000000.png"
    assert ls.read_meta(rel) == {}  # 无图层 → 空 dict
    pid, stem = ls._pid_stem(rel)
    ls.save_layer_bytes(ls.bg_path(pid, stem), b"BG")
    ls.save_layer_bytes(ls.app_path(pid, stem), b"APP")
    ls.save_meta(pid, stem, {"layout_id": "centered_top"})
    assert ls.read_meta(rel)["layout_id"] == "centered_top"
    n = ls.delete_layers(rel)
    assert n == 3
    assert ls.read_meta(rel) == {}
    # 幂等：再删不抛、返回 0
    assert ls.delete_layers(rel) == 0


# ---------- 贴纸图层 ----------

def test_sticker_path_naming(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path)
    assert ls.sticker_path("acme", "s", 0).name == "s__sticker_0.png"
    assert ls.sticker_path("acme", "s", 2).name == "s__sticker_2.png"


def test_list_sticker_paths_sorted_and_skips_nonnumeric(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path)
    # 乱序落盘 + 一个非数字后缀（应被跳过）。
    ls.save_layer_bytes(ls.sticker_path("acme", "s", 2), b"S2")
    ls.save_layer_bytes(ls.sticker_path("acme", "s", 0), b"S0")
    ls.save_layer_bytes(ls.sticker_path("acme", "s", 1), b"S1")
    ls.save_layer_bytes(ls.layers_dir("acme") / "s__sticker_x.png", b"BAD")
    paths = ls.list_sticker_paths("acme", "s")
    assert [p.name for p in paths] == [
        "s__sticker_0.png", "s__sticker_1.png", "s__sticker_2.png",
    ]


def test_next_sticker_index(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path)
    assert ls.next_sticker_index("acme", "s") == 0
    ls.save_layer_bytes(ls.sticker_path("acme", "s", 0), b"S0")
    ls.save_layer_bytes(ls.sticker_path("acme", "s", 1), b"S1")
    assert ls.next_sticker_index("acme", "s") == 2
    # 删掉中间一个不影响「最大+1」语义（避免 index 复用撞已删条目）。
    ls.delete_sticker("acme", "s", 0)
    assert ls.next_sticker_index("acme", "s") == 2


def test_delete_sticker(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path)
    assert ls.delete_sticker("acme", "s", 0) is False  # 不存在
    ls.save_layer_bytes(ls.sticker_path("acme", "s", 0), b"S0")
    assert ls.delete_sticker("acme", "s", 0) is True
    assert ls.sticker_path("acme", "s", 0).exists() is False


def test_clear_layers_removes_stickers(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path)
    ls.save_layer_bytes(ls.bg_path("acme", "s"), b"BG")
    ls.save_meta("acme", "s", {"title": "x"})
    ls.save_layer_bytes(ls.sticker_path("acme", "s", 0), b"S0")
    ls.save_layer_bytes(ls.sticker_path("acme", "s", 1), b"S1")
    n = ls.clear_layers("acme", "s")
    assert n == 4  # bg + meta + 2 贴纸
    assert ls.list_sticker_paths("acme", "s") == []
