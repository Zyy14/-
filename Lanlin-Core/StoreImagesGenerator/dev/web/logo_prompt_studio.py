"""Flask boundary for the sibling Logo Prompt Studio service."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, is_dataclass
from functools import wraps
from io import BytesIO
from pathlib import Path
from typing import Any, Callable, Mapping, NoReturn
from uuid import uuid4

from flask import Blueprint, jsonify, render_template, request, send_file
from PIL import Image, UnidentifiedImageError
from werkzeug.exceptions import BadRequest

import config
from core.logo_prompt_bridge_client import LogoPromptBridgeClient, LogoPromptBridgeError
from core.logo_prompt_jobs import JobRecord, LogoPromptJobStore
from core.logo_prompt_runtime import LogoPromptRuntimeError
from core.project_store import _list_projects
from web.logo_prompt_validation import (
    PayloadValidationError,
    is_asset_id,
    validate_analysis_payload,
    validate_comparison_payload,
    validate_compile_request,
    validate_evaluation,
)


bp = Blueprint("logo_prompt_studio", __name__, template_folder="../templates")

ASSET_LIMIT_BYTES = 10 * 1024 * 1024
_THEME_RE = re.compile(r"^[a-z][a-z0-9_-]{0,127}$")
_IMAGE_MEDIA_TYPES = {
    "PNG": "image/png",
    "JPEG": "image/jpeg",
    "WEBP": "image/webp",
}
_EXTENSION_BY_MEDIA_TYPE = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/webp": ".webp",
}
_SENSITIVE_KEYS = {
    "data_dir",
    "model",
    "model_name",
    "operation_id",
    "output_path",
    "path",
    "provider",
    "upload_path",
    "work_dir",
    "workflow_root",
}
_SAFE_ERROR_DETAIL_KEYS = {
    "active_revision_id",
    "current_version",
    "draft_id",
    "expected_version",
    "expected",
    "actual",
    "fields",
    "retry_side",
    "side",
}

bridge_client = LogoPromptBridgeClient()
job_store = LogoPromptJobStore(bridge_client)


class StudioHTTPError(ValueError):
    def __init__(
        self,
        code: str,
        message: str,
        status: int = 400,
        details: Mapping[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.details = dict(details or {})


def _error_response(
    code: str,
    message: str,
    status: int,
    *,
    retryable: bool = False,
    details: Mapping[str, Any] | None = None,
):
    return jsonify(
        {
            "error": {
                "code": code,
                "message": message,
                "retryable": retryable,
                "details": _public_json(dict(details or {})),
            }
        }
    ), status


@bp.errorhandler(StudioHTTPError)
def _handle_http_error(error: StudioHTTPError):
    return _error_response(error.code, error.message, error.status, details=error.details)


@bp.errorhandler(LogoPromptBridgeError)
def _handle_bridge_error(error: LogoPromptBridgeError):
    status = _bridge_error_status(error.code)
    safe_details = {
        key: value
        for key, value in error.details.items()
        if key in _SAFE_ERROR_DETAIL_KEYS
    }
    return _error_response(
        error.code,
        _safe_error_message(error.message),
        status,
        retryable=error.retryable,
        details=safe_details,
    )


@bp.errorhandler(LogoPromptRuntimeError)
def _handle_runtime_error(_error: LogoPromptRuntimeError):
    return _error_response(
        "studio_unavailable",
        "Prompt Studio is not available on this server.",
        503,
        retryable=True,
    )


@bp.errorhandler(PayloadValidationError)
def _handle_payload_validation_error(error: PayloadValidationError):
    return _error_response(
        "invalid_request",
        "Request fields are invalid.",
        400,
        details={"fields": error.fields},
    )


def _bridge_error_status(code: str) -> int:
    if code in {"read_disabled", "write_disabled"}:
        return 403
    if code == "bridge_timeout":
        return 504
    if code in {
        "bridge_client_error",
        "bridge_process_failed",
        "bridge_protocol_error",
        "bridge_start_failed",
        "comparison_unavailable",
        "vision_provider_unavailable",
    }:
        return 503
    if code.endswith("_not_found") or code in {
        "asset_not_found",
        "draft_not_found",
        "revision_not_found",
    }:
        return 404
    if "conflict" in code or code in {
        "stale_validation_token",
        "validation_token_stale",
        "validation_stale",
    }:
        return 409
    if code in {"payload_too_large", "upload_too_large"}:
        return 413
    return 400


def _public_json(value: Any) -> Any:
    """Remove server-routing and filesystem fields from browser-visible data."""
    if isinstance(value, Mapping):
        public: dict[str, Any] = {}
        for key, item in value.items():
            normalized = str(key).lower()
            if (
                normalized in _SENSITIVE_KEYS
                or normalized.endswith("_path")
                or normalized.endswith("_dir")
            ):
                continue
            public[str(key)] = _public_json(item)
        return public
    if isinstance(value, (list, tuple)):
        return [_public_json(item) for item in value]
    return value


def _safe_error_message(message: str) -> str:
    lowered = message.lower()
    if any(token in lowered for token in ("/", "\\", "provider", "model", "path")):
        return "Prompt Studio request could not be completed."
    return message


def _enabled_response(code: str, message: str):
    return _error_response(code, message, 403)


def require_read_enabled(view: Callable[..., Any]):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not config.LOGO_PROMPT_STUDIO_READ_ENABLED:
            return _enabled_response("read_disabled", "Prompt Studio read access is disabled.")
        return view(*args, **kwargs)

    return wrapped


def require_write_enabled(view: Callable[..., Any]):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not config.LOGO_PROMPT_STUDIO_READ_ENABLED:
            return _enabled_response("read_disabled", "Prompt Studio read access is disabled.")
        if not config.LOGO_PROMPT_STUDIO_WRITE_ENABLED:
            return _enabled_response("write_disabled", "Prompt Studio write access is disabled.")
        return view(*args, **kwargs)

    return wrapped


def _is_expected_type(value: Any, expected: type | tuple[type, ...]) -> bool:
    if expected is int:
        return isinstance(value, int) and not isinstance(value, bool)
    if isinstance(expected, tuple) and int in expected and isinstance(value, bool):
        return False
    return isinstance(value, expected)


def parse_json_fields(
    required: Mapping[str, type | tuple[type, ...]],
    optional: Mapping[str, type | tuple[type, ...]],
) -> dict[str, Any]:
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise StudioHTTPError("invalid_request", "JSON request body must be an object.")

    allowed = set(required) | set(optional)
    invalid = [key for key in payload if key not in allowed]
    invalid.extend(key for key in required if key not in payload)
    for key, value in payload.items():
        expected = required.get(key, optional.get(key))
        if expected is not None and not _is_expected_type(value, expected):
            invalid.append(key)
    if invalid:
        raise StudioHTTPError(
            "invalid_request",
            "Request fields are invalid.",
            details={"fields": list(dict.fromkeys(invalid))},
        )
    return payload


def require_empty_json_object_or_no_body() -> None:
    raw = request.get_data(cache=True)
    if not raw:
        return
    if not request.is_json:
        raise StudioHTTPError("invalid_request", "Request body must be an empty JSON object.")
    try:
        payload = request.get_json(silent=False)
    except BadRequest as error:
        raise StudioHTTPError(
            "invalid_request", "Request body must be valid JSON."
        ) from error
    if not isinstance(payload, dict) or payload:
        raise StudioHTTPError("invalid_request", "Request body must be an empty JSON object.")


def _require_nonempty(payload: Mapping[str, Any], *fields: str) -> None:
    invalid = [
        field
        for field in fields
        if not isinstance(payload.get(field), str) or not payload[field].strip()
    ]
    if invalid:
        raise StudioHTTPError(
            "invalid_request", "Required text fields cannot be empty.", details={"fields": invalid}
        )


def _require_theme(theme: str) -> str:
    if not _THEME_RE.fullmatch(theme):
        raise StudioHTTPError(
            "invalid_request", "Theme is invalid.", details={"fields": ["theme"]}
        )
    return theme


def _call(action: str, payload: Mapping[str, Any], status: int = 200):
    return jsonify(_public_json(bridge_client.call(action, payload))), status


def _protocol_error(
    message: str = "Prompt Studio bridge returned invalid asset data.",
) -> NoReturn:
    raise LogoPromptBridgeError("bridge_protocol_error", message, True)


def _validate_ingested_asset(
    result: Mapping[str, Any],
    *,
    expected_asset_id: str,
    expected_media_type: str,
    expected_size: int,
) -> dict[str, Any]:
    allowed = {"asset_id", "media_type", "size_bytes", "usage"}
    required = {"asset_id", "media_type", "size_bytes"}
    if not required.issubset(result) or any(key not in allowed for key in result):
        _protocol_error()
    size = result.get("size_bytes")
    if (
        result.get("asset_id") != expected_asset_id
        or result.get("media_type") != expected_media_type
        or not isinstance(size, int)
        or isinstance(size, bool)
        or size < 0
        or size != expected_size
        or result.get("usage", "analysis_only") != "analysis_only"
    ):
        _protocol_error()
    return {
        "asset_id": expected_asset_id,
        "media_type": expected_media_type,
        "size_bytes": expected_size,
    }


def _validate_resolved_asset(
    result: Mapping[str, Any], requested_asset_id: str
) -> tuple[BytesIO, str, str]:
    if set(result) != {"asset_id", "media_type", "path", "size_bytes"}:
        _protocol_error()
    media_type = result.get("media_type")
    path_value = result.get("path")
    size = result.get("size_bytes")
    if (
        result.get("asset_id") != requested_asset_id
        or media_type not in _EXTENSION_BY_MEDIA_TYPE
        or not isinstance(path_value, str)
        or not isinstance(size, int)
        or isinstance(size, bool)
        or not 0 <= size <= ASSET_LIMIT_BYTES
    ):
        _protocol_error()

    candidate = Path(path_value)
    if not candidate.is_absolute() or candidate.is_symlink():
        _protocol_error()
    try:
        safe_file = candidate.resolve(strict=True)
    except OSError:
        _protocol_error()
    if candidate != safe_file or not safe_file.is_file():
        _protocol_error()

    digest = requested_asset_id.removeprefix("sha256:")
    expected_name = digest + _EXTENSION_BY_MEDIA_TYPE[str(media_type)]
    if safe_file.name != expected_name or safe_file.stat().st_size != size:
        _protocol_error()
    try:
        raw = safe_file.read_bytes()
    except OSError:
        _protocol_error()
    if len(raw) != size or hashlib.sha256(raw).hexdigest() != digest:
        _protocol_error()
    return BytesIO(raw), str(media_type), expected_name


def _job_payload(record: JobRecord | Any) -> dict[str, Any]:
    if is_dataclass(record):
        value = asdict(record)
    else:
        value = {
            key: getattr(record, key)
            for key in ("job_id", "kind", "status", "progress", "partial_result", "error")
            if hasattr(record, key)
        }
    value.pop("operation_id", None)
    error = value.get("error")
    if isinstance(error, Mapping) and isinstance(error.get("message"), str):
        value["error"] = {**error, "message": _safe_error_message(error["message"])}
    return _public_json(value)


def _project_values(project_id: str) -> dict[str, str]:
    project = next(
        (item for item in _list_projects() if str(item.get("id", "")) == project_id),
        None,
    )
    if project is None:
        raise StudioHTTPError("project_not_found", "Project was not found.", 404)
    logo = project.get("logo") if isinstance(project.get("logo"), Mapping) else {}
    requirement = project.get("logo_requirement", logo.get("requirement", ""))
    return {
        "app_name": str(project.get("name") or ""),
        "description": str(project.get("description") or ""),
        "logo_requirement": str(requirement or ""),
    }


def _apply_project(payload: dict[str, Any], project_id: str | None) -> dict[str, Any]:
    if project_id is None:
        return payload
    return {**payload, **_project_values(project_id)}


@bp.get("/logo-prompt-studio")
@require_read_enabled
def logo_prompt_studio_page():
    bootstrap = json.dumps(
        {
            "read_enabled": bool(config.LOGO_PROMPT_STUDIO_READ_ENABLED),
            "write_enabled": bool(config.LOGO_PROMPT_STUDIO_WRITE_ENABLED),
            "asset_limit_bytes": ASSET_LIMIT_BYTES,
        },
        ensure_ascii=False,
        separators=(",", ":"),
    ).replace("</", "<\\/")
    static_root = Path(config.BASE_DIR) / "static"
    asset_version = max(
        (
            int((static_root / name).stat().st_mtime)
            for name in (
                "logo_prompt_studio_contract.js",
                "logo_prompt_studio.js",
                "logo_prompt_studio.css",
            )
            if (static_root / name).is_file()
        ),
        default=0,
    )
    return render_template(
        "logo_prompt_studio.html",
        bootstrap=bootstrap,
        asset_version=asset_version,
    )


@bp.get("/api/logo-prompt/catalog")
@require_read_enabled
def catalog():
    return _call("catalog", {})


@bp.get("/api/logo-prompt/themes/<theme>")
@require_read_enabled
def theme_detail(theme: str):
    return _call("get_theme", {"theme": _require_theme(theme)})


@bp.get("/api/logo-prompt/revisions")
@require_read_enabled
def revisions():
    if set(request.args) != {"theme"}:
        raise StudioHTTPError(
            "invalid_request", "The theme query parameter is required.", details={"fields": ["theme"]}
        )
    return _call("list_revisions", {"theme": _require_theme(request.args["theme"])})


@bp.get("/api/logo-prompt/revisions/<revision_id>")
@require_read_enabled
def revision_detail(revision_id: str):
    return _call("get_revision", {"revision_id": revision_id})


@bp.post("/api/logo-prompt/diff")
@require_read_enabled
def diff_revisions():
    payload = parse_json_fields({"left": dict, "right": dict}, {})
    return _call("diff_revisions", payload)


_COMPILE_REQUIRED = {"theme": str, "mode": str}
_COMPILE_OPTIONAL = {
    "app_name": str,
    "description": str,
    "logo_requirement": str,
    "include_name": bool,
    "include_product_description": bool,
    "revision_id": str,
    "draft_id": str,
    "seed": int,
    "category_id": str,
    "recipe_id": str,
    "fixed_options": dict,
    "project_id": str,
}


@bp.post("/api/logo-prompt/compile")
@require_read_enabled
def compile_prompt():
    payload = parse_json_fields(_COMPILE_REQUIRED, _COMPILE_OPTIONAL)
    project_id = payload.pop("project_id", None)
    payload = _apply_project(payload, project_id)
    validate_compile_request(payload, "payload", allow_snapshot_fields=True)
    return _call("compile_prompt", payload)


@bp.post("/api/logo-prompt/drafts")
@require_write_enabled
def create_draft():
    payload = parse_json_fields({"theme": str}, {"base_revision_id": str})
    _require_theme(payload["theme"])
    return _call("create_draft", payload, 201)


@bp.get("/api/logo-prompt/drafts/<draft_id>")
@require_read_enabled
def get_draft(draft_id: str):
    return _call("get_draft", {"draft_id": draft_id})


@bp.patch("/api/logo-prompt/drafts/<draft_id>/modules")
@require_write_enabled
def update_module(draft_id: str):
    payload = parse_json_fields(
        {"module_key": str, "module": dict, "expected_version": int}, {}
    )
    _require_nonempty(payload, "module_key")
    if payload["expected_version"] < 1:
        raise StudioHTTPError(
            "invalid_request", "Expected version must be positive.", details={"fields": ["expected_version"]}
        )
    return _call("update_module", {"draft_id": draft_id, **payload})


@bp.delete("/api/logo-prompt/drafts/<draft_id>")
@require_write_enabled
def discard_draft(draft_id: str):
    require_empty_json_object_or_no_body()
    return _call("discard_draft", {"draft_id": draft_id})


@bp.post("/api/logo-prompt/assets")
@require_write_enabled
def ingest_asset():
    uploaded = request.files.get("file")
    if uploaded is None:
        raise StudioHTTPError(
            "invalid_request", "An image file is required.", details={"fields": ["file"]}
        )

    root = Path(config.LOGO_PROMPT_STUDIO_JOB_DIR).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    upload_dir = root / "uploads"
    if upload_dir.is_symlink():
        raise StudioHTTPError("upload_unavailable", "Upload storage is unavailable.", 503)
    upload_dir.mkdir(parents=True, exist_ok=True)
    if upload_dir.resolve().parent != root:
        raise StudioHTTPError("upload_unavailable", "Upload storage is unavailable.", 503)
    temporary = upload_dir / f"{uuid4().hex}.upload"

    try:
        size = 0
        digest = hashlib.sha256()
        with temporary.open("xb") as target:
            while True:
                chunk = uploaded.stream.read(64 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > ASSET_LIMIT_BYTES:
                    raise StudioHTTPError(
                        "upload_too_large",
                        "Image uploads are limited to 10 MiB.",
                        413,
                    )
                digest.update(chunk)
                target.write(chunk)
        if size == 0:
            raise StudioHTTPError("invalid_image", "Uploaded image is empty.")
        try:
            with Image.open(temporary) as image:
                image_format = image.format
                image.verify()
        except (OSError, UnidentifiedImageError, Image.DecompressionBombError) as error:
            raise StudioHTTPError("invalid_image", "Uploaded file is not a valid image.") from error
        media_type = _IMAGE_MEDIA_TYPES.get(str(image_format).upper())
        if media_type is None:
            raise StudioHTTPError("invalid_media_type", "Uploaded image format is not supported.")
        ingested = bridge_client.ingest_asset(temporary, media_type)
        if not isinstance(ingested, Mapping):
            _protocol_error()
        public_asset = _validate_ingested_asset(
            ingested,
            expected_asset_id="sha256:" + digest.hexdigest(),
            expected_media_type=media_type,
            expected_size=size,
        )
        return jsonify(public_asset), 201
    finally:
        temporary.unlink(missing_ok=True)


@bp.get("/api/logo-prompt/assets/<path:asset_id>")
@require_read_enabled
def asset(asset_id: str):
    if not is_asset_id(asset_id):
        raise StudioHTTPError(
            "invalid_request", "Asset ID is invalid.", details={"fields": ["asset_id"]}
        )
    resolved = bridge_client.call("resolve_asset", {"asset_id": asset_id})
    content, media_type, filename = _validate_resolved_asset(resolved, asset_id)
    return send_file(
        content,
        mimetype=media_type,
        download_name=filename,
        conditional=True,
        max_age=0,
    )


@bp.post("/api/logo-prompt/prompt-fragment")
@require_write_enabled
def prompt_fragment():
    payload = parse_json_fields({"description_zh": str, "asset_ids": list}, {})
    _require_nonempty(payload, "description_zh")
    if not payload["asset_ids"] or not all(isinstance(item, str) and item for item in payload["asset_ids"]):
        raise StudioHTTPError(
            "invalid_request", "Asset IDs are invalid.", details={"fields": ["asset_ids"]}
        )
    return _call("suggest_prompt_fragment", payload)


@bp.post("/api/logo-prompt/analyze")
@require_write_enabled
def analyze_logo():
    payload = parse_json_fields(
        {"theme": str, "asset_id": str},
        {
            "revision_id": str,
            "draft_id": str,
            "project_id": str,
            "app_name": str,
            "description": str,
            "logo_requirement": str,
        },
    )
    theme_ref = {"theme": payload.pop("theme")}
    for key in ("revision_id", "draft_id"):
        if key in payload:
            theme_ref[key] = payload.pop(key)
    asset_id = payload.pop("asset_id")
    validate_analysis_payload(theme_ref, asset_id)
    job_payload = {"theme_ref": theme_ref, "asset_id": asset_id}
    return jsonify(_job_payload(job_store.start_analysis(job_payload))), 202


@bp.post("/api/logo-prompt/compare")
@require_write_enabled
def compare():
    payload = parse_json_fields(
        {
            "left": dict,
            "right": dict,
            "compile_input": dict,
            "selection_policy": str,
            "count_per_side": int,
            "size": str,
        },
        {"evaluation": dict, "project_id": str},
    )
    project_id = payload.pop("project_id", None)
    payload["compile_input"] = _apply_project(dict(payload["compile_input"]), project_id)
    validate_comparison_payload(payload)
    return jsonify(_job_payload(job_store.start_comparison(payload))), 202


@bp.post("/api/logo-prompt/comparisons/<comparison_id>/evaluation")
@require_write_enabled
def record_evaluation(comparison_id: str):
    payload = parse_json_fields({"evaluation": dict}, {})
    validate_evaluation(payload["evaluation"], "payload.evaluation")
    return _call(
        "record_comparison_evaluation",
        {"comparison_id": comparison_id, "evaluation": payload["evaluation"]},
    )


@bp.get("/api/logo-prompt/jobs/<job_id>")
@require_read_enabled
def get_job(job_id: str):
    try:
        record = job_store.get_job(job_id)
    except KeyError as error:
        raise StudioHTTPError("job_not_found", "Prompt Studio job was not found.", 404) from error
    return jsonify(_job_payload(record))


@bp.post("/api/logo-prompt/jobs/<job_id>/cancel")
@require_write_enabled
def cancel_job(job_id: str):
    require_empty_json_object_or_no_body()
    try:
        record = job_store.cancel(job_id)
    except KeyError as error:
        raise StudioHTTPError("job_not_found", "Prompt Studio job was not found.", 404) from error
    return jsonify(_job_payload(record)), 202


@bp.post("/api/logo-prompt/jobs/<job_id>/retry")
@require_write_enabled
def retry_job(job_id: str):
    payload = parse_json_fields({"step": str}, {})
    if payload["step"] not in {"analysis", "left", "right"}:
        raise StudioHTTPError("invalid_request", "Retry step is invalid.", details={"fields": ["step"]})
    try:
        record = job_store.retry_failed(job_id, payload["step"])
    except KeyError as error:
        raise StudioHTTPError("job_not_found", "Prompt Studio job was not found.", 404) from error
    except ValueError as error:
        raise StudioHTTPError("retry_conflict", str(error), 409) from error
    return jsonify(_job_payload(record)), 202


@bp.post("/api/logo-prompt/drafts/<draft_id>/validate")
@require_write_enabled
def validate_draft(draft_id: str):
    require_empty_json_object_or_no_body()
    return _call("validate_draft", {"draft_id": draft_id})


@bp.post("/api/logo-prompt/drafts/<draft_id>/publish")
@require_write_enabled
def publish_draft(draft_id: str):
    payload = parse_json_fields(
        {
            "validation_token": str,
            "publisher_name": str,
            "change_note": str,
        },
        {"evidence_ids": list},
    )
    _require_nonempty(payload, "validation_token", "publisher_name", "change_note")
    payload.setdefault("evidence_ids", [])
    if not all(isinstance(item, str) and item for item in payload["evidence_ids"]):
        raise StudioHTTPError(
            "invalid_request", "Evidence IDs are invalid.", details={"fields": ["evidence_ids"]}
        )
    return _call("publish_draft", {"draft_id": draft_id, **payload})


@bp.post("/api/logo-prompt/restore")
@require_write_enabled
def restore():
    payload = parse_json_fields(
        {"theme": str, "source_revision_id": str},
        {"module_keys": list, "restore_all": bool},
    )
    _require_theme(payload["theme"])
    restore_all = payload.pop("restore_all", False)
    module_keys = payload.get("module_keys")
    if restore_all and module_keys is not None:
        raise StudioHTTPError(
            "invalid_request", "Choose all modules or explicit module keys, not both.",
            details={"fields": ["restore_all", "module_keys"]},
        )
    if not restore_all:
        if not isinstance(module_keys, list) or not module_keys or not all(
            isinstance(item, str) and item for item in module_keys
        ):
            raise StudioHTTPError(
                "invalid_request",
                "Explicit module keys are required unless restore_all is true.",
                details={"fields": ["module_keys", "restore_all"]},
            )
    return _call("restore_to_draft", payload, 201)
