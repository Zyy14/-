from __future__ import annotations

from core.batch_import import parse_titles_text


def test_parse_basic_block():
    """标准单块：App 名 + 图1~4，归一化 key，4 元素标题列表。"""
    text = """MyApp
图1：第一张
图2：第二张
图3：第三张
图4：第四张"""
    result, _pkg = parse_titles_text(text)
    assert result == {"myapp": ["第一张", "第二张", "第三张", "第四张"]}


def test_parse_multiple_blocks():
    """多块：空行分隔的两个 App 各自成块。"""
    text = """AppOne
图1：一
图2：二

AppTwo
图1：壹
图2：贰"""
    result, _pkg = parse_titles_text(text)
    assert result == {
        "appone": ["一", "二", "", ""],
        "apptwo": ["壹", "贰", "", ""],
    }


def test_parse_case_and_space_insensitive_key():
    """App 名归一化：大小写 + 首尾空格统一。"""
    text = """  Cool App
图1：x"""
    result, _pkg = parse_titles_text(text)
    assert result == {"cool app": ["x", "", "", ""]}


def test_parse_english_colon():
    """兼容英文冒号。"""
    text = """App
图1:hello
图2:world"""
    result, _pkg = parse_titles_text(text)
    assert result == {"app": ["hello", "world", "", ""]}


def test_parse_missing_pages_left_empty():
    """缺图：未提供的页留空字符串。"""
    text = """App
图2：只有第二张"""
    result, _pkg = parse_titles_text(text)
    assert result == {"app": ["", "只有第二张", "", ""]}


def test_parse_empty_text():
    """空文本：返回空 dict + 空 package_map。"""
    assert parse_titles_text("") == ({}, {})
    assert parse_titles_text("   \n  \n") == ({}, {})


def test_parse_package_name_chinese_colon():
    """「包名：」行（中文冒号）被解析进 package_map。"""
    text = """MyApp
图1：一
包名：com.example.myapp"""
    titles, packages = parse_titles_text(text)
    assert titles == {"myapp": ["一", "", "", ""]}
    assert packages == {"myapp": "com.example.myapp"}


def test_parse_package_name_english_colon():
    """「包名:」行（英文冒号）被解析进 package_map。"""
    text = """MyApp
包名:com.x.y"""
    _titles, packages = parse_titles_text(text)
    assert packages == {"myapp": "com.x.y"}


def test_parse_no_package_name_block():
    """无「包名：」行的块，package_map 无该键。"""
    text = """AppA
图1：一

AppB
包名：com.b"""
    _titles, packages = parse_titles_text(text)
    assert "appa" not in packages
    assert packages == {"appb": "com.b"}


from core.batch_import import group_files_by_project


def test_group_basic_two_projects():
    """两个子文件夹各成一个项目，按文件名排序取图。"""
    paths = [
        "root/AppA/2.png",
        "root/AppA/1.png",
        "root/AppB/a.jpg",
    ]
    titles = {"appa": ["a1", "a2", "", ""], "appb": ["b1", "", "", ""]}
    out = group_files_by_project(paths, titles)
    projs = {p["name"]: p for p in out["projects"]}
    assert set(projs) == {"AppA", "AppB"}
    assert projs["AppA"]["screenshots"] == ["root/AppA/1.png", "root/AppA/2.png"]
    assert projs["AppA"]["titles"] == ["a1", "a2", "", ""]
    assert projs["AppB"]["screenshots"] == ["root/AppB/a.jpg"]
    assert projs["AppB"]["has_background"] is False


def test_group_excludes_background():
    """background.* 不计入截图，设 has_background 与 background 路径。"""
    paths = [
        "root/App/1.png",
        "root/App/background.png",
        "root/App/2.png",
    ]
    out = group_files_by_project(paths, {})
    p = out["projects"][0]
    assert p["has_background"] is True
    assert p["background"] == "root/App/background.png"
    assert p["screenshots"] == ["root/App/1.png", "root/App/2.png"]


def test_group_caps_at_four_screenshots():
    """超过 4 张取前 4（按文件名排序），并记 warning。"""
    paths = [f"root/App/{i}.png" for i in range(1, 7)]  # 1..6
    out = group_files_by_project(paths, {})
    p = out["projects"][0]
    assert p["screenshots"] == [
        "root/App/1.png", "root/App/2.png",
        "root/App/3.png", "root/App/4.png",
    ]
    assert any("App" in w and "4" in w for w in out["warnings"])


