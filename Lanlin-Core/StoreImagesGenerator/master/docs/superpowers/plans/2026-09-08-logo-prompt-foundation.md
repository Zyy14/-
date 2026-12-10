# Logo Prompt Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the local Prompt Seed, Prompt Package, revision, and compiler foundation that no longer depends on the `chatgpt-image` bridge at runtime.

**Architecture:** Store all v2 data under `LOGO_PROMPT_DATA_DIR` using atomic JSON writes and immutable revision snapshots. Import legacy prompts once into a global Seed catalog, then compile only local published package revisions through a pure Python compiler.

**Tech Stack:** Python 3.13, Flask 3.1, dataclasses, pathlib, JSON, pytest

**Spec:** `docs/superpowers/specs/2026-09-08-logo-prompt-production-pipeline-design.md`

## Global Constraints

- Runtime reads must not import or launch `chatgpt-image`.
- Candidate and draft data must never become production-active without an explicit publish operation.
- Published revisions are immutable and contain Seed content snapshots.
- IDs must match `^[a-z][a-z0-9_-]{0,127}$` and all resolved paths must remain under `LOGO_PROMPT_DATA_DIR`.
- JSON writes use a same-directory temporary file, `flush`, `fsync`, and `os.replace`.
- Existing `logo_prompt_jobs/` and legacy Logo routes remain untouched in this phase.

---

### Task 1: Local contracts and atomic repository

**Files:**
- Create: `core/logo_prompt_v2/__init__.py`
- Create: `core/logo_prompt_v2/contracts.py`
- Create: `core/logo_prompt_v2/store.py`
- Modify: `config.py`
- Test: `tests/test_logo_prompt_v2_store.py`

**Interfaces:**
- Consumes: `config.BASE_DIR`.
- Produces: `PromptDataStore(root: Path)`, `PromptDataStore.read_json(relative: tuple[str, ...]) -> dict`, `PromptDataStore.write_json(relative: tuple[str, ...], value: Mapping) -> None`, `validate_id(value: str, field: str) -> str`, and `LOGO_PROMPT_DATA_DIR`.

- [ ] **Step 1: Write failing repository tests**

```python
def test_store_round_trips_json_and_rejects_path_escape(tmp_path):
    store = PromptDataStore(tmp_path)
    store.write_json(("seeds", "seed_one.json"), {"id": "seed_one"})
    assert store.read_json(("seeds", "seed_one.json")) == {"id": "seed_one"}
    with pytest.raises(PromptContractError, match="identifier"):
        validate_id("../escape", "seed_id")
```

- [ ] **Step 2: Verify the tests fail for missing modules**

Run: `.venv/bin/python -m pytest tests/test_logo_prompt_v2_store.py -q`

Expected: FAIL with `ModuleNotFoundError: core.logo_prompt_v2`.

- [ ] **Step 3: Implement contracts, containment checks, and atomic JSON writes**

```python
ID_PATTERN = re.compile(r"^[a-z][a-z0-9_-]{0,127}$")

def validate_id(value: str, field: str) -> str:
    if not isinstance(value, str) or not ID_PATTERN.fullmatch(value):
        raise PromptContractError(f"{field} is not a valid identifier")
    return value
```

Add `LOGO_PROMPT_DATA_DIR = Path(os.environ.get("LOGO_PROMPT_DATA_DIR", BASE_DIR / "logo_prompt_data"))` to `config.py`. Resolve every repository target against the configured root and reject targets outside it before reading or writing.

- [ ] **Step 4: Run repository tests**

Run: `.venv/bin/python -m pytest tests/test_logo_prompt_v2_store.py -q`

Expected: PASS.

- [ ] **Step 5: Commit the repository foundation**

```bash
git add config.py core/logo_prompt_v2 tests/test_logo_prompt_v2_store.py
git commit -m "feat: add local logo prompt data store"
```

### Task 2: Global Prompt Seed catalog and legacy importer

**Files:**
- Create: `core/logo_prompt_v2/seeds.py`
- Create: `scripts/import_logo_prompt_seeds.py`
- Test: `tests/test_logo_prompt_v2_seeds.py`

**Interfaces:**
- Consumes: `PromptDataStore`, source JSON files supplied explicitly to the CLI.
- Produces: `PromptSeedCatalog.list(filters: SeedFilters | None) -> list[dict]`, `PromptSeedCatalog.create(payload: Mapping) -> dict`, `PromptSeedCatalog.disable(seed_id: str) -> dict`, and `import_seed_records(paths: Sequence[Path]) -> list[dict]`.

