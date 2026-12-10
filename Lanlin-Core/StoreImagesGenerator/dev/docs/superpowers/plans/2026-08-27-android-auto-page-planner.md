# Android Auto Page Planner Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add an Android five-page collage planning path that automatically assigns screenshot roles and bounded layouts while preserving the existing iOS/standard behavior.

**Architecture:** A platform-aware template metadata layer validates Android canvas and role capabilities. A pure `core.android_page_planner` module converts screenshot feature candidates into a deterministic five-page `page_plan`, applies required-role and no-duplicate constraints, and selects named layout profiles. `core.collage_adapter` uses that plan only for Android templates, injects the template canvas without changing global config, and persists the effective template plus plan metadata in the existing variant manifest.

**Tech Stack:** Python 3, frozen dataclasses, JSON template schema, PIL-backed collage engine, pytest.

**Spec:** `docs/superpowers/specs/2026-08-27-android-auto-page-planner-design.md`

## Global Constraints

- Standard/iOS templates keep using `config.CANVAS_WIDTH` and `config.CANVAS_HEIGHT` unchanged.
- Android output canvas is exactly `1242×2208`, with five tiles and RGB PNG artifacts.
- The caller selects a template family; page role, order, and layout profile are automatic by default.
- Planner output contains bounded profile names and source indices, never arbitrary pixel geometry.
- Low-confidence classification must fall back to `showcase` and emit a warning instead of failing silently.
- The first phase keeps `people_policy` disabled and does not ask an image model to render readable text.

---

### Task 1: Android Metadata and Planner Contracts

**Files:**
- Create: `core/android_page_planner.py`
- Modify: `core/collage_adapter.py: _validated_template, list_templates`
- Test: `tests/test_android_page_planner.py`

**Interfaces:**
- Consumes: a list of `ScreenshotCandidate` feature dictionaries, template metadata, and an integer seed.
- Produces: `AndroidPagePlan` with five `AndroidPageAssignment` records, JSON-safe `to_dict()`, warnings, and deterministic role/layout selection.

- [ ] **Step 1: Write failing planner tests**

```python
from core.android_page_planner import plan_android_pages


def test_planner_assigns_call_and_chat_without_duplicate_sources():
    result = plan_android_pages(
        [
            {"source_page": 1, "role": "gallery", "confidence": 0.8},
            {"source_page": 2, "role": "profile", "confidence": 0.9},
            {"source_page": 3, "role": "call", "confidence": 0.95},
            {"source_page": 4, "role": "chat", "confidence": 0.92},
            {"source_page": 5, "role": "chat_list", "confidence": 0.7},
        ],
        seed=7,
    )
    assert len(result.pages) == 5
    assert {page.role for page in result.pages} >= {"call", "chat"}
    assert len({page.source_page for page in result.pages}) == 5
    assert result.pages[2].layout_profile == "large_call"


def test_planner_is_deterministic_and_falls_back_for_low_confidence():
    candidates = [{"source_page": 1, "role": "unknown", "confidence": 0.1}]
    first = plan_android_pages(candidates, seed=11)
    second = plan_android_pages(candidates, seed=11)
    assert first.to_dict() == second.to_dict()
    assert all(page.role == "showcase" for page in first.pages)
    assert any("low_confidence" in warning["code"] for warning in first.warnings)
```

- [ ] **Step 2: Run the focused tests and verify they fail because the planner is missing**

Run: `pytest -q tests/test_android_page_planner.py`

Expected: collection failure with `ModuleNotFoundError: No module named 'core.android_page_planner'`.

- [ ] **Step 3: Implement bounded contracts and deterministic planner**

Implement `ScreenshotCandidate`, `AndroidPageAssignment`, and `AndroidPagePlan` as frozen dataclasses. Normalize role aliases, reject invalid source indices/confidences, rank candidates by confidence, reserve `call` first, reserve `chat` when available, fill remaining slots with unique high-value candidates, and use `showcase` fallback assignments. Select from the fixed profile map `{gallery: tilted_overflow, profile: clean_showcase, profile_detail: tilted_overflow, call: large_call, chat: chat_focus, chat_list: chat_focus, showcase: clean_showcase}` using a seed-derived stable rotation. Add `plan_android_pages(candidates, *, seed, required_roles=('call',), max_pages=5)` and `AndroidPagePlan.to_dict()`.

- [ ] **Step 4: Run the focused tests and verify they pass**

Run: `pytest -q tests/test_android_page_planner.py`

Expected: 2 passed.

- [ ] **Step 5: Commit the planner contract**

```bash
git add core/android_page_planner.py tests/test_android_page_planner.py
git commit -m "feat: add deterministic Android page planner"
```

