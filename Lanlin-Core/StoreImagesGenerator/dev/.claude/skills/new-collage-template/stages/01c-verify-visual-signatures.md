# Stage 1c: Independent visual verification

Independently read the same original references, active `00-user-decisions.json`, active
`00-user-feedback.json` under `../references/user-feedback-contract.md`, and evidence directory. Do not open the draft
signature, `01-spec.md`, layout manifest, handlers, templates, or plans until your independent
reading has been saved as `01-visual-signatures.review.json`.

Use the same contract in `../references/visual-signatures.md` and validate the result. Then compare:

```bash
.venv/bin/python .claude/skills/new-collage-template/scripts/compare_visual_signatures.py \
  demo/collage_poster/references/<id>/01-visual-signatures.draft.json \
  demo/collage_poster/references/<id>/01-visual-signatures.review.json \
  --output demo/collage_poster/references/<id>/01-visual-signatures-diff.json
```

The comparison is a routing aid, not an oracle. Re-open only the evidence crops named by conflicts.
Resolve each conflict in a short `01-visual-signatures-resolution.md` entry with: field, draft claim,
review claim, visible evidence, accepted claim, and confidence.

Blocking conflicts are element count/type, dominant group identity, left/right/above/below order,
overlap/z-order, bleed/wrap edge, rotation direction, background continuity, or any confidence below
0.8. Do not proceed while one remains.

For title elements, independently verify `title_visual`. Treat a materially different font category,
emphasis hierarchy, fill/stroke/shadow relationship, backplate, or color relationship as a blocking
conflict. Geometry agreement alone is not enough to accept a title signature.

`00-user-decisions.json` overrides both readers on topology/intent fields. Preserve the visible
fragment observation, set logical object identity/count from the active decision, and cite
`identity_basis:"user_decision"`.

Write the reconciled result as `01-visual-signatures.json` and validate it. This accepted file is the
only visual truth consumed by handler mapping and later quality gates.
