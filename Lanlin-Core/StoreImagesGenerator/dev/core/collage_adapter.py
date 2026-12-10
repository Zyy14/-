"""Narrow production adapter around the independently runnable collage demo."""

from __future__ import annotations

import copy
import hashlib
import json
import logging
import random
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable

from PIL import Image

import config
from core.collage_ai_facade import CollageAIFacade, allocate_template_model_paths
from core.designer.prompt_text import has_full_image_direction
from core.collage_result_store import read_manifest, read_template_snapshot, write_manifest_atomic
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
_TOOLFLOW_FLAG_RE = re.compile(
    r'("toolflow_enabled"\s*:\s*)'
    r'(true|false|null|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|"(?:\\.|[^"\\])*")'
)
# 未显式传 seed 时，模特分配/页面编排派生种子的随机范围，与 demo 引擎自身
# run-level seed 的派生范围（demo/collage_poster/engine/runner.py::_SEED_MAX）保持一致。
_ALLOCATION_SEED_MAX = 2**31 - 1
_MAX_TEMPLATE_WORKERS = 10


def _template_run_controls(options: dict) -> tuple[bool, int]:
    """产品入口缺省并行。线程数夹在 1 到 10，缺省 10。"""
    parallel = bool(options.get("parallel", True))
    raw = options.get("max_workers", _MAX_TEMPLATE_WORKERS)
    try:
        workers = int(raw)
    except (TypeError, ValueError):
        workers = _MAX_TEMPLATE_WORKERS
    return parallel, min(_MAX_TEMPLATE_WORKERS, max(1, workers))


def _canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _template_hash(template: dict) -> str:
    return hashlib.sha256(_canonical_json(template).encode("utf-8")).hexdigest()


def _validate_designer_ai_pages(snapshot: dict) -> None:
    """designer_ai 模板没有 steps（不是 step-DAG），校验其自有的 pages 结构。

    发布方见 core/designer/publisher.py；运行时消费方见 core/designer/runtime.py
    + run_designer_template_variant()。
    """
    pages = snapshot.get("pages")
    if not isinstance(pages, list) or not pages:
        raise ValueError("designer_ai 模板必须有非空 pages 列表")
    seen_indices: set[int] = set()
    for i, page in enumerate(pages):
        if not isinstance(page, dict):
            raise ValueError(f"pages[{i}] 必须是对象")
        idx = page.get("index")
        if not isinstance(idx, int) or isinstance(idx, bool) or idx < 0:
            raise ValueError(f"pages[{i}].index 必须为非负整数")
        if idx in seen_indices:
            raise ValueError(f"pages 里出现重复 index: {idx}")
        seen_indices.add(idx)
        render_mode = page.get("render_mode") or "ai_edit"
        if render_mode in ("layout_decorate", "fan"):
            if not isinstance(page.get("prompt"), str) or not page["prompt"].strip():
                raise ValueError(f"pages[{i}].prompt 必须为非空字符串")
        else:
            if not has_full_image_direction(page.get("ai_prompt"), page.get("bg_prompt")):
                raise ValueError(f"pages[{i}] 的整图 Prompt 或背景 Prompt 必须有一个非空")
        if not isinstance(page.get("ref_image"), str) or not page["ref_image"].strip():
            raise ValueError(f"pages[{i}].ref_image 必须为非空字符串")


def _validated_template(template: Any) -> dict:
    snapshot = copy.deepcopy(template)
    if snapshot.get("engine") == "designer_ai":
        _validate_designer_ai_pages(snapshot)
    else:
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
    if template.get("engine") == "designer_ai":
        from core.designer.runtime import page_needs_source_screenshot

        return sum(
            1 for page in (template.get("pages") or []) if page_needs_source_screenshot(page)
        )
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


def list_template_availability() -> list[dict]:
    """管理页目录：全部模板 JSON，含未开放和读不出来的文件。"""
    if not TEMPLATES_ROOT.is_dir():
        return []
    return [_availability_row(path) for path in sorted(TEMPLATES_ROOT.glob("*.json"))]


