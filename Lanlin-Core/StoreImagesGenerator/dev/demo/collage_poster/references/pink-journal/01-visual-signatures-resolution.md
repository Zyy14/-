# Pink Journal visual-signature conflict resolution

Evidence source: `evidence/overview.png`, the five original tile crops, and active
`00-user-decisions.json`. Historical prose was not used to override visible evidence.

- Tile 0: accept a full-width editorial **photo** group containing one dominant person. The two
  readers described the same object at different granularity. Its photo field reaches both side
  edges; the person is one logical subject. Accept three speech labels, two portrait stickers, one
  illustrated avatar, and one top-corner icon. The bottom photo fade is a fixed compositing
  relationship and must be executed by PIL, not painted into the AI layer.
- Tile 1: accept one right/bottom-bleeding phone and three foreground photo cards that descend and
  grow progressively. The dotted path is P2 decoration, not a blocking group. Cards must overlap in
  front of the phone; attached badges are optional creative decoration, not card geometry.
- Tile 2: both reads agree after alias normalization: one front tilted phone, one rear phone fragment,
  and one ranking seal. Accept the draft geometry and the review's additional right-of relation.
- Tile 3: active user decision wins: one logical phone, two visible vertically wrapped fragments,
  bottom-to-top overflow, and a middle title. No right-edge overflow is evidenced.
- Tile 4: the two visible content cards are inside the phone screenshot and therefore are not
  independent foreground card elements. Accept one title plus one bottom-bleeding upright phone.
- Background: accept five coordinated scene fields with one shared visual language; do not claim
  pixel-continuity across the white reference gutters. Generated delivery tiles may reuse one AI
  background because the gutters belong to the reference presentation, not the individual assets.

Capability mapping consequence: `gen_cards` needs optional per-card widths; all other accepted P0
geometry is expressible using existing PIL layout, edge fade, z-order, and phone wrapping.
