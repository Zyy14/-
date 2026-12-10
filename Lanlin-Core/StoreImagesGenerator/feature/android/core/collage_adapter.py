"""Narrow production adapter around the independently runnable collage demo."""

from __future__ import annotations

import copy
import hashlib
import json
import logging
from pathlib import Path
from typing import Any, Callable

from PIL import Image

import config
from core.collage_ai_facade import CollageAIFacade, allocate_template_model_paths
from core.collage_result_store import write_manifest_atomic
from core.generation_contracts import TemplateArtifact, TemplateRunManifest
from core.android_page_planner import plan_android_pages
from core.android_layout_profiles import profile_params
from demo.collage_poster import ai_client
from demo.collage_poster import template_catalog
from demo.collage_poster.engine.project_input import Canvas, ProjectInput
from demo.collage_poster.engine.runner import run as engine_run
from demo.collage_poster.engine.schema import validate_template
from demo.collage_poster.handlers import HANDLERS


DEMO_ROOT = Path(__file__).resolve().parents[1] / "demo" / "collage_poster"
TEMPLATES_ROOT = DEMO_ROOT / "templates"
_logger = logging.getLogger(__name__)


def _canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _template_hash(template: dict) -> str:
    return hashlib.sha256(_canonical_json(template).encode("utf-8")).hexdigest()


def _validated_template(template: Any) -> dict:
    snapshot = copy.deepcopy(template)
    validate_template(snapshot, HANDLERS.keys())
    template_id = snapshot.get("id")
    if not isinstance(template_id, str) or not template_id.strip() or Path(template_id).name != template_id:
        raise ValueError("模板 id 必须为安全的非空字符串")
    tiles = snapshot.get("tiles", 1)
    if not isinstance(tiles, int) or isinstance(tiles, bool) or tiles <= 0:
        raise ValueError("模板 tiles 必须为正整数")
    if snapshot.get("platform") == "android":
        canvas = snapshot.get("canvas")
        if not isinstance(canvas, dict) or canvas.get("w") != 1242 or canvas.get("h") != 2208:
            raise ValueError("Android canvas 必须为 1242x2208")
        if tiles != 5:
            raise ValueError("Android 模板 tiles 必须为 5")
        if template_need(snapshot) != 5:
            raise ValueError("Android 模板必须读取五个截图")
        roles = snapshot.get("page_roles")
        if not isinstance(roles, list) or not roles or any(
            not isinstance(role, str) or not role.strip() for role in roles
        ):
            raise ValueError("Android page_roles 必须为非空字符串列表")
        required = snapshot.get("required_roles", [])
        if not isinstance(required, list) or any(role not in roles for role in required):
            raise ValueError("Android required_roles 必须是 page_roles 的子集")
        profiles = snapshot.get("layout_profiles")
        allowed_profiles = {
            "clean_showcase", "tilted_overflow", "chat_focus", "large_call",
        }
        if not isinstance(profiles, dict) or any(
            not isinstance(value, str) or value not in allowed_profiles
            for value in profiles.values()
        ):
            raise ValueError("Android layout_profiles 必须映射到受支持的 profile")
        people_policy = snapshot.get("people_policy")
        if not isinstance(people_policy, dict):
            raise ValueError("Android people_policy 必须为对象")
    return snapshot


def load_template_by_id(template_id: str) -> dict:
    if not isinstance(template_id, str) or not template_id or Path(template_id).name != template_id:
        raise ValueError("未知模板")
    path = TEMPLATES_ROOT / f"{template_id}.json"
    if not path.is_file():
        raise ValueError(f"未知模板: {template_id}")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        template = _validated_template(raw)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        raise ValueError(f"模板无效: {template_id}") from exc
    if template["id"] != template_id:
        raise ValueError(f"模板 id 与文件名不一致: {template_id}")
    return template


def template_need(template: dict) -> int:
    max_index = -1
    for step in template.get("steps") or []:
        if not isinstance(step, dict) or step.get("type") != "load_asset":
            continue
        params = step.get("params") or {}
        if params.get("from") != "screenshots":
            continue
        index = params.get("index")
        if not isinstance(index, int) or isinstance(index, bool) or index < 0:
            raise ValueError("截图 load_asset index 必须为非负整数")
        max_index = max(max_index, index)
    return max_index + 1


def _template_canvas(template: dict) -> Canvas:
    """Resolve canvas from Android metadata, retaining global defaults elsewhere."""
    if template.get("platform") == "android":
        canvas = template["canvas"]
        return Canvas(int(canvas["w"]), int(canvas["h"]), tiles=int(template["tiles"]))
    return Canvas(config.CANVAS_WIDTH, config.CANVAS_HEIGHT, tiles=int(template.get("tiles", 1)))