### Task 2: Template-Level Android Schema and Catalog

**Files:**
- Modify: `core/collage_adapter.py: _validated_template, list_templates`
- Create: `demo/collage_poster/templates/android-social-5.json`
- Test: `tests/test_android_template_metadata.py`

**Interfaces:**
- Consumes: the planner contracts from Task 1.
- Produces: validated Android templates with `platform`, `canvas`, `tiles`, `page_roles`, `required_roles`, `layout_profiles`, and `people_policy`; catalog entries expose platform and canvas.

- [ ] **Step 1: Write failing metadata tests**

```python
def test_android_template_requires_exact_canvas_and_five_tiles():
    template = _android_template()
    assert collage_adapter._validated_template(template)["canvas"] == {"w": 1242, "h": 2208}
    assert collage_adapter._validated_template(template)["tiles"] == 5


def test_android_template_rejects_wrong_canvas_or_missing_call_role():
    template = _android_template()
    template["canvas"] = {"w": 1290, "h": 2796}
    with pytest.raises(ValueError, match="Android canvas"):
        collage_adapter._validated_template(template)
    template = _android_template()
    template["required_roles"] = ["chat"]
    with pytest.raises(ValueError, match="required_roles"):
        collage_adapter._validated_template(template)
```

- [ ] **Step 2: Run tests to verify the metadata checks fail**

Run: `pytest -q tests/test_android_template_metadata.py`

Expected: failures because Android metadata is currently accepted/ignored.

- [ ] **Step 3: Implement validation and add the first Android family template**

Extend `_validated_template` with platform-specific validation: Android requires the exact canvas, `tiles == 5`, non-empty `page_roles`, every `required_roles` member in `page_roles`, valid `layout_profiles` mapping to the fixed profile names, and a dict `people_policy`. Keep existing non-Android validation unchanged. Add `android-social-5.json` with one minimal valid collage DAG that consumes five screenshot slots, uses the existing `resolve_layout`, `place_phone`, `gen_title`, and `slice_tiles` handlers, and stores profile metadata without app-specific copy. Extend `list_templates()` entries with `platform` and `canvas` only when present so existing catalog assertions remain unchanged for iOS templates.

- [ ] **Step 4: Run focused and regression tests**

Run: `pytest -q tests/test_android_template_metadata.py tests/test_collage_adapter.py`

Expected: all focused metadata tests pass and existing adapter tests remain green.

- [ ] **Step 5: Commit the Android schema and catalog entry**

```bash
git add core/collage_adapter.py demo/collage_poster/templates/android-social-5.json tests/test_android_template_metadata.py
git commit -m "feat: add Android collage template metadata"
```

### Task 3: Android Canvas Injection and Page-Plan Persistence

**Files:**
- Modify: `core/collage_adapter.py: build_project_input, run_template_variant, build_error_manifest`
- Modify: `core/generation_contracts.py: TemplateRunManifest`
- Test: `tests/test_android_collage_adapter.py`

**Interfaces:**
- Consumes: validated Android template metadata and `AndroidPagePlan`.
- Produces: Android `ProjectInput.canvas`, effective template snapshot with `runtime_page_plan`, and manifest fields `platform`, `canvas`, `page_plan`, `people_policy`.

- [ ] **Step 1: Write failing adapter tests**

```python
def test_android_project_input_uses_template_canvas_without_changing_global_config(tmp_path):
    product = _five_page_product(tmp_path)
    shared = collage_adapter.build_project_input(product, _android_template(), (1, 2, 3, 4, 5))
    assert (shared.canvas.w, shared.canvas.h, shared.canvas.tiles) == (1242, 2208, 5)
    assert (config.CANVAS_WIDTH, config.CANVAS_HEIGHT) != (1242, 2208)


def test_android_variant_archives_page_plan_and_template_snapshot(tmp_path, monkeypatch):
    manifest = collage_adapter.run_template_variant(
        _five_page_product(tmp_path), _android_template(), (1, 2, 3, 4, 5),
        "20260827-120000", 1, {"seed": 9},
    )
    assert manifest.template_metadata["platform"] == "android"
    assert len(manifest.template_metadata["page_plan"]["pages"]) == 5
```

- [ ] **Step 2: Run the focused tests and verify they fail**

Run: `pytest -q tests/test_android_collage_adapter.py`

Expected: failure because `build_project_input` still reads global canvas values and manifests do not contain page plans.

- [ ] **Step 3: Implement template canvas and plan injection**

