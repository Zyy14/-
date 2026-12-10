# Task 6 Report: ScenarioEngine — Selection + LLM Email Generation

## Status

**Completed**

## Summary

Added `ScenarioEngine` to bridge scenario/stage data, account progress, match phrases, and the LLM provider into a single email generation pipeline. The engine auto-selects scenario and stage for an account, generates a unique match phrase, calls the LLM with appended English output-format instructions, and parses the result into subject/body.

## Changes

| File | Change |
|------|--------|
| `src/android_dashboard/scenario_engine.py` | New module: `GeneratedEmail` dataclass, `ScenarioEngine` with selection, generation, and progression |
| `tests/dashboard/test_scenario_engine.py` | 5 tests covering auto-selection, stage advancement, scenario switching, and email generation |

## Interfaces

### GeneratedEmail

Fields: `scenario_slug`, `stage`, `match_phrase`, `subject`, `body`, `llm_provider`, `llm_model`, `prompt_used`

### ScenarioEngine

- `select_scenario_stage(email, scenario_slug=None, stage=None) -> tuple[Scenario, ScenarioStage]`
  - Fixed slug+stage: direct lookup
  - Fixed slug only: uses progress or stage 1
  - Auto: `_auto_select` — new scenario → in-progress scenario → reset oldest completed
- `generate_email(email, scenario_slug=None, stage=None) -> GeneratedEmail`
  - Selects stage, generates match phrase, appends English instruction block, calls LLM, parses output
- `advance_after_send(email, scenario_slug, stage)` — delegates to `AccountProgressRepository.advance`

## Implementation Notes

- `_auto_select` loads full scenarios via `get(slug)` because `ScenarioRepository.list()` returns rows without stages attached.
- Test `db` fixture uses `tmp_path` file database instead of `:memory:` — in-memory DB fails during `apply_migrations` legacy snapshot import.

## Commits

- `50a901b` — `feat(forward): add ScenarioEngine for scenario selection and LLM email generation`

## Test Results

```
pytest tests/dashboard/test_scenario_engine.py -v
```

```
5 passed in 0.16s
```

- `test_select_first_scenario_for_new_account` — PASSED
- `test_select_advances_to_next_stage` — PASSED
- `test_select_switches_scenario_after_completion` — PASSED
- `test_generate_email_returns_complete_result` — PASSED
- `test_generate_email_with_fixed_scenario` — PASSED

## Next Task

Task 7: Integrate `match_phrase` matching into `ForwardTaskService.poll_once`.
