"""tests/test_logo_api.py：Logo API 端点测试。

覆盖 plan logo-05 验收：
- 参数校验：批量生成 project_ids / variants，选择 variant。
- 参数优先级：项目级 theme/mode/requirement > 批量默认 > 系统默认。
- 任务创建：批量生成立即返回 job_id，不在请求线程等待 bridge。
- 无效项目：不存在的项目返回 404。
- 选择/撤销：需完整产物才可选，撤销幂等。
- 资源越权：只允许 outputs/<pid>/logo/v<N>/{logo,splash}.png 白名单。
- 下载 ZIP：只含已确认版本的两张素材，内部固定命名 Logo/icon.png、Logo/splash.png。
- 编辑不触发模型：splash_edit 只落盘参数、不调 AI。
"""
from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path
from unittest.mock import patch

import pytest
from PIL import Image

import config
import app as app_module
from app import app as flask_app
from core import project_store


@pytest.fixture
def client(tmp_path, monkeypatch):
    """Flask 测试客户端 + 临时隔离上传/输出目录。"""
    uploads = tmp_path / "uploads"
    outputs = tmp_path / "outputs"
    uploads.mkdir()
    outputs.mkdir()
    monkeypatch.setattr(config, "UPLOADS_DIR", uploads)
    monkeypatch.setattr(config, "OUTPUT_DIR", outputs)

    flask_app.config["TESTING"] = True
    with flask_app.test_client() as c:
        yield c


@pytest.fixture
def projects(client):
    """建两个测试项目，返回 [(pid, name), ...]。"""
    out = []
    for i, name in enumerate(["TestApp1", "TestApp2"], 1):
        pid = f"test{i:03d}"
        pdir = config.UPLOADS_DIR / pid
        pdir.mkdir()
        meta = {
            "id": pid,
            "name": name,
            "type": "App",
            "description": f"描述 {name}",
            "created": 1234567890.0,
            "updated": 1234567890.0,
            "pages": [
                {"index": 1, "page": "图1", "title": "标题1", "file": "src_1.png"},
            ],
        }
        (pdir / "meta.json").write_text(
            json.dumps(meta, ensure_ascii=False), encoding="utf-8"
        )
        out.append((pid, name))
    return out


def _make_logo_version(pid: str, variant: int, with_splash: bool = True) -> Path:
    """建假 Logo 版本目录 + 产物 + meta.json。"""
    vdir = config.OUTPUT_DIR / pid / "logo" / f"v{variant}"
    vdir.mkdir(parents=True, exist_ok=True)

    logo_path = vdir / "logo.png"
    Image.new("RGBA", (512, 512), (255, 0, 0, 255)).save(logo_path, "PNG")

    files = {"logo": str(logo_path)}
    if with_splash:
        splash_path = vdir / "splash.png"
        Image.new("RGB", (1284, 2778), (0, 0, 255)).save(splash_path, "PNG")
        files["splash"] = str(splash_path)

    meta = {
        "job_id": "test_job",
        "project_id": pid,
        "variant": variant,
        "app_name": f"App {pid}",
        "theme": "modern",
        "mode": "light",
        "created_at": 1234567890.0,
        "files": files,
        "logo_status": "success",
        "splash_status": "success" if with_splash else "failed",
        "logo_prompt": "test prompt",
    }
    (vdir / "meta.json").write_text(
        json.dumps(meta, ensure_ascii=False), encoding="utf-8"
    )
    return vdir


# ---------- 列表与详情 ----------

def test_logo_projects_list(client, projects):
    pid1, name1 = projects[0]
    pid2, name2 = projects[1]
    _make_logo_version(pid1, 1)
    project_store.select_logo_variant(pid1, 1)

    resp = client.get("/api/logo/projects")
    assert resp.status_code == 200
    data = resp.get_json()
    assert len(data["projects"]) == 2

    p1 = next(p for p in data["projects"] if p["id"] == pid1)
    assert p1["name"] == name1
    assert p1["has_logo"] is True
    assert p1["selected_variant"] == 1
    assert len(p1["versions"]) == 1
    assert p1["versions"][0]["logo_url"] == f"{pid1}/logo/v1/logo.png"

    p2 = next(p for p in data["projects"] if p["id"] == pid2)
    assert p2["has_logo"] is False
    assert p2["selected_variant"] is None


