# Team E tools: how to drive brush, felt, rollerball and ballpoint

Physics lives in `src/iw_brush.c`, `src/iw_felt.c`, `src/iw_ball.c`; parameters in
`inkwell/schema/tools_other.py`. Specimens: `python3 examples/tools_e_specimens.py`
(-> `out/specimens/teamE_*.png`) and `examples/tools_e_specimen.nib`.

## Brush (`sable-2 sable-6 synthetic-4 goat-large wolf-medium`)
* **Width comes from force.** `F_full` (query it; 0.76 N for sable-2) presses the head to the belly.
  sable-2 at 300 dpi measures 0.02 N -> 0.34 mm, 0.1 N -> 1.1 mm, 0.3 N -> 2.8 mm, 0.6 N -> 3.6 mm,
  1.2 N -> 4.7 mm. Entries and exits taper as F ramps; keep F < 0.05 N for hairlines.
* **The tip trails the motion** with a damped lag and points away from the hand when landing still,
  so a press-and-pull leaves a pointed entry; corners swing the tip.
* **Flick:** land already moving, press briefly, then lift while accelerating:
  `speed=[0:90 1:600] F=[0:0.05 0.3:0.35 1:0.003]`. Fast tails break up into flying white.
* **Dry brush:** starve it with a shallow, hard-wiped dip: `dip br black depth=2.5mm dwell=0.15s wipe=0.97`.
  Each lateral bristle track presses to its own depth and its tip flies over valleys after a peak
  (longer at speed), so gaps are slivers along the stroke; strokes dry progressively from the belly.
  Or wipe on the rag between strokes: `wipe br amount=0.9` (RFC-E1, wired).
* `split` (0..1) sets how strongly hairs clump into separate tracks as the brush dries.
* Queries: `reservoir`, `saturation`, `belly`, `tip_load`, `splay`, `F_full`, `clumps`.

## Felt (`fineliner-005/03/08 brush-pen marker-bullet marker-chisel`)
* `refill` primes the felt. Long fast strokes drain the felt (lighter, then streaky); a 2 s pause
  recovers it (`saturation_recovery`). Holding still bleeds a blot whose radius grows ~sqrt(time).
* Chisel edge direction = `az + 90deg + rot`; strokes across the edge are thick, along it thin.
* `dryness` 0..1 makes a worn, streaky marker. Queries: `saturation`, `reservoir`, `wear`, `dwell`.

## Rollerball and ballpoint (`roller-05 gel-038 gel-07 bic-medium ballpoint-fine`)
* Flow follows ball rotation (`revolutions` query), starves at speed, and needs force to roll.
* Skips rise with speed, paper tooth and low force (`skips` query). Ballpoint lines are grainy on
  rough paper and darker at the edges. Start blobs after pauses (`blob`, `start_blobs` query);
  paste gathers on the lip and drops at direction reversals (hatching ends get dots).
