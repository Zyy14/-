"""server 新建项目端点单测：全程 mock 飞书 API 与 slogan.generate，不打网络、不需 .env。

盯 plan 175 的同步建项目流程：
    - _generate_project_id：kebab-case slug + 时间戳，撞名追加毫秒段。
    - _save_uploaded_screenshots：校验类型/大小/数量/可打开，落 screenshots/ 返相对路径。
    - _parse_docx_desc：wiki/docx 规范化 + resolve_wiki_node + read_docx + extract。
    - POST /api/projects/create：编排 + 四条失败路径 + 一条成功路径。

运行：.venv/bin/python -m pytest demo/collage_poster/tests/test_server_create_project.py
"""
from __future__ import annotations

import io
import json
from pathlib import Path
from unittest import mock

import pytest
from PIL import Image
from werkzeug.datastructures import FileStorage

from demo.collage_poster import server


@pytest.fixture
def client():
    return server.app.test_client()


# ---- _generate_project_id ----

def test_generate_project_id_format():
    """slug + 时间戳格式：glow-board-20260810-143052。"""
    pid = server._generate_project_id("Glow Board")
    assert pid.startswith("glow-board-")
    parts = pid.split("-")
    assert len(parts) >= 3  # glow, board, 20260810
    # 时间戳部分能解析（YYYYMMDD-HHMMSS）
    ts_part = "-".join(parts[2:])
    assert len(ts_part) >= 15  # "20260810-143052"


def test_generate_project_id_empty_name_fallback():
    """空名回落 project-<ts>。"""
    pid = server._generate_project_id("")
    assert pid.startswith("project-")


def test_generate_project_id_special_chars_stripped():
    """特殊字符转连字符归并。"""
    pid = server._generate_project_id("My@#App!!  2024")
    assert "my-app-2024-" in pid


def test_generate_project_id_collision_appends_ms(tmp_path, monkeypatch):
    """撞名追加毫秒段直到不撞。"""
    monkeypatch.setattr(server, "_PROJECTS", tmp_path)
    # 先建一个占位
    (tmp_path / "test-20260810-143052.json").write_text("{}")
    # 再跑同名，time.strftime 固定返回相同秒级时间戳
    with mock.patch("demo.collage_poster.server.time.strftime", return_value="20260810-143052"):
        with mock.patch("demo.collage_poster.server.time.time", side_effect=[1723300852.0, 1723300852.123]):
            pid = server._generate_project_id("test")
            # 应追加毫秒段
            assert pid.startswith("test-20260810-143052-")
            assert pid != "test-20260810-143052"


# ---- _save_uploaded_screenshots ----

def _fake_file(data: bytes, filename: str = "shot.png", mimetype: str = "image/png") -> FileStorage:
    return FileStorage(stream=io.BytesIO(data), filename=filename, content_type=mimetype)


def _png_bytes(w: int = 100, h: int = 100) -> bytes:
    """生成最小合法 PNG 字节。"""
    img = Image.new("RGB", (w, h), color="red")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_save_uploaded_screenshots_ok(tmp_path, monkeypatch):
    """正常存盘返相对路径。"""
    monkeypatch.setattr(server, "_HERE", tmp_path)
    files = [_fake_file(_png_bytes(), "a.png"), _fake_file(_png_bytes(), "b.png")]
    paths = server._save_uploaded_screenshots(files)
    assert len(paths) == 2
    for p in paths:
        assert p.startswith("screenshots/")
        assert (tmp_path / p).exists()


def test_save_uploaded_screenshots_no_files():
    """无文件 → ValueError。"""
    with pytest.raises(ValueError, match="未收到截图文件"):
        server._save_uploaded_screenshots([])


def test_save_uploaded_screenshots_count_exceeds_20():
    """超 20 张 → ValueError。"""
    files = [_fake_file(_png_bytes(), f"s{i}.png") for i in range(21)]
    with pytest.raises(ValueError, match="截图数量须为 1–20 张"):
        server._save_uploaded_screenshots(files)


def test_save_uploaded_screenshots_invalid_mimetype():
    """非 png/jpeg → ValueError。"""
    files = [_fake_file(b"not-image", "x.txt", "text/plain")]
    with pytest.raises(ValueError, match="仅支持 PNG/JPEG 截图"):
        server._save_uploaded_screenshots(files)


def test_save_uploaded_screenshots_size_exceeds_10mb():
    """单文件超 10MB → ValueError。"""
    big = b"x" * (10 * 1024 * 1024 + 1)
    files = [_fake_file(big, "big.png")]
    with pytest.raises(ValueError, match="单张截图不得超过 10MB"):
        server._save_uploaded_screenshots(files)


def test_save_uploaded_screenshots_bad_image():
    """PIL 打不开 → ValueError。"""
    files = [_fake_file(b"not-image-data", "bad.png")]
    with pytest.raises(ValueError, match="截图无法打开"):
        server._save_uploaded_screenshots(files)


# ---- _parse_docx_desc ----

def test_parse_docx_desc_wiki_node_ok():
    """wiki 节点 → resolve → obj_type=docx → read → extract。"""
    with mock.patch.object(server.feishu_client, "parse_wiki_url", return_value="wiki_tok"):
        with mock.patch.object(server.feishu_client, "resolve_wiki_node", return_value=("docx", "doc_tok")):
            with mock.patch.object(server.feishu_client, "read_docx", return_value=[{"block_type": 1}]):
                with mock.patch.object(server.doc_parser, "extract", return_value={"description": "描述"}):
                    desc = server._parse_docx_desc("https://xxx.feishu.cn/wiki/KItQwk")
                    assert desc == "描述"