def test_logo_projects_search(client, projects):
    pid1, _ = projects[0]
    _make_logo_version(pid1, 1)

    resp = client.get("/api/logo/projects?q=testapp1")
    assert resp.status_code == 200
    data = resp.get_json()
    assert len(data["projects"]) == 1
    assert data["projects"][0]["id"] == pid1


def test_logo_projects_status_filter(client, projects):
    pid1, _ = projects[0]
    pid2, _ = projects[1]
    _make_logo_version(pid1, 1)

    resp = client.get("/api/logo/projects?status=has_generated")
    assert {p["id"] for p in resp.get_json()["projects"]} == {pid1}

    resp = client.get("/api/logo/projects?status=no_logo")
    assert {p["id"] for p in resp.get_json()["projects"]} == {pid2}


def test_logo_project_detail(client, projects):
    pid, name = projects[0]
    _make_logo_version(pid, 1)
    _make_logo_version(pid, 2)
    project_store.select_logo_variant(pid, 1)

    resp = client.get(f"/api/logo/project/{pid}")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["ok"] is True
    assert data["project"]["name"] == name
    assert data["logo"]["selected_variant"] == 1
    assert len(data["logo"]["versions"]) == 2

    v1 = next(v for v in data["logo"]["versions"] if v["variant"] == 1)
    assert v1["status"] == "selected"
    assert v1["logo_prompt"] == "test prompt"


def test_logo_project_detail_not_found(client):
    resp = client.get("/api/logo/project/nonexistent")
    assert resp.status_code == 404


def test_logo_project_detail_restores_retry_job_without_version(client, projects):
    """Logo 阶段失败无版本目录时，刷新详情仍能恢复重试任务。"""
    pid, _ = projects[0]
    job_id = "retryable-logo-job"
    app_module.JOBS[job_id] = {
        "id": job_id,
        "kind": "logo",
        "created_at": 10,
        "_logo_items": [{"project_id": pid, "variant": 1}],
        "_logo_result": {"items": [{
            "project_id": pid,
            "variant": 1,
            "logo_status": "failed",
            "splash_status": "skipped",
            "error": {"retryable": True},
        }]},
    }
    try:
        resp = client.get(f"/api/logo/project/{pid}")
        assert resp.status_code == 200
        assert resp.get_json()["logo"]["retry_job_id"] == job_id
    finally:
        app_module.JOBS.pop(job_id, None)


# ---------- 批量生成：参数校验 + 优先级 + 任务创建 ----------

def test_logo_batch_generate_empty_ids(client, projects):
    resp = client.post("/api/logo/batch_generate", json={"project_ids": []})
    assert resp.status_code == 400


def test_logo_batch_generate_invalid_variants(client, projects):
    pid, _ = projects[0]
    resp = client.post("/api/logo/batch_generate",
                       json={"project_ids": [pid], "variants": 0})
    assert resp.status_code == 400
    resp = client.post("/api/logo/batch_generate",
                       json={"project_ids": [pid], "variants": 11})  # > 10
    assert resp.status_code == 400


def test_logo_batch_generate_no_prompt_or_path_accepted(client, projects):
    """API 不接受客户端传入 prompt / 文件路径 / bridge 命令。"""
    pid, _ = projects[0]
    captured = {}

    def fake_start(job_id, items):
        captured["items"] = items

    with patch.object(app_module, "start_logo_job", side_effect=fake_start):
        resp = client.post("/api/logo/batch_generate", json={
            "project_ids": [pid],
            "variants": 1,
            "theme": "cartoon",
            "mode": "direct",
            # 尝试注入 prompt / 路径 / 命令 —— 应被忽略
            "prompt": "恶意 prompt",
            "logo_path": "/etc/passwd",
            "bridge_command": "rm -rf /",
        })
    assert resp.status_code == 200
    assert "job_id" in resp.get_json()

    # 构建的 item 不含任何 prompt / 路径 / 命令字段
    item = captured["items"][0]
    assert "prompt" not in item
    assert "logo_path" not in item
    assert "bridge_command" not in item
    assert item["project_id"] == pid


