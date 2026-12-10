# Logo Prompt Designer Workflow Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let designers upload one Logo, rediscover dimensions, combine analysis with Prompt Seeds, review candidate packages, and publish approved content.

**Architecture:** Persist uploaded assets and analyses locally, run vision analysis behind an adapter, and transform accepted analysis into isolated candidate batches. Extend the existing Prompt Studio UI to operate on v2 candidates and drafts while keeping legacy routes available during migration.

**Tech Stack:** Python 3.13, Flask 3.1, Google GenAI vision adapter, Pillow, vanilla JavaScript, CSS, pytest, Node syntax checks

**Spec:** `docs/superpowers/specs/2026-09-08-logo-prompt-production-pipeline-design.md`

## Global Constraints

- Requires completion of `2026-09-08-logo-prompt-foundation.md`.
- Uploaded images are limited to 10 MiB and verified as PNG, JPEG, or WebP with Pillow.
- Analysis never mutates a draft, candidate batch, or active revision automatically.
- “重新发现维度” must not send current theme dimensions to the vision model.
- Every accepted candidate fragment retains Seed, analysis, and manual-edit provenance.
- Existing production Logo APIs stay available until the v2 production page is accepted.

---

### Task 1: Asset store and vision analysis contracts

**Files:**
- Create: `core/logo_prompt_v2/assets.py`
- Create: `core/logo_prompt_v2/analysis.py`
- Test: `tests/test_logo_prompt_v2_analysis.py`

**Interfaces:**
- Consumes: `PromptDataStore`, verified image bytes, `VisionAnalyzer.analyze(image_bytes: bytes, instruction: str) -> Mapping`.
- Produces: `AssetStore.ingest(data: bytes, media_type: str) -> dict`, `AnalysisService.analyze(theme: str, asset_id: str, mode: Literal["match_existing", "rediscover"]) -> dict`, `AnalysisJobService.start(theme: str, asset_id: str, mode: str) -> JobRecord`, `AnalysisJobService.get(job_id: str) -> JobRecord`, and normalized analysis records under `analyses/<analysis_id>.json`.

- [ ] **Step 1: Write failing analysis tests**

```python
def test_rediscover_instruction_excludes_existing_dimensions(tmp_path):
    vision = CapturingVisionAnalyzer(result=analysis_fixture())
    service = analysis_service_fixture(tmp_path, vision)
    result = service.analyze("word", "asset_one", "rediscover")
    assert "existing dimensions" not in vision.instruction
    assert result["dimensions"][0]["visible_evidence"]
    assert result["status"] == "completed"
```

- [ ] **Step 2: Verify analysis tests fail**

Run: `.venv/bin/python -m pytest tests/test_logo_prompt_v2_analysis.py -q`

Expected: FAIL because v2 asset and analysis services are missing.

- [ ] **Step 3: Implement content-addressed assets and strict analysis normalization**

Use `asset_<sha256>` IDs and derive the extension from Pillow’s decoded format. Require every returned dimension to contain `id`, `name_zh`, `observation_zh`, `prompt_fragment`, `visible_evidence`, and confidence in `[0, 1]`. `AnalysisJobService` persists `queued`, `running`, `completed`, and `failed` state while delegating the actual work to `AnalysisService.analyze`.

- [ ] **Step 4: Run analysis tests**

Run: `.venv/bin/python -m pytest tests/test_logo_prompt_v2_analysis.py -q`

Expected: PASS.

- [ ] **Step 5: Commit analysis foundation**

```bash
git add core/logo_prompt_v2/assets.py core/logo_prompt_v2/analysis.py tests/test_logo_prompt_v2_analysis.py
git commit -m "feat: analyze logo examples into new dimensions"
```

### Task 2: Candidate batch service

**Files:**
- Create: `core/logo_prompt_v2/candidates.py`
- Test: `tests/test_logo_prompt_v2_candidates.py`

**Interfaces:**
- Consumes: analysis records, Seed records, and manual fragments.
- Produces: `CandidateBatchService.create(theme: str, analysis_id: str | None, seed_ids: Sequence[str]) -> dict`, `update(batch_id: str, expected_version: int, operations: Sequence[Mapping]) -> dict`, `promote_to_draft(batch_id: str, option_ids: Sequence[str]) -> dict`, and `restore_dimensions(batch_id: str, source_version: int, dimension_ids: Sequence[str]) -> dict`.

- [ ] **Step 1: Write failing isolation and provenance tests**

```python
def test_candidate_update_does_not_change_active_package(tmp_path):
    services = workflow_fixture(tmp_path)
    active_before = services.packages.active("word")
    batch = services.candidates.create("word", "analysis_one", ["seed_one"])
    services.candidates.update(batch["batch_id"], batch["version"], [{
        "op": "replace_fragment", "dimension_id": "text_form",
        "option_id": "soft", "prompt_fragment": "new fragment"
    }])
    assert services.packages.active("word") == active_before
    assert batch["options"][0]["sources"] == ["analysis_one", "seed_one"]
```

- [ ] **Step 2: Verify candidate tests fail**

Run: `.venv/bin/python -m pytest tests/test_logo_prompt_v2_candidates.py -q`

Expected: FAIL because `CandidateBatchService` is missing.

- [ ] **Step 3: Implement versioned candidate operations**

Support only declared operations: `rename_dimension`, `add_option`, `replace_fragment`, `disable_option`, `delete_option`, `keep_variant`, and `reject_variant`. Persist every prior batch version under `candidate-batches/<batch_id>/versions/<version>.json` before replacing `current.json`.

- [ ] **Step 4: Run candidate and package tests**

Run: `.venv/bin/python -m pytest tests/test_logo_prompt_v2_candidates.py tests/test_logo_prompt_v2_packages.py -q`