- [ ] **Step 1: Write failing catalog and importer tests**

```python
def test_imported_seed_keeps_source_and_is_searchable(tmp_path):
    source = tmp_path / "prompts.json"
    source.write_text(json.dumps([{"prompt": "rounded rubber letters", "theme": "word"}]))
    records = import_seed_records([source])
    catalog = PromptSeedCatalog(PromptDataStore(tmp_path / "data"))
    saved = catalog.create(records[0])
    assert saved["source"]["kind"] == "legacy_local_prompt"
    assert catalog.list(SeedFilters(query="rubber", theme="word"))[0]["id"] == saved["id"]
```

- [ ] **Step 2: Verify the tests fail for missing Seed APIs**

Run: `.venv/bin/python -m pytest tests/test_logo_prompt_v2_seeds.py -q`

Expected: FAIL because `PromptSeedCatalog` is not defined.

- [ ] **Step 3: Implement normalized Seed records and deterministic import IDs**

```python
seed_id = "seed_" + hashlib.sha256(
    f"{source_path}:{index}:{prompt}".encode("utf-8")
).hexdigest()[:16]
```

Persist `id`, `name`, `prompt`, `tags`, `themes`, `dimensions`, `quality_score`, `notes`, `enabled`, timestamps, and `source`. Importing the same source twice must update neither content nor timestamps and must return the same IDs.

- [ ] **Step 4: Run Seed tests and a dry-run import**

Run: `.venv/bin/python -m pytest tests/test_logo_prompt_v2_seeds.py -q`

Run: `.venv/bin/python scripts/import_logo_prompt_seeds.py --source .worktrees/chatgpt-image/refer --dry-run`

Expected: tests PASS; dry-run prints counts without creating `logo_prompt_data/`.

- [ ] **Step 5: Commit the Seed catalog**

```bash
git add core/logo_prompt_v2/seeds.py scripts/import_logo_prompt_seeds.py tests/test_logo_prompt_v2_seeds.py
git commit -m "feat: add global logo prompt seed catalog"
```

### Task 3: Prompt Package validation and pure compiler

**Files:**
- Create: `core/logo_prompt_v2/schema.py`
- Create: `core/logo_prompt_v2/compiler.py`
- Test: `tests/test_logo_prompt_v2_compiler.py`

**Interfaces:**
- Consumes: a Prompt Package mapping and generation input mapping.
- Produces: `validate_package(package: Mapping) -> dict`, `compile_prompt(package: Mapping, inputs: Mapping, selections: Mapping[str, str]) -> CompileResult`, where `CompileResult` contains `prompt`, `selected_options`, `applied_rules`, and `source_trace`.

- [ ] **Step 1: Write failing compiler tests**

```python
def test_compile_uses_declared_order_and_matching_rules():
    package = package_fixture(
        template=["product_context", "dimensions", "rules", "negative_constraints"]
    )
    result = compile_prompt(package, {"app_name": "Momo", "description": "chat"}, {"text_form": "soft"})
    assert result.selected_options == {"text_form": "soft"}
    assert "rounded soft lettering" in result.prompt
    assert "keep letter edges clean" in result.prompt

def test_unknown_template_variable_is_rejected():
    with pytest.raises(PromptContractError, match="unknown template variable"):
        validate_package(package_fixture(template=["arbitrary_code"]))
```

- [ ] **Step 2: Verify compiler tests fail**

Run: `.venv/bin/python -m pytest tests/test_logo_prompt_v2_compiler.py -q`

Expected: FAIL because compiler functions are missing.

- [ ] **Step 3: Implement schema normalization and deterministic compilation**

```python
ALLOWED_TEMPLATE_SECTIONS = {
    "product_context", "base_prompt", "dimensions", "rules",
    "references", "negative_constraints", "logo_requirement",
}
```

Reject duplicate dimension/option IDs, unknown rule references, empty enabled Prompt fragments, and undeclared template sections. Apply rule conditions only as equality matches over declared dimensions; do not evaluate code or expressions.

- [ ] **Step 4: Run compiler tests**

Run: `.venv/bin/python -m pytest tests/test_logo_prompt_v2_compiler.py -q`

Expected: PASS.

- [ ] **Step 5: Commit the compiler**

```bash
git add core/logo_prompt_v2/schema.py core/logo_prompt_v2/compiler.py tests/test_logo_prompt_v2_compiler.py
git commit -m "feat: compile local logo prompt packages"
```