def test_logo_batch_generate_priority(client, projects):
    """参数优先级：项目级 > 批量默认。"""
    pid, name = projects[0]
    # 设项目级 theme（覆盖批量默认）
    project_store.set_logo_overrides(pid, theme="beauty")
    project_store.update_logo_requirement(pid, "项目要求文本")
    captured = {}

    def fake_start(job_id, items):
        captured["items"] = items

    with patch.object(app_module, "start_logo_job", side_effect=fake_start):
        resp = client.post("/api/logo/batch_generate", json={
            "project_ids": [pid],
            "variants": 1,
            "theme": "cartoon",   # 应被项目级覆盖
            "mode": "llm",        # 项目未设 → 用批量默认
        })
    assert resp.status_code == 200
    item = captured["items"][0]
    assert item["theme"] == "beauty"           # 项目级优先
    assert item["mode"] == "llm"                # 回落批量默认
    assert item["logo_requirement"] == "项目要求文本"
    assert item["splash"] is True
    assert item["app_name"] == name
    assert item["description"] == f"描述 {name}"


def test_logo_batch_generate_bridge_defaults(client, projects):
    """未传主题/模式时仍构建 bridge 可接受的完整请求。"""
    pid, _ = projects[0]
    captured = {}

    def fake_start(job_id, items):
        captured["items"] = items

    with patch.object(app_module, "start_logo_job", side_effect=fake_start):
        resp = client.post("/api/logo/batch_generate", json={
            "project_ids": [pid], "variants": 1,
        })
    assert resp.status_code == 200
    item = captured["items"][0]
    assert item["theme"] == "cartoon"
    assert item["mode"] == "direct"
    assert "logo_requirement" in item
    assert item["splash"] is True
    assert "requirement" not in item
    assert "generate_splash" not in item


def test_logo_batch_generate_ignores_stale_project_enums(client, projects):
    """历史自由文本覆盖值不应阻塞新版枚举生成。"""
    pid, _ = projects[0]
    project_store.set_logo_overrides(pid, theme="旧主题", mode="旧模式")
    captured = {}

    def fake_start(job_id, items):
        captured["items"] = items

    with patch.object(app_module, "start_logo_job", side_effect=fake_start):
        resp = client.post("/api/logo/batch_generate", json={
            "project_ids": [pid], "theme": "word", "mode": "llm",
        })
    assert resp.status_code == 200
    assert captured["items"][0]["theme"] == "word"
    assert captured["items"][0]["mode"] == "llm"


@pytest.mark.parametrize("field,value", [
    ("theme", "unknown"),
    ("mode", "unknown"),
])
def test_logo_batch_generate_rejects_invalid_bridge_enum(client, projects, field, value):
    pid, _ = projects[0]
    with patch.object(app_module, "start_logo_job") as mock_start:
        resp = client.post("/api/logo/batch_generate", json={
            "project_ids": [pid], field: value,
        })
    assert resp.status_code == 400
    mock_start.assert_not_called()


def test_logo_batch_generate_multiple_variants(client, projects):
    """N 个方案 × M 个项目 = N×M items。"""
    pid1, _ = projects[0]
    pid2, _ = projects[1]
    captured = {}

    def fake_start(job_id, items):
        captured["items"] = items

    with patch.object(app_module, "start_logo_job", side_effect=fake_start):
        resp = client.post("/api/logo/batch_generate", json={
            "project_ids": [pid1, pid2],
            "variants": 3,
        })
    assert resp.status_code == 200
    assert len(captured["items"]) == 6  # 2 项目 × 3 方案
    variants = sorted(it["variant"] for it in captured["items"] if it["project_id"] == pid1)
    assert variants == [1, 2, 3]


def test_logo_batch_generate_appends_to_existing_variants(client, projects):
    """再次生成时必须追加版本号，不能覆盖历史方案。"""
    pid, _ = projects[0]
    _make_logo_version(pid, 1)
    _make_logo_version(pid, 2)
    captured = {}

    def fake_start(job_id, items):
        captured["items"] = items

    with patch.object(app_module, "start_logo_job", side_effect=fake_start):
        resp = client.post("/api/logo/batch_generate", json={
            "project_ids": [pid],
            "variants": 2,
        })
    assert resp.status_code == 200
    assert [item["variant"] for item in captured["items"]] == [3, 4]


