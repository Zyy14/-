# User Feedback Contract

`demo/collage_poster/references/<id>/00-user-feedback.json` is the cross-stage and cross-session
source of truth for explicit user feedback. Conversation history is not durable state.

Use this shape:

```json
{
  "schema_version": 1,
  "template_id": "<id>",
  "items": [
    {
      "id": "feedback-stable-slug",
      "status": "active",
      "source": "stage-5-user-reply",
      "feedback": "The user's exact requirement, without reinterpretation",
      "target": {"step_id": "optional", "fields": ["optional.path"]},
      "acceptance_test": "A visible or deterministic condition proving the requirement",
      "created_at": "ISO-8601 timestamp",
      "updated_at": "ISO-8601 timestamp",
      "verification": null
    }
  ]
}
```

Allowed statuses are `active`, `resolved`, `superseded`, and `rejected`. Preserve the user's wording
in `feedback`; put implementation interpretation in `target` and `acceptance_test`. A later conclusion
on the same issue supersedes the old item instead of deleting it.

At the start of every stage, load all active items. They override historical briefs, specs, plans, QA
reports, and model inference. `--auto` skips confirmation pauses but never skips active feedback.

Every proposed change and QA finding must cite a feedback id. Mark an item `resolved` only after a new
output or deterministic check satisfies its `acceptance_test`; store the run path, report path, and a
short evidence summary in `verification`. A quality score alone cannot resolve an explicit user
requirement. Keep unmet items active and list them in the stage handoff.
