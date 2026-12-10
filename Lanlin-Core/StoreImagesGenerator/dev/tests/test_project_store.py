from __future__ import annotations

import json
from pathlib import Path

import pytest

import config
from core.project_store import create_project, BATCH_DEFAULT_PAGE_OVERRIDE


@pytest.fixture
def tmp_uploads(tmp_path, monkeypatch):
    """把上传根目录指向临时目录，隔离落盘。"""
    root = tmp_path / "uploads"
    root.mkdir()
    monkeypatch.setattr(config, "UPLOADS_DIR", root)
    return root


def _load_meta(root: Path, pid: str) -> dict:
    return json.loads((root / pid / "meta.json").read_text(encoding="utf-8"))


def test_create_project_basic(tmp_uploads):
    """2 段 bytes 截图 + titles：meta 存在，pages 数量/index/file/title 正确，overrides 四项默认全开。"""
    shots = [b"\x89PNG-fake-1", b"\x89PNG-fake-2", b"\x89PNG-fake-3"]
    titles = ["标题一", "标题二", "标题三"]
    meta = create_project("我的项目", shots, titles)

    pid = meta["id"]
    assert (tmp_uploads / pid / "meta.json").exists()
    assert meta["name"] == "我的项目"
    assert meta["type"] == "App"
    assert "created" in meta and "updated" in meta

    on_disk = _load_meta(tmp_uploads, pid)
    assert on_disk == meta

    pages = meta["pages"]
    assert len(pages) == 3
    for i, pg in enumerate(pages):
        idx = i + 1
        assert pg["index"] == idx
        assert pg["page"] == f"图{idx}"
        assert pg["file"] == f"src_{idx}.png"
        assert pg["title"] == titles[i]
        assert pg["overrides"] == BATCH_DEFAULT_PAGE_OVERRIDE
        # 真实文件已落盘
        assert (tmp_uploads / pid / pg["file"]).read_bytes() == shots[i]


def test_create_project_titles_shortfall(tmp_uploads):
    """titles 缺位的页 title 回落空串。"""
    shots = [b"a", b"b", b"c"]
    meta = create_project("少标题", shots, ["只有一个"])
    titles = [pg["title"] for pg in meta["pages"]]
    assert titles == ["只有一个", "", ""]


def test_create_project_background(tmp_uploads):
    """background 给定时落盘并写 background_global / background_source。"""
    meta = create_project("带背景", [b"shot"], ["t"], background=b"bg-bytes")
    pid = meta["id"]
    assert meta["background_global"] == "bg_global.png"
    assert meta["background_source"] == "upload"
    assert (tmp_uploads / pid / "bg_global.png").read_bytes() == b"bg-bytes"


def test_create_project_no_background_fields(tmp_uploads):
    """未给 background 时 meta 不含 background_* 字段。"""
    meta = create_project("无背景", [b"shot"], ["t"])
    assert "background_global" not in meta
    assert "background_source" not in meta


def test_create_project_path_screenshots(tmp_path, tmp_uploads):
    """screenshots 元素为 Path 时按后缀推断扩展名、读后写。"""
    src = tmp_path / "photo.jpg"
    src.write_bytes(b"jpeg-data")
    meta = create_project("路径截图", [src], ["t"])
    pid = meta["id"]
    pg = meta["pages"][0]
    assert pg["file"] == "src_1.jpg"
    assert (tmp_uploads / pid / "src_1.jpg").read_bytes() == b"jpeg-data"


def test_create_project_package_name(tmp_uploads):
    """package_name 非空时写入 meta["package_name"]（strip 后）。"""
    meta = create_project("带包名", [b"shot"], ["t"], package_name="com.example.app")
    assert meta["package_name"] == "com.example.app"
    on_disk = _load_meta(tmp_uploads, meta["id"])
    assert on_disk["package_name"] == "com.example.app"


def test_create_project_package_name_stripped(tmp_uploads):
    """package_name 带空白时 strip 后写入。"""
    meta = create_project("带空白包名", [b"shot"], ["t"], package_name="  com.x  ")
    assert meta["package_name"] == "com.x"


