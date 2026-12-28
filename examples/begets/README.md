# Begets

[Open the gallery](../../index.html#begets) · [Read the 18-page catalogue](INKWELL-Begets.pdf) · [View the contact sheet](INKWELL-Begets.jpg)

Four artists each took one theme and drew a silent graphic novel page, a wall installation and an open work. All twelve use simulated black India ink on white Bristol. Select a title to see the original impression or an artist to find the program, NIB score and PNG for each work.

| Artist | Theme | Graphic novel page | Wall installation | Open work |
|---|---|---|---|---|
| [Ivory](ivory/) | Light begets Darkness | [Last Watch](ivory/page-final.png) | [Sounding](ivory/wall-final.png) | [Phototaxis](ivory/wild-final.png) |
| [Flint](flint/) | Darkness begets Light | [The Night Catch](flint/page-final.png) | [Where the Current Divides](flint/wall-final.png) | [The Watcher Emerges](flint/wild-final.png) |
| [Onyx](onyx/) | Darkness begets Darkness | [One More Tide](onyx/page-final.png) | [Roost](onyx/wall-final.png) | [Widow’s Brood](onyx/wild-final.png) |
| [Opal](opal/) | Light begets Light | [A Star in the Plankton](opal/page-final.png) | [Each Hill Has Its Own Dawn](opal/wall-final.png) | [The Lamp That Saw You First](opal/wild-final.png) |

## Proof a wall

Print the [four A4 proofs](walls/Proofs-A4.pdf) at actual size. Check the 50 mm line with a ruler. Each sheet includes hanging directions and a detail at full exhibition scale.

The [wall PDFs](walls/) enlarge each score tenfold in both directions. Each holds one lossless grayscale image at about 52.5 pixels per inch. Use 100% scale, black ink on white stock and no automatic colour correction. The files have no bleed or trim marks.

| Wall PDF | Width × height |
|---|---|
| [Sounding](walls/ivory.pdf) | 2,120 × 1,120 mm |
| [Where the Current Divides](walls/flint.pdf) | 2,120 × 1,120 mm |
| [Roost](walls/onyx.pdf) | 2,220 × 1,080 mm |
| [Each Hill Has Its Own Dawn](walls/opal.pdf) | 2,380 × 1,120 mm |

## Verify the edition

The twelve scores contain **1,368,262 distinct paths** in total. The count treats one pen-down path as one stroke, regardless of how many turns it takes. Within a sheet, a path and its exact reversal count once, even across pen widths. Each sheet has more than 100,000 distinct paths. The original receipts record positive travel and ink deposit for every stroke.

Each PNG stores its receipt under `inkwell.sheet`. The [ledger](ledger.csv) lists print sizes, counts and file hashes. The [plate records](plates.json) include the receipts, labels and installation notes. The [audit](audit.py) checks score geometry, timing, materials and pen counts against the PNGs. The [checksums](SHA256SUMS.txt) verify the files in this directory.

Run from the repository root with Python 3.10+ and Pillow. This check needs no native build.

```sh
(cd examples/begets && sha256sum -c SHA256SUMS.txt && python3 audit.py)
```

## Make another impression

Start at the repository root on Linux or WSL with GCC, OpenMP and Make. The following commands build the shared engine and copy the edition tools into a temporary directory. The compiled adapter and fresh print stay there.

```sh
python3 -m pip install numpy Pillow
make
export PYTHONPATH="$PWD"
export INKWELL_THREADS=1 OMP_NUM_THREADS=1
edition="$PWD/examples/begets"
work=$(mktemp -d)
cp "$edition"/*.py "$edition/linear.c" "$work/"
cd "$work"
python3 compare.py
python3 perform.py "$edition/flint/page.nib" --output fresh.png
pwd
```

[compare.py](compare.py) compares a 125-stroke calibration sheet against the full NIB reader with fixed material settings. A pixel match reports `differences 0.0 0.0 0`. [perform.py](perform.py) and [linear.c](linear.c) stream this edition’s linear, constant-pressure scores to the engine, calling `iw_stroke_run` once per path. Use the [full reader](../../docs/NIB.md) for other NIB files.

The edition uses `entropy` mode. One Unix timestamp in nanoseconds and 16 bytes of operating-system randomness enter each performance. Geometry stays fixed, while ink response can vary. The supplied PNGs preserve the original impressions.

## Rebuild a score

Continue in the same shell and temporary directory. This example recreates [Flint’s page](flint/page.nib) from its [Python program](flint/page.py).

```sh
cp "$edition/flint/page.py" .
python3 page.py
python3 perform.py page.marks --score-only --dpi 390
cmp "$edition/flint/page.nib" page.nib
```

[press.py](press.py) records the marks. The score writer groups them by starting position in 3 mm blocks and preserves their order within each block. Ten pen widths share one ink. The force is 0.45 N and the lift lasts 4 ms. For other works use the `page`, `wall` or `wild` stem and the score’s `dpi` from the ledger. The original programs were checked with NumPy 2.3.5. Numerical results can vary across platforms.

## Rights

The [MIT license](LICENSE) covers the engine and general utilities. **All rights to the artwork are reserved**, including artist programs, scores, images, wall texts and print files. Local examination, rendering and private proofing for evaluation are permitted. See [Begets rights](ARTWORK.md) and [repository notices](../../ARTWORK.md).
