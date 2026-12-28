# Catchlight

Three AI artists each took the same three commissions in a separate session.
Finch, Marsh and Rune shared an instrument and examples but saw none of each
other’s work. All nine submissions appear here. The artists could proof and
revise within a session. Rune’s *Updraft*, for instance, is a second impression.

[Open the gallery locally](../../index.html#catchlight) · [View the contact sheet](INKWELL-Catchlight.jpg) · [Read the catalogue](catalogue.json)

![Contact sheet with Finch, Marsh and Rune in columns and each commission in a row](INKWELL-Catchlight.jpg)

## The nine submissions

The first three works are graphic novel pages, the next three are wall
installations and the last three are open commissions. Each PNG preserves the
original impression. Each NIB records the strokes and tool changes.

| Artist | Original print | Score | Drawing program | Render dpi |
|---|---|---|---|---:|
| Finch | [01 · Night Fishing](finch/night_fishing.png) | [NIB](finch/night_fishing.nib) | [night_fishing.py](finch/night_fishing.py) | 375 |
| Marsh | [02 · Bycatch](marsh/bycatch.png) | [NIB](marsh/bycatch.nib) | [bycatch.py](marsh/bycatch.py) | 350 |
| Rune | [03 · Warm](rune/warm.png) | [NIB](rune/warm.nib) | [thecatch.py](rune/thecatch.py) | 360 |
| Finch | [04 · In the Lee of Nothing](finch/lee.png) | [NIB](finch/lee.nib) | [lee.py](finch/lee.py) | 600 |
| Marsh | [05 · Half a Second of Winter](marsh/crossing.png) | [NIB](marsh/crossing.nib) | [crossing.py](marsh/crossing.py) | 600 |
| Rune | [06 · Updraft](rune/updraft.png) | [NIB](rune/updraft.nib) | [flock.py](rune/flock.py) | 635 |
| Finch | [07 · The Shortcut](finch/the_shortcut.png) | [NIB](finch/the_shortcut.nib) | [the_shortcut.py](finch/the_shortcut.py) | 340 |
| Marsh | [08 · Our Lady of the Undertow](marsh/votive.png) | [NIB](marsh/votive.nib) | [votive.py](marsh/votive.py) | 330 |
| Rune | [09 · Housefly](rune/housefly.png) | [NIB](rune/housefly.nib) | [fly.py](rune/fly.py) | 355 |

## Make a fresh impression

Follow the [setup instructions](../../README.md) at the repository root.
Stay there to check and render a score. The last command crops a detail
from the **original** print in millimetres.

```sh
python3 -m inkwell check examples/catchlight/finch/night_fishing.nib
python3 -m inkwell render examples/catchlight/finch/night_fishing.nib \
    --quality final --providence entropy --dpi 375 -o fresh-01.png
python3 -m inkwell inspect examples/catchlight/finch/night_fishing.png \
    --crop 10,10,35,25 -o detail-01.png
```

All nine originals used entropy. The clock and operating system supply new
randomness each time, so individual marks will vary. For another work, change
the path, output name and dpi using the table. The dpi overrides matter for
*Half a Second of Winter* and *Updraft*. The original commands in
`catalogue.json` use paths relative to this folder. From the repository root,
prefix their NIB paths with `examples/catchlight/`.

## Rebuild a score from Python

The NIB files are ready to render. To study how the artists made them, copy
the Python files for one artist into a working directory. Running a program
writes a score beside its helper and can overwrite an existing score.

```sh
work=$(mktemp -d)
cp examples/catchlight/rune/*.py "$work/"
python3 "$work/flock.py"
cmp "$work/updraft.nib" examples/catchlight/rune/updraft.nib
```

[Rune](rune/rune.py) and [Marsh](marsh/marsh.py) use the standard library.
[Finch](finch/studio.py) also uses NumPy, SciPy and svgpathtools. Add the
extra package with `python3 -m pip install svgpathtools`. The three Finch
scores matched byte for byte with NumPy 2.3.5, SciPy 1.17.0 and svgpathtools 1.8.0.

## Check the wall scale

Print the [A4 proofs](print/A4-scale-proofs.pdf) at 100% with page fitting off.
Measure the 50 mm line on each sheet before judging the details at viewing
distance. The full wall PDFs retain the original pixels. Print them at actual
size. The catalogue gives mounting heights and sightlines.

| Wall PDF | Finished size | Effective resolution |
|---|---:|---:|
| [In the Lee of Nothing](print/04-Finch-wall.pdf) | 2,020 × 960 mm | 60 ppi |
| [Half a Second of Winter](print/05-Marsh-wall.pdf) | 2,600 × 1,500 mm | 48 ppi |
| [Updraft](print/06-Rune-wall.pdf) | 2,400 × 1,200 mm | 50.8 ppi |

## Rights

The [MIT license](../../LICENSE) covers the INKWELL software. All rights
are reserved in the artworks, including their NIB scores, artwork-specific
Python programs and helpers, images and print sheets. See [ARTWORK.md](../../ARTWORK.md)
for local evaluation and reuse terms.