def test_group_one_to_three_screenshots_kept():
    """1~3 张也建项目。"""
    paths = ["root/App/only.png"]
    out = group_files_by_project(paths, {})
    assert len(out["projects"]) == 1
    assert out["projects"][0]["screenshots"] == ["root/App/only.png"]


def test_group_zero_screenshots_skipped_with_warning():
    """仅 background、无截图 → 跳过该项目 + warning。"""
    paths = ["root/App/background.png"]
    out = group_files_by_project(paths, {})
    assert out["projects"] == []
    assert any("App" in w for w in out["warnings"])


def test_group_ignores_top_level_and_bad_ext():
    """母文件夹直下散图忽略；非法扩展名忽略并记 warning。"""
    paths = [
        "root/loose.png",        # 段数 2，无子文件夹 → 忽略
        "root/App/notes.txt",    # 非法扩展名 → 忽略 + warning
        "root/App/1.png",
    ]
    out = group_files_by_project(paths, {})
    assert len(out["projects"]) == 1
    assert out["projects"][0]["screenshots"] == ["root/App/1.png"]
    assert any("notes.txt" in w or "格式" in w for w in out["warnings"])


def test_group_missing_titles_warns_and_empties():
    """子文件夹配不到文案：titles 全空 + warning。"""
    paths = ["root/App/1.png"]
    out = group_files_by_project(paths, {})
    assert out["projects"][0]["titles"] == ["", "", "", ""]
    assert any("App" in w and "文案" in w for w in out["warnings"])


def test_group_extra_titles_warns():
    """titles_map 有但文件夹里没有的 App → 文案多余 warning。"""
    paths = ["root/App/1.png"]
    titles = {"app": ["x", "", "", ""], "ghost": ["g", "", "", ""]}
    out = group_files_by_project(paths, titles)
    assert any("ghost" in w for w in out["warnings"])


def test_group_with_package_map_sets_package_name():
    """package_map 给定时，命中包名并入 project 的 package_name；无则空串。"""
    paths = ["root/AppA/1.png", "root/AppB/x.png"]
    titles = {"appa": ["a", "", "", ""], "appb": ["b", "", "", ""]}
    package_map = {"appa": "com.a"}
    out = group_files_by_project(paths, titles, package_map)
    projs = {p["name"]: p for p in out["projects"]}
    assert projs["AppA"]["package_name"] == "com.a"
    assert projs["AppB"]["package_name"] == ""


def test_group_without_package_map_defaults_empty():
    """不传 package_map 时 project 的 package_name 为空串。"""
    paths = ["root/App/1.png"]
    out = group_files_by_project(paths, {})
    assert out["projects"][0]["package_name"] == ""


def test_group_skipped_folder_with_titles_no_spurious_extra_warning():
    """0 截图被跳过的文件夹若有匹配文案，不应再报「文案多余」（文件夹确实存在）。"""
    paths = ["root/App/background.png"]  # 仅 background，0 截图 → 跳过
    titles = {"app": ["x", "", "", ""]}
    out = group_files_by_project(paths, titles)
    assert out["projects"] == []
    # 应有「无有效截图」跳过警告
    assert any("无有效截图" in w for w in out["warnings"])
    # 不应有把 app 当成「未找到对应文件夹」的多余警告
    assert not any("未找到对应文件夹" in w for w in out["warnings"])


# ---------------------------------------------------------------------------
# Task 4: /api/batch_preview endpoint tests
# ---------------------------------------------------------------------------

import json as _json

import app as app_module


def _client():
    """构造 Flask 测试客户端。"""
    app_module.app.config["TESTING"] = True
    return app_module.app.test_client()


def test_batch_preview_returns_match_table():
    """预览：返回每项目截图数/是否配到文案/是否含背景 + warnings。"""
    client = _client()
    payload = {
        "rel_paths": [
            "root/AppA/1.png", "root/AppA/2.png",
            "root/AppA/background.png",
            "root/AppB/x.png",
        ],
        "titles_text": "AppA\n图1：一\n图2：二",
    }
    resp = client.post("/api/batch_preview", json=payload)
    assert resp.status_code == 200
    data = resp.get_json()
    projs = {p["name"]: p for p in data["projects"]}
    assert projs["AppA"]["screenshot_count"] == 2
    assert projs["AppA"]["has_background"] is True
    assert projs["AppA"]["matched_titles"] is True
    assert projs["AppB"]["matched_titles"] is False
    # AppB 配不到文案 → warnings 至少一条
    assert any("AppB" in w for w in data["warnings"])


