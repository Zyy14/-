# Task 7–8 Report: ForwardTaskService Scenario Integration

**Date:** 2026-09-10  
**Status:** Complete

## Summary

Tasks 7 and 8 integrate the scenario-based LLM email system into `ForwardTaskService`: inbound matching by `match_phrase` (Task 7) and outbound sending via `ScenarioEngine` when `template_mode="auto"` (Task 8).

## Task 7: match_phrase matching in poll_once

### Changes

**File:** `src/android_dashboard/forward_service.py`

- Added `_match_by_phrase()` that queries waiting items with a non-null `match_phrase` and matches forwarded mail by:
  1. `X-Forward-Check-Hash` header (MD5 of phrase, first 12 hex chars)
  2. Exact substring in subject + body
  3. Case-insensitive substring (handles forwarded mail that lowercases text)
  4. Whitespace-normalized substring (exact and case-insensitive)
- Updated `poll_once()` to try `_match_by_phrase()` **before** legacy token matching; on match, updates item status, records the message, and increments the matched count.

### Test

**File:** `tests/dashboard/test_forward_service.py`

- `test_poll_once_matches_by_match_phrase` — verifies a forwarded email body containing the stored phrase is matched and classified as success or delayed.

### Test adjustment

The plan's fixed `sent_at` (`2026-09-10T10:00:00+00:00`) exceeded the 35-minute observation window at test runtime, causing `timeout` classification. The test uses a recent `sent_at` (2 minutes ago) so classification stays within the success/delayed window.

### Commit

```
63b2e51 feat(forward): integrate match_phrase matching into poll_once
```

## Task 8: Send pipeline integration with ScenarioEngine

### Changes

**File:** `src/android_dashboard/forward_service.py`

- Added optional `scenario_engine` parameter to `ForwardTaskService.__init__`.
- In `run()`, when `scenario_engine` is set and `template_mode == "auto"`:
  - Skips legacy template selection
  - Calls `scenario_engine.generate_email()` for each item
  - Persists scenario metadata (`scenario_slug`, `scenario_stage`, `match_phrase`, LLM fields, message snapshot)
  - Sends email with `X-Forward-Check-Hash` header when a match phrase exists
  - Calls `advance_after_send()` after successful send
- Non-auto modes fall through to existing template rotation/random logic unchanged.

### Test

**File:** `tests/dashboard/test_forward_service.py`

- `test_run_uses_scenario_engine_when_available` — creates a run with `template_mode="auto"`, wires `ScenarioEngine` + `FakeLLMProvider`, runs the service, and asserts the item is sent with scenario fields populated.

### Commit

```
a2ea658 feat(forward): integrate ScenarioEngine into ForwardTaskService send pipeline
```

## Verification

```bash
pytest tests/dashboard/test_forward_service.py -v -k match_phrase   # PASS
pytest tests/dashboard/test_forward_service.py -v                   # 17 passed
pytest tests/ -v --tb=short                                         # 252 passed
```

## Notes for downstream tasks

- Task 9 (app startup) should inject `ScenarioEngine` via the new `scenario_engine=` constructor parameter.
- Case-insensitive phrase matching was added beyond the plan snippet because forwarded mail commonly alters casing; the plan's test body uses lowercase while the stored phrase uses title case.
- Auto-mode items that hit sender rate limits before send are queued with `template=None`; the retry loop still uses legacy template rendering. A follow-up could route retries through the scenario engine for auto-mode runs.
