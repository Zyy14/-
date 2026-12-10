from __future__ import annotations

from io import BytesIO
import zipfile

from flask import Blueprint, current_app, jsonify, render_template, request, send_file

import config
from core.logo_prompt_v2.compiler import compile_prompt
from core.logo_prompt_v2.analysis import AnalysisService
from core.logo_prompt_v2.assets import KIND_GENERATED, AssetStore
from core.logo_prompt_v2.dimension_templates import get_templates, get_all_unique_templates
from core.logo_prompt_v2.template_overrides import hidden_template_ids, hide_template
from core.logo_prompt_v2.suggest import DimensionSuggester, FragmentRefiner
from core.logo_prompt_v2.candidates import CandidateBatchService
from core.logo_prompt_v2.generation import AppSpec, GenerationRequest, LogoGenerationService
from core.logo_prompt_v2.naming import logo_archive_filename, safe_logo_download_name, unique_logo_filename
from core.logo_prompt_v2.packages import PromptPackageService
from core.logo_prompt_v2.provider import OpenAILogoProvider
from core.logo_prompt_v2.seeds import PromptSeedCatalog, SeedFilters
from core.logo_prompt_v2.store import PromptDataStore

bp = Blueprint("logo_prompt_v2", __name__)
store = PromptDataStore(config.LOGO_PROMPT_DATA_DIR)
seeds = PromptSeedCatalog(store)
packages = PromptPackageService(store)
assets = AssetStore(store)
candidates = CandidateBatchService(store)
generation = LogoGenerationService(store, packages)


@bp.get("/logo-production")
def production_page():
    if not config.LOGO_PRODUCTION_V2_ENABLED:
        return "", 404
    return render_template("logo_production.html")


def _error(code: str, message: str, status: int = 400, **extra):
    body = {"error": {"code": code, "message": message, "details": {}, "retryable": False}}
    for key, value in extra.items():
        if value is not None:
            body[key] = value
    return jsonify(body), status


@bp.get("/logo-prompt-designer")
def designer_page():
    if not config.LOGO_PROMPT_V2_ENABLED:
        return "", 404
    return render_template("logo_prompt_designer.html")


@bp.post("/api/logo-prompts/v2/assets")
def upload_asset():
    uploaded = request.files.get("file")
    if uploaded is None:
        return _error("invalid_request", "file is required")
    try:
        return jsonify(assets.ingest(uploaded.read(), uploaded.mimetype or "application/octet-stream")), 201
    except (ValueError, OSError) as exc:
        return _error("invalid_asset", str(exc))


@bp.get("/api/logo-prompts/v2/assets/<asset_id>")
def get_asset(asset_id: str):
    """获取已上传/已生成的图片二进制内容（供 <img> 标签直接引用）。"""
    try:
        metadata, data = assets.resolve(asset_id)
        extension = metadata["extension"]
        media_type = metadata.get("media_type") or f"image/{extension}"
        return send_file(BytesIO(data), mimetype=media_type)
    except FileNotFoundError:
        return _error("asset_not_found", "图片不存在", 404)


@bp.post("/api/logo-prompts/v2/analyses")
def analyze_asset():
    payload = request.get_json(silent=True) or {}
    if not payload.get("theme") or not payload.get("asset_id"):
        return _error("invalid_request", "theme and asset_id are required")
    analyzer = getattr(current_app, "logo_prompt_v2_vision", None)
    if analyzer is None:
        return _error("vision_unavailable", "当前环境未配置 Logo 示例分析服务", 503)
    try:
        result = AnalysisService(store, assets, analyzer).analyze(
            payload["theme"], payload["asset_id"], payload.get("mode", "rediscover")
        )
    except FileNotFoundError:
        return _error("asset_not_found", "示例图片不存在", 404)
    except RuntimeError as exc:
        return _error("analysis_failed", str(exc), 502)
    return jsonify(result), 202


