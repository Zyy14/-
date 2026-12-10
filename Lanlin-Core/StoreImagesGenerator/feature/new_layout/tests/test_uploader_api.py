"""上包 Tab 接口测试（list / search / download）。

造几个带 selection 的假 App（项目 meta + outputs 套图 + selection.json），
覆盖：
- list 按 submit_date 分组，每 App 带 name 与张数
- search 按 App 名命中并返回文件 paths
- download 返回合法 zip，内部结构 <App名>/1.*,2.*...，每成员 <1M
- download 空/无效 product_ids 报 4xx
- outputs/ 原图不被压缩改动
"""
from __future__ import annotations

import io
import os
import zipfile

from PIL import Image
import pytest

import config
import app as appmod
from core import project_store


@pytest.fixture
def tmp_dirs(tmp_path, monkeypatch):
    """OUTPUT_DIR + UPLOADS_DIR 指向临时目录，隔离落盘。"""
    out = tmp_path / "outputs"
    up = tmp_path / "uploads"
    out.mkdir()
    up.mkdir()
    monkeypatch.setattr(config, "OUTPUT_DIR", out)
    monkeypatch.setattr(config, "UPLOADS_DIR", up)
    return out, up


def _make_project(up_root, pid, name, package_name=None):
    """建项目 meta.json（提供 App 名，可选包名）。"""
    (up_root / pid).mkdir(parents=True, exist_ok=True)
    import json
    meta = {"id": pid, "name": name}
    if package_name:
        meta["package_name"] = package_name
    (up_root / pid / "meta.json").write_text(
        json.dumps(meta, ensure_ascii=False),
        encoding="utf-8",
    )


def _make_variant(out_root, pid, batch, variant, pages=(1, 2, 3, 4), big=False):
    """在 outputs/<pid>/ 造一套图，符合 _list_outputs 文件名格式。

    big=True 时造高熵大图（>1M），验证下载压缩。
    """
    pdir = out_root / pid
    pdir.mkdir(parents=True, exist_ok=True)
    for p in pages:
        f = pdir / f"{pid}_p{p}_v{variant}_{batch}.png"
        if big:
            im = Image.frombytes("RGB", (1200, 1200), os.urandom(1200 * 1200 * 3))
        else:
            im = Image.new("RGB", (8, 8), (p * 10, 0, 0))
        im.save(f, format="PNG")


def _confirm(pid, batch, variant, submit_date):
    """直接经数据层写 selection（含指定提审日期）。"""
    project_store.save_selection(pid, batch, variant, submit_date=submit_date)


def test_list_grouped_by_date(tmp_dirs):
    out, up = tmp_dirs
    _make_project(up, "app1", "美妆相机")
    _make_project(up, "app2", "养宠助手")
    _make_variant(out, "app1", "20260706_101530123456", 1)
    _make_variant(out, "app2", "20260705_090000000000", 2)
    _confirm("app1", "20260706_101530123456", 1, "2026-07-06")
    _confirm("app2", "20260705_090000000000", 2, "2026-07-05")

    c = appmod.app.test_client()
    r = c.get("/api/uploader/list")
    assert r.status_code == 200
    groups = r.get_json()["groups"]
    dates = [g["date"] for g in groups]
    # 倒序：新日期在前
    assert dates == ["2026-07-06", "2026-07-05"]
    by_date = {g["date"]: g["apps"] for g in groups}
    app1 = by_date["2026-07-06"][0]
    assert app1["name"] == "美妆相机"
    assert app1["count"] == 4
    assert app1["product_id"] == "app1"


def test_search_by_name_with_paths(tmp_dirs):
    out, up = tmp_dirs
    _make_project(up, "app1", "美妆相机")
    _make_project(up, "app2", "养宠助手")
    _make_variant(out, "app1", "20260706_101530123456", 1)
    _make_variant(out, "app2", "20260705_090000000000", 1)
    _confirm("app1", "20260706_101530123456", 1, "2026-07-06")
    _confirm("app2", "20260705_090000000000", 1, "2026-07-05")

    c = appmod.app.test_client()
    r = c.get("/api/uploader/search?q=美妆")
    assert r.status_code == 200
    results = r.get_json()["results"]
    assert len(results) == 1
    assert results[0]["name"] == "美妆相机"
    assert len(results[0]["paths"]) == 4
    assert all(p.startswith("app1/") for p in results[0]["paths"])


def test_search_empty_query_returns_all(tmp_dirs):
    out, up = tmp_dirs
    _make_project(up, "app1", "美妆相机")
    _make_variant(out, "app1", "20260706_101530123456", 1)
    _confirm("app1", "20260706_101530123456", 1, "2026-07-06")

    c = appmod.app.test_client()
    r = c.get("/api/uploader/search?q=")
    assert len(r.get_json()["results"]) == 1


