# The second wash

A line drawn in waterproof ink, given time to cure, should survive when the
sky is painted across it. A soluble mark is a choice as well. A brush can
bring the line back into motion.

## Painting

Each dry contact can leave its own coat at a pixel. The next coat has its
own saturation limit. Using the same pale jar twice therefore deepens a tone.
The result still depends on the paper, amount deposited and time between
passes. A long pause lets a clear layer form. Shorten it to let the wet
marks meet. Use final quality to inspect flow, smear and pickup.

* `examples/coats/lines.nib` draws three rollerball lines.
* `lines-first.nib` and `wash-first.nib` cross the same marks in both orders.
* `wash.nib`, `wash-2.nib` and `wash-3.nib` lay a single D2 dilution one,
  two and three times on hot-pressed paper, with 60 simulated seconds
  between passes.
* `examples/papers` contrasts waterproof and soluble marks, six pulls on a
  single dip and a pressure taper. The study guide specifies the geometry.

The NIB ink parameters still use the original units. The most useful ones
are `waterfast` (0 to 1), `cure_time` in seconds, `dye_fraction`,
`dye_affinity`, `optical_density` and `od_per_um`. A waterfast value of
one protects a fully cured deposit. A value of zero permits substantial
lifting. A partly cured film remains susceptible.

### Where the colour goes

The active surface and absorbed liquid still move through the original
tiled solver. When liquid meets a dry deposit, a sparse arena records the
older surface pigment, fibre stain, binder, ink ID, dry time and accumulated
rewetting dose. The active deposit is cleared of exactly that material.
A dry contact requires an absent surface film and a short 40 ms separation
after estimated drying to avoid splitting successive tool samples. Fluid
fronts and dragged ink can also encounter dry marks.

A new solvent dose can put a fraction of the old material back in the
mobile film. The fraction falls as a waterfast binder cures. Dissolving
dye also takes time. For a solvent dose `q` and contact time `t` in
seconds the dye contribution uses `q * t / (t + 0.006 * q)`. The 6 ms
coefficient is a modelling choice awaiting measurements. Brush contacts
include the full time accumulated between stamps. This makes a slow
pass capable of lifting more dye at equal total liquid volume. Stains inside
fibres resist extraction and the binder above a buried layer attenuates
the dose. Mobile pigment and dye are then available to the existing flow,
smear, pickup and blotting operations. The scanner ages and saturates
each retained coat separately, adds channel optical densities and applies
wet-paper darkening once. Public pigment, stain and binder field reads
include buried material.

These are modelling choices. Simultaneously wet inks share a dominant
liquid identity and mobile mixture. A lifted particle takes part in that
mixture. The model does not track the chemistry of every dissolved species.
Draft mode estimates immediate drying and skips transport and lifting.
Deeply overpainted areas use extra memory proportional to the number of
dry contacts. Physical calibration awaits matched scans.

### Reading the control samples

`out/release-two/crossings.csv` compares the original release with these
six tests using the same inputs at 600 dpi. Use `--providence fixed` to
repeat a control. For brightness take the mean of R, G and B per pixel
on a scale from 0 to 255. Measure the central 16 × 8 mm rectangle, x = 9
to 25 and y = 5 to 13 mm. Round endpoints to the nearest pixel and exclude
the upper endpoint on each axis. Count values below 128 as dark. Dark
pixel counts measure the crossing before the wash itself reaches that
threshold. For the wash alone, compare median brightness instead.

## Simulated providence

```sh
python3 -m inkwell render examples/providence.nib -o now.png
python3 -m inkwell render examples/providence.nib --entropy -o wild.png
INKWELL_PROVIDENCE=entropy python3 examples/page_template.py --out out/demo
```

| Mode | Additional source |
|---|---|
| `epoch` (default) | Render host Unix time in nanoseconds |
| `entropy` or `--entropy` | Same timestamp plus 16 bytes from the kernel |
| `fixed` | None. The authored seed alone controls a comparison. |

The CLI flag or explicit API mode takes precedence over the environment.
A frozen clock can repeat a timestamp. Choose entropy to add another
source. If the OS cannot supply it, the render reports the failure.
The entropy bytes are never logged. The generator does not use arbitrary
environment variables, machine IDs, private files or network requests.

`render_file` takes the timestamp after acquiring the render lock and
before evaluating NIB expressions. The SplitMix64 finalizer mixes time,
optional OS bytes, a stream name and an authored salt. Separate streams
feed NIB rand(), drawing, hands, lettering and the native sheet. The sheet
feeds paper fibre, tool construction, contact variation, fluid, blotting
and scanner noise. Coordinates and tool state give individual marks their
variation within the impression. Worker threads never draw separate clocks.
A NIB `seed N` directive changes the salt for later random expressions
and pen variation. A stroke's `seed=N` applies to that stroke's tool
variation only. Neither replaces the page grain.

### Python

```python
from inkwell.providence import session
from inkwell.draw import ComicPage
from inkwell.render import render_file

with session("entropy") as impression:
    pg = ComicPage(seed=17, title="Wind")
    wind = impression.rng(17, "wind")
    for x in range(25, 115, 8):
        pg.line((x, 65), (x + wind.uniform(-4, 6), 30), tool="pen")
    pg.render("wind.png")
```

Use one session around all operations intended to belong to one physical
sheet. It also works for a sequence of crops from the same NIB in one
process. Separate shell launches normally get separate impressions. The scanner replays all events when given a region. Use
`python3 -m inkwell inspect` to read a finished PNG without redrawing.

A fresh Page, Sim or render call outside a session draws a new impression.
Pass `providence="entropy"` or a Providence object for an explicit choice.
The interpreter resolves `rand()` at compile time. Saving a generated NIB
fixes its written coordinates. Compiled JSON likewise stores resolved
values. Render the source anew to vary its expressions. Rerun the page
program to change the drawn gestures. A pre-existing Python script's
private random generator is outside the engine. Use `impression.rng` for
those choices as shown above.

Native hosts use `iw_sim_create`, which reads the clock and the mode on
the C side. A host that already composed the sheet uses
`iw_sim_create_seeded` to avoid a second clock draw. The Python bridge
uses that path. The native seed accessor reports the effective sheet seed.
Run `make clean && make` after switching versions.

### Comparing changes

For A/B studies, `--providence fixed` isolates the material change.
This is also the mode used for the pre-existing regression tests. Fixed
mode selects the seed policy only. The new coat equations still apply.
See `examples/providence.png` for epoch and `examples/providence-entropy.png` for entropy.
