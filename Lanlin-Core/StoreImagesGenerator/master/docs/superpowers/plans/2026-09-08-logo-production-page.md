# Logo Production Page Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a new production Web page that generates Logo images exclusively from published v2 Prompt Package revisions.

**Architecture:** Compile the active package inside the main project, submit the compiled Prompt and optional references to a small Provider adapter, and persist asynchronous jobs and output provenance locally. The production page exposes business inputs and limited design selections but never edits Prompt configuration.

**Tech Stack:** Python 3.13, Flask 3.1, OpenAI Images HTTP client, Pillow, vanilla JavaScript, CSS, pytest

**Spec:** `docs/superpowers/specs/2026-09-08-logo-prompt-production-pipeline-design.md`

## Global Constraints

- Requires completion of both earlier Logo Prompt v2 plans.
- Production generation only loads `active.json`; draft or candidate identifiers are rejected.
- Reuse the main project’s image Provider credentials and HTTP client, not `logo_bridge.py` or `logo_prompt_bridge.py`.
- Each job stores revision ID, package hash, selected dimensions, final Prompt, reference asset IDs, Provider, model, and output assets.
- Provider failure must not change Prompt packages, revisions, candidates, or analyses.
- The existing Logo production route remains available as a compatibility path during rollout.

---

### Task 1: Public Logo image Provider adapter

**Files:**
- Modify: `core/openai_image_client.py`
- Create: `core/logo_prompt_v2/provider.py`
- Test: `tests/test_logo_prompt_v2_provider.py`

**Interfaces:**
- Consumes: existing credential rotation and response parsing in `core.openai_image_client`.
- Produces: `generate_images(prompt: str, reference_paths: Sequence[Path], size: str, count: int) -> list[GeneratedImage]`, where `GeneratedImage` contains raw PNG bytes, provider ID, and model ID.

- [ ] **Step 1: Write failing Provider contract tests**

```python
def test_provider_generates_requested_count_without_logo_workflow(monkeypatch):
    monkeypatch.setattr(openai_image_client, "_request_once", lambda **kwargs: PNG_BYTES)
    images = OpenAILogoProvider().generate("logo prompt", [], "1024x1024", 3)
    assert len(images) == 3
    assert all(image.provider == "chatgpt_image" for image in images)
```

- [ ] **Step 2: Verify Provider tests fail**

Run: `.venv/bin/python -m pytest tests/test_logo_prompt_v2_provider.py -q`

Expected: FAIL because the public adapter is absent.

- [ ] **Step 3: Implement a narrow public client over existing HTTP primitives**

Do not import `core.logo_runtime`, `core.logo_jobs`, or any sibling-repository module. Validate `count` in `1..8`, size in `1024x1024`, `1024x1536`, `1536x1024`, and verify every returned payload with Pillow before returning it.

- [ ] **Step 4: Run Provider tests**

Run: `.venv/bin/python -m pytest tests/test_logo_prompt_v2_provider.py tests/test_model_studio_api.py -q`

Expected: PASS.

- [ ] **Step 5: Commit Provider adapter**

```bash
git add core/openai_image_client.py core/logo_prompt_v2/provider.py tests/test_logo_prompt_v2_provider.py
git commit -m "feat: expose logo image provider adapter"
```

### Task 2: Persistent production job service

**Files:**
- Create: `core/logo_prompt_v2/generation.py`
- Test: `tests/test_logo_prompt_v2_generation.py`

**Interfaces:**
- Consumes: `PromptPackageService.active`, `compile_prompt`, `AssetStore`, and the Provider adapter.
- Produces: `LogoGenerationService.start(request: GenerationRequest) -> JobRecord`, `get(job_id: str) -> JobRecord`, `cancel(job_id: str) -> JobRecord`, and `retry(job_id: str) -> JobRecord`.

- [ ] **Step 1: Write failing provenance and failure-isolation tests**

```python
def test_generation_persists_active_revision_and_final_prompt(tmp_path):
    service = generation_fixture(tmp_path, images=[PNG_BYTES])
    job = service.start(GenerationRequest(theme="word", app_name="Momo", count=1))
    completed = wait_for_terminal_job(service, job.job_id)
    assert completed.revision_id.startswith("rev_")
    assert "Momo" in completed.final_prompt
    assert completed.outputs[0]["asset_id"].startswith("asset_")
```

- [ ] **Step 2: Verify generation tests fail**

Run: `.venv/bin/python -m pytest tests/test_logo_prompt_v2_generation.py -q`

Expected: FAIL because `LogoGenerationService` is absent.

- [ ] **Step 3: Implement durable job transitions**

Persist `queued → compiling → generating → completed|partial|failed|cancelled` records under `generation-jobs/<job_id>/job.json`. A retry creates a new job with `retry_of` and reuses the pinned revision and selections, never the latest active revision.

- [ ] **Step 4: Run generation tests**

Run: `.venv/bin/python -m pytest tests/test_logo_prompt_v2_generation.py -q`

Expected: PASS.

- [ ] **Step 5: Commit generation jobs**

```bash
git add core/logo_prompt_v2/generation.py tests/test_logo_prompt_v2_generation.py
git commit -m "feat: persist logo production generation jobs"
```

### Task 3: Production HTTP API

**Files:**
- Modify: `web/logo_prompt_v2.py`
- Test: `tests/test_logo_production_api.py`

