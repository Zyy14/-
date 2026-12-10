"""Local HTTP validators mirroring the sibling Prompt Studio protocol schemas."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any


_STABLE_ID_RE = re.compile(r"^[a-z][a-z0-9_-]{0,127}$")
_REVISION_ID_RE = re.compile(r"^[a-z][a-z0-9_]{0,127}-r[0-9]{6}-[0-9a-f]{8}$")
_DRAFT_ID_RE = re.compile(r"^draft_[a-z][a-z0-9_]{0,127}_[0-9a-f]{32}$")
_ASSET_ID_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
_SIZE_RE = re.compile(r"[1-9][0-9]{1,4}x[1-9][0-9]{1,4}")


class PayloadValidationError(ValueError):
    def __init__(self, fields: Sequence[str]) -> None:
        self.fields = list(dict.fromkeys(fields))
        super().__init__("invalid Prompt Studio payload")


def is_asset_id(value: object) -> bool:
    return isinstance(value, str) and bool(_ASSET_ID_RE.fullmatch(value))


def _is_stable_id(value: object) -> bool:
    return isinstance(value, str) and bool(_STABLE_ID_RE.fullmatch(value))


def _is_revision_id(value: object) -> bool:
    return isinstance(value, str) and bool(_REVISION_ID_RE.fullmatch(value))


def _is_draft_id(value: object) -> bool:
    return isinstance(value, str) and bool(_DRAFT_ID_RE.fullmatch(value))


def _is_text(value: object, limit: int = 10_000) -> bool:
    return isinstance(value, str) and len(value) <= limit


def _raise_if_invalid(fields: list[str]) -> None:
    if fields:
        raise PayloadValidationError(fields)


def validate_snapshot_ref(value: object, path: str) -> None:
    if not isinstance(value, Mapping):
        raise PayloadValidationError([path])
    allowed = {"theme", "revision_id", "draft_id"}
    fields = [f"{path}.{name}" for name in value if name not in allowed]
    if not _is_stable_id(value.get("theme")):
        fields.append(f"{path}.theme")
    revision_id = value.get("revision_id")
    draft_id = value.get("draft_id")
    if revision_id is not None and not _is_revision_id(revision_id):
        fields.append(f"{path}.revision_id")
    if draft_id is not None and not _is_draft_id(draft_id):
        fields.append(f"{path}.draft_id")
    if revision_id is not None and draft_id is not None:
        fields.extend((f"{path}.revision_id", f"{path}.draft_id"))
    _raise_if_invalid(fields)


def validate_compile_request(
    value: object,
    path: str,
    *,
    allow_snapshot_fields: bool,
) -> None:
    if not isinstance(value, Mapping):
        raise PayloadValidationError([path])
    required = {"theme", "mode", "app_name"}
    optional = {
        "description",
        "logo_requirement",
        "include_name",
        "include_product_description",
        "seed",
        "category_id",
        "recipe_id",
        "fixed_options",
    }
    if allow_snapshot_fields:
        optional.update({"revision_id", "draft_id"})
    fields = [f"{path}.{name}" for name in value if name not in required | optional]
    fields.extend(f"{path}.{name}" for name in sorted(required) if name not in value)
    if not _is_stable_id(value.get("theme")):
        fields.append(f"{path}.theme")
    if value.get("mode") not in {"direct", "llm", "img2img"}:
        fields.append(f"{path}.mode")
    if not _is_text(value.get("app_name"), 500):
        fields.append(f"{path}.app_name")
    for name in ("description", "logo_requirement"):
        if name in value and not _is_text(value[name]):
            fields.append(f"{path}.{name}")
    for name in ("include_name", "include_product_description"):
        if name in value and not isinstance(value[name], bool):
            fields.append(f"{path}.{name}")
    seed = value.get("seed", 0)
    if not isinstance(seed, int) or isinstance(seed, bool) or seed < 0:
        fields.append(f"{path}.seed")
    for name in ("category_id", "recipe_id"):
        if name in value and not _is_stable_id(value[name]):
            fields.append(f"{path}.{name}")
    fixed = value.get("fixed_options")
    if "fixed_options" in value and (
        not isinstance(fixed, Mapping)
        or not all(_is_stable_id(key) and _is_stable_id(item) for key, item in fixed.items())
    ):
        fields.append(f"{path}.fixed_options")
    if allow_snapshot_fields:
        revision_id = value.get("revision_id")
        draft_id = value.get("draft_id")
        if revision_id is not None and not _is_revision_id(revision_id):
            fields.append(f"{path}.revision_id")
        if draft_id is not None and not _is_draft_id(draft_id):
            fields.append(f"{path}.draft_id")
        if revision_id is not None and draft_id is not None:
            fields.extend((f"{path}.revision_id", f"{path}.draft_id"))
    _raise_if_invalid(fields)


def validate_evaluation(value: object, path: str) -> None:
    if not isinstance(value, Mapping):
        raise PayloadValidationError([path])
    allowed = {"winner", "left_score", "right_score", "note"}
    fields = [f"{path}.{name}" for name in value if name not in allowed]
    if value.get("winner", "unset") not in {"left", "right", "tie", "unset"}:
        fields.append(f"{path}.winner")
    for name in ("left_score", "right_score"):
        if name in value:
            score = value[name]
            if (
                isinstance(score, bool)
                or not isinstance(score, (int, float))
                or not 0 <= score <= 10
            ):
                fields.append(f"{path}.{name}")
    note = value.get("note", "")
    if not isinstance(note, str) or len(note) > 2_000:
        fields.append(f"{path}.note")
    _raise_if_invalid(fields)


def validate_analysis_payload(theme_ref: object, asset_id: object) -> None:
    fields: list[str] = []
    try:
        validate_snapshot_ref(theme_ref, "payload.theme_ref")
    except PayloadValidationError as error:
        fields.extend(error.fields)
    if not is_asset_id(asset_id):
        fields.append("payload.asset_id")
    _raise_if_invalid(fields)


def validate_comparison_payload(value: object) -> None:
    if not isinstance(value, Mapping):
        raise PayloadValidationError(["payload"])
    required = {
        "left",
        "right",
        "compile_input",
        "selection_policy",
        "count_per_side",
        "size",
    }
    optional = {"evaluation"}
    fields = [f"payload.{name}" for name in value if name not in required | optional]
    fields.extend(f"payload.{name}" for name in sorted(required) if name not in value)
    for side in ("left", "right"):
        try:
            validate_snapshot_ref(value.get(side), f"payload.{side}")
        except PayloadValidationError as error:
            fields.extend(error.fields)
    try:
        validate_compile_request(
            value.get("compile_input"),
            "payload.compile_input",
            allow_snapshot_fields=False,
        )
    except PayloadValidationError as error:
        fields.extend(error.fields)

    policy = value.get("selection_policy")
    if policy not in {"fixed_common", "per_snapshot_defaults"}:
        fields.append("payload.selection_policy")
    compile_input = value.get("compile_input")
    if isinstance(compile_input, Mapping):
        common_theme = compile_input.get("theme")
        for side in ("left", "right"):
            snapshot = value.get(side)
            if isinstance(snapshot, Mapping) and snapshot.get("theme") != common_theme:
                fields.append(f"payload.{side}.theme")
        if policy == "per_snapshot_defaults" and (
            compile_input.get("category_id") is not None
            or compile_input.get("recipe_id") is not None
            or bool(compile_input.get("fixed_options"))
        ):
            fields.append("payload.compile_input.selection")
    count = value.get("count_per_side")
    if not isinstance(count, int) or isinstance(count, bool) or not 1 <= count <= 4:
        fields.append("payload.count_per_side")
    size = value.get("size")
    if not isinstance(size, str) or not _SIZE_RE.fullmatch(size):
        fields.append("payload.size")
    if "evaluation" in value:
        try:
            validate_evaluation(value["evaluation"], "payload.evaluation")
        except PayloadValidationError as error:
            fields.extend(error.fields)
    _raise_if_invalid(fields)