def test_batch_preview_empty_paths():
    """空路径清单：projects 空，不报 500。"""
    client = _client()
    resp = client.post("/api/batch_preview", json={"rel_paths": [], "titles_text": ""})
    assert resp.status_code == 200
    assert resp.get_json()["projects"] == []


# ---------------------------------------------------------------------------
# Task 5: /api/batch_import endpoint tests
# ---------------------------------------------------------------------------

import io as _io

import config as config_mod


def test_batch_import_creates_projects(tmp_path, monkeypatch):
    """真导入：两个文件夹各建一个项目，src_N 落盘、标题入 meta、background 识别。"""
    # 把 config.UPLOADS_DIR 重定向到 tmp_path，_project_dir 依赖它
    monkeypatch.setattr(config_mod, "UPLOADS_DIR", tmp_path)

    client = _client()
    rel_paths = [
        "root/AppA/1.png",
        "root/AppA/2.png",
        "root/AppA/background.png",
        "root/AppB/x.png",
    ]
    data = {
        "titles_text": "AppA\n图1：一\n图2：二",
        "rel_paths": _json.dumps(rel_paths),
        "files": [
            (_io.BytesIO(b"a"), "1.png"),
            (_io.BytesIO(b"b"), "2.png"),
            (_io.BytesIO(b"bg"), "background.png"),
            (_io.BytesIO(b"c"), "x.png"),
        ],
    }
    resp = client.post(
        "/api/batch_import", data=data, content_type="multipart/form-data"
    )
    assert resp.status_code == 200
    out = resp.get_json()
    names = {p["name"] for p in out["projects"]}
    assert names == {"AppA", "AppB"}

    appa = next(p for p in out["projects"] if p["name"] == "AppA")
    # 标题正确写入每页
    assert [pg["title"] for pg in appa["pages"]] == ["一", "二"]
    # background 字段与 background_source 存在
    assert appa.get("background_source") == "upload"
    assert appa.get("background_global")

    # 文件确实落盘到 tmp_path 下（不写到真实 uploads/）
    pid = appa["id"]
    proj_dir = tmp_path / pid
    assert (proj_dir / "meta.json").exists()
    # src_1.png 与 src_2.png 都落盘
    assert (proj_dir / "src_1.png").exists()
    assert (proj_dir / "src_2.png").exists()
    # background 落盘
    bg_name = appa["background_global"]
    assert (proj_dir / bg_name).exists()

    # meta 结构与 /api/upload 一致：type=App、created/updated 为 float、pages 有 index/page/title/file
    assert appa["type"] == "App"
    assert isinstance(appa["created"], float)
    assert isinstance(appa["updated"], float)
    for pg in appa["pages"]:
        assert {"index", "page", "title", "file"} <= pg.keys()
        # 建项目时写入「四项全开」默认 override，使项目页 UI 显示与批量生成一致。
        # （plan 23 已全链路删除 subtitle 维度，默认 override 只剩四类元素 + 文字开关。）
        assert pg["overrides"] == {
            "stickers": "on",
            "corner_model": "on",
            "screen_replace": "on",
            "headline": "on",
        }


def test_batch_import_no_projects_returns_400():
    """没有任何可建项目 → 400。"""
    client = _client()
    resp = client.post(
        "/api/batch_import",
        data={"titles_text": "", "rel_paths": _json.dumps([])},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 400
    assert "error" in resp.get_json()


def test_batch_import_length_mismatch_returns_400():
    """files 与 rel_paths 数量不一致 → 400，宁可整批拒绝也不错位落盘。"""
    client = _client()
    data = {
        "titles_text": "",
        # 2 条路径，但只上传 1 个文件 → 长度不一致
        "rel_paths": _json.dumps(["root/App/1.png", "root/App/2.png"]),
        "files": [(_io.BytesIO(b"a"), "1.png")],
    }
    resp = client.post(
        "/api/batch_import", data=data, content_type="multipart/form-data"
    )
    assert resp.status_code == 400
    assert "error" in resp.get_json()