@bp.get("/api/logo-prompts/v2/designer/themes")
def list_designer_themes():
    """列出设计台可选的所有主题（已发布 + 有效工作区 + 预设模板）。

    注意：这条路由专供设计台下拉框使用，路径与
    /api/logo-prompts/v2/themes（生产页读取「已发布主题」列表，
    见 list_published_themes）区分开，避免路由冲突导致生产页数据结构错乱。
    """
    from core.logo_prompt_v2.dimension_templates import _THEME_TEMPLATES

    themes: dict[str, dict] = {}

    # 1. 已发布的主题
    for pub in packages.list_published():
        t = pub["theme"]
        themes[t] = {"id": t, "status": "published", "revision_id": pub.get("revision_id")}

    # 2. 有效工作区（至少有 1 个维度）
    ws_dir = store.root / "workspaces"
    if ws_dir.is_dir():
        for f in ws_dir.glob("*.json"):
            t = f.stem
            if t in themes:
                continue
            try:
                ws = store.read_json(("workspaces", f"{t}.json"))
                batch_id = ws.get("batch_id")
                if batch_id:
                    batch = candidates.get(batch_id)
                    dim_count = len(batch.get("dimensions", []))
                    if dim_count > 0:
                        themes[t] = {"id": t, "status": "workspace", "dimension_count": dim_count}
            except (FileNotFoundError, Exception):
                pass

    # 3. 预设模板主题（作为可选建议）
    for t in _THEME_TEMPLATES:
        if t not in themes:
            themes[t] = {"id": t, "status": "template"}

    result = sorted(themes.values(), key=lambda x: (
        0 if x["status"] == "published" else 1 if x["status"] == "workspace" else 2,
        x["id"],
    ))
    return jsonify({"themes": result})


@bp.get("/api/logo-prompts/v2/dimension-templates")
def dimension_templates():
    """获取维度模板列表：主题推荐 + 所有可选，按当前主题过滤掉设计师手动隐藏的模板。"""
    theme = request.args.get("theme", "")
    recommended = get_templates(theme)
    recommended_ids = {d["id"] for d in recommended}
    all_dims = get_all_unique_templates()
    extra = [d for d in all_dims if d["id"] not in recommended_ids]
    hidden = hidden_template_ids(store, theme)
    recommended = [d for d in recommended if d["id"] not in hidden]
    extra = [d for d in extra if d["id"] not in hidden]
    return jsonify({"recommended": recommended, "extra": extra})


@bp.delete("/api/logo-prompts/v2/dimension-templates/<template_id>")
def hide_dimension_template(template_id: str):
    """把某个预设模板标记为「在当前主题下不再推荐」，仅影响 theme 这一个主题。"""
    theme = request.args.get("theme", "")
    if not theme:
        return _error("invalid_request", "theme is required")
    hidden = hide_template(store, theme, template_id)
    return jsonify({"theme": theme, "hidden_ids": sorted(hidden)})


@bp.post("/api/logo-prompts/v2/themes/<theme>/suggest-dimensions")
def suggest_dimensions(theme: str):
    """使用 LLM 为主题推荐新维度，可选附带示意图。"""
    suggester_client = getattr(current_app, "logo_prompt_v2_vision", None)
    if suggester_client is None:
        return _error("llm_unavailable", "当前环境未配置 AI 服务", 503)
    payload = request.get_json(silent=True) or {}
    existing_ids = payload.get("existing_ids", [])
    count = min(int(payload.get("count", 3)), 6)
    asset_id = payload.get("asset_id")

    image_bytes = None
    if asset_id:
        try:
            _, image_bytes = assets.resolve(asset_id)
        except FileNotFoundError:
            pass

    try:
        suggester = DimensionSuggester()
        dims = suggester.suggest(
            theme, existing_ids=existing_ids, count=count,
            image_bytes=image_bytes,
        )
    except RuntimeError as exc:
        return _error("suggest_failed", str(exc), 502)
    return jsonify({"suggestions": dims})


@bp.post("/api/logo-prompts/v2/refine-fragment")
def refine_fragment():
    """LLM 优化 prompt 片段：设计师用简单语言描述，AI 优化为专业英文 prompt。"""
    vision = getattr(current_app, "logo_prompt_v2_vision", None)
    if vision is None:
        return _error("llm_unavailable", "当前环境未配置 AI 服务", 503)
    payload = request.get_json(silent=True) or {}
    raw = (payload.get("raw_input") or "").strip()
    if not raw:
        return _error("invalid_request", "raw_input is required")
    try:
        refiner = FragmentRefiner()
        result = refiner.refine(
            raw, dimension_name=payload.get("dimension_name", ""),
            theme=payload.get("theme", ""),
        )
    except RuntimeError as exc:
        return _error("refine_failed", str(exc), 502)
    return jsonify(result)


