"""中转站凭据与模型名的页面配置。"""
from __future__ import annotations

from flask import Blueprint, jsonify, render_template, request

import config
from core.ai_providers.relay_overrides import (
    OverridesError,
    has_snapshot,
    reset_group,
    update_from_body,
    view_state,
)

bp = Blueprint("relay_settings", __name__)


def _asset_version() -> int:
    css = config.BASE_DIR / "static" / "style.css"
    return int(css.stat().st_mtime) if css.exists() else 0


def _not_ready():
    return jsonify({"error": "中转站覆盖层尚未初始化"}), 500


@bp.route("/relay-settings")
def relay_settings_page():
    return render_template("relay_settings.html", asset_version=_asset_version())


@bp.route("/api/relay-settings", methods=["GET"])
def api_get():
    if not has_snapshot():
        return _not_ready()
    return jsonify(view_state())


@bp.route("/api/relay-settings", methods=["PUT"])
def api_put():
    if not has_snapshot():
        return _not_ready()
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify({"error": "请求体必须是 JSON 对象"}), 400
    try:
        return jsonify(update_from_body(body))
    except OverridesError as exc:
        return jsonify({"error": str(exc)}), exc.status


@bp.route("/api/relay-settings/reset", methods=["POST"])
def api_reset():
    if not has_snapshot():
        return _not_ready()
    body = request.get_json(silent=True) or {}
    if not isinstance(body, dict):
        return jsonify({"error": "请求体必须是 JSON 对象"}), 400
    try:
        return jsonify(reset_group(str(body.get("group") or "")))
    except OverridesError as exc:
        return jsonify({"error": str(exc)}), exc.status