def test_logo_batch_generate_skips_invalid_project(client, projects):
    """混入不存在项目：跳过，只用有效项目。"""
    pid, _ = projects[0]
    captured = {}

    def fake_start(job_id, items):
        captured["items"] = items

    with patch.object(app_module, "start_logo_job", side_effect=fake_start):
        resp = client.post("/api/logo/batch_generate", json={
            "project_ids": [pid, "nonexistent"],
            "variants": 1,
        })
    assert resp.status_code == 200
    pids = {it["project_id"] for it in captured["items"]}
    assert pids == {pid}


def test_logo_batch_generate_all_invalid(client, projects):
    """全部项目无效 → 400。"""
    with patch.object(app_module, "start_logo_job"):
        resp = client.post("/api/logo/batch_generate", json={
            "project_ids": ["nope1", "nope2"],
            "variants": 1,
        })
    assert resp.status_code == 400


def test_logo_batch_generate_runtime_error(client, projects):
    """部署不全 → validate_runtime 抛错 → 503。"""
    from core import logo_runtime
    pid, _ = projects[0]

    def raise_runtime(job_id, items):
        raise logo_runtime.LogoRuntimeError("部署缺失")

    with patch.object(app_module, "start_logo_job", side_effect=raise_runtime):
        resp = client.post("/api/logo/batch_generate", json={
            "project_ids": [pid],
            "variants": 1,
        })
    assert resp.status_code == 503


def test_logo_refine_creates_new_edit_variant(client, projects):
    """二次优化以当前 Logo 为参考，创建新版本且不改变已选方案。"""
    pid, _ = projects[0]
    source_dir = _make_logo_version(pid, 1)
    project_store.select_logo_variant(pid, 1)
    captured = {}

    def fake_start(job_id, items):
        captured["items"] = items

    with patch.object(app_module, "start_logo_job", side_effect=fake_start):
        resp = client.post(f"/api/logo/project/{pid}/refine", json={
            "variant": 1,
            "instruction": "把背景改成更清爽的薄荷绿，保留主体",
        })
    assert resp.status_code == 200
    assert resp.get_json()["variant"] == 2
    item = captured["items"][0]
    assert item["variant"] == 2
    assert item["source_variant"] == 1
    assert item["mode"] == "edit"
    assert item["splash"] is True
    assert item["edit_instruction"] == "把背景改成更清爽的薄荷绿，保留主体"
    assert Path(item["reference_logo_path"]) == (source_dir / "logo.png").resolve()
    assert project_store.get_selected_logo_variant(pid) == 1


def test_logo_refine_allows_empty_instruction(client, projects):
    pid, _ = projects[0]
    _make_logo_version(pid, 1)
    captured = {}
    with patch.object(
        app_module, "start_logo_job",
        side_effect=lambda job_id, items: captured.update(items=items),
    ):
        resp = client.post(f"/api/logo/project/{pid}/refine", json={
            "variant": 1, "instruction": "",
        })
    assert resp.status_code == 200
    assert captured["items"][0]["edit_instruction"] == ""


def test_logo_refine_rejects_missing_source(client, projects):
    pid, _ = projects[0]
    with patch.object(app_module, "start_logo_job") as mock_start:
        resp = client.post(f"/api/logo/project/{pid}/refine", json={"variant": 99})
    assert resp.status_code == 404
    mock_start.assert_not_called()


def test_logo_refine_rejects_long_instruction(client, projects):
    pid, _ = projects[0]
    _make_logo_version(pid, 1)
    resp = client.post(f"/api/logo/project/{pid}/refine", json={
        "variant": 1, "instruction": "x" * 2001,
    })
    assert resp.status_code == 400


def test_logo_job_poll(client, projects):
    """任务轮询接口。"""
    pid, _ = projects[0]

    real_ids = []

    def fake_start(job_id, items):
        real_ids.append(job_id)
        app_module._register_job({
            "id": job_id,
            "kind": "logo",
            "status": "running",
            "created_at": 1.0,
            "total": 1,
            "done": 0,
            "current": None,
            "items": [],
        })

    with patch.object(app_module, "start_logo_job", side_effect=fake_start):
        resp = client.post("/api/logo/batch_generate", json={
            "project_ids": [pid], "variants": 1,
        })
    job_id = resp.get_json()["job_id"]

    resp = client.get(f"/api/logo/job/{job_id}")
    assert resp.status_code == 200
    assert resp.get_json()["kind"] == "logo"

    # 不存在的任务
    assert client.get("/api/logo/job/nope").status_code == 404