@bp.post("/api/logo-prompts/v2/translate-fragment")
def translate_fragment():
    """将英文 prompt 片段翻译为中文。"""
    vision = getattr(current_app, "logo_prompt_v2_vision", None)
    if vision is None:
        return _error("llm_unavailable", "当前环境未配置 AI 服务", 503)
    payload = request.get_json(silent=True) or {}
    text = (payload.get("text") or "").strip()
    if not text:
        return _error("invalid_request", "text is required")
    try:
        refiner = FragmentRefiner()
        translation = refiner.translate(text)
    except RuntimeError as exc:
        return _error("translate_failed", str(exc), 502)
    return jsonify({"translation": translation})


@bp.get("/api/logo-prompts/v2/themes/<theme>/workspace")
def get_workspace(theme: str):
    """获取或创建主题的持久化维度工作区。"""
    published_dims: list | None = None
    try:
        active = packages.active(theme)
        published_dims = (active.get("package") or {}).get("dimensions") or []
    except FileNotFoundError:
        pass
    templates = get_templates(theme) if not published_dims else None
    return jsonify(candidates.ensure_workspace(theme, published_dims, template_dims=templates))


@bp.delete("/api/logo-prompts/v2/themes/<theme>/workspace")
def reset_workspace(theme: str):
    """重置工作区，从已发布维度重新初始化。"""
    published_dims: list | None = None
    try:
        active = packages.active(theme)
        published_dims = (active.get("package") or {}).get("dimensions") or []
    except FileNotFoundError:
        pass
    return jsonify(candidates.reset_workspace(theme, published_dims))


@bp.post("/api/logo-prompts/v2/themes/<theme>/workspace/analyze")
def workspace_analyze(theme: str):
    """分析 Logo 图片并将结果合并进工作区。"""
    payload = request.get_json(silent=True) or {}
    asset_id = payload.get("asset_id")
    if not asset_id:
        return _error("invalid_request", "asset_id is required")
    analyzer = getattr(current_app, "logo_prompt_v2_vision", None)
    if analyzer is None:
        return _error("vision_unavailable", "当前环境未配置 Logo 示例分析服务", 503)
    # 收集已有维度 ID，引导 AI 分析对齐
    published_dims: list | None = None
    try:
        active = packages.active(theme)
        published_dims = (active.get("package") or {}).get("dimensions") or []
    except FileNotFoundError:
        pass
    templates = get_templates(theme) if not published_dims else None
    workspace = candidates.ensure_workspace(theme, published_dims, template_dims=templates)
    existing_ids = [d.get("id") for d in workspace.get("dimensions", []) if d.get("id")]

    try:
        analysis_result = AnalysisService(store, assets, analyzer).analyze(
            theme, asset_id, payload.get("mode", "rediscover"),
            existing_dimension_ids=existing_ids,
        )
    except FileNotFoundError:
        return _error("asset_not_found", "示例图片不存在", 404)
    except RuntimeError as exc:
        return _error("analysis_failed", str(exc), 502)
    merged = candidates.merge_analysis(
        workspace["batch_id"], analysis_result.get("dimensions") or []
    )
    merged["analysis_id"] = analysis_result.get("analysis_id")
    merged["analysis_dimensions"] = analysis_result.get("dimensions") or []
    return jsonify(merged)


@bp.post("/api/logo-prompts/v2/candidates")
def create_candidate():
    payload = request.get_json(silent=True) or {}
    analysis = payload.get("analysis")
    if isinstance(analysis, str):
        try:
            analysis = store.read_json(("analyses", f"{analysis}.json"))
        except FileNotFoundError:
            return _error("analysis_not_found", "分析记录不存在", 404)
    return jsonify(candidates.create(str(payload.get("theme") or ""), analysis, list(payload.get("seed_ids") or []))), 201


@bp.get("/api/logo-prompts/v2/candidates/<batch_id>")
def get_candidate(batch_id: str):
    try:
        return jsonify(candidates.get(batch_id))
    except FileNotFoundError:
        return _error("candidate_not_found", "候选方案不存在", 404)


@bp.patch("/api/logo-prompts/v2/candidates/<batch_id>")
def update_candidate(batch_id: str):
    payload = request.get_json(silent=True) or {}
    try:
        return jsonify(candidates.update(batch_id, int(payload["expected_version"]), list(payload.get("operations") or [])))
    except FileNotFoundError:
        return _error("candidate_not_found", "候选方案不存在", 404)
    except KeyError:
        return _error("invalid_request", "expected_version and operations are required")
    except ValueError as exc:
        return _error("version_conflict" if str(exc) == "version_conflict" else "invalid_request", str(exc), 409 if str(exc) == "version_conflict" else 400)