### Task 4: Draft, immutable revision, and publish services

**Files:**
- Create: `core/logo_prompt_v2/packages.py`
- Test: `tests/test_logo_prompt_v2_packages.py`

**Interfaces:**
- Consumes: `PromptDataStore`, `PromptSeedCatalog`, `validate_package`.
- Produces: `PromptPackageService.create_draft(theme: str, base_revision_id: str | None) -> dict`, `save_draft(theme: str, expected_version: int, package: Mapping) -> dict`, `publish(theme: str, expected_version: int, publisher: str, change_note: str) -> dict`, `active(theme: str) -> dict`, and `restore_dimensions(theme: str, source_revision_id: str, dimension_ids: Sequence[str]) -> dict`.

- [ ] **Step 1: Write failing publication tests**

```python
def test_publish_snapshots_seeds_and_does_not_mutate_active_revision(tmp_path):
    service, seeds = package_service_fixture(tmp_path)
    draft = service.create_draft("word", None)
    saved = service.save_draft("word", draft["version"], package_using_seed("seed_one"))
    revision = service.publish("word", saved["version"], "designer", "new word system")
    seeds.disable("seed_one")
    assert service.active("word")["seed_snapshots"][0]["enabled"] is True
    assert service.active("word")["revision_id"] == revision["revision_id"]
```

- [ ] **Step 2: Verify publication tests fail**

Run: `.venv/bin/python -m pytest tests/test_logo_prompt_v2_packages.py -q`

Expected: FAIL because `PromptPackageService` is missing.

- [ ] **Step 3: Implement optimistic drafts and immutable revisions**

Use revision IDs shaped as `rev_<UTC timestamp>_<12 hex chars>`. Store `packages/<theme>/draft.json`, immutable `packages/<theme>/revisions/<revision_id>.json`, and `packages/<theme>/active.json`. Publish writes the revision first, then atomically switches `active.json`.

- [ ] **Step 4: Run all foundation tests**

Run: `.venv/bin/python -m pytest tests/test_logo_prompt_v2_store.py tests/test_logo_prompt_v2_seeds.py tests/test_logo_prompt_v2_compiler.py tests/test_logo_prompt_v2_packages.py -q`

Expected: PASS.

- [ ] **Step 5: Commit Package revisions**

```bash
git add core/logo_prompt_v2/packages.py tests/test_logo_prompt_v2_packages.py
git commit -m "feat: version and publish logo prompt packages"
```

### Task 5: Foundation HTTP API

**Files:**
- Create: `web/logo_prompt_v2.py`
- Modify: `app.py`
- Test: `tests/test_logo_prompt_v2_api.py`

**Interfaces:**
- Consumes: `PromptSeedCatalog`, `PromptPackageService`, `compile_prompt`.
- Produces: `/api/logo-prompts/v2/seeds`, `/api/logo-prompts/v2/themes/<theme>/draft`, `/api/logo-prompts/v2/themes/<theme>/publish`, `/api/logo-prompts/v2/themes/<theme>/active`, and `/api/logo-prompts/v2/compile`.

- [ ] **Step 1: Write failing endpoint tests**

```python
def test_production_compile_reads_only_active_revision(client):
    assert client.post("/api/logo-prompts/v2/compile", json={
        "theme": "word", "inputs": {"app_name": "Momo"}, "selections": {}
    }).status_code == 404
```

- [ ] **Step 2: Verify endpoint tests fail with 404 routes**

Run: `.venv/bin/python -m pytest tests/test_logo_prompt_v2_api.py -q`

Expected: FAIL because v2 routes are not registered.

- [ ] **Step 3: Implement the Blueprint and stable error envelopes**

```json
{"error":{"code":"active_revision_not_found","message":"该主题尚未发布 Prompt 版本","details":{},"retryable":false}}
```

Draft compile accepts an explicit draft version for design testing; production compile accepts only `theme`, inputs, and selections and always loads `active.json` server-side.

- [ ] **Step 4: Run foundation API regression tests**

Run: `.venv/bin/python -m pytest tests/test_logo_prompt_v2_*.py tests/test_logo_prompt_studio_api.py -q`

Expected: PASS.

- [ ] **Step 5: Commit the foundation API**

```bash
git add app.py web/logo_prompt_v2.py tests/test_logo_prompt_v2_api.py
git commit -m "feat: expose logo prompt v2 foundation api"
```