# ---------- 选择 / 撤销 ----------

def test_logo_select_success(client, projects):
    pid, _ = projects[0]
    _make_logo_version(pid, 1)

    resp = client.post(f"/api/logo/project/{pid}/select", json={"variant": 1})
    assert resp.status_code == 200
    assert resp.get_json()["selected_variant"] == 1
    assert project_store.get_selected_logo_variant(pid) == 1


def test_logo_select_incomplete_version(client, projects):
    """缺 splash 的版本不可选。"""
    pid, _ = projects[0]
    _make_logo_version(pid, 1, with_splash=False)

    resp = client.post(f"/api/logo/project/{pid}/select", json={"variant": 1})
    assert resp.status_code == 404


def test_logo_select_missing_variant(client, projects):
    pid, _ = projects[0]
    resp = client.post(f"/api/logo/project/{pid}/select", json={})
    assert resp.status_code == 400


def test_logo_select_invalid_variant(client, projects):
    pid, _ = projects[0]
    resp = client.post(f"/api/logo/project/{pid}/select", json={"variant": "abc"})
    assert resp.status_code == 400


def test_logo_clear_selection(client, projects):
    pid, _ = projects[0]
    _make_logo_version(pid, 1)
    project_store.select_logo_variant(pid, 1)

    resp = client.post(f"/api/logo/project/{pid}/clear_selection", json={})
    assert resp.status_code == 200
    assert project_store.get_selected_logo_variant(pid) is None

    # 幂等：再次撤销仍成功
    resp = client.post(f"/api/logo/project/{pid}/clear_selection", json={})
    assert resp.status_code == 200


def test_logo_clear_selection_no_project(client):
    resp = client.post("/api/logo/project/nonexistent/clear_selection", json={})
    assert resp.status_code == 404


# ---------- 启动图编辑（不触发模型） ----------

def test_logo_splash_edit_save_and_load(client, projects):
    """保存编辑参数只落盘、不调 AI。"""
    pid, _ = projects[0]
    _make_logo_version(pid, 1)

    # 保存
    resp = client.post(f"/api/logo/project/{pid}/splash_edit", json={
        "variant": 1,
        "x": 0.4,
        "y": 0.6,
        "width_ratio": 0.8,
        "corner_ratio": 0.15,
        "shadow": False,
    })
    assert resp.status_code == 200
    assert resp.get_json()["params"]["x"] == 0.4

    # 读回
    resp = client.get(f"/api/logo/project/{pid}/splash_edit?variant=1")
    assert resp.status_code == 200
    params = resp.get_json()["params"]
    assert params["x"] == 0.4
    assert params["width_ratio"] == 0.8
    assert params["shadow"] is False

    # 落盘文件存在
    edit_file = config.OUTPUT_DIR / pid / "logo" / "v1" / "splash_edit.json"
    assert edit_file.exists()


def test_logo_splash_edit_accepts_variant_in_json_body(client, projects):
    """前端保存请求将 variant 与编辑参数一起放入 JSON body。"""
    pid, _ = projects[0]
    _make_logo_version(pid, 1)

    resp = client.post(f"/api/logo/project/{pid}/splash_edit", json={
        "variant": 1, "x": 0.5, "y": 0.5,
    })
    assert resp.status_code == 200


def test_logo_splash_edit_get_default(client, projects):
    """未编辑过返回默认值。"""
    pid, _ = projects[0]
    _make_logo_version(pid, 1)

    resp = client.get(f"/api/logo/project/{pid}/splash_edit?variant=1")
    assert resp.status_code == 200
    params = resp.get_json()["params"]
    assert "x" in params and "width_ratio" in params


def test_logo_splash_edit_invalid_version(client, projects):
    """版本不存在 → 保存失败。"""
    pid, _ = projects[0]
    resp = client.post(f"/api/logo/project/{pid}/splash_edit", json={
        "variant": 99, "x": 0.5, "y": 0.5,
    })
    assert resp.status_code == 400


