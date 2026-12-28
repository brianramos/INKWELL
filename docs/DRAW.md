# inkwell.draw cookbook (Team F)

Release Two draws from the renderer’s Unix epoch by default. Page seeds are
salts. Use `with inkwell.providence.session("entropy"):` around the page build
and render to share one impression with extra OS entropy. See [the guide](RELEASE_TWO.md).

`inkwell.draw` turns Python calls into a **physical inking performance** in NIB.
Every mark goes through a hand model (speed from curvature, pressure attack and
release, 10 Hz tremor, flicks and overshoot, dips, drying waits) and comes out as
NIB keyframes for the simulator. You think in shapes; the page comes out inked.

## 1. A page in 20 lines

```python
from pathlib import Path
Path("out").mkdir(exist_ok=True)
from inkwell.draw import ComicPage, Region, Camera, fills

pg = ComicPage(seed=7, title="E01 p1")           # 170 x 260 mm, bristol-smooth
a, b, c = pg.tiers([1.2, 1, 1], bleed_top=True)    # or pg.grid([2, [1.3, 1], 3])
a.caption("MOTHER'S DAY, 2005.", at=(4, 14), width=50)
a.balloon("WHERE ARE YOU, BRIAN?", at=(110, 14), tail=(120, 40))
a.hatch(Region.rect(0, 0, a.w, a.h), angle=40, spacing=0.9)     # knocked out under balloons
b.spot(Region.ellipse((60, 30), 20, 8))                          # brushed solid black
c.burst("BRIAN!!", at=(40, 15), tail=(55, 35))
pg.borders()                                                     # ruler + technical pen
pg.save("out/p1.nib")
pg.render("out/p1.png", quality="draft")  # 150 dpi preview; quality="final" for the real thing
```

Panels are canvases in **panel-local mm** (origin at the panel's top-left;
`p.w`, `p.h`). Art is clipped to the panel and kept out from under balloons,
captions and SFX, whether they were added before or after the art.

## 2. Tools (the rack)

Use these names in `tool=`; each is defined the first time you use it, and dip
tools are dipped automatically when they run dry.

| name | preset | use it for | typical F (N) |
|---|---|---|---|
| `pen` | nikko-g (G-pen) | figure lines, swelling contours | 0.3-0.9 |
| `crow` | hunt-102 | hatching, fine detail | 0.12-0.3 |
| `brush` | sable-2 | bold lines, spotting blacks | 0.3-1.0 |
| `bigbrush` | sable-6 | big fills | 0.5-1.0 |
| `tech` | rapido-050 | borders, balloons, ruled lines | 0.4-0.6 |
| `fine` | rapido-018 | perspective lines, stipple | 0.3-0.5 |
| `letter`, `letter_bold` | rapido-035/050 | lettering | 0.4-0.5 |

Your own: `pg.tool("g2", "zebra-g", stiffness=1.1)`. Width estimate: `pg.width("brush", 0.8)`.
Dips: `pg.dip("brush")` re-loads; `pg.dip("bigbrush", depth="2.5mm", dwell="0.15s", wipe=0.97)`
starves it for dry brush; `pg.wipe("brush", 0.8)` wipes it on the rag (NIB `wipe`).
Technical pens are held near vertical automatically (tilt 6°); brushes at 24°.

## 3. Lines

```python
cv.line((10, 10), (60, 20), tool="pen", F=0.7)            # flicked both ends
cv.line(p0, p1, taper=(0, 1))                              # blunt start, flicked end
cv.curve([(10, 40), (30, 30), (50, 45)], tool="brush")     # spline through points
cv.bezier(p0, c1, c2, p3); cv.arc(center, r, 0, 90); cv.path("M 0 0 C 10 0, 20 10, 30 10")
cv.ruler(p0, p1, tool="tech")                              # straight edge: no sideways tremor
cv.ellipse(c, 10, 6, guide=True)                           # ellipse template
cv.stroke(points, F=0.6, F_profile=[(0, .3), (.5, 1), (1, .2)], speed=40)
```

`taper`: 1 = hairline flick (the pen keeps moving as it lifts, with a little
overshoot); 0 = blunt. Corners slow the hand down by the 2/3 power law, so ink
pools slightly at them, as in real inking.

## 4. Fills (all take a `Region`)

