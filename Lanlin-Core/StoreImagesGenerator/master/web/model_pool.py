"""模特池管理：上传 / 浏览 / 删除 assets/{female,male}_models 库存参考图。"""
from __future__ import annotations

import random
from pathlib import Path

from flask import (
    Blueprint, abort, jsonify, render_template, request, send_from_directory,
)
from werkzeug.utils import secure_filename

import config
from core import model_blacklist, model_usage
from core import model_pool as mp
from core.prompt_builder import pick_model_refs

bp = Blueprint("model_pool", __name__)

# 与 core/collage_adapter.py::_ALLOCATION_SEED_MAX 保持一致：自检要模拟的就是
# 模板生成「未显式传 seed」时现场派生随机种子的那条真实路径。
_TEST_PICK_SEED_MAX = 2**31 - 1


def _asset_version() -> int:
    static_dir = config.BASE_DIR / "static"
    latest = 0.0
    css = static_dir / "style.css"
    if css.exists():
        latest = css.stat().st_mtime
    return int(latest)


@bp.route("/model-pool")
def model_pool_page():
    return render_template(
        "model_pool.html",
        asset_version=_asset_version(),
    )


def _tail_key(ref: str) -> str:
    """把 ref 归一成 `gender_models/文件名`（取末两段）。

    落盘 key 正常是相对 assets/ 的路径；历史遗留的跨机器绝对路径也能靠末两段对上同一张图。
    """
    parts = str(ref).replace("\\", "/").split("/")
    return "/".join(parts[-2:])


def _annotate_usage(pool: dict[str, list[dict]]) -> dict[str, list[dict]]:
    """给每个模特条目补「采用 / 审核拦截」计数与是否已被剔除出抽取池（只读，不写任何文件）。"""
    usage = {_tail_key(k): v for k, v in model_usage.usage_counts().items()}
    blocks = {_tail_key(k): v for k, v in model_blacklist.hit_counts().items()}
    for gender, items in pool.items():
        for it in items:
            key = f"{gender}_models/{it['filename']}"
            u = usage.get(key) or {}
            b = blocks.get(key) or {}
            usage_count = int(u.get("count", 0))
            block_count = int(b.get("count", 0))
            exhausted = usage_count >= model_usage._THRESHOLD
            blocked = block_count >= model_blacklist._THRESHOLD
            if exhausted and blocked:
                reason = "both"
            elif blocked:
                reason = "blocked"
            elif exhausted:
                reason = "exhausted"
            else:
                reason = ""
            it.update({
                "usage_count": usage_count,
                "usage_last": u.get("last", ""),
                "usage_threshold": model_usage._THRESHOLD,
                "block_count": block_count,
                "block_last": b.get("last", ""),
                "block_threshold": model_blacklist._THRESHOLD,
                "unavailable": exhausted or blocked,
                "unavailable_reason": reason,
            })
    return pool


@bp.route("/api/model_pool")
def api_list():
    return jsonify(_annotate_usage(mp.list_pool()))


@bp.route("/api/model_pool/upload", methods=["POST"])
def api_upload():
    gender = request.form.get("gender") or ""
    files = request.files.getlist("files")
    if not files or all(not f.filename for f in files):
        return jsonify({"error": "未收到文件"}), 400
    added = []
    try:
        for f in files:
            if not f.filename:
                continue
            ext = Path(secure_filename(f.filename)).suffix
            added.append(mp.add_image(gender, f.read(), ext))
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    if not added:
        return jsonify({"error": "未收到文件"}), 400
    return jsonify({"ok": True, "added": added, "count": len(added)})


@bp.route("/api/model_pool/delete", methods=["POST"])
def api_delete():
    data = request.get_json(force=True, silent=True) or {}
    try:
        ok = mp.delete_image(data.get("gender") or "", data.get("filename") or "")
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    if not ok:
        return jsonify({"error": "未找到该模特"}), 404
    return jsonify({"ok": True})


@bp.route("/api/model_pool/test_pick")
def api_test_pick():
    """自检：模拟一次「模板生成未显式传 seed」时的真实抽取路径，看看这次会抽到谁。

    与 core/collage_adapter.py::run_template_variant 未传 seed 时完全同构：现场
    派生一个随机种子 → 建 rng → 调 pick_model_refs 抽取（其内部已合并黑名单 +
    采用耗尽的排除）。纯只读自检，不写任何计数/黑名单文件，不影响正式生成。
    """
    gender = (request.args.get("gender") or "female").strip().lower()
    if gender not in mp.GENDERS:
        return jsonify({"error": f"非法 gender：{gender!r}"}), 400
    try:
        n = int(request.args.get("n", 1))
    except (TypeError, ValueError):
        n = 1
    n = max(1, min(n, 8))
    seed = random.randrange(_TEST_PICK_SEED_MAX)
    refs = pick_model_refs(gender, n, rng=random.Random(seed))
    picks = [{"filename": Path(ref).name} for ref in refs if ref]
    return jsonify({"ok": True, "gender": gender, "seed": seed, "picks": picks})


@bp.route("/api/model_pool/file/<gender>/<filename>")
def serve_file(gender, filename):
    try:
        d = mp.gender_dir(gender).resolve()
        name = mp.normalize_filename(filename)
    except ValueError:
        abort(400)
    full = (d / name).resolve()
    if full.parent != d:
        abort(403)
    if not full.is_file():
        abort(404)
    return send_from_directory(d, name)
