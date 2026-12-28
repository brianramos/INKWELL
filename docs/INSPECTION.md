# One impression, many windows

`render --crop X,Y,W,H` runs every event at the requested quality before shading
the window. Distant marks can empty a reservoir. A later wet pass can carry
material back in. Both count. Time and simulation memory approach a full
render. The scanner allocates only the selected output. The former shortcut
that pruned strokes is retired.

For an impression already on disk, `inspect` opens the PNG and does no simulation,
sampling of the clock or reading of entropy. It reports JSON even without `-o`.
Use it for token-limited close reading. It decodes the saved image, so RAM still
depends on its pixel dimensions. Supply the reference patch on the whole sheet
when the detail lacks a blank margin.

```sh
python3 -m inkwell inspect examples/providence.png --crop 4,33,54,2 -o water.png
python3 -m inkwell inspect water.png --crop 5,33.2,12,1.4 -o split.png
```

The `inkwell.sheet` PNG text record contains original physical and output size,
origin and extent in pixels, dpi, quality, mode and timestamp. It excludes the OS
entropy and internal root. Every box uses original sheet coordinates, including
a box selected from another saved detail. Scale each axis by its total pixels
divided by its original millimetres and round both endpoints to nearest, ties to
even. The high endpoints are exclusive. This agrees with the paper-study cards.
Out-of-bounds, nonfinite and zero-pixel selections fail. Older untagged PNGs
use stored dpi. Pass `--dpi N` to supply a missing scale or intentionally reset
the origin to the local image. PNG physical resolution is rounded to pixels per
metre. Prefer original tags when a boundary pixel matters.

## The sixth pull

Use `python3 tools/check_preview.py` for a 400 dpi paired run. It makes three
fresh fixed-control renders with the current binary. The original source is
`examples/papers/watercolor-cold.nib`. A single dip feeds six pulls. The probe
is 36 × 2.7 mm centred on the last one. The larger window is 62 × 6 mm.
The two former shortcut regions had omitted the first four pulls. In our
control run the standalone strip was 99.26% dark with that shortcut, against
64.95% from the full scan. The revised scans matched in every RGB channel.
Each one had 15,836 of 24,381 pixels dark. Threshold 130.35, paper 237. Values may
vary across machines. The test asserts equality within one build.

## Two optional brush controls

Both accept 0 through 1 and default to 0 for existing drawings. `carry` adds
distance-weighted shear inside the moving contact and shares fresh lift with
the downstream film during the same stamp. Carried liquid is subtracted at
the source before bilinear remapping. It uses the existing mixed film. It does
not simulate individual dye molecules or long-term contamination between jars.
Draft omits wet transport. `fringe` varies lateral displacement and width with
travel, flex and the brush seed. It changes contact before clump volume allocation.
The coefficients are artistic model parameters, awaiting measurements on paper.