def test_logo_splash_edit_does_not_call_ai(client, projects):
    """编辑参数保存全程不触及 bridge / AI。"""
    pid, _ = projects[0]
    _make_logo_version(pid, 1)

    with patch.object(app_module, "start_logo_job") as mock_start:
        resp = client.post(f"/api/logo/project/{pid}/splash_edit", json={
            "variant": 1, "x": 0.5, "y": 0.5,
        })
    assert resp.status_code == 200
    mock_start.assert_not_called()


# ---------- 重试失败方案 ----------

def test_logo_retry_failed_items(client, projects):
    """从上次任务提取 retryable 失败项，起新任务。"""
    pid, _ = projects[0]

    # 登记一个「有失败项」的完成任务
    original_items = [
        {"project_id": pid, "variant": 1, "app_name": "App", "description": "d"},
        {"project_id": pid, "variant": 2, "app_name": "App", "description": "d"},
    ]
    result = {
        "items": [
            {"project_id": pid, "variant": 1, "logo_status": "success"},
            {"project_id": pid, "variant": 2, "logo_status": "failed",
             "error": {"code": "gen_error", "message": "失败", "retryable": True}},
        ]
    }
    app_module._register_job({
        "id": "prev_job", "kind": "logo", "status": "done",
        "created_at": 1.0, "total": 2, "done": 2, "current": None, "items": [],
        "_logo_items": original_items, "_logo_result": result,
    })

    captured = {}

    def fake_start(job_id, items):
        captured["items"] = items

    with patch.object(app_module, "start_logo_job", side_effect=fake_start):
        resp = client.post(f"/api/logo/project/{pid}/retry",
                           json={"job_id": "prev_job"})
    assert resp.status_code == 200
    assert "job_id" in resp.get_json()
    # 只重试失败的 variant 2
    assert len(captured["items"]) == 1
    assert captured["items"][0]["variant"] == 2


def test_logo_retry_no_failed_items(client, projects):
    """全部成功 → 无可重试 → 400。"""
    pid, _ = projects[0]
    result = {"items": [{"project_id": pid, "variant": 1, "logo_status": "success"}]}
    app_module._register_job({
        "id": "prev_job2", "kind": "logo", "status": "done",
        "created_at": 1.0, "total": 1, "done": 1, "current": None, "items": [],
        "_logo_items": [{"project_id": pid, "variant": 1}], "_logo_result": result,
    })

    with patch.object(app_module, "start_logo_job"):
        resp = client.post(f"/api/logo/project/{pid}/retry",
                           json={"job_id": "prev_job2"})
    assert resp.status_code == 400


def test_logo_retry_missing_job_id(client, projects):
    pid, _ = projects[0]
    resp = client.post(f"/api/logo/project/{pid}/retry", json={})
    assert resp.status_code == 400


def test_logo_retry_job_not_found(client, projects):
    pid, _ = projects[0]
    resp = client.post(f"/api/logo/project/{pid}/retry",
                       json={"job_id": "nonexistent"})
    assert resp.status_code == 404


# ---------- 资源访问越权 ----------

def test_logo_serve_valid_resource(client, projects):
    pid, _ = projects[0]
    _make_logo_version(pid, 1)

    resp = client.get(f"/outputs/{pid}/logo/v1/logo.png")
    assert resp.status_code == 200
    resp = client.get(f"/outputs/{pid}/logo/v1/splash.png")
    assert resp.status_code == 200


def test_logo_serve_rejects_non_whitelist_file(client, projects):
    """logo 目录下非白名单文件（meta.json）被拒。"""
    pid, _ = projects[0]
    _make_logo_version(pid, 1)

    # meta.json 存在但不在白名单
    resp = client.get(f"/outputs/{pid}/logo/v1/meta.json")
    assert resp.status_code == 403


def test_logo_serve_rejects_traversal(client, projects):
    """目录穿越被拒。"""
    pid, _ = projects[0]
    _make_logo_version(pid, 1)

    resp = client.get(f"/outputs/{pid}/logo/v1/../../../etc/passwd")
    assert resp.status_code in (403, 404)