def _android_candidates(product: dict, source_pages: tuple[int, ...]) -> list[dict]:
    pages = {page.get("index"): page for page in product.get("pages") or [] if isinstance(page, dict)}
    candidates = []
    for source_page in source_pages:
        page = pages.get(source_page) or {}
        role = page.get("role", page.get("page_role", "showcase"))
        confidence = page.get("confidence", 0.0 if role == "showcase" else 0.5)
        candidates.append({
            "source_page": source_page,
            "role": role,
            "confidence": confidence,
            "signals": page.get("signals", ()),
            "safe_for_large_phone": page.get("safe_for_large_phone", True),
        })
    return candidates


def _prepare_android_template(
    product: dict, template: dict, source_pages: tuple[int, ...], seed: int,
) -> tuple[dict, dict | None]:
    """Attach a semantic plan to a template without changing its static source file."""
    snapshot = _validated_template(template)
    if snapshot.get("platform") != "android":
        return snapshot, None
    existing = snapshot.get("runtime_page_plan")
    if isinstance(existing, dict) and isinstance(existing.get("pages"), list):
        return snapshot, existing
    plan = plan_android_pages(
        _android_candidates(product, source_pages),
        seed=seed,
        required_roles=tuple(snapshot.get("required_roles") or ()),
    )
    page_by_index = {page.position: page.to_dict() for page in plan.pages}
    for step in snapshot["steps"]:
        params = step.setdefault("params", {})
        if step.get("type") == "load_asset":
            if params.get("from") != "screenshots":
                continue
            index = params.get("index")
            if isinstance(index, int) and index in page_by_index:
                params["runtime_page"] = copy.deepcopy(page_by_index[index])
        elif step.get("type") == "resolve_layout":
            tile = params.get("tile", 0)
            if isinstance(tile, int) and tile in page_by_index:
                page = page_by_index[tile]
                profile = profile_params(page["layout_profile"])
                params["layout"] = {
                    key: profile[key]
                    for key in (
                        "phone_anchor", "phone_top_frac", "phone_height_frac",
                        "phone_h_shift", "tilt_angles", "phone_overflow",
                        "wrap_axes", "title_center",
                    )
                    if key in profile
                }
                params["runtime_page"] = copy.deepcopy(page)
        elif step.get("type") == "gen_title":
            index = params.get("slogan_index", 0)
            if isinstance(index, int) and index in page_by_index:
                params["slogan_index"] = index
    snapshot["runtime_page_plan"] = plan.to_dict()
    return snapshot, snapshot["runtime_page_plan"]


def _template_metadata(snapshot: dict, page_plan: dict | None = None) -> dict:
    metadata = {"label": snapshot.get("label") or snapshot["id"]}
    if snapshot.get("platform") == "android":
        metadata.update({
            "platform": "android",
            "canvas": copy.deepcopy(snapshot["canvas"]),
            "page_plan": copy.deepcopy(page_plan or snapshot.get("runtime_page_plan") or {}),
            "people_policy": copy.deepcopy(snapshot.get("people_policy") or {}),
        })
    return metadata


def _preview_entries(template: dict, *, strict: bool) -> list[tuple[Path, str]]:
    return template_catalog.preview_entries(
        template, demo_root=DEMO_ROOT, strict=strict,
    )


def template_previews(
    template: dict,
    *,
    strict: bool,
    url_builder: Callable[[str, int], str],
) -> list[dict]:
    return template_catalog.template_previews(
        template, demo_root=DEMO_ROOT, strict=strict, url_builder=url_builder,
    )


def require_toolflow_template(template: dict) -> dict:
    if template.get("toolflow_enabled") is not True:
        raise ValueError("模板未开放用于工具流生产")
    _preview_entries(template, strict=True)
    return template


def resolve_preview_file(
    template_id: str, index: int, *, require_toolflow: bool,
) -> Path:
    template = load_template_by_id(template_id)
    if require_toolflow:
        require_toolflow_template(template)
    entries = _preview_entries(template, strict=True)
    if not isinstance(index, int) or isinstance(index, bool) or not 0 <= index < len(entries):
        raise ValueError("模板参考图序号无效")
    return entries[index][0]