@bp.post("/api/logo-prompts/v2/candidates/<batch_id>/promote")
def promote_candidate(batch_id: str):
    payload = request.get_json(silent=True) or {}
    try:
        package = candidates.promote_to_draft(batch_id, list(payload.get("option_ids") or []))
        saved = packages.save_draft(package["theme"], int(payload.get("expected_version", packages.create_draft(package["theme"], None)["version"])), package)
        return jsonify(saved), 201
    except FileNotFoundError:
        return _error("candidate_not_found", "候选方案不存在", 404)
    except ValueError as exc:
        if str(exc) == "version_conflict":
            return _error("version_conflict", "草稿已被其他修改更新，请刷新后重试", 409)
        return _error("invalid_request", str(exc))
    except (KeyError, TypeError) as exc:
        return _error("invalid_request", str(exc))


@bp.post("/api/logo-prompts/v2/candidates/<batch_id>/restore")
def restore_candidate(batch_id: str):
    payload = request.get_json(silent=True) or {}
    try:
        return jsonify(candidates.restore_dimensions(batch_id, int(payload["expected_version"]), int(payload["source_version"]), list(payload.get("dimension_ids") or [])))
    except FileNotFoundError:
        return _error("candidate_not_found", "候选方案不存在", 404)
    except KeyError:
        return _error("invalid_request", "expected_version, source_version and dimension_ids are required")
    except ValueError as exc:
        return _error("version_conflict" if str(exc) == "version_conflict" else "invalid_request", str(exc), 409 if str(exc) == "version_conflict" else 400)


@bp.get("/api/logo-production/jobs")
def list_production_jobs():
    return jsonify({"jobs": generation.list()})