def test_logo_serve_rejects_wrong_depth(client, projects):
    """logo 路径深度不对被拒。"""
    pid, _ = projects[0]
    _make_logo_version(pid, 1)

    # 少一层
    resp = client.get(f"/outputs/{pid}/logo/logo.png")
    assert resp.status_code == 403


# ---------- 下载 ZIP ----------

def test_logo_download_selected(client, projects):
    """下载选中版本，ZIP 内固定命名 Logo/icon.png、Logo/splash.png。"""
    pid, _ = projects[0]
    _make_logo_version(pid, 1)
    project_store.select_logo_variant(pid, 1)

    resp = client.get(f"/api/logo/project/{pid}/download")
    assert resp.status_code == 200
    assert resp.mimetype == "application/zip"

    zf = zipfile.ZipFile(io.BytesIO(resp.data))
    names = set(zf.namelist())
    assert names == {"Logo/icon.png", "Logo/splash.png"}


def test_logo_download_explicit_variant(client, projects):
    pid, _ = projects[0]
    _make_logo_version(pid, 1)
    _make_logo_version(pid, 2)

    resp = client.get(f"/api/logo/project/{pid}/download?variant=2")
    assert resp.status_code == 200
    zf = zipfile.ZipFile(io.BytesIO(resp.data))
    assert set(zf.namelist()) == {"Logo/icon.png", "Logo/splash.png"}


def test_logo_download_no_selection(client, projects):
    """未选中且未指定 variant → 404。"""
    pid, _ = projects[0]
    _make_logo_version(pid, 1)

    resp = client.get(f"/api/logo/project/{pid}/download")
    assert resp.status_code == 404


def test_logo_download_missing_splash(client, projects):
    """缺 splash → 404（下载要求完整两张）。"""
    pid, _ = projects[0]
    _make_logo_version(pid, 1, with_splash=False)

    resp = client.get(f"/api/logo/project/{pid}/download?variant=1")
    assert resp.status_code == 404


def test_logo_download_invalid_variant(client, projects):
    pid, _ = projects[0]
    resp = client.get(f"/api/logo/project/{pid}/download?variant=abc")
    assert resp.status_code == 400


# ---------- Logo 与上包联动（logo-07） ----------

def test_uploader_logo_variant_helper_confirmed(client, projects):
    """选中且完整的 Logo：_uploader_logo_variant 返回版本号。"""
    pid, _ = projects[0]
    _make_logo_version(pid, 1)
    project_store.select_logo_variant(pid, 1)
    assert app_module._uploader_logo_variant(pid) == 1


def test_uploader_logo_variant_helper_not_selected(client, projects):
    """已生成但未选中 → None（未确认不算可下载）。"""
    pid, _ = projects[0]
    _make_logo_version(pid, 1)
    assert app_module._uploader_logo_variant(pid) is None


def test_uploader_logo_variant_helper_incomplete(client, projects):
    """选中版本缺 splash（部分失败）→ None（不完整不纳入）。"""
    pid, _ = projects[0]
    _make_logo_version(pid, 1)
    project_store.select_logo_variant(pid, 1)
    # 删掉 splash 模拟素材缺失
    (config.OUTPUT_DIR / pid / "logo" / "v1" / "splash.png").unlink()
    assert app_module._uploader_logo_variant(pid) is None


def test_uploader_logo_variant_helper_no_logo(client, projects):
    """历史无 Logo 数据 → None，平稳回落不报错。"""
    pid, _ = projects[0]
    assert app_module._uploader_logo_variant(pid) is None


def test_uploader_asset_flags_with_logo(client, projects):
    """_uploader_asset_flags 汇总：确认 Logo 后 assets 含 logo。"""
    pid, _ = projects[0]
    _make_logo_version(pid, 1)
    project_store.select_logo_variant(pid, 1)
    flags = app_module._uploader_asset_flags(pid)
    assert flags["store_confirmed"] is True
    assert flags["logo_confirmed"] is True
    assert flags["logo_variant"] == 1
    assert flags["assets"] == ["store", "logo"]


def test_uploader_asset_flags_without_logo(client, projects):
    """无已确认 Logo：assets 只含 store。"""
    pid, _ = projects[0]
    flags = app_module._uploader_asset_flags(pid)
    assert flags["logo_confirmed"] is False
    assert flags["assets"] == ["store"]
