# Visual Signatures Contract

`01-visual-signatures.json` records what must survive theme replacement. It is written before
any handler is selected. Do not mention handler names in this artifact.

## Top-level shape

```json
{
  "schema_version": 2,
  "template_id": "example",
  "reference_images": ["/absolute/reference.png"],
  "background": {
    "fixed_structure": {
      "continuity": "continuous_span",
      "safe_zones": [{"scene_id":"tile-0","bbox_norm":[0.05,0.04,0.90,0.14]}],
      "density_map": "quiet center; sparse edge decoration",
      "contrast_role": "support subjects; never dominate"
    },
    "creative_direction": ["bright polished color field", "theme-derived tiny motifs"],
    "forbidden": ["readable text", "phones", "people", "large scenic objects"],
    "evidence": [{"asset":"evidence/overview.png","observation":"shared visual field"}],
    "confidence": {"score": 0.9, "uncertain": []}
  },
  "scenes": [{
    "id": "tile-0",
    "evidence_asset": "evidence/tile-0.png",
    "groups": [{
      "id": "primary-composition",
      "priority": "P0",
      "elements": [{
        "id": "phone",
        "type": "phone",
        "count": 1,
        "visible_fragment_count": 1,
        "identity_basis": "direct_visual_evidence",
        "bbox_norm": [0.34,0.18,0.80,0.82],
        "rotation_deg_visual": 0,
        "z_order": 2,
        "overflow_edges": ["right", "bottom"]
      }, {
        "id": "cards",
        "type": "card_group",
        "count": 3,
        "bbox_norm": [0.04,0.28,0.28,0.56],
        "rotation_deg_visual": 0,
        "z_order": 3,
        "overflow_edges": []
      }],
      "relations": [{"type":"left_of","source":"cards","target":"phone"}],
      "fixed_structure": ["three supporting cards form one even vertical rhythm"],
      "creative_direction": ["cards reinterpret the current App's evidence or moments"],
      "forbidden": ["cards covering the phone's important UI"],
      "evidence": [{"asset":"evidence/tile-0.png","observation":"phone dominates right side"}],
      "confidence": {"score":0.92,"uncertain":[]}
    }]
  }]
}
```

New signatures use `schema_version:2`. The validator still accepts legacy v1 files so existing
in-flight templates do not need migration; v2 makes `title_visual` mandatory for every title.

## Reading rules

- `bbox_norm` is `[x,y,w,h]` relative to one scene and may extend outside `0..1` to express bleed.
- Use visual rotation: positive means the visible top edge points right (clockwise). API sign
  conversion happens later.
- `type` describes the visible object, not an implementation: `phone`, `person`, `card_group`,
  `card`, `title`, `badge`, `photo`, `decoration`, `panel`, or `other`.
- Every `type:"title"` element must also record `title_visual`: `case_and_width` (condensed/wide,
  upper/mixed), `weight`, `serif`, `shape` (upright/italic/rounded/editorial/hand-drawn),
  `hierarchy` (uniform or emphasized word count), `line_count`, `alignment`, `fill`, `stroke`,
  `shadow_or_glow`, `backplate_or_decor`, and `color_relationship`. Describe visible evidence, not a
  preset id. Record `unknown` when pixels cannot prove a detail; never silently substitute a default.
- `relations.type` should use `left_of`, `right_of`, `above`, `below`, `overlaps`, `contains`,
  `in_front_of`, `behind`, `aligned`, `repeated`, `bleeds`, or `wraps` where possible.
- Put only geometry, count, hierarchy, clipping, rhythm, and spatial relationships in
  `fixed_structure`.
- Put theme-dependent scene, subject, surface, material, colors, symbols, and card contents in
  `creative_direction`.
- `forbidden` records visually plausible but structurally wrong interpretations.
- Keep object identity separate from visible fragments. `count` is the number of real logical
  objects represented by that element/group; `visible_fragment_count` is the total disconnected
  pieces visible after repetition, clipping, or wrapping. For example a three-card group normally
  has `count:3, visible_fragment_count:3`; one wrapped phone has `count:1,
  visible_fragment_count:2`. `identity_basis` must be `direct_visual_evidence`,
  `cross_scene_continuity`, `user_decision`, or `uncertain`. Two disconnected UI pieces do not prove
  two phones/panels.
- User decisions may settle topology or intent that pixels cannot prove. Record them as
  `identity_basis:"user_decision"`; never overwrite them with an image-only guess.
- Every P0/P1 group and the background require direct evidence and a confidence score.
- Title evidence is first-class: inspect an enlarged crop for each distinct title treatment. A title
  signature is incomplete if it records only bbox/rotation while omitting typography, effects,
  hierarchy, and color relationship.
- A confidence below `0.8`, or uncertainty about count, identity, overlap, bleed, wrap, or
  direction, is a blocking conflict to re-read before implementation mapping.
- The validator intentionally rejects the accepted final file while any group is below `0.8` or
  has unresolved uncertainty. Draft/review files may temporarily fail this gate during reconciliation.

## Capability routing after signatures are accepted

Only the later mapping stage may inspect handlers. Route each fixed requirement as follows:

- Existing handler expresses every invariant: compose it normally.
- Existing model is correct but lacks a parameter: extend that layout/handler generically.
- The object model is different and reusable: add a new general handler.
- The behavior is unique to one reference and deterministic: use a template-local PIL asset/script.
- Visual content is creative but position is fixed: AI creates the layer; PIL places it.
- AI must control internal composition: provide a guide/reference crop and a quality gate.

Never delete or reinterpret an accepted invariant merely because current handlers cannot express it.
