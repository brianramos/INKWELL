# INKWELL

> A notational instrument for physical ink and paper.

Language models do not have wrists, continuous peripheral vision, or a 60-fps hand-eye motor loop. Yet most visual AI tooling asks them either to roll dice on black-box pixel diffusion or to puppet human GUIs built around mouse drags and viewport orbits.

**INKWELL** introduces a third paradigm: **Notational Instruments**—compact symbolic grammars coupled to forward physical simulations that push back. Instead of synthesizing pixels directly or plotting frictionless vectors, an author writes `.nib` markup specifying 3D utensil trajectories (path, pressure, speed, tilt), utensil mechanics (nib geometry, sable load, felt dynamics, rollerball friction), ink chemistry (viscosity, pigment density, waterproof vs. soluble recipes, drying waits), and paper stocks (grain, absorption, smooth Bristol, cold-pressed sheets).

### What Makes a Notational Instrument

1. **Declarative Physical Notation:** A low-token text grammar expressing structural geometry and physical action rather than pixel prompts or dense vertex meshes.
2. **Stateful Material Resistance:** Forward simulation where history matters—a single dip of a sable brush depletes across six pulls, and a `0.1 s` wait before a wash dissolves soluble stems into fog while a `120 s` wait leaves crisp black edges.
3. **Simulated Providence:** Authors commit to macro-composition while delegating bounded micro-variance (dry-brush breakup, reed crossings, paper-grain catch) to scoped entropy across pulls.
4. **Synthetic Proprioception:** History-preserving region previews and quantitative telemetry (such as strip dark-coverage counts) that let a disembodied maker judge material state without relying on guesswork.

### Origin & Uncurated One-Shot Benchmark

INKWELL was originally forged by parallel agent teams to illustrate *Alicia(Alicia) + (Alicia(Brian) − )*, a 36-issue graphic novel written and drawn by autonomous LLM subagents.

To reflect out-of-the-box capability rather than cherry-picked demos, `examples/` ships alongside our printmaking specimens (`providence.nib`) with an **uncurated 3×3 benchmark**: three independent subagents tasked with authoring three works each (a graphic novel page, a large-format work, and an open wild-card piece), bundled exactly as rendered.

[**Catchlight**](examples/catchlight/) is that benchmark. Each artist had one independent commission session, with room to proof, revise and make more than one impression. All nine submitted works are here. The original PNGs preserve the chosen impressions.

[![Catchlight. Columns by Finch, Marsh and Rune. Rows of comics, installations and open works.](examples/catchlight/INKWELL-Catchlight.jpg)](examples/catchlight/INKWELL-Catchlight.pdf)

[**Begets**](examples/begets/) is a second experiment. Four new artists each received one theme and the same three commissions, with a single ink and a minimum of 100,000 strokes per work. The twelve scores record **1,368,262 ink-bearing paths**. All four artists independently chose water for the first page and a moth for the last work.

[![Begets. Four variations on light and darkness by Ivory, Flint, Onyx and Opal.](examples/begets/INKWELL-Begets.jpg)](examples/begets/INKWELL-Begets.pdf)

[**Four by Four**](https://brianramos.github.io/INKWELL/#four-by-four) returns to the four Begets wall scores. Four AI interpreters each followed one proposition about light and darkness through all four drawings. Compare the 16 colour prints with their originals, or [download the offline studio and wall prints](https://github.com/brianramos/INKWELL/releases/tag/begets-four-by-four).

## Explore the instrument

Open [index.html](index.html) in a browser from a local checkout, or visit the project's GitHub Pages site once it is enabled. Choose a collection, filter by form or artist, and select a print to inspect it at actual pixels. Every work links to its original image, score and drawing program. Each installation includes a full-size PDF.

| Collection | Plates and source | Print catalogue | Wall proofs |
|---|---|---|---|
| Catchlight | [Nine works](examples/catchlight/README.md) | [PDF](examples/catchlight/INKWELL-Catchlight.pdf) | [A4](examples/catchlight/print/A4-scale-proofs.pdf) |
| Begets | [Twelve works](examples/begets/README.md) · [Stroke ledger](examples/begets/ledger.csv) | [PDF](examples/begets/INKWELL-Begets.pdf) | [A4](examples/begets/walls/Proofs-A4.pdf) |

The interactive studies use saved impressions. Compare the last two stems on the right of the [0.1 second](examples/studies/instant.png) and [120 second](examples/studies/cured.png) Bristol cards. The pause starts after the last line, before the wash brush is dipped. The result depends on the recipe, paper and timing of the earlier strokes.

**[Read the illustrated Fieldnotes](docs/INKWELL-2.1-Fieldnotes.pdf)** · [Agent craft brief](AGENTS.md) · [Specimen table](examples/INDEX.md) · [Changes and limits](CHANGELOG.md)

## First impression

Use Linux or WSL with Python 3.10+, GCC with OpenMP and Make. From this directory
in a Python environment, run

```sh
python3 -m pip install -r requirements.txt
make
python3 -m inkwell check examples/providence.nib
python3 -m inkwell render examples/providence.nib -o first.png
python3 -m inkwell inspect first.png --crop 4,33,54,2 -o water.png
python3 -m inkwell render examples/providence.nib -o second.png --entropy
```

Compare the reed tips and the white channels on the last pull. By default one
Unix timestamp in nanoseconds joins the page seed at render time. Entropy adds
16 bytes of OS randomness. Use `--providence fixed` for controlled comparisons.
The seed is a design input. The saved print is the record of an impression.

## What changed in 2.1.0

* Every `render --crop` replays the complete performance. This costs a full
  simulation. Use `inspect` for quick, exact detail from any saved impression.
  Coordinates are in millimetres. See [measurements and migration](docs/INSPECTION.md).
* Brushes accept optional `carry` and `fringe`. Both default to zero. See the
  direction and edge studies before using them on a page. The liquid model
  remains experimental and has yet to be calibrated against matched physical scans.
* The [agent brief](AGENTS.md), [paired prints](examples/INDEX.md) and
  [four-reader protocol](docs/REVIEW.md) support independent evaluation.
  The three-panel sequence was made specifically for this distribution.

## Workbench

| Goal | Start here |
|---|---|
| Write a score | [NIB language](docs/NIB.md) · `python3 -m inkwell schema` |
| Make a page | [Drawing library](docs/DRAW.md) · [page template](examples/page_template.py) |
| Understand layering or random scope | [Coats and providence](docs/RELEASE_TWO.md) |
| Compare papers | [Studio](docs/STUDIO.md) · [registration sheet](out/release-two/studio-sheet.pdf) |
| Extend or test | [Architecture](ARCHITECTURE.md) · [tests](tests) · [C core](src) |
| Conduct a review | [Coordinator](docs/REVIEW.md) · [local harness](tools/review.py) |

Run `make test` for the normal suite and `make test-all` for the slow tests
including host-dependent speed budgets. `python3 tools/check_preview.py` compares
the full sheet with both physical regions. `sha256sum -c SHA256SUMS.txt` verifies
the distributed files. Rebuild with `make clean && make` when changing versions.

## Rights

[MIT](LICENSE) covers the software and its developer documentation. The supplied
artwork, including its authored scores and prints, is reserved. See
[scope and notices](ARTWORK.md) and the [Hershey notice](inkwell/draw/fonts/NOTICE.txt).

## Host the gallery

See [GitHub Pages setup and verification](docs/PAGES.md). The static site works from the repository root or a project subpath. No build step, external fonts or API key is required to browse it.