def test_create_project_no_package_name(tmp_uploads):
    """不传 package_name 时 meta 无该键。"""
    meta = create_project("无包名", [b"shot"], ["t"])
    assert "package_name" not in meta


def test_create_project_empty_package_name(tmp_uploads):
    """传空串 / 纯空白 package_name 时 meta 无该键。"""
    meta1 = create_project("空包名", [b"shot"], ["t"], package_name="")
    assert "package_name" not in meta1
    meta2 = create_project("空白包名", [b"shot"], ["t"], package_name="   ")
    assert "package_name" not in meta2


def test_create_project_grade(tmp_uploads):
    """grade 非空时写入 meta["grade"]（strip 后），并落盘。"""
    meta = create_project("带级别", [b"shot"], ["t"], grade="7")
    assert meta["grade"] == "7"
    on_disk = _load_meta(tmp_uploads, meta["id"])
    assert on_disk["grade"] == "7"


def test_create_project_grade_stripped(tmp_uploads):
    """grade 带空白时 strip 后写入。"""
    meta = create_project("带空白级别", [b"shot"], ["t"], grade="  6  ")
    assert meta["grade"] == "6"


def test_create_project_no_grade(tmp_uploads):
    """不传 grade 时 meta 无该键（下游生成期回落默认 8 级）。"""
    meta = create_project("无级别", [b"shot"], ["t"])
    assert "grade" not in meta


def test_create_project_empty_grade(tmp_uploads):
    """传空串 / 纯空白 grade 时 meta 无该键。"""
    meta1 = create_project("空级别", [b"shot"], ["t"], grade="")
    assert "grade" not in meta1
    meta2 = create_project("空白级别", [b"shot"], ["t"], grade="   ")
    assert "grade" not in meta2


def test_create_project_generation_engine_and_template(tmp_uploads):
    """generation_engine/collage_template_id 非空时写入 meta 并落盘。"""
    meta = create_project(
        "模板项目", [b"shot"], ["t"],
        generation_engine="collage", collage_template_id="four-panel-showcase",
    )
    assert meta["generation_engine"] == "collage"
    assert meta["collage_template_id"] == "four-panel-showcase"
    on_disk = _load_meta(tmp_uploads, meta["id"])
    assert on_disk["generation_engine"] == "collage"
    assert on_disk["collage_template_id"] == "four-panel-showcase"


def test_create_project_no_generation_engine(tmp_uploads):
    """不传 generation_engine/collage_template_id 时 meta 无这两个键（标准生成项目）。"""
    meta = create_project("标准项目", [b"shot"], ["t"])
    assert "generation_engine" not in meta
    assert "collage_template_id" not in meta


def test_create_project_feishu(tmp_uploads):
    """feishu dict 非空时写入 meta["feishu"]（只留非空字段），并落盘。"""
    meta = create_project("带来源", [b"shot"], ["t"], feishu={
        "record_id": "tok:12", "doc_token": "DOC", "package_name": "com.x", "name": "Foo",
    })
    assert meta["feishu"] == {
        "record_id": "tok:12", "doc_token": "DOC", "package_name": "com.x", "name": "Foo"}
    on_disk = _load_meta(tmp_uploads, meta["id"])
    assert on_disk["feishu"]["doc_token"] == "DOC"


def test_create_project_feishu_drops_empty_fields(tmp_uploads):
    """feishu 里空字段被剔除，只保留非空的。"""
    meta = create_project("部分来源", [b"shot"], ["t"], feishu={
        "record_id": "tok:3", "doc_token": "", "package_name": "  ", "name": "Bar"})
    assert meta["feishu"] == {"record_id": "tok:3", "name": "Bar"}


def test_create_project_no_feishu(tmp_uploads):
    """不传 / 全空 feishu 时 meta 无该键（非飞书导入的项目）。"""
    assert "feishu" not in create_project("无来源", [b"shot"], ["t"])
    assert "feishu" not in create_project("空来源", [b"shot"], ["t"], feishu={})
    assert "feishu" not in create_project(
        "全空来源", [b"shot"], ["t"], feishu={"doc_token": "", "name": "  "})