def test_download_zip_structure_and_size(tmp_dirs):
    out, up = tmp_dirs
    _make_project(up, "app1", "美妆相机")
    _make_variant(out, "app1", "20260706_101530123456", 2, big=True)
    _confirm("app1", "20260706_101530123456", 2, "2026-07-06")

    # 记录原图字节，验证下载后不被改动
    orig = (out / "app1" / "app1_p1_v2_20260706_101530123456.png").read_bytes()

    c = appmod.app.test_client()
    r = c.post("/api/uploader/download", json={"product_ids": ["app1"]})
    assert r.status_code == 200
    assert r.mimetype == "application/zip"

    zf = zipfile.ZipFile(io.BytesIO(r.data))
    names = sorted(zf.namelist())
    # 结构：<App名>/1.*,2.*,3.*,4.*
    assert len(names) == 4
    for i, n in enumerate(names, start=1):
        assert n.startswith("美妆相机/")
        base = n.split("/", 1)[1]
        assert base.startswith(f"{i}.")
    # 每成员 <1M
    for info in zf.infolist():
        assert info.file_size < 1024 * 1024

    # outputs 原图未被改动
    after = (out / "app1" / "app1_p1_v2_20260706_101530123456.png").read_bytes()
    assert after == orig


def test_download_multiple_apps_separate_folders(tmp_dirs):
    out, up = tmp_dirs
    _make_project(up, "app1", "美妆相机")
    _make_project(up, "app2", "养宠助手")
    _make_variant(out, "app1", "20260706_101530123456", 1)
    _make_variant(out, "app2", "20260705_090000000000", 1)
    _confirm("app1", "20260706_101530123456", 1, "2026-07-06")
    _confirm("app2", "20260705_090000000000", 1, "2026-07-05")

    c = appmod.app.test_client()
    r = c.post("/api/uploader/download", json={"product_ids": ["app1", "app2"]})
    assert r.status_code == 200
    zf = zipfile.ZipFile(io.BytesIO(r.data))
    folders = {n.split("/", 1)[0] for n in zf.namelist()}
    assert folders == {"美妆相机", "养宠助手"}


def test_download_empty_ids_rejected(tmp_dirs):
    c = appmod.app.test_client()
    r = c.post("/api/uploader/download", json={"product_ids": []})
    assert 400 <= r.status_code < 500


def test_list_carries_review_field(tmp_dirs):
    """/api/uploader/list 的每个 app entry 带出 selection.review（plan 110）。"""
    out, up = tmp_dirs
    _make_project(up, "app1", "美妆相机")
    _make_variant(out, "app1", "20260706_101530123456", 1)
    _confirm("app1", "20260706_101530123456", 1, "2026-07-06")
    project_store.set_review(
        "app1", {"status": "approved", "raw": "彻底OK", "source": "feishu"}
    )

    c = appmod.app.test_client()
    r = c.get("/api/uploader/list")
    assert r.status_code == 200
    app1 = r.get_json()["groups"][0]["apps"][0]
    assert app1["review"]["status"] == "approved"
    assert app1["review"]["raw"] == "彻底OK"


def test_list_review_null_when_unset(tmp_dirs):
    """未同步过审的选套，review 为 null。"""
    out, up = tmp_dirs
    _make_project(up, "app1", "美妆相机")
    _make_variant(out, "app1", "20260706_101530123456", 1)
    _confirm("app1", "20260706_101530123456", 1, "2026-07-06")

    c = appmod.app.test_client()
    r = c.get("/api/uploader/list")
    app1 = r.get_json()["groups"][0]["apps"][0]
    assert app1["review"] is None


def test_list_carries_package_name(tmp_dirs):
    """/api/uploader/list 的 app entry 带出 meta.package_name；无包名回落空串。"""
    out, up = tmp_dirs
    _make_project(up, "app1", "美妆相机", package_name="com.beauty.cam")
    _make_project(up, "app2", "养宠助手")  # 无包名
    _make_variant(out, "app1", "20260706_101530123456", 1)
    _make_variant(out, "app2", "20260705_090000000000", 1)
    _confirm("app1", "20260706_101530123456", 1, "2026-07-06")
    _confirm("app2", "20260705_090000000000", 1, "2026-07-05")

    c = appmod.app.test_client()
    r = c.get("/api/uploader/list")
    assert r.status_code == 200
    by_date = {g["date"]: g["apps"][0] for g in r.get_json()["groups"]}
    assert by_date["2026-07-06"]["package_name"] == "com.beauty.cam"
    assert by_date["2026-07-05"]["package_name"] == ""


def test_search_carries_package_name(tmp_dirs):
    """/api/uploader/search 的 result 带出 meta.package_name；无包名回落空串。"""
    out, up = tmp_dirs
    _make_project(up, "app1", "美妆相机", package_name="com.beauty.cam")
    _make_variant(out, "app1", "20260706_101530123456", 1)
    _confirm("app1", "20260706_101530123456", 1, "2026-07-06")

    c = appmod.app.test_client()
    r = c.get("/api/uploader/search?q=美妆")
    assert r.status_code == 200
    results = r.get_json()["results"]
    assert results[0]["package_name"] == "com.beauty.cam"


def test_download_no_selection_returns_404(tmp_dirs):
    out, up = tmp_dirs
    _make_project(up, "app1", "美妆相机")
    _make_variant(out, "app1", "20260706_101530123456", 1)
    # 未 confirm，没有 selection

    c = appmod.app.test_client()
    r = c.post("/api/uploader/download", json={"product_ids": ["app1"]})
    assert r.status_code == 404