def list_templates() -> list[dict]:
    catalog = []
    for path in sorted(TEMPLATES_ROOT.glob("*.json")):
        try:
            template = load_template_by_id(path.stem)
            if template.get("toolflow_enabled") is not True:
                continue
            require_toolflow_template(template)
            catalog.append({
                "id": template["id"],
                "label": template.get("label") or template["id"],
                "need": template_need(template),
                "tiles": int(template.get("tiles", 1)),
                "output_hint": "dynamic",
                "supports_batch": True,
                "preview_images": template_previews(
                    template,
                    strict=True,
                    url_builder=lambda template_id, index: (
                        f"/api/collage/templates/{template_id}/previews/{index}"
                    ),
                ),
            })
            if template.get("platform"):
                catalog[-1]["platform"] = template["platform"]
            if isinstance(template.get("canvas"), dict):
                catalog[-1]["canvas"] = copy.deepcopy(template["canvas"])
        except ValueError as exc:
            _logger.error("collage 模板 %s 未进入工具流目录: %s", path.stem, exc)
    return catalog


def build_project_input(product: dict, template: dict, source_pages: tuple[int, ...]) -> ProjectInput:
    if not isinstance(source_pages, tuple) or len(source_pages) != len(set(source_pages)):
        raise ValueError("source_pages 必须是不重复的 tuple")
    need = template_need(template)
    if len(source_pages) != need:
        raise ValueError(f"source_pages 数量必须等于模板需要的 {need}")
    pages = {page.get("index"): page for page in product.get("pages") or [] if isinstance(page, dict)}
    selected = []
    for index in source_pages:
        page = pages.get(index)
        if page is None or not page.get("screenshot") or not Path(page["screenshot"]).is_file():
            raise ValueError(f"source_pages 包含不可用页面: {index}")
        selected.append(page)
    description = str(product.get("description") or product.get("intro") or product.get("name") or "").strip()
    name = str(product.get("name") or product.get("id") or "").strip()
    slogans = tuple(str(page.get("title") or name).strip() for page in selected)
    return ProjectInput(
        project_name=name,
        app_desc=description or name,
        slogan=next((value for value in slogans if value), name),
        screenshots=tuple(str(page["screenshot"]) for page in selected),
        slogans=slogans,
        canvas=_template_canvas(template),
    )


def _resolve_asset(relative: str, *, allowed_absolute: tuple[str, ...] = ()) -> str:
    requested = Path(relative)
    if requested.is_absolute():
        candidate = requested.resolve()
        allowed = {Path(path).resolve() for path in allowed_absolute}
        if candidate not in allowed:
            raise ValueError("运行时素材绝对路径未获授权")
        return str(candidate)

    candidate = (DEMO_ROOT / requested).resolve()
    try:
        candidate.relative_to(DEMO_ROOT.resolve())
    except ValueError as exc:
        raise ValueError("模板素材路径越出 demo 根目录") from exc
    return str(candidate)


def _variant_dir(product_id: str, batch_stamp: str, variant: int) -> Path:
    return config.OUTPUT_DIR / product_id / "collage" / batch_stamp / f"v{variant}"


def _write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _failure_detail(error: Exception | None) -> dict:
    if isinstance(error, ai_client.ModerationBlocked):
        code, retryable = "moderation_blocked", False
    elif isinstance(error, ai_client.AIGenerationError):
        code, retryable = "ai_generation_error", True
    else:
        code = type(error).__name__ if error else "variant_failed"
        retryable = False
    return {
        "stage": "variant",
        "code": code,
        "retryable": retryable,
        "message": str(error)[:500] if error is not None else "variant failed",
    }


def build_error_manifest(product, template, source_pages, batch_stamp, variant, options, error) -> TemplateRunManifest:
    snapshot = _validated_template(template)
    events = list(getattr(error, "_collage_events", ()) or ())
    detail = _failure_detail(error)
    if not events or events[-1].get("code") != detail["code"]:
        events.append(detail)
    return TemplateRunManifest(
        product_id=product["id"], batch_stamp=batch_stamp, variant=variant, engine="collage",
        source_pages=source_pages, artifacts=(), template_id=snapshot["id"],
        template_sha256=_template_hash(snapshot), seed=options.get("seed"), options=options,
        template_metadata=_template_metadata(snapshot),
        warnings=tuple(events),
        status="error", capabilities={"set_rerun": True, "artifact_retry": False},
    )


# Kept for the demo adapter's existing focused tests and callers.
_error_manifest = build_error_manifest


def archive_failed_variant(
    product: dict,
    template: dict,
    source_pages: tuple[int, ...],
    batch_stamp: str,
    variant: int,
    options: dict,
    error: Exception,
) -> TemplateRunManifest:
    effective_template = getattr(error, "_collage_template_snapshot", template)
    manifest = build_error_manifest(
        product, effective_template, source_pages, batch_stamp, variant, options, error,
    )
    variant_dir = _variant_dir(product["id"], batch_stamp, variant)
    variant_dir.mkdir(parents=True, exist_ok=True)
    _write_json(variant_dir / "template.json", _validated_template(effective_template))
    write_manifest_atomic(variant_dir / "meta.json", manifest)
    return manifest