Add a `_template_canvas(template)` helper returning `Canvas(template.canvas.w, template.canvas.h, template.tiles)` for Android and the existing global canvas for other templates. Require Android `template_need == 5`. Before engine execution, derive candidates from selected page metadata (`role`/`confidence` when supplied, otherwise `showcase`), call `plan_android_pages`, and deep-copy the template with `runtime_page_plan` plus per-page `source_page`/`role`/`layout_profile` params injected into matching screenshot steps. Persist the plan in `template_metadata` for success and error manifests. Include `platform`, `canvas`, `page_plan`, and `people_policy` in the manifest while preserving all existing fields and replay behavior.

- [ ] **Step 4: Run focused, adapter, and contract tests**

Run: `pytest -q tests/test_android_collage_adapter.py tests/test_collage_adapter.py tests/test_generation_contracts.py`

Expected: all pass; standard templates still use configured canvas dimensions.

- [ ] **Step 5: Commit adapter integration**

```bash
git add core/collage_adapter.py core/generation_contracts.py tests/test_android_collage_adapter.py
git commit -m "feat: persist Android page plans in collage runs"
```

### Task 4: Layout Profile Safety and Content Contracts

**Files:**
- Create: `core/android_layout_profiles.py`
- Create: `core/android_content.py`
- Test: `tests/test_android_layout_profiles.py`
- Test: `tests/test_android_content.py`

**Interfaces:**
- Consumes: Android planner role/profile names.
- Produces: validated profile geometry parameters and deterministic title/chat payload normalization for future handlers.

- [ ] **Step 1: Write failing safety/content tests**

```python
def test_profile_geometry_stays_inside_declared_safety_ranges():
    for profile in android_layout_profiles.all_profiles():
        geometry = android_layout_profiles.profile_params(profile)
        assert 0 <= geometry["title_center"][0] <= 1
        assert -0.15 <= geometry["phone_top_frac"] <= 1
        assert 0.45 <= geometry["phone_height_frac"] <= 0.95


def test_normalize_chat_copy_keeps_three_to_four_messages_and_safe_sides():
    result = normalize_chat_copy({"messages": [{"side": "left", "text": "Hello"}]})
    assert len(result["messages"]) == 3
    assert {item["side"] for item in result["messages"]} <= {"left", "right"}
```

- [ ] **Step 2: Run tests and verify missing modules fail**

Run: `pytest -q tests/test_android_layout_profiles.py tests/test_android_content.py`

Expected: collection failure because the new modules do not exist.

- [ ] **Step 3: Implement fixed profile registry and content normalization**

Define four profiles (`clean_showcase`, `tilted_overflow`, `chat_focus`, `large_call`) as immutable dicts containing `phone_top_frac`, `phone_height_frac`, `phone_h_shift`, `tilt_angles`, `phone_overflow`, `title_center`, `title_position`, and safety zones. Expose `profile_params(name)` and `all_profiles()`, rejecting unknown names. Implement `normalize_title_candidates()` with 2–4 English-word fallback titles and `normalize_chat_copy()` with deterministic three-message fallback, two-sided validation, bounded text length, and optional `has_image` booleans. No rendering or AI calls belong in these modules.

- [ ] **Step 4: Run focused tests**

Run: `pytest -q tests/test_android_layout_profiles.py tests/test_android_content.py`

Expected: all tests pass.

- [ ] **Step 5: Commit profile and content contracts**

```bash
git add core/android_layout_profiles.py core/android_content.py tests/test_android_layout_profiles.py tests/test_android_content.py
git commit -m "feat: add Android layout and content contracts"
```

### Task 5: Full Verification and Documentation

**Files:**
- Modify: `demo/collage_poster/README.md`
- Test: existing collage and API suites

- [ ] **Step 1: Document the Android toolflow contract**

Add a concise section describing `android-social-5`, automatic role assignment, the five screenshot input requirement, exact output canvas, deterministic `seed`, and manifest replay fields.

- [ ] **Step 2: Run the full relevant test suite**

Run: `pytest -q tests/test_android_page_planner.py tests/test_android_template_metadata.py tests/test_android_collage_adapter.py tests/test_android_layout_profiles.py tests/test_android_content.py tests/test_collage_adapter.py tests/test_collage_generation_api.py tests/test_collage_retry_api.py tests/test_collage_result_store.py tests/test_generation_contracts.py`

Expected: all tests pass with no standard/iOS regression.

- [ ] **Step 3: Validate every production template and output contract**

Run: `python -m compileall core demo/collage_poster` and `pytest -q tests/test_collage_integration_regression.py`.

Expected: compile succeeds and integration regression tests pass.

- [ ] **Step 4: Commit documentation and final verification**

```bash
git add demo/collage_poster/README.md
git commit -m "docs: describe Android automatic collage planning"
```