```python
r = Region.rect(0, 0, 40, 30) - Region.circle((20, 15), 6)      # | & - combine
cv.hatch(r, angle=45, spacing=0.8, flick_from=(0, 30))          # lines start on the dark side
cv.crosshatch(r, angles=(45, -45, 0), spacing=0.9, wait=1.5)    # drying waits between layers
cv.contour_hatch(Region.ellipse((20, 15), 10, 12), spacing=0.7, depth=3, light=(1, -1))
cv.flow_hatch(r, fills.around((20, 15)), spacing=1.0)           # streamlines: around/radial/along
cv.stipple(r, tone=0.4)                                          # or tone=fn(x, y)
cv.spot(r, tool="brush", outline_tool="pen")                     # outline, then contour fill
cv.tone(r, fills.sphere_tone((20, 15), 12, light=(1, -1, 1)))    # tone map -> hatch layers + black
```

Tone values run 0 (white) to 1 (black). A tone can be a number, a vectorised
`fn(x, y)`, or `(array, (x, y, w, h))`. Helpers: `fills.gradient(p0, p1, t0, t1)`,
`fills.sphere_tone(center, r, light)`.

Effects: `cv.rain(region, angle=102, density=0.8)`, `cv.speed_lines(region, focus=(x, y))`
(focus lines) or `angle=` (motion lines, `clear=Region` keeps the figure white),
`cv.glint(center, size)` (glass shine), `cv.sparkle(center, size)`.

## 5. Lettering, balloons, SFX

```python
cv.balloon("TEXT, *BOLD* WORDS.", at=(cx, cy), tail=(x, y))   # centred lens-shaped text
cv.balloon("psst", at=..., dashed=True)                        # whisper
cv.thought("...", at=..., tail=...)                            # cloud + bubbles
cv.burst("NO!!", at=..., tail=...)                             # jagged shout
cv.caption("TEXT", at=(x, y), width=60)                        # ruled box, left aligned
cv.sfx("KRASSH", at=(x, y), size=14, fill="black", shadow=(1, 0.8))   # fill: black|hatch|None
cv.letter("FREE TEXT", (x, y), size=2.6, align="center")
```

Lettering is single-stroke Hershey (`futural` by default; also futuram, rowmans,
rowmand, timesr, timesrb, timesi, scripts, cursive, gothiceng, greek), upper-cased,
with natural stroke order, kerning for common pairs and per-glyph jitter.
Size is the cap height in mm: 2.2-2.6 for dialogue on a 170 x 260 page.

## 6. Perspective

```python
from inkwell.draw import Camera, Perspective
cam = Camera(eye=(0, 1.6, -5), look=(0, 1.2, 20), focal=28, frame=(0, 0, p.w, p.h))
cam.box(p, (-1, 0, 10), (1.8, 1.4, 4.2), yaw=15)       # hidden faces culled, ruled edges
cam.ground_grid(p, (-8, 8), (0, 60), step=2); cam.line3d(p, A, B); cam.circle3d(p, C, r)
P = Perspective.two_point(horizon=40, left=-60, right=230)
P.ray(p, (50, 70), vp=0, length=30); P.grid(p, Region.rect(0, 0, p.w, 40), vp=1)
```

Camera lines get lighter with distance (`depth_weight`). 1-, 2- and 3-point
perspective come from where the camera looks (pitch it for 3-point).

## 7. Hands and styles

`ComicPage(hand="crisp" | "raw" | "bold" | "technical")`, or a `Hand(...)` with
`speed, tremor, wobble, pressure, pull_bias, attack, release, overshoot, hook,
handed="left", fatigue`. Any call accepts `hand=` for a one-off.

## 8. Reversed (white) lettering

```python
from inkwell.draw import lettering
letters = lettering.text_region("GO. DON'T WAKE, BRIAN.", (75, 20), 7.0, mono=6.0,
                                fnt="timesr", align="center", jitter=1)   # (x, baseline)
p.spot(Region.rect(0, 0, p.w, p.h) - letters, tool="pen")    # cut in around the letters
```

`text_region` gives the letters as a Region (true minus `−` supported, `mono=` advance for a
typewriter grid); subtract it from any black. `text_strokes` gives the placed polylines.
Fills and blacks are clipped by the tool's own width, so a brush stops with its edge at
panel borders, balloons, captions and reserved regions.

## 9. Rendering tips

* Iterate at `dpi=100-150` and look at the PNG; render hero panels larger.
* A page is a long performance (minutes of simulated drawing), so a full page is
  slow to render. Prototype one panel on a small `ComicPage(size=(80, 60), margin=(3,)*4)`.
* `pg.text()` gives the NIB; `pg.doc()` gives canonical NIB-JSON directly.
* `pg.render(png, quality="draft"|"final", crop=None, settle=None)`; `pg.settle = 60` writes
  `settle=60s` into the page so the ink is dry at the scan. Renders queue on a shared lock.

Full example: `examples/draw_demo_page.py`.
