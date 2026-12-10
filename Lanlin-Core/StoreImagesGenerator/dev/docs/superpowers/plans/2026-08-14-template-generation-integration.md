# Template Generation Integration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Integrate the existing collage template DAG as a second generation engine while sharing projects, jobs, galleries, selection, and downloads.

**Architecture:** Keep `demo/collage_poster` independently runnable and unrenamed. Add a focused collage adapter and manifest store; the main Flask task layer dispatches `engine=standard|collage` while retaining `kind=single|batch|retry|logo`. Template outputs use dynamic per-variant manifests; legacy standard outputs remain unchanged.

**Tech Stack:** Python 3.10+, Flask, Pillow, pytest, existing demo engine/handlers, browser JavaScript in `static/app.js`.

**Spec:** `docs/superpowers/specs/2026-08-14-模板生成流程融入主工具-design.md`

## Global Constraints

- Do not rename/move `demo/collage_poster`; its server, projects, outputs, and tests must remain runnable.
- Do not copy the demo engine or handlers.
- Omitting `engine` must preserve standard generation behavior and legacy flat outputs.
- A template batch uses one template and rejects incompatible projects before starting.
- Template artifacts are dynamic 1–N and are resolved from manifests.
- Template results support set rerun only; standard results retain existing controls.
- OpenAI moderation is non-retryable and records model blacklist hits; transient errors use existing retry/backoff.

---

### Task 1: Generation Contracts and Manifest Store

**Files:** Create `core/generation_contracts.py`, `core/collage_result_store.py`; test `tests/test_generation_contracts.py`, `tests/test_collage_result_store.py`.

**Interfaces:**
- `GenerationRequest(engine: str, product_id: str, variants: int, source_pages: tuple[int, ...], options: dict)` validates input.
- `TemplateArtifact(position: int, rel_path: str, status: str, error: dict | None = None)` serializes safely.
- `TemplateRunManifest.to_dict()/from_dict()` stores product, batch, variant, engine, source pages, artifacts, template metadata, warnings, status, capabilities.
- `write_manifest_atomic(path, manifest)`, `read_manifest(path)`, `list_template_artifacts(product_id, batch, variant)`, and `delete_template_variant(product_id, batch, variant)` are the persistence API.

- [ ] Write failing tests for unknown engines, dynamic artifact round-trip, corrupt/missing manifests, missing artifact files, and traversal-safe deletion.
- [ ] Run `.venv/bin/python -m pytest tests/test_generation_contracts.py tests/test_collage_result_store.py -q`; verify failure.
- [ ] Implement frozen dataclasses, JSON-safe conversion, atomic sibling-temp replacement, and paths rooted at `config.OUTPUT_DIR/<pid>/collage`.
- [ ] Re-run focused tests; require corrupt JSON to return `None` and only existing manifest artifacts to list.
- [ ] Commit: `git add core/generation_contracts.py core/collage_result_store.py tests/test_generation_contracts.py tests/test_collage_result_store.py && git commit -m "feat: add generation contracts and collage manifest store"`.

### Task 2: Template Catalog and Project Adapter

**Files:** Create `core/collage_adapter.py`; test `tests/test_collage_adapter.py`.

**Interfaces:**
- `list_templates() -> list[dict]` returns `id`, `label`, `need`, `output_hint`, `supports_batch` from demo JSON.
- `template_need(template) -> int` computes screenshot need from `load_asset(from="screenshots")` indices.
- `build_project_input(product, template, source_pages) -> ProjectInput` preserves selected screenshot order.
- `run_template_variant(product, template, source_pages, batch_stamp, variant, options, on_step=None) -> TemplateRunManifest`.
- `run_template_batch(product: dict, template: dict, source_pages: tuple[int, ...], batch_stamp: str, variants: int, options: dict, on_variant: Callable | None = None) -> list[TemplateRunManifest]` preserves variant order and isolates variant failures.

- [ ] Write failing tests for real template needs (`pixelart-cards=1`, `four-panel-showcase=4`), selected-page ordering, unknown/malformed template rejection, dynamic list-output expansion, and failed-variant manifests.
- [ ] Run `.venv/bin/python -m pytest tests/test_collage_adapter.py -q`; verify failure.
- [ ] Implement demo-root path resolution, strict source-page validation, deep-copied template snapshots, `engine.run` invocation, scalar/list output archiving, `template.json`, timings, quality reports, and manifest status.
- [ ] Add seed and progress callback tests; ensure no demo `projects/` or demo `outputs/` are written.
- [ ] Commit: `git add core/collage_adapter.py tests/test_collage_adapter.py && git commit -m "feat: add collage template adapter"`.