def _string_id_list(value, field: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ValueError(f"{field} must be a list of asset IDs")
    return value


def _parse_app_spec(item, fallback_theme: str = "") -> AppSpec:
    if not isinstance(item, dict):
        raise ValueError("apps 项必须是对象")
    theme = str(item.get("theme") or fallback_theme or "").strip()
    if not theme:
        raise ValueError("theme is required")
    return AppSpec(
        theme=theme,
        app_name=str(item.get("app_name") or ""),
        description=str(item.get("description") or ""),
        logo_requirement=str(item.get("logo_requirement") or ""),
        product_doc_url=str(item.get("product_doc_url") or ""),
        selections=dict(item.get("selections") or {}),
        reference_asset_ids=_string_id_list(item.get("reference_asset_ids"), "reference_asset_ids"),
    )


def _generation_request(payload: dict) -> GenerationRequest:
    mode = str(payload.get("mode") or "direct")
    if mode not in {"direct", "llm"}:
        raise ValueError("mode must be direct or llm")
    apps_raw = payload.get("apps")
    apps = None
    if apps_raw is not None:
        if not isinstance(apps_raw, list) or not apps_raw:
            raise ValueError("apps must be a non-empty list")
        fallback = str(payload.get("theme") or "")
        apps = tuple(_parse_app_spec(item, fallback) for item in apps_raw)
    first = apps[0] if apps else None
    theme = str(payload.get("theme") or (first.theme if first else ""))
    if not theme:
        raise KeyError("theme")
    return GenerationRequest(
        theme=theme,
        app_name=str(payload.get("app_name") or (first.app_name if first else "")),
        description=str(payload.get("description") or (first.description if first else "")),
        logo_requirement=str(payload.get("logo_requirement") or (first.logo_requirement if first else "")),
        selections=dict(payload.get("selections") or (first.selections if first and first.selections else {})),
        count=int(payload.get("count", 1)),
        size=str(payload.get("size", "1024x1024")),
        reference_asset_ids=_string_id_list(payload.get("reference_asset_ids"), "reference_asset_ids"),
        mode=mode,
        apps=apps,
        product_doc_url=str(payload.get("product_doc_url") or (first.product_doc_url if first else "")),
    )


@bp.post("/api/logo-production/jobs")
def start_production():
    payload = request.get_json(silent=True) or {}
    if any(key in payload for key in ("draft_id", "candidate_id")):
        return _error("invalid_request", "生产页只能使用已发布 Prompt 版本")
    allowed = {
        "theme", "app_name", "description", "logo_requirement", "reference_asset_ids",
        "selections", "size", "count", "mode", "apps", "product_doc_url",
    }
    unknown = sorted(set(payload) - allowed)
    if unknown:
        return _error("invalid_request", f"不支持的字段: {', '.join(unknown)}")
    try:
        result = generation.start(_generation_request(payload))
        return jsonify(result), 202
    except FileNotFoundError:
        return _error("active_revision_not_found", "该主题尚未发布 Prompt 版本", 404)
    except (KeyError, TypeError, ValueError) as exc:
        return _error("invalid_request", str(exc), job_id=getattr(exc, "job_id", None))
    except RuntimeError as exc:
        return _error("generation_failed", str(exc), 502, job_id=getattr(exc, "job_id", None))


@bp.get("/api/logo-production/jobs/<job_id>")
def production_job(job_id: str):
    try:
        return jsonify(generation.get(job_id))
    except FileNotFoundError:
        return _error("job_not_found", "生成任务不存在", 404)


@bp.post("/api/logo-production/jobs/<job_id>/cancel")
def cancel_production(job_id: str):
    try:
        return jsonify(generation.cancel(job_id))
    except FileNotFoundError:
        return _error("job_not_found", "生成任务不存在", 404)
    except ValueError as exc:
        return _error("invalid_request", str(exc), 409)


@bp.post("/api/logo-production/jobs/<job_id>/retry")
def retry_production(job_id: str):
    payload = request.get_json(silent=True) or {}
    app_index = payload.get("app_index")
    try:
        if app_index is not None:
            app_index = int(app_index)
        return jsonify(generation.retry(job_id, app_index=app_index)), 202
    except FileNotFoundError:
        return _error("job_not_found", "生成任务不存在", 404)
    except ValueError as exc:
        return _error("invalid_request", str(exc), 409)


@bp.get("/api/logo-production/jobs/<job_id>/download")
def download_production(job_id: str):
    """把这次任务里已生成的图打成一个压缩包。包内文件名以 App 名开头。"""
    try:
        record = generation.get(job_id)
    except FileNotFoundError:
        return _error("job_not_found", "生成任务不存在", 404)
    outputs = [item for item in (record.get("outputs") or []) if isinstance(item, dict) and item.get("asset_id")]
    if not outputs:
        return _error("no_outputs", "没有可下载的图片", 404)
    buf = BytesIO()
    used: set[str] = set()
    written = 0
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as archive:
        for output in sorted(outputs, key=lambda item: (item.get("app_index", 0), item.get("index", 0))):
            try:
                _metadata, path = assets.locate(str(output["asset_id"]))
            except (FileNotFoundError, KeyError):
                continue
            name = unique_logo_filename(
                used,
                str(output.get("app_name") or record.get("app_name") or ""),
                int(output.get("index") or written + 1),
                str(output.get("extension") or "png"),
            )
            archive.write(path, arcname=name)
            written += 1
    if written == 0:
        return _error("no_outputs", "没有可下载的图片", 404)
    buf.seek(0)
    app_names = []
    for output in outputs:
        label = str(output.get("app_name") or record.get("app_name") or "").strip()
        if label and label not in app_names:
            app_names.append(label)
    if len(app_names) == 1:
        zip_name = logo_archive_filename(app_names[0])
    else:
        zip_name = "logo.zip"
    return send_file(buf, mimetype="application/zip", as_attachment=True, download_name=zip_name)


@bp.get("/api/logo-production/assets/<asset_id>")
def production_asset(asset_id: str):
    try:
        metadata, path = assets.locate(asset_id)
    except (FileNotFoundError, KeyError):
        return _error("asset_not_found", "生成图片不存在", 404)
    media_type = metadata.get("media_type") or f"image/{metadata['extension']}"
    # 预览不带 name，继续 inline，供 <img> 显示。带 name 的下载必须用
    # filename*=UTF-8，浏览器才会按中文保存；<a download> 会把中文存成乱码。
    requested = request.args.get("name", "").strip()
    if not requested:
        return send_file(path, mimetype=media_type)
    download_name = safe_logo_download_name(requested, str(metadata.get("extension") or "png"))
    return send_file(path, mimetype=media_type, as_attachment=True, download_name=download_name)


@bp.get("/api/logo-prompts/v2/seeds")
def list_seeds():
    values = seeds.list(SeedFilters(query=request.args.get("q", ""), theme=request.args.get("theme", ""), dimension=request.args.get("dimension", ""), enabled_only=request.args.get("enabled", "") == "true"))
    return jsonify({"seeds": values})


@bp.get("/api/logo-prompts/v2/themes/<theme>/draft")
def get_draft(theme: str):
    return jsonify(packages.create_draft(theme, None))


@bp.put("/api/logo-prompts/v2/themes/<theme>/draft")
def save_draft(theme: str):
    payload = request.get_json(silent=True) or {}
    try:
        return jsonify(packages.save_draft(theme, int(payload["expected_version"]), payload["package"]))
    except KeyError:
        return _error("invalid_request", "expected_version and package are required")
    except ValueError as exc:
        if str(exc) == "version_conflict":
            return _error("version_conflict", "内容已被其他修改更新", 409)
        return _error("invalid_package", str(exc))


@bp.post("/api/logo-prompts/v2/themes/<theme>/publish")
def publish(theme: str):
    payload = request.get_json(silent=True) or {}
    try:
        return jsonify(packages.publish(theme, int(payload["expected_version"]), str(payload["publisher"]), str(payload["change_note"])))
    except KeyError:
        return _error("invalid_request", "expected_version, publisher and change_note are required")
    except ValueError as exc:
        return _error("version_conflict" if str(exc) == "version_conflict" else "invalid_request", str(exc), 409 if str(exc) == "version_conflict" else 400)


@bp.get("/api/logo-prompts/v2/themes/<theme>/active")
def active(theme: str):
    try:
        return jsonify(packages.active(theme))
    except FileNotFoundError:
        return _error("active_revision_not_found", "该主题尚未发布 Prompt 版本", 404)


@bp.get("/api/logo-prompts/v2/themes")
def list_published_themes():
    return jsonify({"themes": packages.list_published()})


@bp.post("/api/logo-prompts/v2/candidates/<batch_id>/preview")
def preview_candidate(batch_id: str):
    payload = request.get_json(silent=True) or {}
    try:
        package = candidates.promote_to_draft(batch_id, list(payload.get("option_ids") or []))
        result = compile_prompt(package, payload.get("inputs") or {}, payload.get("selections") or {})
        return jsonify({
            "prompt": result.prompt,
            "selected_options": result.selected_options,
            "applied_rules": result.applied_rules,
            "source_trace": result.source_trace,
        })
    except FileNotFoundError:
        return _error("candidate_not_found", "候选方案不存在", 404)
    except (KeyError, TypeError, ValueError) as exc:
        return _error("invalid_request", str(exc))


@bp.post("/api/logo-prompts/v2/candidates/<batch_id>/generate")
def generate_from_candidate(batch_id: str):
    payload = request.get_json(silent=True) or {}
    try:
        package = candidates.promote_to_draft(batch_id, list(payload.get("option_ids") or []))
        inputs = payload.get("inputs") or {}
        result = compile_prompt(package, inputs, payload.get("selections") or {})
        provider = OpenAILogoProvider()
        size = payload.get("size", "1024x1024")
        if size not in {"1024x1024", "1024x1536", "1536x1024"}:
            return _error("invalid_request", "unsupported size")
        images = provider.generate(result.prompt, [], size, 1)
        metadata = assets.ingest(images[0].data, "image/png", kind=KIND_GENERATED)
        return jsonify({
            "prompt": result.prompt,
            "asset_id": metadata["asset_id"],
            "extension": metadata.get("extension", "png"),
        })
    except FileNotFoundError:
        return _error("candidate_not_found", "候选方案不存在", 404)
    except (KeyError, TypeError, ValueError) as exc:
        return _error("invalid_request", str(exc))
    except RuntimeError as exc:
        return _error("generation_failed", str(exc), 502)


@bp.post("/api/logo-prompts/v2/compile")
def compile_active():
    payload = request.get_json(silent=True) or {}
    try:
        active_package = packages.active(str(payload["theme"]))
        result = compile_prompt(active_package["package"], payload.get("inputs") or {}, payload.get("selections") or {})
        return jsonify({"prompt": result.prompt, "selected_options": result.selected_options, "applied_rules": result.applied_rules, "source_trace": result.source_trace, "revision_id": active_package["revision_id"]})
    except FileNotFoundError:
        return _error("active_revision_not_found", "该主题尚未发布 Prompt 版本", 404)
    except (KeyError, TypeError):
        return _error("invalid_request", "theme is required")