Expected: PASS.

- [ ] **Step 5: Commit candidate batches**

```bash
git add core/logo_prompt_v2/candidates.py tests/test_logo_prompt_v2_candidates.py
git commit -m "feat: review versioned logo prompt candidates"
```

### Task 3: Analysis and candidate HTTP APIs

**Files:**
- Modify: `web/logo_prompt_v2.py`
- Test: `tests/test_logo_prompt_v2_workflow_api.py`

**Interfaces:**
- Consumes: `AssetStore`, `AnalysisJobService`, `CandidateBatchService`.
- Produces: asset upload, analysis start/status, candidate create/read/update/promote, and dimension restore endpoints below `/api/logo-prompts/v2/`.

- [ ] **Step 1: Write failing workflow API tests**

```python
def test_upload_analyze_and_create_candidate(client, png_bytes):
    asset = upload_logo(client, png_bytes)
    analysis = client.post("/api/logo-prompts/v2/analyses", json={
        "theme": "word", "asset_id": asset["asset_id"], "mode": "rediscover"
    })
    assert analysis.status_code == 202
```

- [ ] **Step 2: Verify workflow route tests fail**

Run: `.venv/bin/python -m pytest tests/test_logo_prompt_v2_workflow_api.py -q`

Expected: FAIL with missing routes.

- [ ] **Step 3: Implement APIs with optimistic version conflicts**

Return HTTP 409 and this envelope when the submitted candidate or draft version is stale:

```json
{"error":{"code":"version_conflict","message":"内容已被其他修改更新","details":{"current_version":4},"retryable":false}}
```

- [ ] **Step 4: Run v2 API tests**

Run: `.venv/bin/python -m pytest tests/test_logo_prompt_v2_api.py tests/test_logo_prompt_v2_workflow_api.py -q`

Expected: PASS.

- [ ] **Step 5: Commit workflow APIs**

```bash
git add web/logo_prompt_v2.py tests/test_logo_prompt_v2_workflow_api.py
git commit -m "feat: expose logo prompt designer workflow api"
```

### Task 4: Designer configuration UI

**Files:**
- Create: `templates/logo_prompt_designer.html`
- Create: `static/logo_prompt_designer.js`
- Create: `static/logo_prompt_designer.css`
- Modify: `templates/index.html`
- Modify: `web/logo_prompt_v2.py`
- Test: `tests/test_logo_prompt_designer_frontend.py`

**Interfaces:**
- Consumes: v2 Seed, asset, analysis, candidate, draft compile, and publish APIs.
- Produces: `/logo-prompt-designer` and a designer workflow with Seed selection, single-image analysis, candidate review, Prompt preview, test generation entry, and publish confirmation.

- [ ] **Step 1: Write failing page contract tests**

```python
def test_designer_page_exposes_the_five_stage_workflow(client):
    html = client.get("/logo-prompt-designer").get_data(as_text=True)
    for label in ("选择优质 Prompt", "上传示例 Logo", "审核设计维度", "测试 Prompt", "发布版本"):
        assert label in html
```

- [ ] **Step 2: Verify page tests fail**

Run: `.venv/bin/python -m pytest tests/test_logo_prompt_designer_frontend.py -q`

Expected: FAIL with 404.

- [ ] **Step 3: Implement the task-oriented designer UI**

Default to the `rediscover` mode. Show one primary action per stage; keep raw Prompt templates under an “高级配置” disclosure. Analysis rows must display visible evidence, confidence, Chinese explanation, generated Prompt fragment, and keep/edit/reject controls.

- [ ] **Step 4: Run frontend contracts and syntax checks**

Run: `.venv/bin/python -m pytest tests/test_logo_prompt_designer_frontend.py -q`

Run: `node --check static/logo_prompt_designer.js`

Expected: PASS.

- [ ] **Step 5: Commit the designer UI**

```bash
git add templates/logo_prompt_designer.html static/logo_prompt_designer.js static/logo_prompt_designer.css templates/index.html web/logo_prompt_v2.py tests/test_logo_prompt_designer_frontend.py
git commit -m "feat: add logo prompt designer workflow"
```

### Task 5: Designer workflow browser acceptance

**Files:**
- Modify only if an acceptance defect is found: `static/logo_prompt_designer.js`, `static/logo_prompt_designer.css`, `templates/logo_prompt_designer.html`
- Test: `tests/test_logo_prompt_designer_frontend.py`

**Interfaces:**
- Consumes: completed designer page and local Flask server.
- Produces: verified desktop and 390×844 workflows with no horizontal overflow.

- [ ] **Step 1: Start the local server from the feature worktree**

Run: `sh run.sh`

Expected: `/logo-prompt-designer` loads from the same process as its APIs.

- [ ] **Step 2: Exercise the full workflow with a fixture analyzer**

Verify Seed search, one Logo upload, `rediscover` analysis, candidate editing, Prompt compilation, and publish confirmation. Do not call a paid image Provider in this acceptance task.

- [ ] **Step 3: Check responsive constraints**

At 1440×900 and 390×844, verify `document.documentElement.scrollWidth === document.documentElement.clientWidth`, controls do not overlap, and long Prompt fragments wrap inside their panels.

- [ ] **Step 4: Run the workflow regression suite**

Run: `.venv/bin/python -m pytest tests/test_logo_prompt_v2_*.py tests/test_logo_prompt_designer_frontend.py -q && node --check static/logo_prompt_designer.js && git diff --check`

Expected: PASS.

- [ ] **Step 5: Commit acceptance fixes if any**

```bash
git add static/logo_prompt_designer.js static/logo_prompt_designer.css templates/logo_prompt_designer.html tests/test_logo_prompt_designer_frontend.py
git commit -m "fix: polish logo prompt designer workflow"
```