### Task 3: Reliability, Fallbacks, Retries, and Model Blacklist

**Files:** Create `core/collage_ai_facade.py`, `demo/collage_poster/handlers/_events.py`; modify `core/collage_adapter.py`, `demo/collage_poster/handlers/analyze_theme.py`, `demo/collage_poster/handlers/analyze_screenshot_features.py`, `demo/collage_poster/handlers/gen_title.py`, `demo/collage_poster/handlers/replace_screen_photo.py`; test `tests/test_collage_reliability.py` and the corresponding existing demo handler tests.

**Interfaces:**
- `CollageAIFacade(base_client, event_sink)` delegates demo AI methods and emits structured moderation/transient events.
- `allocate_template_model_paths(template, page_indexes, seed) -> dict[str, str]` uses `allocate_model_refs`, excluding `blacklisted_refs()` and `exhausted_refs()`.
- `emit_fallback(ctx, step_id, code, fallback, detail="")` reads `ctx.options.get("event_sink")`, invokes it with a JSON-safe dict, and is a no-op when absent.

- [ ] Write failing tests: moderation stops retries and records a hit; transient errors retry; blacklisted refs are excluded; fixed picked paths replay unchanged; AI title fallback becomes a warning, not a failed artifact.
- [ ] Run `.venv/bin/python -m pytest tests/test_collage_reliability.py -q`; verify failure.
- [ ] Implement the facade without duplicating provider retry logic; only OpenAI moderation calls `record_moderation_hit`; Gemini safety/network errors do not blacklist.
- [ ] Deep-copy templates and inject existing `pick_person.params.picked_path`; collect optional handler fallback events while leaving standalone demo defaults unchanged.
- [ ] Run `.venv/bin/python -m pytest tests/test_collage_reliability.py demo/collage_poster/tests/test_handler_analyze_theme.py demo/collage_poster/tests/test_handler_gen_title.py demo/collage_poster/tests/test_handler_replace_screen_photo.py -q`.
- [ ] Commit: `git add core/collage_ai_facade.py core/collage_adapter.py demo/collage_poster/handlers/_events.py demo/collage_poster/handlers/analyze_theme.py demo/collage_poster/handlers/analyze_screenshot_features.py demo/collage_poster/handlers/gen_title.py demo/collage_poster/handlers/replace_screen_photo.py tests/test_collage_reliability.py && git commit -m "feat: apply collage reliability policies"`.

### Task 4: Shared JOBS Dispatch and Batch Preflight

**Files:** Create `core/generation_dispatcher.py`; modify `app.py` request parsing, single/batch runners, public job view; test `tests/test_collage_generation_api.py`.

**Interfaces:**
- `dispatch_generation(request, standard_runner, collage_runner, callbacks) -> str` registers a normal job and dispatches by engine.
- `register_collage_job(request: GenerationRequest, project_ids: tuple[str, ...], kind: str) -> str` creates `kind=single|batch`, `engine=collage`, template/source metadata, and variant/project items, then returns the job id.
- `run_collage_job(job_id)` updates existing JOBS helpers and persists each manifest.

- [ ] Test omitted engine standard zero-regression, unknown template 400/no JOB, collage single job fields, isolated variant failure, and batch item creation.
- [ ] Run `.venv/bin/python -m pytest tests/test_collage_generation_api.py -q`; verify failure before implementation.
- [ ] Add nested `collage` request validation while leaving standard payload parsing untouched.
- [ ] Run single variants through adapter; report variant progress (not guessed artifact count); expose template id/hash/snapshot in safe job fields.
- [ ] Reuse batch pause/cancel scheduling and reject incompatible selected projects before thread start.
- [ ] Add task-center engine/template metadata tests.
- [ ] Commit: `git add core/generation_dispatcher.py app.py tests/test_collage_generation_api.py && git commit -m "feat: dispatch collage runs through shared jobs"`.

### Task 5: Gallery, Selection, Delete, Download, and Output Security

**Files:** Modify `app.py` output/gallery/selection/delete/clear/serve/uploader helpers; modify `core/project_store.py` selection helpers; test `tests/test_collage_gallery_selection.py`.

**Interfaces:**
- `_list_outputs(product_id)` merges legacy standard items and manifest-derived collage items with engine/template/position metadata.
- `_selection_output_items(product_id, selection)` dispatches by `selection.engine`, defaulting missing engine to standard.
- `save_selection(product_id: str, batch: str, variant: int, submit_date: str | None = None, engine: str = "standard") -> dict` reads old records and writes the engine field for new records.

