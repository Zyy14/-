# Task 11–12 Report: Stage Seed Data & App Startup Integration

**Date:** 2026-09-10  
**Status:** Complete

## Summary

Task 11 adds 18 English-prompt stage rows (3 per scenario) to migration `0011_scenario_templates.sql`. Task 12 wires `ScenarioEngine` into app startup, promotes `httpx` to a runtime dependency, and documents LLM configuration in `docs/commands.md`.

## Task 11: Initial Scenario Stage Prompts

### Changes

**File:** `src/android_dashboard/migrations/0011_scenario_templates.sql`

- Appended six `INSERT OR IGNORE INTO forward_scenario_stages` blocks after the existing match-phrase seed data.
- Covers all six scenarios: 老朋友, 网友, 同事, 同学, 旅行分享, 兴趣交流 — 3 stages each (18 total).
- All `system_prompt` / `user_prompt` values instruct the LLM to write emails in English; `stage_name` remains Chinese for UI display.

### Test adjustments

Seed stages conflicted with tests that manually created duplicate rows. Updated to rely on migration seed data:

| File | Change |
| --- | --- |
| `tests/dashboard/test_db.py` | Assert `forward_scenario_stages` count == 18 |
| `tests/dashboard/test_scenario_engine.py` | Remove manual `create_stage` calls; advance through 3 stages before scenario switch |
| `tests/dashboard/test_forward_repository.py` | Use seed stages for get/advance tests |
| `tests/dashboard/test_forward_service.py` | Remove manual `create_stage` in scenario-engine send test |

### Verification

```
Scenarios: 6, Stages: 18, Phrases: 7
```

Note: `:memory:` SQLite databases fail at `_import_latest_legacy_snapshot` because post-migration state differs from file-backed DBs; tests and verification use file-backed temp databases (same as `conftest.py`).

### Commit

```
ddfb7e1 feat(forward): add initial scenario stage prompts as seed data
```

## Task 12: App Startup Integration + Docs

### Changes

**File:** `src/android_dashboard/app.py`

- After `ForwardTaskService` creation and before `recover_stale_runs()` / listener start:
  - Calls `settings.create_llm_provider()`
  - Builds `ScenarioEngine` when LLM is configured
  - Assigns `forward_service.scenario_engine`
  - Stores `app.state.scenario_engine` for route access

**File:** `pyproject.toml`

- Added `httpx>=0.27,<1` to main `[project] dependencies` (required for LLM API calls at runtime).

**File:** `docs/commands.md`

- Added “转发检测与 LLM 配置（场景化邮件生成）” subsection under `android-account-dashboard` documenting `LLM_PROVIDER`, `LLM_API_KEY`, `LLM_MODEL`, and `LLM_BASE_URL`.

### Verification

```
pytest tests/ -v --tb=short
============================= 266 passed in 14.83s =============================
```

### Commit

```
14baf3a feat(forward): integrate ScenarioEngine into app startup and update docs
```

## Notes

- When `LLM_API_KEY` is unset, `scenario_engine` remains `None` and forwarding falls back to template-based sending.
- Route preview endpoint (`/forwarding/scenarios/{slug}/preview`) still builds a per-request engine via `_scenario_engine(request)`; startup wiring primarily enables `ForwardTaskService` auto-mode sends.
