from __future__ import annotations

from collections.abc import Mapping

from .contracts import PromptContractError, validate_id

ALLOWED_TEMPLATE_SECTIONS = {"product_context", "base_prompt", "dimensions", "rules", "references", "negative_constraints", "logo_requirement"}


def validate_package(package: Mapping) -> dict:
    if not isinstance(package, Mapping):
        raise PromptContractError("package must be an object")
    value = dict(package)
    validate_id(str(value.get("theme") or ""), "theme")
    dimensions = value.get("dimensions", [])
    if not isinstance(dimensions, list):
        raise PromptContractError("dimensions must be a list")
    dimension_ids = set()
    option_ids = set()
    for dimension in dimensions:
        if not isinstance(dimension, Mapping):
            raise PromptContractError("dimension must be an object")
        dimension_id = validate_id(str(dimension.get("id") or ""), "dimension_id")
        if dimension_id in dimension_ids:
            raise PromptContractError("duplicate dimension id")
        dimension_ids.add(dimension_id)
        options = dimension.get("options", [])
        if not isinstance(options, list):
            raise PromptContractError("dimension options must be a list")
        for option in options:
            option_id = validate_id(str(option.get("id") or ""), "option_id")
            if option_id in option_ids:
                raise PromptContractError("duplicate option id")
            option_ids.add(option_id)
            if option.get("enabled", True) and not str(option.get("prompt_fragment") or "").strip():
                raise PromptContractError("enabled option prompt_fragment is required")
    for section in value.get("template", []):
        if section not in ALLOWED_TEMPLATE_SECTIONS:
            raise PromptContractError(f"unknown template variable: {section}")
    return value
