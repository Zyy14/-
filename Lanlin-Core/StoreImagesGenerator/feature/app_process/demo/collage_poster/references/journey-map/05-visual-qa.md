---
template_id: journey-map
reference: /Users/hql/Downloads/图片/新模板/模板9/20260810-145237.jpeg
run: demo/collage_poster/outputs/journey-map_20260816-224927_s1
verdict: ITERATE
feedback_ids:
  - feedback-autonomous-reference-template
---

# Visual QA: first real generation

## Outcome

The five-tile structure is viable, but this run is not ready for user inspection. It preserves the wide rhythm, large screenshot hierarchy, tile-0 portrait medallions, tile-1 tilted photo collage, separators, and numbered markers. The active feedback remains unresolved because three P1 requirements fail visibly.

## P1 findings

1. The background is a cream, beige, and pale amber field across all five tiles. `theme.json` explicitly derived `soft warm sand cream`, `pale amber`, `matte beige`, and `warm cream`; this conflicts with the accepted signature's bright chromatic atmosphere and with the template's intended neutral-dominance rejection. Target: `theme.params.derive.journey_background`, `bg_prompt.params.prompt_hint`, and `bg_tile.params.quality_gate`.
2. All runtime titles render as black geometric sans-serif. The accepted signature requires primarily white editorial display lettering with a subtle shadow and high contrast against the chromatic field. `theme.json` returned `title_text_color: #111827`, which was consumed by all four `gen_title` steps. Target: lock all four title slots to a deterministic white treatment. The currently enabled PIL registry has no clean editorial serif preset, so font category remains a capability-limited approximation and must be evaluated separately after the color/background correction.
3. `hero_world_layer` scored 60 against a threshold of 78. Its raw and cutout debug images show a flat brushed-metal progress dial with icons around a planar ring. The required relationship is a three-dimensional spherical micro-world with a route crossing and wrapping around its curved surface. Target: `theme.params.derive.world_metaphor`, `hero_world_prompt.params.content`, and the step quality gate.

## Screenshot replacement evidence

`snapshot.json` records four distinct picked model paths, but the run did not export `screen0` through `screen3`, so direct replacement/fallback inspection is unavailable. The next run must add these four steps to `debug_outputs`; any fallback must be reported explicitly.

## Translation compromise

The reference has five visible text regions, while runtime projects provide four distinct slogans. Tile 0's two title regions are represented by one three-line title slot. This avoids duplicate `slogan_index`, hardcoded title text, and an unsupported fifth runtime index.

## Next iteration hypothesis

For `feedback-autonomous-reference-template`, strengthening the chromatic field requirement and neutral hard fail should correct the one-note background; forcing deterministic white title color should restore contrast; and explicitly banning flat dials while requiring curved spherical volume should raise `hero_world_layer` above its gate. The next run will also export all four replacement results.

---

# Second real generation: 20260816-231736

## Outcome

Verdict: `ITERATE` for one remaining P1 typography mismatch. The background and world hypotheses are accepted.

- `bg_tile` passed at 85. The final field is visibly chromatic blue/orange across all tiles, with pale blue title bands and clear separators; neutral dominance is gone.
- `hero_world_layer` passed at 95. Raw and final debug show one complete spherical blue-and-gold world, a luminous route wrapping its curved surface, and one movement cue at lower-right.
- `hero_portrait_cards` passed at 95, `collage_cards` at 90, and `metric_badge` at 82.
- Final P0 geometry passes: five `1290x2796` tiles, no incoherent title/UI overlap, large screenshots remain readable, tile-1 cards preserve the clockwise top-right tilt, and the top/bottom title rhythm matches the accepted layout.

## Remaining P1

All four titles are now white and readable, but `editorial_clean` uses `MontserratAlternates-Bold`, so the visible category remains geometric sans-serif. The accepted signature for tiles 2–5 is an upright editorial serif. The next and final automatic iteration changes only `text_style_id` to a deterministic clean serif preset with the same size and spacing, retaining `fixed_white` and unique runtime slogan indices.

