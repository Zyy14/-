# Task 5 Report: Repository Layer — Scenario, Progress, Match Phrase

## Status

**Completed**

## Summary

Added three repository classes for the scenario-based LLM email template system: `ScenarioRepository` (CRUD for scenarios and stages), `AccountProgressRepository` (upsert-based stage advancement), and `MatchPhraseRepository` (enabled template listing and active phrase lookup). Extended `ForwardCheckRepository.update_item` to allow scenario/LLM fields on check items.

## Changes

| File | Change |
|------|--------|
| `src/android_dashboard/forward_repository.py` | Import domain models; add `ScenarioRepository`, `AccountProgressRepository`, `MatchPhraseRepository`; extend `ForwardCheckRepository.update_item` allowed fields |
| `tests/dashboard/test_forward_repository.py` | Add `db` fixture alias; add 5 tests for scenario, progress, and match phrase repositories |

## Repository Interfaces

### ScenarioRepository

- `list(enabled_only=False)` — ordered by `sort_order, slug`
- `get(slug)` — includes stages
- `create(slug, name, category, description, sort_order)`
- `update(slug, **fields)` — name, category, description, enabled, sort_order
- `delete(slug)` — cascades stages and account progress
- `set_enabled(slug, enabled)`
- `create_stage(...)`, `update_stage(...)`, `delete_stage(...)`
- `_load_scenario(row, stage_rows)` — static row mapper

### AccountProgressRepository

- `get(email, scenario_slug)` / `get_current(email)`
- `advance(email, scenario_slug, current_stage, max_stage)` — INSERT or UPDATE; marks completed when `current_stage >= max_stage`
- `reset(email, scenario_slug)` — sets stage 1, completed 0

### MatchPhraseRepository

- `list(category=None)` — enabled templates only, optional category filter
- `active_phrases(run_id=None)` — match phrases from waiting/pending check items

### ForwardCheckRepository.update_item

New allowed fields: `scenario_slug`, `scenario_stage`, `match_phrase`, `llm_provider`, `llm_model`, `generation_prompt`

## Commits

- `d9ea719` — `feat(forward): add ScenarioRepository, AccountProgressRepository, MatchPhraseRepository`

## Test Results

### Scenario/progress/match phrase tests

```
pytest tests/dashboard/test_forward_repository.py -v -k "scenario or progress or match_phrase"
```

```
5 passed, 10 deselected in 0.13s
```

- `test_scenario_repository_list_returns_seed_data` — PASSED
- `test_scenario_repository_get_with_stages` — PASSED
- `test_scenario_repository_create_and_delete` — PASSED
- `test_account_progress_advance_and_complete` — PASSED
- `test_match_phrase_repository_list_by_category` — PASSED

### Full file (no regression)

```
pytest tests/dashboard/test_forward_repository.py -v
```

```
15 passed in 0.34s
```

## Notes

- Seed data from migration `0011_scenario_templates.sql` provides 6 scenarios and 7 match phrase templates used by list tests.
- `AccountProgressRepository.advance` increments stage on send; when the current stage equals `max_stage`, `completed` is set and stage is not incremented further.
- `MatchPhraseRepository.active_phrases` ignores `run_id` for now (global waiting/pending items); parameter reserved for future scoping.
