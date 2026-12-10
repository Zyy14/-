# Tasks 1–3 Implementation Report

## Status

**DONE**

## Commits

| Task | Hash | Message |
|------|------|---------|
| 1 | `2d6cccb` | feat(forward): add scenario tables and match phrase seeds (migration 0011) |
| 2 | `5955e56` | feat(forward): add Scenario, MatchPhrase domain models and match phrase generation |
| 3 | `4b3a0f0` | feat(forward): add LLM provider abstraction with DeepSeek/OpenAI/Anthropic |

## Test Results

| Command | Result |
|---------|--------|
| `pytest tests/dashboard/test_db.py -v -k scenario` | **1 passed**, 0 failed |
| `pytest tests/dashboard/test_forwarding.py -v -k "match_phrase or parse_llm"` | **5 passed**, 0 failed |
| `pytest tests/dashboard/test_llm_provider.py -v` | **7 passed**, 0 failed |
| `pytest tests/dashboard/test_forwarding.py -v` (full file) | **15 passed**, 0 failed |

## Deliverables

### Task 1 — Database Migration

- Created `src/android_dashboard/migrations/0011_scenario_templates.sql` with 4 new tables, 6 new columns on `forward_check_items`, 6 scenario seeds, and 7 English match phrase templates.
- Added `test_scenario_tables_exist_after_migration` in `tests/dashboard/test_db.py`.
- Updated `test_migrations_are_idempotent` and `test_legacy_database_is_upgraded_without_losing_latest_snapshot` to expect `0011_scenario_templates.sql` in the applied migration list.

### Task 2 — Domain Models

- Appended to `src/android_dashboard/forwarding.py` (no existing code modified):
  - `ScenarioStage`, `Scenario`, `AccountProgress`, `MatchPhraseTemplate` dataclasses
  - `generate_match_phrase()` and `parse_llm_output()` with bilingual `Subject:/Body:` and `主题:/正文:` regex support
  - `_LLM_OUTPUT_RE` with `re.DOTALL`; `parse_llm_output` sets `token=match_phrase` and `X-Forward-Check-Hash` header
- Added 5 tests in `tests/dashboard/test_forwarding.py`.

### Task 3 — LLM Provider

- Created `src/android_dashboard/llm_provider.py` with `LLMProvider` Protocol, `FakeLLMProvider`, `DeepSeekProvider`, `OpenAIProvider`, `AnthropicProvider`, and `create_llm_provider()` factory.
- Created `tests/dashboard/test_llm_provider.py` with 7 tests (FakeLLMProvider + factory).

## Concerns / Deviations

1. **Fixture name**: Plan used `db` fixture; project convention uses `database` from `tests/dashboard/conftest.py`. Test uses `database` to match existing dashboard tests.
2. **Class order**: `ScenarioStage` is defined before `Scenario` (required for frozen dataclass forward reference); plan snippet had them reversed.
3. **Migration list assertions**: Also updated existing idempotency tests to include `0011_scenario_templates.sql` — necessary to prevent regression, slightly beyond the plan's explicit test addition.
4. **`httpx` dependency**: LLM providers import `httpx`, which is currently only listed under `[project.optional-dependencies].dev`. Production runtime will need `httpx` added to main dependencies before real API calls (Task 4+ / deployment concern).
5. **Branch context**: Commit `64067ce` (Task 4 LLM config) already exists on this branch from prior work; Tasks 1–3 were implemented independently and do not depend on it.
