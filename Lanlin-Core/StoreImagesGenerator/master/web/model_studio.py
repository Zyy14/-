"""模特工坊 Flask Blueprint：参考图驱动的透明背景模特图批量生成。

自带独立 JOBS（与 app.py 解耦）。项目持久化到 model_uploads/<pid>/meta.json，
结果到 model_outputs/<pid>/。生成接口见 Task 7 追加部分。
"""
from __future__ import annotations

import io
import json
import uuid
import zipfile
import threading
from pathlib import Path
from datetime import datetime

from flask import (
    Blueprint, render_template, request, jsonify,
    send_from_directory, send_file, abort,
)
from werkzeug.utils import secure_filename

import config
from core.model_gen import (
    generate_for_ref, RESULT_FNAME_RE, sort_gallery_items,
    get_base_prompt, set_base_prompt,
)
from core.model_backend import (
    get_model_backend, list_model_backends, DEFAULT_MODEL_BACKEND_ID,
)

bp = Blueprint("model_studio", __name__)

MODEL_UPLOADS = config.BASE_DIR / "model_uploads"
MODEL_OUTPUTS = config.BASE_DIR / "model_outputs"
ALLOWED_EXT = {".png", ".jpg", ".jpeg", ".webp"}

JOBS: dict[str, dict] = {}
JOBS_LOCK = threading.Lock()


def _backend_available(kind: str) -> bool:
    """该后端是否已配置好凭证。

    199 清理：底层生图早已改走 core.ai_providers 统一入口（189/191），此处判据同步
    换成新配置项——gemini 需 GEMINI_IMAGE_*（中转站），chatgpt_image 需
    OPENAI_IMAGE_{1K,HD}_*（任一池有凭据即可，openai_image.generate_many 会按目标
    尺寸自动路由，HD 池失败还会自动降级到 1K 池重试）。
    """
    if kind == "chatgpt_image":
        return bool(config.OPENAI_IMAGE_1K_API_KEY or config.OPENAI_IMAGE_HD_API_KEY)
    return bool(config.GEMINI_IMAGE_API_KEY)  # gemini（默认）


def _backends_with_state() -> list[dict]:
    """后端列表附 enabled 标记，供前端禁用未配置项。第一项为默认（gemini）。"""
    out = []
    for b in list_model_backends():
        kind = get_model_backend(b["id"]).kind
        out.append({**b, "enabled": _backend_available(kind)})
    return out


def _proj_dir(pid: str) -> Path:
    return MODEL_UPLOADS / pid


