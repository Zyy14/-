# tests/test_model_studio_api.py
"""模特工坊 Blueprint 冒烟：projects 空列表 / upload 建项目 / 缺主题报错。"""
from __future__ import annotations

import io
import pytest
from PIL import Image
from flask import Flask

from web.model_studio import bp, MODEL_UPLOADS


@pytest.fixture
def client(tmp_path, monkeypatch):
    # 把存储根指到临时目录，避免污染仓库
    import web.model_studio as ms
    monkeypatch.setattr(ms, "MODEL_UPLOADS", tmp_path / "mu")
    monkeypatch.setattr(ms, "MODEL_OUTPUTS", tmp_path / "mo")
    app = Flask(__name__)
    app.register_blueprint(bp)
    app.config["TESTING"] = True
    return app.test_client()


def _png_upload(name="ref.png"):
    buf = io.BytesIO()
    Image.new("RGB", (32, 32), (200, 150, 150)).save(buf, format="PNG")
    buf.seek(0)
    return (buf, name)


def test_projects_empty(client):
    r = client.get("/api/model/projects")
    assert r.status_code == 200
    assert r.get_json() == {"projects": []}


def test_upload_creates_project(client):
    r = client.post("/api/model/upload", data={
        "name": "夏日", "theme": "at the beach",
        "refs": [_png_upload("a.png"), _png_upload("b.png")],
    }, content_type="multipart/form-data")
    assert r.status_code == 200
    proj = r.get_json()["project"]
    assert proj["theme"] == "at the beach"
    assert len(proj["refs"]) == 2
    # 列表里能查到
    assert len(client.get("/api/model/projects").get_json()["projects"]) == 1


def test_upload_requires_theme(client):
    r = client.post("/api/model/upload", data={
        "name": "x", "theme": "  ", "refs": [_png_upload()],
    }, content_type="multipart/form-data")
    assert r.status_code == 400


def test_upload_requires_ref(client):
    r = client.post("/api/model/upload", data={"name": "x", "theme": "beach"},
                    content_type="multipart/form-data")
    assert r.status_code == 400


import time


def _make_project(client):
    r = client.post("/api/model/upload", data={
        "name": "p", "theme": "beach", "refs": [_png_upload("a.png")],
    }, content_type="multipart/form-data")
    return r.get_json()["project"]["id"]


def test_generate_runs_and_gallery_lists(client, monkeypatch):
    import config
    import web.model_studio as ms
    # 默认后端是 chatgpt_image（DEFAULT_MODEL_BACKEND_ID），本用例不关心具体后端，
    # 只需让默认后端可用即可触发 generate（generate_for_ref 已被整体 mock）。
    monkeypatch.setattr(config, "OPENAI_IMAGE_1K_API_KEY", "ok-demo")
    pid = _make_project(client)

    # 把生成替换成直接落盘 3 张假图（透明小图），不触网
    def fake_gen(ref_path, theme, out_dir, p, ref_index, batch_stamp, backend_id=None):
        from PIL import Image
        out = ms.MODEL_OUTPUTS / p
        out.mkdir(parents=True, exist_ok=True)
        res = []
        for v in range(1, 4):
            fn = f"{p}_r{ref_index}_v{v}_{batch_stamp}.png"
            Image.new("RGBA", (8, 8), (0, 0, 0, 0)).save(out / fn)
            res.append({"ok": True, "ref_index": ref_index, "variant": v,
                        "rel_path": f"{p}/{fn}", "error": None})
        return res

    monkeypatch.setattr(ms, "generate_for_ref", fake_gen)

    job_id = client.post("/api/model/generate", json={"project_ids": [pid]}).get_json()["job_id"]

    # 轮询到结束（后台线程）
    for _ in range(50):
        job = client.get(f"/api/model/job/{job_id}").get_json()
        if job["status"] in ("done", "error"):
            break
        time.sleep(0.05)
    assert job["status"] == "done"
    assert job["done_images"] == 3

    items = client.get(f"/api/model/gallery?project_id={pid}").get_json()["items"]
    assert len(items) == 3
    assert [it["variant"] for it in items] == [1, 2, 3]
    # 每项带上对应参考图的上传相对路径，供画廊把原图与结果并排展示
    assert all(it["ref_rel"] == f"{pid}/ref_1.png" for it in items)

    # 项目列表带 result_count，供前端刷新后回填画廊
    proj = next(p for p in client.get("/api/model/projects").get_json()["projects"]
                if p["id"] == pid)
    assert proj["result_count"] == 3


def test_generate_empty_ids_400(client):
    assert client.post("/api/model/generate", json={"project_ids": []}).status_code == 400


