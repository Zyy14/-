# Task 9–10 Report: Scenario Management Routes and UI

## Summary

Added scenario management routes, list/edit HTML pages, task-dialog scenario mode selection, and subnav link update. Scenarios are grouped by category with stats; edit page supports stage CRUD and LLM preview.

## Task 9: Routes (`system.py`)

### New helpers

- `_scenario_options(request)` — enabled scenarios with stage lists for task dialog
- `_scenario_engine(request)` — builds `ScenarioEngine` when LLM is configured

### Routes added

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/forwarding/scenarios` | List scenarios grouped by category + stats |
| GET | `/forwarding/scenarios/{slug}/edit` | Edit scenario + stages |
| POST | `/forwarding/scenarios/create` | Create scenario → redirect to edit |
| POST | `/forwarding/scenarios/{slug}/update` | Update metadata |
| POST | `/forwarding/scenarios/{slug}/toggle` | Enable/disable |
| POST | `/forwarding/scenarios/{slug}/delete` | Delete scenario |
| POST | `/forwarding/scenarios/{slug}/stages/create` | Add stage |
| POST | `/forwarding/scenarios/{slug}/stages/{stage_id}/update` | Update stage |
| POST | `/forwarding/scenarios/{slug}/stages/{stage_id}/delete` | Delete stage |
| POST | `/forwarding/scenarios/{slug}/preview` | JSON preview via LLM |

Routes are registered **before** the `/forwarding/{section}` catch-all to avoid shadowing.

### Supporting change

- `ScenarioStage` now includes `id` (from DB) so stage update/delete forms can reference `stage_id`.

## Task 10: UI Templates

### `forwarding_scenarios.html`

- Header「场景管理」+ 新建场景 dialog
- Scenarios grouped by category (交友, 生活, …)
- Each row: slug, name, stage count, enabled status, edit/toggle/delete
- Stats table + filter bar (mirrors `forwarding_templates.html`)

### `forwarding_scenario_edit.html`

- Metadata form (name, category, description, sort_order)
- Inline stage editing (system_prompt / user_prompt textareas)
- Add-stage form
- Preview button → `fetch()` POST to preview API → modal with subject/body/match_phrase

### `_forwarding_task_dialog.html`

Replaced template mode with:

- ○ 自动进阶 (`auto`)
- ○ 指定场景 (`scenario_fixed`) + scenario dropdown
- ○ 指定场景+阶段 (`scenario_stage_fixed`) + scenario + stage dropdowns

### Navigation

Updated `_forwarding_subnav.html`:「邮件模板」→「场景管理」→ `/forwarding/scenarios`.

(`_nav.html` has no forwarding sub-link; subnav is the correct location.)

### Route context

`forwarding_tasks` and `forwarding_schedules` now pass `scenario_options` instead of `template_options`.

## Tests

```text
pytest tests/dashboard/test_web.py -v -k scenario
# test_forwarding_scenarios_page_loads PASSED
```

Full suite: 258 passed. 8 failures/errors in `test_scenario_engine.py`, `test_forward_repository.py`, and `test_forward_service.py` due to migration `0011` seed stages conflicting with tests that call `create_stage("老朋友", 1, …)` — pre-existing, not introduced by this task.

## Files changed

| File | Change |
|------|--------|
| `src/android_dashboard/routes/system.py` | Scenario routes + helpers |
| `src/android_dashboard/forwarding.py` | `ScenarioStage.id` |
| `src/android_dashboard/forward_repository.py` | Load stage `id` |
| `src/android_dashboard/templates/forwarding_scenarios.html` | **New** |
| `src/android_dashboard/templates/forwarding_scenario_edit.html` | **New** |
| `src/android_dashboard/templates/_forwarding_task_dialog.html` | Scenario mode UI |
| `src/android_dashboard/templates/_forwarding_subnav.html` | Nav link |
| `tests/dashboard/test_web.py` | `test_forwarding_scenarios_page_loads` |