def _load_project(pid: str) -> dict | None:
    meta = _proj_dir(pid) / "meta.json"
    if not meta.exists():
        return None
    try:
        return json.loads(meta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None



def _save_project(proj: dict) -> None:
    d = _proj_dir(proj["id"])
    d.mkdir(parents=True, exist_ok=True)
    (d / "meta.json").write_text(
        json.dumps(proj, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _list_projects() -> list[dict]:
    out = []
    if not MODEL_UPLOADS.exists():
        return out
    for d in MODEL_UPLOADS.iterdir():
        if d.is_dir():
            p = _load_project(d.name)
            if p:
                out.append(p)
    out.sort(key=lambda x: x.get("created", 0), reverse=True)
    return out


def _asset_version() -> int:
    """以 model_studio 静态文件最新修改时间作为版本号，避免浏览器缓存旧的 JS/CSS。"""
    static_dir = config.BASE_DIR / "static"
    latest = 0.0
    for name in ("model_studio.js", "model_studio.css", "style.css"):
        f = static_dir / name
        if f.exists():
            latest = max(latest, f.stat().st_mtime)
    return int(latest)


@bp.route("/model-studio")
def model_studio_page():
    backends = _backends_with_state()
    return render_template(
        "model_studio.html",
        # 任一后端可用即可用工坊（默认 gemini，OpenAI 为备选）
        api_enabled=any(b["enabled"] for b in backends),
        backends=backends,
        default_backend=DEFAULT_MODEL_BACKEND_ID,
        # AI 润色走统一文本入口（先 Gemini 中转站，全站失败退化 OpenAI 文本模型），
        # 199 清理：判据从 GCP_PROJECT_ID 换成任一文本供应商已配凭据。
        polish_enabled=bool(config.GEMINI_TEXT_API_KEY or config.OPENAI_TEXT_API_KEY),
        asset_version=_asset_version(),
    )


@bp.route("/api/model/backends")
def api_model_backends():
    """返回模特生成后端列表 [{id, label, enabled}, ...]，第一项为默认（gemini）。"""
    return jsonify({"backends": _backends_with_state()})


@bp.route("/api/model/base_prompt", methods=["GET", "POST"])
def api_model_base_prompt():
    """GET 取当前基底模板；POST 保存编辑后的基底模板。

    基底模板是所有项目共用的出图核心约束（绿幕、保留五官、商业目录风等），
    主题描述会拼接在它之后。
    """
    if request.method == "GET":
        polish_enabled = bool(config.GEMINI_TEXT_API_KEY or config.OPENAI_TEXT_API_KEY)
        return jsonify({"base": get_base_prompt(), "polish_enabled": polish_enabled})

    data = request.get_json(force=True, silent=True) or {}
    try:
        saved = set_base_prompt(data.get("base", ""))
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    return jsonify({"ok": True, "base": saved})


@bp.route("/api/model/polish", methods=["POST"])
def api_model_polish():
    """AI 润色：mode=theme 润色主题片段，mode=base 改写整段基底模板。走 Gemini 文本。

    mode=base 时可带 instruction（用户的中文修改要求）做指令驱动改写；
    instruction 为空则退回纯语言优化。
    """
    from core.prompt_polish import polish_theme, polish_base, PolishUnavailable

    data = request.get_json(force=True, silent=True) or {}
    mode = (data.get("mode") or "theme").strip()
    text = data.get("text", "")
    try:
        if mode == "base":
            result = polish_base(text, instruction=data.get("instruction", ""))
        else:
            result = polish_theme(text)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except PolishUnavailable as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:  # noqa: BLE001
        return jsonify({"error": f"{type(e).__name__}: {e}"}), 502
    return jsonify({"ok": True, "result": result})


@bp.route("/api/model/projects")
def api_model_projects():
    projects = _list_projects()
    for p in projects:
        # 附已生成结果数，前端据此显示「查看结果」并自动回填画廊
        p["result_count"] = len(_list_results(p["id"]))
    return jsonify({"projects": projects})


@bp.route("/api/model/upload", methods=["POST"])
def api_model_upload():
    name = (request.form.get("name") or "").strip()
    theme = (request.form.get("theme") or "").strip()
    if not theme:
        return jsonify({"error": "请填写主题"}), 400

    files = request.files.getlist("refs")
    files = [f for f in files if f and f.filename]
    if not files:
        return jsonify({"error": "请至少上传 1 张参考图"}), 400

    pid = request.form.get("project_id") or uuid.uuid4().hex[:10]
    pdir = _proj_dir(pid)
    pdir.mkdir(parents=True, exist_ok=True)

    refs = []
    for i, f in enumerate(files, start=1):
        ext = Path(secure_filename(f.filename)).suffix.lower()
        if ext not in ALLOWED_EXT:
            return jsonify({"error": f"参考图格式不支持：{ext}"}), 400
        fname = f"ref_{i}{ext}"
        f.save(pdir / fname)
        refs.append({"index": i, "file": fname})

    existing = _load_project(pid)
    now = datetime.now().timestamp()
    proj = {
        "id": pid,
        "name": name or pid,
        "theme": theme,
        "created": existing.get("created") if existing else now,
        "updated": now,
        "refs": refs,
    }
    _save_project(proj)
    return jsonify({"ok": True, "project": proj})


@bp.route("/api/model/project/<pid>/delete", methods=["POST"])
def api_model_project_delete(pid):
    import shutil
    pdir = _proj_dir(pid)
    if pdir.exists():
        shutil.rmtree(pdir, ignore_errors=True)
    odir = MODEL_OUTPUTS / pid
    if odir.exists():
        shutil.rmtree(odir, ignore_errors=True)
    return jsonify({"ok": True})


@bp.route("/model_uploads/<pid>/<path:fname>")
def serve_model_upload(pid, fname):
    d = _proj_dir(pid).resolve()
    full = (d / fname).resolve()
    if d != full and d not in full.parents:
        abort(403)
    if not full.exists():
        abort(404)
    return send_from_directory(d, fname)


def _list_results(pid: str) -> list[dict]:
    """扫 model_outputs/<pid>/，解析文件名 → 排序后的结果项。

    每项附 ref_rel（对应参考图的上传相对路径），供画廊把原始参考图与生成结果并排展示。
    """
    items = []
    pdir = MODEL_OUTPUTS / pid
    if not pdir.is_dir():
        return items
    # ref 序号 → 上传相对路径，用于在画廊里同时展示原始参考图
    meta = _load_project(pid) or {}
    ref_map = {r["index"]: f"{pid}/{r['file']}" for r in meta.get("refs", [])}
    for f in pdir.glob("*.png"):
        m = RESULT_FNAME_RE.match(f.name)
        if not m:
            continue
        ref = int(m.group("ref"))
        items.append({
            "rel_path": f"{pid}/{f.name}",
            "filename": f.name,
            "ref": ref,
            "ref_rel": ref_map.get(ref),
            "variant": int(m.group("variant")),
            "batch": m.group("stamp"),
        })
    return sort_gallery_items(items)


def _safe_output_path(rel_path: str) -> Path | None:
    full = (MODEL_OUTPUTS / rel_path).resolve()
    root = MODEL_OUTPUTS.resolve()
    if root != full and root not in full.parents:
        return None
    return full



def _run_model_batch(batch_id: str):
    """后台线程：串行逐项目、逐参考图生成。单项目失败不中断整批。"""
    job = JOBS[batch_id]
    with JOBS_LOCK:
        job["status"] = "running"
    backend_id = job.get("_model_backend") or DEFAULT_MODEL_BACKEND_ID
    try:
        for pid in job["project_ids"]:
            meta = _load_project(pid)
            if meta is None:
                with JOBS_LOCK:
                    job["per_project"][pid] = {
                        "name": pid, "ok_count": 0, "fail_count": 0,
                        "status": "error", "error": "项目不存在",
                    }
                    job["done_projects"] += 1
                continue

            name = meta.get("name", pid)
            refs = meta.get("refs", [])
            total = len(refs) * 3
            batch_stamp = datetime.now().strftime("%Y%m%d_%H%M%S%f")
            with JOBS_LOCK:
                job["per_project"][pid] = {
                    "name": name, "ok_count": 0, "fail_count": 0,
                    "status": "running", "error": None,
                }
                job["current_project"] = {"id": pid, "name": name, "total": total, "done": 0}

            pdir = _proj_dir(pid)
            for ref in refs:
                ref_path = str(pdir / ref["file"])
                results = generate_for_ref(
                    ref_path, meta.get("theme", ""), str(MODEL_OUTPUTS / pid),
                    pid, ref["index"], batch_stamp, backend_id=backend_id,
                )
                with JOBS_LOCK:
                    for r in results:
                        job["done_images"] += 1
                        if job["current_project"] is not None:
                            job["current_project"]["done"] += 1
                        pp = job["per_project"][pid]
                        if r.get("ok"):
                            pp["ok_count"] += 1
                            job["ok_images"] += 1
                        else:
                            pp["fail_count"] += 1
                            job["fail_images"] += 1
                            # 记录首个失败原因，供前端提示
                            if r.get("error") and not pp.get("error"):
                                pp["error"] = r["error"]
                            if r.get("error") and not job.get("error"):
                                job["error"] = r["error"]

            with JOBS_LOCK:
                pp = job["per_project"][pid]
                # 该项目一张都没成功 → 标记为失败
                pp["status"] = "error" if pp["ok_count"] == 0 else "done"
                job["done_projects"] += 1
        with JOBS_LOCK:
            # 整批一张都没成功 → 任务失败；否则成功（部分失败由 fail_images 透出）
            if job["ok_images"] == 0:
                job["status"] = "error"
                if not job.get("error"):
                    job["error"] = "生成失败：未产出任何图片"
            else:
                job["status"] = "done"
    except Exception as e:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        with JOBS_LOCK:
            job["status"] = "error"
            job["error"] = f"{type(e).__name__}: {e}"
    finally:
        with JOBS_LOCK:
            job["finished_at"] = datetime.now().timestamp()
            job["current_project"] = None



@bp.route("/api/model/generate", methods=["POST"])
def api_model_generate():
    data = request.get_json(force=True)
    project_ids = data.get("project_ids") or []
    if not project_ids:
        return jsonify({"error": "未选择任何项目"}), 400

    # 后端选择：缺省走默认（gemini）；未知 id 由 get_model_backend 回退默认。
    backend = get_model_backend(data.get("model_backend"))
    if not _backend_available(backend.kind):
        need = (
            "OPENAI_IMAGE_1K_API_KEY/HD_API_KEY" if backend.kind == "chatgpt_image"
            else "GEMINI_IMAGE_API_KEY"
        )
        return jsonify({"error": f"所选引擎「{backend.label}」未配置（缺少 {need}）"}), 400

    total_images = 0
    for pid in project_ids:
        meta = _load_project(pid)
        if meta:
            total_images += len(meta.get("refs", [])) * 3

    batch_id = uuid.uuid4().hex[:12]
    with JOBS_LOCK:
        JOBS[batch_id] = {
            "id": batch_id, "status": "queued",
            "project_ids": list(project_ids),
            "total_projects": len(project_ids), "done_projects": 0,
            "total_images": total_images, "done_images": 0,
            "ok_images": 0, "fail_images": 0,
            "current_project": None, "per_project": {},
            "error": None, "finished_at": None,
            "_model_backend": backend.id,
        }

    t = threading.Thread(target=_run_model_batch, args=(batch_id,), daemon=True)
    t.start()
    return jsonify({"job_id": batch_id})


@bp.route("/api/model/job/<job_id>")
def api_model_job(job_id):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            return jsonify({"error": "未找到任务"}), 404
        return jsonify({k: v for k, v in job.items() if not k.startswith("_")})



@bp.route("/api/model/gallery")
def api_model_gallery():
    pid = request.args.get("project_id") or ""
    if not pid:
        return jsonify({"items": []})
    return jsonify({"items": _list_results(pid)})


@bp.route("/api/model/download_zip")
def api_model_download_zip():
    pid = request.args.get("project_id", "")
    batch_stamp = request.args.get("batch_stamp", "")
    items = _list_results(pid)
    if batch_stamp:
        items = [it for it in items if it.get("batch") == batch_stamp]
    if not items:
        return jsonify({"error": "没有可下载的图片"}), 404
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for it in items:
            full = _safe_output_path(it["rel_path"])
            if full and full.exists():
                zf.write(full, arcname=it["filename"])
    buf.seek(0)
    label = pid or "all"
    if batch_stamp:
        label = f"{label}_{batch_stamp}"
    return send_file(buf, mimetype="application/zip", as_attachment=True,
                     download_name=f"model_studio_{label}.zip")


@bp.route("/model_outputs/<path:rel_path>")
def serve_model_output(rel_path):
    full = _safe_output_path(rel_path)
    if full is None:
        abort(403)
    if not full.exists() or full.suffix.lower() != ".png":
        abort(404)
    return send_from_directory(MODEL_OUTPUTS, rel_path)