- [ ] Create a three-artifact collage manifest plus a standard PNG; test gallery merging, collage selection, dynamic count, ZIP position order, and variant deletion.
- [ ] Run `.venv/bin/python -m pytest tests/test_collage_gallery_selection.py -q`; verify failure.
- [ ] Implement manifest-aware listing and nested collage output whitelist (product ownership, fixed depth, numeric variant, PNG, manifest membership).
- [ ] Extend selection validation/clear and uploader ZIP while preserving standard compression and Logo whitelist behavior.
- [ ] Run `.venv/bin/python -m pytest tests/test_collage_gallery_selection.py tests/test_download_zip_variant.py tests/test_uploader_api.py -q`.
- [ ] Commit: `git add app.py core/project_store.py core/collage_result_store.py tests/test_collage_gallery_selection.py && git commit -m "feat: expose collage manifests in gallery and selection"`.

### Task 6: Project-Page Mode and Dynamic Gallery UI

**Files:** Modify `templates/index.html`, `static/app.js`, `static/style.css`; test `tests/test_collage_frontend_contract.py`.

**Interfaces:**
- `selectedGenerationEngine() -> "standard" | "collage"`.
- `selectedCollageConfig() -> {template_id, source_pages, options}`.
- `renderResults()` branches actions on `item.engine` and renders manifest artifact arrays.

- [ ] Add backend response-contract tests for template catalog, incompatibility preflight, dynamic artifacts, and engine/template labels.
- [ ] Add `[标准生成] [模板生成]` toggle defaulting to standard; fetch catalog; render ordered source-page selectors; hide/disable standard-only controls in collage mode.
- [ ] Send nested collage payload for single and batch generation; render compatibility errors and block invalid batch submission.
- [ ] Render 1–N collage artifacts without four-cell padding; add template badge and set rerun; keep standard row markup/actions unchanged.
- [ ] Hide standard recompose/single retry controls from collage cards; reuse preview/delete/ZIP/set-selection events.
- [ ] Run `.venv/bin/python -m pytest tests/test_collage_frontend_contract.py -q` and `node --check static/app.js`; manually verify old standard and three-artifact collage batches.
- [ ] Commit: `git add templates/index.html static/app.js static/style.css tests/test_collage_frontend_contract.py && git commit -m "feat: add collage mode and dynamic gallery UI"`.

### Task 7: Variant Retry, Set Rerun, Diagnostics, and Documentation

**Files:** Modify `app.py` retry/public error routes, `static/app.js` task actions, `docs/程序执行流程.md`, `README.md`; test `tests/test_collage_retry_api.py`.

**Interfaces:**
- `POST /api/task/<job_id>/retry_failed` retries only failed collage variants.
- `POST /api/collage/rerun` accepts `{product_id, batch, variant, use_snapshot: true}` and creates a new set job.
- Public error detail contains `stage`, `code`, `retryable`, and `message`, never raw traceback.

- [ ] Test transient retryable failure, non-retryable moderation, successful-variant exclusion, snapshot reuse, and rejection of artifact-level collage retry.
- [ ] Run `.venv/bin/python -m pytest tests/test_collage_retry_api.py -q`; verify failure.
- [ ] Implement new batch directories for every retry/rerun; never overwrite old manifests or successful variants.
- [ ] Surface fallback warnings, step ids, moderation non-retryability, and transient retry guidance in task/result detail.
- [ ] Document mode selection, template need, dynamic output, manifest layout, retry/blacklist semantics, and demo independence.
- [ ] Commit: `git add app.py static/app.js docs/程序执行流程.md README.md tests/test_collage_retry_api.py && git commit -m "feat: add collage retries and diagnostics"`.

### Task 8: Full Regression and Migration Guardrails

**Files:** Create `tests/test_collage_integration_regression.py`; modify the plan only with verified results.

- [x] Run focused integration tests:

```bash
.venv/bin/python -m pytest \
  tests/test_generation_contracts.py tests/test_collage_result_store.py \
  tests/test_collage_adapter.py tests/test_collage_reliability.py \
  tests/test_collage_generation_api.py tests/test_collage_gallery_selection.py \
  tests/test_collage_retry_api.py tests/test_collage_frontend_contract.py -q
```

- [x] Run `.venv/bin/python -m pytest demo/collage_poster/tests/ -q`; all existing demo tests must pass independently.
- [ ] Run `.venv/bin/python -m pytest -q` and `node --check static/app.js`.
- [x] Run `git diff --name-only 4a82578..HEAD -- demo/collage_poster` and verify it contains only the additive event helper/handler calls from Task 3; run `rg -n "from demo\\.collage_poster" core app.py` and verify production imports are limited to `core/collage_adapter.py` and `core/collage_ai_facade.py`.
- [x] Commit verified results with `git commit -m "test: verify collage integration and demo compatibility"`.