def test_parse_docx_desc_wiki_node_not_docx():
    """obj_type 非 docx → 空串。"""
    with mock.patch.object(server.feishu_client, "parse_wiki_url", return_value="wiki_tok"):
        with mock.patch.object(server.feishu_client, "resolve_wiki_node", return_value=("sheet", "sheet_tok")):
            desc = server._parse_docx_desc("https://xxx.feishu.cn/wiki/KItQwk")
            assert desc == ""


def test_parse_docx_desc_direct_docx_ok():
    """docx 直链 → 直接 read。"""
    with mock.patch.object(server.feishu_client, "parse_wiki_url", return_value=""):
        with mock.patch.object(server.feishu_client, "parse_docx_url", return_value="doc_id"):
            with mock.patch.object(server.feishu_client, "read_docx", return_value=[{"block_type": 1}]):
                with mock.patch.object(server.doc_parser, "extract", return_value={"description": "D"}):
                    desc = server._parse_docx_desc("https://xxx.feishu.cn/docx/ABC123")
                    assert desc == "D"


def test_parse_docx_desc_feishu_error_returns_empty():
    """飞书 API 异常 → 空串。"""
    with mock.patch.object(server.feishu_client, "parse_wiki_url", side_effect=RuntimeError("API 挂了")):
        desc = server._parse_docx_desc("https://xxx.feishu.cn/wiki/X")
        assert desc == ""


# ---- POST /api/projects/create ----

def test_create_project_missing_fields(client):
    """缺必填字段 → 400。"""
    r = client.post("/api/projects/create", data={"docx_url": "http://x"})
    assert r.status_code == 400
    assert r.get_json()["error"] == "缺少必填字段"


def test_create_project_docx_parse_failed(client):
    """文档解析返空 → 400。"""
    with mock.patch.object(server, "_parse_docx_desc", return_value=""):
        r = client.post("/api/projects/create", data={
            "docx_url": "http://x",
            "project_name": "test",
            "files": (_fake_file(_png_bytes(), "a.png"),),
        })
        assert r.status_code == 400
        assert "文档解析失败或为空" in r.get_json()["error"]


def test_create_project_screenshot_validation_failed(client):
    """截图校验抛 ValueError → 400。"""
    with mock.patch.object(server, "_parse_docx_desc", return_value="desc"):
        with mock.patch.object(server, "_save_uploaded_screenshots", side_effect=ValueError("太大")):
            r = client.post("/api/projects/create", data={
                "docx_url": "http://x",
                "project_name": "test",
                "files": (_fake_file(b"x", "a.png"),),
            })
            assert r.status_code == 400
            assert "太大" in r.get_json()["error"]


def test_create_project_disk_write_failed(client, tmp_path, monkeypatch):
    """磁盘写失败 → 500。"""
    monkeypatch.setattr(server, "_HERE", tmp_path)
    monkeypatch.setattr(server, "_PROJECTS", tmp_path / "projects")
    (tmp_path / "screenshots").mkdir()
    (tmp_path / "screenshots" / "a.png").write_bytes(_png_bytes())
    with mock.patch.object(server, "_parse_docx_desc", return_value="desc"):
        with mock.patch.object(server, "_save_uploaded_screenshots", return_value=["screenshots/a.png"]):
            with mock.patch.object(server.slogan, "generate", return_value=["S"]):
                # 项目 JSON 落盘 open 失败模拟磁盘满
                with mock.patch.object(Path, "open", side_effect=OSError("磁盘满")):
                    r = client.post("/api/projects/create", data={
                        "docx_url": "http://x",
                        "project_name": "test",
                        "files": (_fake_file(_png_bytes(), "a.png"),),
                    })
                    assert r.status_code == 500
                    assert "项目保存失败" in r.get_json()["error"]


def test_create_project_ok(client, tmp_path, monkeypatch):
    """成功路径：落盘 + 返回 project_id。"""
    monkeypatch.setattr(server, "_HERE", tmp_path)
    monkeypatch.setattr(server, "_PROJECTS", tmp_path / "projects")
    (tmp_path / "projects").mkdir()
    (tmp_path / "screenshots").mkdir()
    # mock 截图已存到磁盘（_save_uploaded_screenshots 返相对路径）
    (tmp_path / "screenshots" / "a.png").write_bytes(_png_bytes())
    with mock.patch.object(server, "_parse_docx_desc", return_value="App 描述"):
        with mock.patch.object(server, "_save_uploaded_screenshots", return_value=["screenshots/a.png"]):
            with mock.patch.object(server.slogan, "generate", return_value=["Slogan 1"]):
                r = client.post("/api/projects/create", data={
                    "docx_url": "http://feishu.cn/docx/ABC",
                    "project_name": "测试产品",
                    "files": (_fake_file(_png_bytes(), "a.png"),),
                })
                assert r.status_code == 200
                data = r.get_json()
                assert data["ok"] is True
                assert "project_id" in data
                assert data["message"] == "项目创建成功"
                # 验证落盘内容
                pid = data["project_id"]
                proj_file = tmp_path / "projects" / f"{pid}.json"
                assert proj_file.exists()
                proj = json.loads(proj_file.read_text(encoding="utf-8"))
                assert proj["project_name"] == "测试产品"
                assert proj["app_desc"] == "App 描述"
                assert proj["slogan"] == "Slogan 1"
                assert proj["slogans"] == ["Slogan 1"]
                assert proj["screenshots"] == ["screenshots/a.png"]
                assert proj["canvas"] == {"w": 1290, "h": 2796}
