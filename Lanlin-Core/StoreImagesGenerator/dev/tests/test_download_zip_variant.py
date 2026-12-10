"""/api/download_zip 按方案号（variant）过滤到「一套」的回归测试。

批量生成 variants=3 时，同一 batch_stamp 下会有 3 套 × 4 图 = 12 张。
打包下载应能只取「同 batch + 同 variant」的那一套 4 张，而非整批 12 张。
"""

from __future__ import annotations

import io
import zipfile

import app as app_module


def _seed_outputs(root, pid="p1", batch="20260601_101530123456",
                  variants=(1, 2, 3), pages=(1, 2, 3, 4)):
    """在临时 OUTPUT_DIR 下按文件名规范铺一批假 PNG。

    文件名格式：{product_id}_p{page}_v{variant}_{batch}.png（见 app._FNAME_RE）。
    """
    pdir = root / pid
    pdir.mkdir(parents=True, exist_ok=True)
    for v in variants:
        for p in pages:
            (pdir / f"{pid}_p{p}_v{v}_{batch}.png").write_bytes(b"\x89PNG\r\n\x1a\n")


def _client(monkeypatch, tmp_path):
    root = tmp_path / "outputs"
    root.mkdir()
    monkeypatch.setattr(app_module.config, "OUTPUT_DIR", root)
    app_module.app.config["TESTING"] = True
    return app_module.app.test_client(), root


def _zip_names(resp):
    with zipfile.ZipFile(io.BytesIO(resp.data)) as zf:
        return sorted(zf.namelist())


def test_download_zip_variant_returns_one_set(monkeypatch, tmp_path):
    client, root = _client(monkeypatch, tmp_path)
    batch = "20260601_101530123456"
    _seed_outputs(root, batch=batch)

    r = client.get(f"/api/download_zip?product_id=p1&batch_stamp={batch}&variant=2")
    assert r.status_code == 200
    names = _zip_names(r)
    # 只应含 variant=2 的 4 张，且平铺重命名为 en1..en4.png
    assert names == ["en1.png", "en2.png", "en3.png", "en4.png"]


def test_download_zip_batch_only_returns_all_sets(monkeypatch, tmp_path):
    client, root = _client(monkeypatch, tmp_path)
    batch = "20260601_101530123456"
    _seed_outputs(root, batch=batch)

    # 不传 variant：整批 12 张，各套放 v{n}/ 子目录避免 en 重名碰撞
    r = client.get(f"/api/download_zip?product_id=p1&batch_stamp={batch}")
    assert r.status_code == 200
    names = _zip_names(r)
    assert len(names) == 12
    assert names == [
        f"v{v}/en{p}.png" for v in (1, 2, 3) for p in (1, 2, 3, 4)
    ]


def test_download_zip_bad_variant_is_400(monkeypatch, tmp_path):
    client, _ = _client(monkeypatch, tmp_path)
    r = client.get("/api/download_zip?product_id=p1&variant=abc")
    assert r.status_code == 400


def test_download_zip_variant_no_match_is_404(monkeypatch, tmp_path):
    client, root = _client(monkeypatch, tmp_path)
    batch = "20260601_101530123456"
    _seed_outputs(root, batch=batch)

    r = client.get(f"/api/download_zip?product_id=p1&batch_stamp={batch}&variant=9")
    assert r.status_code == 404


def _remaining(root, pid="p1"):
    return sorted(p.name for p in (root / pid).glob("*.png"))


def test_clear_variant_removes_only_that_set(monkeypatch, tmp_path):
    client, root = _client(monkeypatch, tmp_path)
    batch = "20260601_101530123456"
    _seed_outputs(root, batch=batch)

    r = client.post("/api/clear", json={
        "product_id": "p1", "batch_stamp": batch, "variant": 2,
    })
    assert r.status_code == 200
    assert r.get_json()["removed"] == 4
    remaining = _remaining(root)
    # variant=2 的 4 张被清，variant 1/3 各 4 张仍在
    assert len(remaining) == 8
    assert not any("_v2_" in n for n in remaining)
    assert all("_v1_" in n or "_v3_" in n for n in remaining)


def test_clear_variant_only_removes_matching_failures(monkeypatch, tmp_path):
    client, root = _client(monkeypatch, tmp_path)
    batch = "20260601_101530123456"
    _seed_outputs(root, batch=batch)
    # 播种失败库：同批 variant 1/2 各一条
    app_module._save_failures("p1", [
        {"batch": batch, "variant": 1, "page_index": 1},
        {"batch": batch, "variant": 2, "page_index": 3},
    ])

    r = client.post("/api/clear", json={
        "product_id": "p1", "batch_stamp": batch, "variant": 2,
    })
    assert r.status_code == 200
    remaining_fail = app_module._load_failures("p1")
    # 只应剩 variant=1 那条
    assert len(remaining_fail) == 1
    assert remaining_fail[0]["variant"] == 1


def test_clear_batch_only_removes_all_sets(monkeypatch, tmp_path):
    client, root = _client(monkeypatch, tmp_path)
    batch = "20260601_101530123456"
    _seed_outputs(root, batch=batch)

    r = client.post("/api/clear", json={"product_id": "p1", "batch_stamp": batch})
    assert r.status_code == 200
    assert r.get_json()["removed"] == 12
    assert _remaining(root) == []


def test_clear_variant_without_batch_is_400(monkeypatch, tmp_path):
    client, _ = _client(monkeypatch, tmp_path)
    r = client.post("/api/clear", json={"product_id": "p1", "variant": 2})
    assert r.status_code == 400


def test_clear_bad_variant_is_400(monkeypatch, tmp_path):
    client, _ = _client(monkeypatch, tmp_path)
    r = client.post("/api/clear", json={
        "product_id": "p1", "batch_stamp": "x", "variant": "abc",
    })
    assert r.status_code == 400


# ---------- logo-07 回归：商店图 ZIP 不受 Logo 融入影响 ----------

def test_download_zip_ignores_logo_dir(monkeypatch, tmp_path):
    """outputs/<pid>/logo/ 目录存在时，/api/download_zip 仍只打包商店图，不混入 Logo。

    Logo 归档到 outputs/<pid>/logo/v<N>/logo.png，其文件名不匹配 _FNAME_RE，
    _list_outputs 天然忽略；本用例做显式回归，确保商店图下载语义未变。
    """
    client, root = _client(monkeypatch, tmp_path)
    batch = "20260601_101530123456"
    _seed_outputs(root, batch=batch, variants=(1,))
    # 造一个 Logo 版本目录（含 logo.png / splash.png），不应进商店图 ZIP
    logo_dir = root / "p1" / "logo" / "v1"
    logo_dir.mkdir(parents=True, exist_ok=True)
    (logo_dir / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (logo_dir / "splash.png").write_bytes(b"\x89PNG\r\n\x1a\n")

    r = client.get(f"/api/download_zip?product_id=p1&batch_stamp={batch}&variant=1")
    assert r.status_code == 200
    names = _zip_names(r)
    # 仍为单套 4 张平铺 en1..en4，无任何 Logo 素材
    assert names == ["en1.png", "en2.png", "en3.png", "en4.png"]
    assert not any("logo" in n.lower() or "splash" in n.lower() for n in names)