def test_generate_all_fail_marks_job_error(client, monkeypatch):
    """全部图生成失败时，job 状态应为 error 并带原因（如 401），而非 done。"""
    import config
    import web.model_studio as ms
    monkeypatch.setattr(config, "OPENAI_IMAGE_1K_API_KEY", "ok-demo")
    pid = _make_project(client)

    def fail_gen(ref_path, theme, out_dir, p, ref_index, batch_stamp, backend_id=None):
        return [{"ok": False, "ref_index": ref_index, "variant": 1,
                 "rel_path": None, "error": "生成失败：HTTP 401: Invalid Token"}]

    monkeypatch.setattr(ms, "generate_for_ref", fail_gen)

    job_id = client.post("/api/model/generate", json={"project_ids": [pid]}).get_json()["job_id"]
    for _ in range(50):
        job = client.get(f"/api/model/job/{job_id}").get_json()
        if job["status"] in ("done", "error"):
            break
        time.sleep(0.05)
    assert job["status"] == "error"
    assert job["ok_images"] == 0
    assert job["fail_images"] >= 1
    assert "401" in (job["error"] or "")
    assert job["per_project"][pid]["status"] == "error"


def test_generate_partial_fail_marks_job_done(client, monkeypatch):
    """部分成功时 job 仍为 done，但 fail_images 透出失败计数。"""
    import config
    import web.model_studio as ms
    monkeypatch.setattr(config, "OPENAI_IMAGE_1K_API_KEY", "ok-demo")
    pid = _make_project(client)

    def partial_gen(ref_path, theme, out_dir, p, ref_index, batch_stamp, backend_id=None):
        from PIL import Image
        out = ms.MODEL_OUTPUTS / p
        out.mkdir(parents=True, exist_ok=True)
        fn = f"{p}_r{ref_index}_v1_{batch_stamp}.png"
        Image.new("RGBA", (8, 8), (0, 0, 0, 0)).save(out / fn)
        return [
            {"ok": True, "ref_index": ref_index, "variant": 1,
             "rel_path": f"{p}/{fn}", "error": None},
            {"ok": False, "ref_index": ref_index, "variant": 2,
             "rel_path": None, "error": "生成失败：上游未返回图片"},
        ]

    monkeypatch.setattr(ms, "generate_for_ref", partial_gen)

    job_id = client.post("/api/model/generate", json={"project_ids": [pid]}).get_json()["job_id"]
    for _ in range(50):
        job = client.get(f"/api/model/job/{job_id}").get_json()
        if job["status"] in ("done", "error"):
            break
        time.sleep(0.05)
    assert job["status"] == "done"
    assert job["ok_images"] == 1
    assert job["fail_images"] == 1


def test_download_zip(client):
    import web.model_studio as ms
    pid = _make_project(client)
    # 直接放一张结果图
    out = ms.MODEL_OUTPUTS / pid
    out.mkdir(parents=True, exist_ok=True)
    from PIL import Image
    Image.new("RGBA", (8, 8), (0, 0, 0, 0)).save(
        out / f"{pid}_r1_v1_20260622_000000000000.png")
    r = client.get(f"/api/model/download_zip?project_id={pid}")
    assert r.status_code == 200
    assert r.mimetype == "application/zip"


def test_backends_route_lists_with_enabled(client, monkeypatch):
    """/api/model/backends 按注册表顺序返回后端及 enabled 标记。"""
    import config
    monkeypatch.setattr(config, "GEMINI_IMAGE_API_KEY", "gk-demo")
    monkeypatch.setattr(config, "OPENAI_IMAGE_1K_API_KEY", "")
    monkeypatch.setattr(config, "OPENAI_IMAGE_HD_API_KEY", "")
    j = client.get("/api/model/backends").get_json()
    backends = j["backends"]
    assert backends[0]["id"] == "chatgpt_image"
    by_id = {b["id"]: b for b in backends}
    assert by_id["gemini"]["enabled"] is True            # 配了 project
    assert by_id["chatgpt_image"]["enabled"] is False    # 没配 openai key


def test_generate_passes_backend_to_runner(client, monkeypatch):
    """所选后端透传到 generate_for_ref 的 backend_id。"""
    import config
    import web.model_studio as ms
    monkeypatch.setattr(config, "GEMINI_IMAGE_API_KEY", "gk-demo")
    pid = _make_project(client)

    seen = {}

    def fake_gen(ref_path, theme, out_dir, p, ref_index, batch_stamp, backend_id=None):
        seen["backend_id"] = backend_id
        return [{"ok": True, "ref_index": ref_index, "variant": 1,
                 "rel_path": None, "error": None}]

    monkeypatch.setattr(ms, "generate_for_ref", fake_gen)
    job_id = client.post("/api/model/generate",
                         json={"project_ids": [pid], "model_backend": "gemini"}).get_json()["job_id"]
    for _ in range(50):
        job = client.get(f"/api/model/job/{job_id}").get_json()
        if job["status"] in ("done", "error"):
            break
        time.sleep(0.05)
    assert seen.get("backend_id") == "gemini"
    # _model_backend 是内部字段，不应出现在 job 状态里
    assert "_model_backend" not in job