## Screenshot replacement evidence

- `screen0`: `status=replaced`, bbox `[48,433,1242,1918]`, generated photo `1123x1400`.
- `screen1`, `screen2`, `screen3`: `status=no_qualifying_photo`; these screenshots contain no qualifying photo region, so the handler safely retained the original pixels.
- `snapshot.json` records four distinct selected local model paths. Only model0 is consumed by a successful in-screen replacement; the other three are explicit safe fallbacks, not silent replacements.

---

# Third real generation: 20260816-234040

## Outcome

Verdict: `ITERATE` for one generated card-frame failure. The new typography is accepted: all four runtime slogans are now deterministic white Georgia-style editorial serif, remain within their title zones, preserve correct line wrapping, and do not overlap screenshots or markers.

Quality results: `bg_tile=80 PASS`, `hero_world_layer=98 PASS`, `hero_portrait_cards=95 PASS`, `metric_badge=85 PASS`, `collage_cards=65 FAIL`.

## Remaining P1

`dbg_collage_cards.raw.png` contains three separate correct identities, but each card has a dark theme-colored outer border with only a thin inner white line. The accepted signature requires substantial white photo frames. The quality instruction also incorrectly expected the raw source layer to include the main screen/final placement even though `gen_cards` delegates placement to PIL. The last refinement locks a single pure-white outer frame and explicitly tells the gate to assess the raw source layer without a main screenshot.

Screenshot replacement evidence is unchanged in behavior: `screen0=replaced`; `screen1..3=no_qualifying_photo` explicit safe fallbacks.

---

# Fourth real generation: 20260816-235439

## Outcome

Verdict: `ITERATE`. `bg_tile=88`, `hero_world_layer=95`, and `hero_portrait_cards=90` pass. `metric_badge=65` and `collage_cards=45` do not pass.

The card raw image visibly contains three separate pure-green-backed cards with substantial white frames. The quality model scores the processed transparent candidate, where transparent pixels preview as black, and incorrectly treats that preview color as a generated black background. A real issue remains after processing: `gen_cards.shadow` used `opacity=135` and `grow=2`, producing a thick navy rim outside the white frame. The next correction removes shadow growth, halves opacity, increases blur, and explicitly evaluates transparency separately from a generated backing field.

The metric failure is a stochastic badge-copy issue in this run (`Road Trip Checklist` was too long and dominant); the same unchanged step passed at 85 in the preceding run. It remains subject to the existing gate in the next complete run.

---

# Final real generation: 20260817-005350

## Outcome

Verdict: `PASS`. Output: `demo/collage_poster/outputs/journey-map_20260817-005350_s1`.

- All configured gates pass: `bg_tile=88`, `metric_badge=85`, `hero_world_layer=98`, `hero_portrait_cards=90`, and `collage_cards=96`.
- The two stochastic steps that failed the preceding run use the user-authorized five-candidate limit. `bg_tile` selected attempt 5; `metric_badge` selected attempt 1 after evaluating all five under `best_of_all`. The other gates remain capped at three attempts.
- Manual inspection accepts all five `1290x2796` delivery tiles and the `6450x2796` wide composite. The chromatic blue/gold background, quiet title zones, pale separators, white editorial serif titles, screenshot hierarchy, spherical route world, portrait medallions, numbered markers, and lower-right badge remain coherent and unobstructed.
- `dbg_collage_cards.raw.png` and `dbg_collage_cards.png` show three separate cards with one substantial white outer frame each. Removing the processed shadow eliminated the previous navy rim; the final placement retains the intended clockwise top-right tilt and overlap around the main screenshot.
- Screenshot replacement is explicit: `screen0=status=replaced`, bbox `[48,433,1242,1918]`, generated size `1123x1401`; `screen1..3=status=no_qualifying_photo` and retain their original pixels as documented safe fallbacks.

The accepted four-slogan translation compromise remains unchanged: tile 0 combines the reference's two text regions into one title slot so all visible runtime titles use unique `slogan_index` values without hardcoded copy.