**Interfaces:**
- Consumes: `LogoGenerationService`.
- Produces: `POST /api/logo-production/jobs`, `GET /api/logo-production/jobs/<job_id>`, `POST /api/logo-production/jobs/<job_id>/cancel`, `POST /api/logo-production/jobs/<job_id>/retry`, and `GET /api/logo-production/assets/<asset_id>`.

- [ ] **Step 1: Write failing production API tests**

```python
def test_generation_rejects_draft_and_candidate_ids(client):
    response = client.post("/api/logo-production/jobs", json={
        "theme": "word", "app_name": "Momo", "draft_id": "draft_one"
    })
    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "invalid_request"
```

- [ ] **Step 2: Verify production route tests fail**

Run: `.venv/bin/python -m pytest tests/test_logo_production_api.py -q`

Expected: FAIL with missing routes.

- [ ] **Step 3: Implement strict request parsing and safe asset serving**

Accept only `theme`, `app_name`, `description`, `logo_requirement`, `reference_asset_ids`, `selections`, `size`, and `count`. Resolve assets by content ID through `AssetStore`; never accept browser-supplied filesystem paths.

- [ ] **Step 4: Run production API tests**

Run: `.venv/bin/python -m pytest tests/test_logo_production_api.py tests/test_logo_prompt_v2_*.py -q`

Expected: PASS.

- [ ] **Step 5: Commit production APIs**

```bash
git add web/logo_prompt_v2.py tests/test_logo_production_api.py
git commit -m "feat: expose logo production job api"
```

### Task 4: Logo production Web page

**Files:**
- Create: `templates/logo_production.html`
- Create: `static/logo_production.js`
- Create: `static/logo_production.css`
- Modify: `templates/index.html`
- Modify: `web/logo_prompt_v2.py`
- Test: `tests/test_logo_production_frontend.py`

**Interfaces:**
- Consumes: active-theme catalog, v2 compile metadata, asset upload, and production job APIs.
- Produces: `/logo-production` with production inputs, reference upload, published-theme selection, limited dimension preferences, generation progress, result comparison, and download.

- [ ] **Step 1: Write failing production page tests**

```python
def test_production_page_does_not_expose_prompt_editing(client):
    html = client.get("/logo-production").get_data(as_text=True)
    assert "生成 Logo" in html
    assert "设计偏好" in html
    assert "编辑 Prompt 模板" not in html
```

- [ ] **Step 2: Verify frontend tests fail**

Run: `.venv/bin/python -m pytest tests/test_logo_production_frontend.py -q`

Expected: FAIL with 404.

- [ ] **Step 3: Implement the production workflow UI**

Use a quiet operational layout: inputs on the left, stable square result grid on the right, and one primary “生成 Logo” command. Show revision ID and selected directions under a collapsible “本次生成信息”; never expose editable raw Prompt fields.

- [ ] **Step 4: Run frontend and syntax checks**

Run: `.venv/bin/python -m pytest tests/test_logo_production_frontend.py -q`

Run: `node --check static/logo_production.js`

Expected: PASS.

- [ ] **Step 5: Commit the production page**

```bash
git add templates/logo_production.html static/logo_production.js static/logo_production.css templates/index.html web/logo_prompt_v2.py tests/test_logo_production_frontend.py
git commit -m "feat: add published-prompt logo production page"
```

### Task 5: End-to-end rollout and compatibility gate

**Files:**
- Modify: `config.py`
- Modify: `.env.example`
- Modify: `README.md`
- Test: `tests/test_logo_production_rollout.py`

**Interfaces:**
- Consumes: completed designer and production workflows.
- Produces: `LOGO_PROMPT_V2_ENABLED` and `LOGO_PRODUCTION_V2_ENABLED` rollout flags plus documented local setup.

- [ ] **Step 1: Write failing rollout tests**

```python
def test_tool_entry_requires_v2_flag(client, monkeypatch):
    monkeypatch.setattr(config, "LOGO_PRODUCTION_V2_ENABLED", False)
    assert client.get("/logo-production").status_code == 404
```

- [ ] **Step 2: Verify rollout tests fail**

Run: `.venv/bin/python -m pytest tests/test_logo_production_rollout.py -q`

Expected: FAIL because rollout flags are absent.

- [ ] **Step 3: Add flags, startup documentation, and explicit legacy labeling**

Document `LOGO_PROMPT_DATA_DIR`, both rollout flags, Provider credentials, Seed import command, and the distinction between “Logo Prompt 设计台”, “Logo 生产”, and “旧版 Logo”. Do not require any `LOGO_WORKFLOW_*` setting for v2 pages.

- [ ] **Step 4: Run full Logo regression and browser acceptance**

Run: `.venv/bin/python -m pytest tests/test_logo*.py -q && node --check static/logo_prompt_designer.js && node --check static/logo_production.js && git diff --check`

At 1440×900 and 390×844, verify the designer and production pages have no horizontal overflow, task controls do not overlap, and generated images remain square without layout shifts.

Expected: automated checks PASS; both pages complete their fixture-backed workflow.

- [ ] **Step 5: Commit rollout controls**

```bash
git add config.py .env.example README.md tests/test_logo_production_rollout.py
git commit -m "docs: add logo prompt v2 rollout controls"
```