def test_generate_rejects_unconfigured_backend(client, monkeypatch):
    """选了未配置的 chatgpt_image（无 openai key）→ 400，不起任务。"""
    import config
    import web.model_studio as ms
    monkeypatch.setattr(config, "GEMINI_IMAGE_API_KEY", "gk-demo")
    monkeypatch.setattr(config, "OPENAI_IMAGE_1K_API_KEY", "")
    monkeypatch.setattr(config, "OPENAI_IMAGE_HD_API_KEY", "")
    pid = _make_project(client)
    r = client.post("/api/model/generate",
                    json={"project_ids": [pid], "model_backend": "chatgpt_image"})
    assert r.status_code == 400
    assert "未配置" in r.get_json()["error"]


def test_base_prompt_get_and_post(client, tmp_path, monkeypatch):
    """GET 取基底；POST 保存并立即生效（落到临时 JSON，不污染仓库）。"""
    import core.model_gen as mg
    p = tmp_path / "prompt.json"
    p.write_text('{"base": "ORIGINAL"}', encoding="utf-8")
    monkeypatch.setattr(mg, "_PROMPT_PATH", p)
    mg._load_base_prompt.cache_clear()

    assert client.get("/api/model/base_prompt").get_json()["base"] == "ORIGINAL"

    r = client.post("/api/model/base_prompt", json={"base": "EDITED BASE"})
    assert r.status_code == 200
    assert r.get_json()["base"] == "EDITED BASE"
    assert client.get("/api/model/base_prompt").get_json()["base"] == "EDITED BASE"
    mg._load_base_prompt.cache_clear()


def test_base_prompt_post_rejects_empty(client, tmp_path, monkeypatch):
    import core.model_gen as mg
    p = tmp_path / "prompt.json"
    p.write_text('{"base": "KEEP"}', encoding="utf-8")
    monkeypatch.setattr(mg, "_PROMPT_PATH", p)
    mg._load_base_prompt.cache_clear()
    r = client.post("/api/model/base_prompt", json={"base": "   "})
    assert r.status_code == 400
    mg._load_base_prompt.cache_clear()


def test_polish_theme_calls_backend(client, monkeypatch):
    """mode=theme 走 polish_theme，返回润色结果。"""
    import core.prompt_polish as pp
    monkeypatch.setattr(pp, "polish_theme", lambda t: f"POLISHED::{t}")
    r = client.post("/api/model/polish", json={"mode": "theme", "text": "海边白裙"})
    assert r.status_code == 200
    assert r.get_json()["result"] == "POLISHED::海边白裙"


def test_polish_base_calls_backend(client, monkeypatch):
    import core.prompt_polish as pp
    monkeypatch.setattr(pp, "polish_base", lambda t, instruction="": "BETTER BASE")
    r = client.post("/api/model/polish", json={"mode": "base", "text": "old base"})
    assert r.status_code == 200
    assert r.get_json()["result"] == "BETTER BASE"


def test_polish_base_passes_instruction(client, monkeypatch):
    """mode=base 带 instruction 时透传给 polish_base 做指令驱动改写。"""
    import core.prompt_polish as pp
    seen = {}

    def fake(text, instruction=""):
        seen["text"] = text
        seen["instruction"] = instruction
        return "REWRITTEN"

    monkeypatch.setattr(pp, "polish_base", fake)
    r = client.post("/api/model/polish", json={
        "mode": "base", "text": "old base", "instruction": "换成户外自然光",
    })
    assert r.status_code == 200
    assert r.get_json()["result"] == "REWRITTEN"
    assert seen == {"text": "old base", "instruction": "换成户外自然光"}


def test_polish_unavailable_returns_400(client, monkeypatch):
    """未配置 GCP 时润色后端抛 PolishUnavailable → 400。"""
    import core.prompt_polish as pp

    def boom(_t):
        raise pp.PolishUnavailable("未配置任何 GEMINI_TEXT_*/OPENAI_TEXT_* 中转站凭据，AI 润色不可用")

    monkeypatch.setattr(pp, "polish_theme", boom)
    r = client.post("/api/model/polish", json={"mode": "theme", "text": "x"})
    assert r.status_code == 400
    assert "GEMINI_TEXT" in r.get_json()["error"]


def test_polish_empty_text_returns_400(client, monkeypatch):
    """空文本（ValueError）→ 400。"""
    import core.prompt_polish as pp
    r = client.post("/api/model/polish", json={"mode": "theme", "text": "  "})
    assert r.status_code == 400