def _availability_row(path: Path) -> dict:
    template_id = path.stem
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return _unavailable_row(template_id, "模板文件无法读取")
    if not isinstance(raw, dict) or raw.get("id") != template_id:
        reason = "模板 id 与文件名不一致" if isinstance(raw, dict) else "模板文件无法读取"
        return _unavailable_row(template_id, reason)
    label = raw.get("label") or template_id
    if not isinstance(label, str) or not label.strip():
        label = template_id
    enabled = raw.get("toolflow_enabled") is True
    admitted = False
    blocked_reason = ""
    if enabled:
        try:
            require_toolflow_template(load_template_by_id(template_id))
            admitted = True
        except ValueError as exc:
            blocked_reason = str(exc)
    return {
        "id": template_id,
        "label": label.strip(),
        "source": "designer" if raw.get("engine") == "designer_ai" else "handwritten",
        "enabled": enabled,
        "admitted": admitted,
        "toggleable": True,
        "blocked_reason": blocked_reason,
    }


def set_toolflow_enabled(template_id: str, enabled: bool) -> dict:
    """只改模板 JSON 里的 toolflow_enabled，其余文本保持原样。"""
    if not isinstance(enabled, bool):
        raise ValueError("enabled 必须是布尔值")
    path = _template_json_path(template_id)
    if not path.is_file():
        raise ValueError(f"未知模板: {template_id}")
    try:
        original = path.read_text(encoding="utf-8")
        raw = json.loads(original)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"模板无效: {template_id}") from exc
    if not isinstance(raw, dict) or raw.get("id") != template_id:
        raise ValueError(f"模板无效: {template_id}")
    updated = _rewrite_toolflow_flag(original, enabled)
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(updated, encoding="utf-8")
    try:
        parsed = json.loads(tmp.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        tmp.unlink(missing_ok=True)
        raise ValueError(f"模板无效: {template_id}") from exc
    if not isinstance(parsed, dict) or parsed.get("toolflow_enabled") is not enabled:
        tmp.unlink(missing_ok=True)
        raise ValueError(f"模板开关写入失败: {template_id}")
    tmp.replace(path)
    return {"id": template_id, "enabled": enabled}


def _template_json_path(template_id: str) -> Path:
    if (
        not isinstance(template_id, str)
        or not template_id
        or template_id != Path(template_id).name
        or "\\" in template_id
    ):
        raise ValueError("未知模板")
    return TEMPLATES_ROOT / f"{template_id}.json"


def _rewrite_toolflow_flag(text: str, enabled: bool) -> str:
    literal = "true" if enabled else "false"
    match = _TOOLFLOW_FLAG_RE.search(text)
    if match:
        return text[:match.start(2)] + literal + text[match.end(2):]
    brace = text.find("{")
    if brace < 0:
        raise ValueError("模板无效")
    newline = text.find("\n", brace)
    indent = "  "
    if newline != -1:
        indent_match = re.match(r"[ \t]+", text[newline + 1:])
        if indent_match:
            indent = indent_match.group(0)
    return text[:brace + 1] + f'\n{indent}"toolflow_enabled": {literal},' + text[brace + 1:]


def _unavailable_row(template_id: str, reason: str) -> dict:
    return {
        "id": template_id,
        "label": template_id,
        "source": "handwritten",
        "enabled": False,
        "admitted": False,
        "toggleable": False,
        "blocked_reason": reason,
    }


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
            if template.get("engine"):
                catalog[-1]["engine"] = template["engine"]
        except ValueError as exc:
            _logger.error("collage 模板 %s 未进入工具流目录: %s", path.stem, exc)
    return catalog


def pick_random_template(n_shots: int) -> str | None:
    """从 list_templates()（已只含 toolflow_enabled=true 的可用模板）里随机挑一个模板 id。

    手写模板仍要求 need<=n_shots。设计台模板只要项目至少有 1 张截图就可以入选，
    张数不够时由 resolve_designer_source_pages 循环补齐。无可用模板回落 None。
    """
    eligible = []
    for item in list_templates():
        need = item.get("need", 0)
        if item.get("engine") == "designer_ai":
            if n_shots >= 1 and need >= 1:
                eligible.append(item["id"])
        elif need <= n_shots:
            eligible.append(item["id"])
    return random.choice(eligible) if eligible else None


def usable_screenshot_indexes(product: dict | None) -> tuple[int, ...]:
    """按页号返回这个项目里确实有截图的页。"""
    pages = [page for page in ((product or {}).get("pages") or []) if isinstance(page, dict)]

    def sort_key(page: dict) -> tuple[int, int]:
        index = page.get("index")
        if isinstance(index, int) and not isinstance(index, bool):
            return (0, index)
        return (1, 0)

    seen: set[int] = set()
    indexes: list[int] = []
    for page in sorted(pages, key=sort_key):
        index = page.get("index")
        if isinstance(index, bool) or not isinstance(index, int) or index <= 0 or index in seen:
            continue
        if not page.get("screenshot"):
            continue
        seen.add(index)
        indexes.append(index)
    return tuple(indexes)


def cycle_source_pages(indexes: tuple[int, ...] | list[int], need: int) -> tuple[int, ...]:
    """把已有页号循环铺到 need 个素材位。两张图、四个位时得到 (1, 2, 1, 2)。"""
    usable = tuple(indexes)
    if need < 0:
        raise ValueError("模板截图数量无效")
    if need == 0:
        return ()
    if not usable:
        raise ValueError("项目没有可用截图")
    return tuple(usable[offset % len(usable)] for offset in range(need))


def resolve_designer_source_pages(
    product: dict | None,
    requested: tuple[int, ...] | None,
    need: int,
) -> tuple[int, ...]:
    """为设计台模板排好素材位。

    requested 为 None 时按页号使用全部有图页。否则保留请求顺序，丢掉没有截图的页号。
    选中的页都没有图时，改用这个项目实际有图的页，再按顺序循环补齐。
    """
    available = usable_screenshot_indexes(product)
    if requested is None:
        chosen = available
    else:
        available_set = set(available)
        chosen = tuple(index for index in requested if index in available_set)
        if not chosen:
            chosen = available
    return cycle_source_pages(chosen, need)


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
        code, retryable = "moderation_blocked", True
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


def run_designer_template_variant(
    product: dict,
    template: dict,
    source_pages: tuple[int, ...],
    batch_stamp: str,
    variant: int,
    options: dict,
) -> TemplateRunManifest:
    """engine="designer_ai" 模板的运行时分支：不走 step-DAG engine_run，改由
    core/designer/runtime.py 用主工具的截图/slogan/产品描述跑设计台的生成流水线
    （materialize_background_prompt + build_generation_prompt + generate_store_image
    + 标题合成），产出与 run_template_variant 完全同构的 TemplateRunManifest，
    对上层（app.py 的任务编排）零感知差异。
    """
    from core.designer import runtime as designer_runtime

    snapshot = _validated_template(template)
    need = template_need(snapshot)
    if len(source_pages) != need:
        raise ValueError(f"source_pages 数量必须等于模板需要的 {need}")

    persisted_options = copy.deepcopy(options or {})
    persisted_options.pop("event_sink", None)

    try:
        images = designer_runtime.run_designer_template(
            product, snapshot, source_pages, persisted_options,
        )
    except Exception as exc:
        exc._collage_template_snapshot = copy.deepcopy(snapshot)
        raise

    variant_dir = _variant_dir(product["id"], batch_stamp, variant)
    variant_dir.mkdir(parents=True, exist_ok=True)
    artifacts = []
    for position, image in enumerate(images, start=1):
        if not isinstance(image, Image.Image):
            raise ValueError("designer_ai 模板 output 必须是 PIL.Image")
        filename = f"{position:02d}.png"
        image.convert("RGB").save(variant_dir / filename)
        rel_path = (variant_dir / filename).relative_to(config.OUTPUT_DIR).as_posix()
        artifacts.append(TemplateArtifact(position=position, rel_path=rel_path, status="done"))
    _write_json(variant_dir / "template.json", snapshot)
    manifest = TemplateRunManifest(
        # TemplateRunManifest.engine 是清单契约本身固定的取值（见
        # generation_contracts.py 的 __post_init__），不是模板的 engine 字段——
        # 两者是不同层面的概念，这里必须仍然填 "collage"。
        product_id=product["id"], batch_stamp=batch_stamp, variant=variant, engine="collage",
        source_pages=source_pages, artifacts=tuple(artifacts), template_id=snapshot["id"],
        template_sha256=_template_hash(snapshot), seed=persisted_options.get("seed"),
        options=persisted_options,
        template_metadata=_template_metadata(snapshot),
        warnings=(), status="done",
        capabilities={"set_rerun": True, "artifact_retry": False},
    )
    write_manifest_atomic(variant_dir / "meta.json", manifest)
    return manifest


def retry_designer_page(
    product: dict,
    batch_stamp: str,
    variant: int,
    position: int,
) -> str:
    """重跑设计台成图的一页。成功后原位覆盖这一张，其它张不动。失败时原图保留。"""
    snapshot = read_template_snapshot(product["id"], batch_stamp, variant)
    if not isinstance(snapshot, dict) or snapshot.get("engine") != "designer_ai":
        raise ValueError("只有设计台模板可以单张重试")
    manifest = read_manifest(
        _variant_dir(product["id"], batch_stamp, variant) / "meta.json"
    )
    if manifest is None:
        raise ValueError("模板结果不存在")
    artifact = next(
        (item for item in manifest.artifacts if item.position == int(position)),
        None,
    )
    if artifact is None:
        raise ValueError("这一张成图不存在")
    from core.designer import runtime as designer_runtime

    images = designer_runtime.run_designer_template(
        product,
        snapshot,
        tuple(manifest.source_pages),
        copy.deepcopy(manifest.options or {}),
        page_position=int(position),
    )
    if not images or any(not isinstance(image, Image.Image) for image in images):
        raise ValueError("设计台重试必须返回图片")
    template_pages = snapshot.get("pages") or []
    from core.designer.spread import spread_of
    target = template_pages[int(position) - 1]
    group = spread_of(target)
    if group:
        positions = [
            index + 1 for index, page in enumerate(template_pages)
            if (spread_of(page) or {}).get("id") == group.get("id")
        ]
    else:
        positions = [int(position)]
    if len(images) != len(positions):
        raise ValueError("设计台重试返回的张数和连页不一致")
    written = []
    temporaries = []
    try:
        for image, page_position in zip(images, positions):
            item = next(
                (entry for entry in manifest.artifacts if entry.position == page_position),
                None,
            )
            if item is None:
                raise ValueError(f"成图 {page_position} 不存在")
            dest = config.OUTPUT_DIR / item.rel_path
            temporary = dest.with_name(f".{dest.name}.retry")
            image.convert("RGB").save(temporary, format="PNG")
            temporaries.append((temporary, dest))
        for temporary, dest in temporaries:
            temporary.replace(dest)
            written.append(dest.relative_to(config.OUTPUT_DIR).as_posix())
    finally:
        for temporary, _dest in temporaries:
            if temporary.exists():
                temporary.unlink()
    return written


def run_template_variant(
    product: dict,
    template: dict,
    source_pages: tuple[int, ...],
    batch_stamp: str,
    variant: int,
    options: dict,
    on_step: Callable | None = None,
) -> TemplateRunManifest:
    if template.get("engine") == "designer_ai":
        return run_designer_template_variant(
            product, template, source_pages, batch_stamp, variant, options,
        )
    persisted_options = copy.deepcopy(options or {})
    persisted_options.pop("event_sink", None)
    requested_seed = persisted_options.get("seed")
    if isinstance(requested_seed, int):
        allocation_seed = requested_seed
    else:
        # 首次生成（未显式传 seed）：派生一个真随机种子，绝不能退化成套号 variant。
        # 模特另用每次运行新抽的 model_seed，不跟这份引擎种子绑死。
        allocation_seed = random.randrange(_ALLOCATION_SEED_MAX)
        persisted_options["seed"] = allocation_seed
    snapshot, page_plan = _prepare_android_template(product, template, source_pages, allocation_seed)
    # 每次生成都重新抽模特，不沿用快照里上次固化的人选；种子也换新的，避免同种子抽出同一批人。
    for step in snapshot.get("steps") or []:
        if isinstance(step, dict) and step.get("type") == "pick_person":
            params = step.get("params")
            if isinstance(params, dict):
                params.pop("picked_path", None)
    model_seed = random.randrange(_ALLOCATION_SEED_MAX)
    fixed_paths = allocate_template_model_paths(snapshot, source_pages, model_seed)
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

        parallel, max_workers = _template_run_controls(persisted_options)
        result = engine_run(
            snapshot, shared, ai=CollageAIFacade(ai_client, event_sink), resolve_asset=resolve_asset,
            seed=seed, options=runtime_options, handlers=handlers,
            parallel=parallel,
            max_workers=max_workers,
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
    if variants <= 0:
        return []
    manifests: list[TemplateRunManifest | None] = [None] * variants

    def run_one(variant: int) -> None:
        try:
            manifest = run_template_variant(product, template, source_pages, batch_stamp, variant, options)
        except Exception as exc:  # A failed set must not abort the remaining variants.
            manifest = archive_failed_variant(
                product, template, source_pages, batch_stamp, variant, options, exc,
            )
        manifests[variant - 1] = manifest
        if on_variant is not None:
            on_variant(variant, manifest)

    workers = 1 if variants == 1 else 2
    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(run_one, range(1, variants + 1)))
    return [manifest for manifest in manifests if manifest is not None]