def run_template_variant(
    product: dict,
    template: dict,
    source_pages: tuple[int, ...],
    batch_stamp: str,
    variant: int,
    options: dict,
    on_step: Callable | None = None,
) -> TemplateRunManifest:
    persisted_options = copy.deepcopy(options or {})
    persisted_options.pop("event_sink", None)
    requested_seed = persisted_options.get("seed")
    allocation_seed = requested_seed if isinstance(requested_seed, int) else variant
    snapshot, page_plan = _prepare_android_template(product, template, source_pages, allocation_seed)
    fixed_paths = allocate_template_model_paths(snapshot, source_pages, allocation_seed)
    for step in snapshot["steps"]:
        step.setdefault("params", {})["_step_id"] = step["id"]
        if step.get("type") == "pick_person" and step["id"] in fixed_paths:
            step["params"]["picked_path"] = fixed_paths[step["id"]]
    shared = build_project_input(product, snapshot, source_pages)
    warnings: list[dict] = []
    external_sink = (options or {}).get("event_sink")

    def event_sink(event: dict) -> None:
        warnings.append(copy.deepcopy(event))
        if callable(external_sink):
            external_sink(copy.deepcopy(event))

    runtime_options = copy.deepcopy(persisted_options)
    runtime_options["event_sink"] = event_sink
    seed = persisted_options.get("seed")
    handlers = HANDLERS
    if on_step is not None:
        def wrap(step_type, handler):
            def invoke(ctx, inputs, params):
                value = handler(ctx, inputs, params)
                on_step(step_type)
                return value
            return invoke
        handlers = {name: wrap(name, handler) for name, handler in HANDLERS.items()}
    try:
        def resolve_asset(path: str) -> str:
            return _resolve_asset(path, allowed_absolute=shared.screenshots)

        result = engine_run(
            snapshot, shared, ai=CollageAIFacade(ai_client, event_sink), resolve_asset=resolve_asset,
            seed=seed, options=runtime_options, handlers=handlers,
            parallel=bool(persisted_options.get("parallel", False)),
            max_workers=int(persisted_options.get("max_workers", 3)),
        )
    except Exception as exc:
        # Preserve the exact in-memory template and provider events for failed-variant replay.
        exc._collage_template_snapshot = copy.deepcopy(snapshot)
        exc._collage_events = copy.deepcopy(warnings)
        raise
    variant_dir = _variant_dir(product["id"], batch_stamp, variant)
    variant_dir.mkdir(parents=True, exist_ok=True)
    artifacts = []
    position = 0
    for output in result.outputs:
        values = output if isinstance(output, list) else [output]
        for image in values:
            if not isinstance(image, Image.Image):
                raise ValueError("模板 output 必须是 PIL.Image 或图片列表")
            position += 1
            filename = f"{position:02d}.png"
            image.convert("RGB").save(variant_dir / filename)
            rel_path = (variant_dir / filename).relative_to(config.OUTPUT_DIR).as_posix()
            artifacts.append(TemplateArtifact(position=position, rel_path=rel_path, status="done"))
    _write_json(variant_dir / "template.json", snapshot)
    if result.quality_reports:
        _write_json(variant_dir / "quality_reports.json", result.quality_reports)
    if result.timings:
        _write_json(variant_dir / "timings.json", result.timings)
    manifest = TemplateRunManifest(
        product_id=product["id"], batch_stamp=batch_stamp, variant=variant, engine="collage",
        source_pages=source_pages, artifacts=tuple(artifacts), template_id=snapshot["id"],
        template_sha256=_template_hash(snapshot), seed=result.seed, options=persisted_options,
        template_metadata=_template_metadata(snapshot, page_plan),
        warnings=tuple(warnings), status="done",
        capabilities={"set_rerun": True, "artifact_retry": False},
    )
    write_manifest_atomic(variant_dir / "meta.json", manifest)
    return manifest


def run_template_batch(
    product: dict,
    template: dict,
    source_pages: tuple[int, ...],
    batch_stamp: str,
    variants: int,
    options: dict,
    on_variant: Callable | None = None,
) -> list[TemplateRunManifest]:
    manifests = []
    for variant in range(1, variants + 1):
        try:
            manifest = run_template_variant(product, template, source_pages, batch_stamp, variant, options)
        except Exception as exc:  # A failed set must not abort the remaining variants.
            manifest = archive_failed_variant(
                product, template, source_pages, batch_stamp, variant, options, exc,
            )
        manifests.append(manifest)
        if on_variant is not None:
            on_variant(variant, manifest)
    return manifests
