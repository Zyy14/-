"""标题风格库管理：上传参考图、增删改 core/title_styles.json。"""
from __future__ import annotations

import tempfile
from pathlib import Path

from flask import (
    Blueprint, abort, jsonify, render_template, request, send_from_directory,
)

import config
from core import title_gen
from core import title_style_infer as tsi

bp = Blueprint("title_styles", __name__)
ALLOWED_EXT = {".png", ".jpg", ".jpeg", ".webp"}


def _image_ext(filename: str) -> str:
    """从原始文件名取小写后缀。
    不用 secure_filename：纯中文文件名会被剥成 ``png``，后缀变空。
    """
    return Path(filename or "").suffix.lower()


def _asset_version() -> int:
    css = config.BASE_DIR / "static" / "style.css"
    return int(css.stat().st_mtime) if css.exists() else 0


@bp.route("/title-styles")
def title_styles_page():
    return render_template("title_styles.html", asset_version=_asset_version())


@bp.route("/api/title_styles/full")
def api_full():
    return jsonify(title_gen.list_styles_full())


@bp.route("/api/title_styles/add", methods=["POST"])
def api_add():
    bf = request.files.get("image")
    if not bf or not bf.filename:
        return jsonify({"error": "必须上传参考图"}), 400
    ext = _image_ext(bf.filename)
    if ext not in ALLOWED_EXT:
        return jsonify({"error": f"不支持的格式：{ext}"}), 400
    mw = request.form.get("main_words")
    ff = request.form.get("fill_frac")
    try:
        item = title_gen.add_style(
            label_cn=request.form.get("label_cn") or "",
            prompt_fragment=request.form.get("prompt_fragment") or "",
            image_bytes=bf.read(),
            ext=ext,
            style_id=(request.form.get("style_id") or "").strip() or None,
            main_words=int(mw) if mw not in (None, "") else 1,
            fill_frac=float(ff) if ff not in (None, "") else None,
        )
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    return jsonify({"ok": True, "item": item})


@bp.route("/api/title_styles/update", methods=["POST"])
def api_update():
    data = request.get_json(silent=True) or {}
    sid = (data.get("id") or "").strip()
    kwargs = {}
    for key in ("label_cn", "prompt_fragment", "main_words", "fill_frac"):
        if key in data:
            kwargs[key] = data[key]
    try:
        item = title_gen.update_style(sid, **kwargs)
    except ValueError as e:
        msg = str(e)
        return jsonify({"error": msg}), 404 if "未找到" in msg else 400
    return jsonify({"ok": True, "item": item})


@bp.route("/api/title_styles/delete", methods=["POST"])
def api_delete():
    data = request.get_json(force=True, silent=True) or {}
    try:
        title_gen.delete_style(data.get("id") or "")
    except ValueError as e:
        msg = str(e)
        return jsonify({"error": msg}), 404 if "未找到" in msg else 400
    return jsonify({"ok": True})


@bp.route("/api/title_styles/set_default", methods=["POST"])
def api_set_default():
    data = request.get_json(force=True, silent=True) or {}
    try:
        default = title_gen.set_default(data.get("id") or "")
    except ValueError as e:
        msg = str(e)
        return jsonify({"error": msg}), 404 if "未找到" in msg else 400
    return jsonify({"ok": True, "default": default})


@bp.route("/api/title_styles/infer", methods=["POST"])
def api_infer():
    bf = request.files.get("image")
    if not bf or not bf.filename:
        return jsonify({"error": "未收到参考图"}), 400
    ext = _image_ext(bf.filename)
    if ext not in ALLOWED_EXT:
        return jsonify({"error": f"不支持的格式：{ext}"}), 400
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tf:
            tf.write(bf.read())
            tmp = tf.name
        inferred = tsi.infer_title_style(tmp)
    except RuntimeError as e:
        return jsonify({"error": str(e)}), 502
    finally:
        if tmp:
            try:
                Path(tmp).unlink()
            except OSError:
                pass
    return jsonify({"ok": True, **inferred})


@bp.route("/api/title_styles/ref/<filename>")
def serve_ref(filename):
    name = Path(filename).name
    if name != filename or name in {".", ".."}:
        abort(400)
    d = title_gen.refs_dir().resolve()
    full = (d / name).resolve()
    if full.parent != d:
        abort(403)
    if not full.is_file():
        abort(404)
    return send_from_directory(d, name)
