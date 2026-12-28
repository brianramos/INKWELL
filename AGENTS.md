# A craft brief for drawing agents

Think in strokes, hands and elapsed seconds. The performance is the source. Save the
PNG when you like an accident. A second performance can miss it.

## A first page

1. Decide what must read at thumbnail size. Write down the darkest mass, the
   brightest opening and the turn in the story. Block panels in millimetres
   from the upper left. Reserve the lettering, faces and negative space before
   hatching. A white mark can be an area the brush never touches.
2. Start with `examples/page_template.py` or a short NIB. Run `make` once.
   Check the source, then proof the page cheaply.

```sh
python3 -m inkwell check examples/panels/signal-2.nib
python3 -m inkwell render examples/panels/signal-2.nib -q draft -o draft.png
python3 -m inkwell render examples/panels/signal-2.nib -q final -o keeper.png
python3 -m inkwell inspect keeper.png --crop 29,14,24,20 -o eye.png
```

3. Look at the whole draft for pacing, tangents and clipping. Read the actual
   words. Draft resolves liquid immediately. Judge edge, smear, pickup, dryout
   and cured line survival on the final. Budget for the full simulation even
   with `render --crop`. Use `inspect` repeatedly on the keeper for cheap details.
   A separate render normally takes a new draw. A crop from a different draw
   cannot decide whether to reload the first one.
4. Save the source, keeper, tool version, physical size, dpi, mode and the
   intervention you made. Avoid overwriting a keeper. Report an enlargement's
   effective print resolution and hanging dimensions.

## What to fix and what to risk

Keep the story beat, body gesture, horizon, eye, type and clearances under
explicit control. Bound accidents locally. The bank in `examples/providence.nib`
is a cubic. Its random roots are evaluated on that curve. Height and lean can
wander. Constrain a grass blade to a permitted patch, test the tip against a
silhouette enlarged by the nib radius, and shorten or redirect the blade if it
crosses. Keep a clean margin around the subject even when every blade leans
inward. Try three impressions. Describe the luck in the one you save.

Default `epoch` combines the page salt with one Unix timestamp in nanoseconds.
`--entropy` also reads 16 OS random bytes. Use `--providence fixed` for paired
material trials. A stroke seed is local variation. `rand()` resolves at compile
time. A saved NIB with explicit coordinates freezes those decisions. To share
one draw across a Python design and its material rendering, use

```python
from inkwell.providence import session
from inkwell.draw import Page
with session("entropy") as impression:
    p = Page(size=(62,38), dpi=400, seed=201)
    rng = impression.rng(201, "reeds")
    for x in range(5,57,3):
        p.line((x,30),(x+rng.uniform(-2,2),rng.uniform(6,23)),tool="pen", F=.39)
    p.render("bank.png", via="nib")
```

## Lay the wash

* For an eye, lettering or a silhouette use a dedicated pen and `waterfast=1`.
  Wait for that ink to cure. Try 120 simulated seconds on the Bristol cards.
  For an edge that should disappear, use the separate soluble recipe in
  `examples/studies/instant.nib`. Using both through one dirty pen changes the trial.
* Keep the wash pale. Dip the goat, cross both marks once, and inspect them
  together. Try a 0.1 s wait after the last line. Earlier strokes have also aged
  during subsequent drawing, lifting and dipping. Return after drying to deepen
  one band without darkening the entire sheet. Reverse the pull to test direction.
* `tool w = goat-large { carry=0.95 fringe=0.6 }` increases transport beneath
  the moving brush and lets the bundle change width and track. Both default to
  zero. On a sky, overlap passes at uneven intervals and ease off at the lift.
  The controls cannot make a fully cured permanent mark soluble.

## Read the strip

```sh
python3 -m inkwell inspect out/release-two/watercolor-cold.png \
    --crop 9,73.65,36,2.7 --paper 10,88,42,3 -o pull-six.png
```

The reference is the median of pixel mean RGB on a blank patch of the same sheet.
Count a pixel when its mean RGB is strictly below 0.55 times that value. Without
`--paper` the reference is 255. To use the historical absolute 128 cutoff, omit
`--paper` and set `--threshold 0.5019607843137255`. Keep the two conventions separate.
Repeat at y centres 50, 55, 60, 65, 70, 75. Compare the same widths, paper, phase
and resolution. Falling coverage can mean bristle breakup or a narrowed stroke.
Check the gaps and the edge before reloading. A dark wash can raise coverage all
by itself. For a uniform wash compare median brightness and local line contrast.

The original card above ends at roughly 65% after one dip. A deliberate reload
is an event in the score. Do not repair a convincing dry brush just to reach 100%.
