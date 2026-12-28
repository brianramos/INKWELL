# The paper study

Compare repeated marks on smooth Bristol and cold-pressed watercolour
paper. Two simulated cards live in `out/release-two`. Print the matching
`studio-sheet.pdf` on A4 at 100%. Measure its 50 mm scale before use.
The active rectangles are 62 × 92 mm. All registration marks sit outside.

## Make the physical reference

Aim for three or more independent cards on each stock. Use the same
tools and dilution across stocks. Record the stock and side, ink, dilution,
brush size, dip, wipe, actual drying time and any departures from this
procedure. The NIB parameters are simulation inputs. Match the action
and the first wash, as opposed to interpreting those numbers as a recipe
for mixing real ink.

1. Measure from the upper left registration corner. At x = 12 and 23 mm
   draw two fine waterproof lines from y = 1 to 45 mm. At x = 35 and 46
   use water-soluble ink. Use a light pull then a slightly heavier one
   in each pair. The simulation uses a G nib at 0.27 and 0.50 N.
   Let the waterproof strokes cure according to the ink maker's directions.
2. With a loaded soft brush draw one pale horizontal band at each of
   y = 9, 23 and 37 mm. Pull from x = 5 to 56 mm in about 0.64 seconds,
   aiming for bands about 11 mm wide. Allow the film to dry. Load the
   same wash and repeat at y = 23 and 37. Dry again and repeat at 37.
   Use one dilution throughout. Record lifting, edge bleed and tone buildup.
3. Dip a No. 6 sable once, wipe lightly and draw six pulls from x = 6 to
   48 mm at y = 50, 55, 60, 65, 70 and 75. Aim for 0.38 seconds per pull.
   Keep the same grip and travel direction. Do not reload.
4. Draw a pressure taper from x = 5 to 57 mm at y = 85. Begin lightly,
   swell up to the middle and release over the second half.
5. Scan upright with the same exposure and colour settings, ideally at
   400 dpi or higher. Disable adaptive contrast, sharpening and automatic
   white balance. Crop to the registration rectangle with no border and
   save separate, oriented PNG or JPEG files. A 400 dpi card is about
   977 × 1449 pixels. Keep every attempt.

## Vary the timing

The supplied drawings pause for 120 simulated seconds and pass the wash
brush at 80 mm/s. Repeat the physical study with a slower pass. Record
the elapsed time across 51 mm and use 51 divided by that time for
`--speed`. For example, try two runs with 80 and 40 mm/s. Change one
variable at a time. A slower brush may also deposit more liquid. To
explore curing instead, reduce `--dry` without changing the speed.

```sh
python3 examples/papers/generate.py --dry 120 --speed 40 -o slow
for stock in bristol-smooth watercolor-cold
do
    python3 -m inkwell render "slow/$stock.nib" -o "slow/$stock.png"
done
python3 tools/compare_papers.py --sim slow -o slow-study
```

Use a fresh output folder per trial. For a comparison that holds paper
grain and hand variation constant, render both the 80 and 40 mm/s trials
with `--providence fixed`. The included 80 mm/s cards and their 40 mm/s
counterparts in `out/release-two/slow` use this control. The two reed impressions demonstrate epoch and entropy.

## Compare

The following example assumes that the six scans are beside the release
folder. Run from the INKWELL root.

```sh
python3 tools/compare_papers.py --bristol ../b1.png ../b2.png ../b3.png \
    --cold ../c1.png ../c2.png ../c3.png -o paper-study
```

Open `paper-study/comparison.html` locally. It embeds your supplied scans
and simulations, and displays the cards at print dimensions with two
4× views. Keep this output private if the scans are private. The companion
CSV contains a row per image. Running without scans prints a labelled
simulation baseline. `--sim FOLDER` selects alternate renders with the
same filenames. The script assumes correctly aligned, unscaled artwork.
An 8-bit RGB channel mean measures brightness. The central median of each
band is sampled from x = 26 to 32 mm within 3 mm of its centre.
For the heavier line of each pair, the core reading is the median of
the darkest pixel on each row. Local contrast measures the difference
between that pixel and the median on both sides. A gap in a wash can
raise local contrast on rough stock. Check the enlarged mark as well. Sable
coverage counts pixels below 55% of the paper value in the central band
of each pull. Taper widths are medians near 8, 31 and 54 mm. A simple
80% to 20% paper-brightness transition measures the first pull's upper
edge. A zero width puts that transition below the pixel resolution.
Compare all three impressions at print size as well as under magnification.

The scan tool describes differences and variation. It never writes to the
source scans or silently adjusts an ink or paper preset. Physical agreement
has not been established for the included simulations.

## Reading the supplied trials

With the same grain and ink settings at 80 and 40 mm/s, the third band
showed more lifting on the slower pass. These are digital readings from
the heavier line in each pair. A higher core value means a lighter mark.

| Stock | Waterproof at 80 | Waterproof at 40 | Soluble at 80 | Soluble at 40 |
|---|---:|---:|---:|---:|
| Smooth Bristol | 0 | 0 | 51.3 | 62.7 |
| Cold-pressed watercolour | 0 | 0 | 1.0 | 12.3 |

On the rougher stock the faster pass leaves visibly unpainted fibres near
the soluble stroke. That can raise local contrast even when the ink has
lifted. The heavier mark here stays nearly black. The neighbouring fine
line lifts more visibly. The equal-volume trial in
`tests/test_release_two.py` separates duration from brush feed.
