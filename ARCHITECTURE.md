# INKWELL architecture (Release Two, ABI 1 with additional entry points)

INKWELL simulates black ink on paper so that a rendered page reads as a
**flatbed scan of a real inked page**. LLM illustrator agents describe a page
as a timed physical performance in **NIB** (docs/NIB.md). INKWELL simulates
it and returns a PNG.

Python orchestrates: parsing, validation, stroke sampling and the event
loop. C does everything per pixel: tool contact, ink transfer, fluid and
paper physics, and shading. The library is `lib/libinkwell.so`, loaded with
ctypes and built by `make`.

```
 .nib ──► inkwell.nib (A) ──► canonical NIB-JSON ──► inkwell.render (core) ──► Sim (core, ctypes)
           lexer/parser/compiler        │                 event loop             │
           schema/* (B,C,D,E) ◄─────────┘                 interp.sample_stroke(A)│
                                                                                  ▼
 libinkwell.so:  iw_stroke_run (core) ─► tool vtable.footprint (D,E) ─► iw_fluid_apply (C)
                 iw_sim_advance (core) ─► iw_fluid_step (C) over ACTIVE tiles
                 tiles (core) ─► iw_paper_generate_tile (B), lazily and seamlessly
                 iw_render (core "scanner") ─► iw_paper_appearance_tile (B) × 10^-OD from iw_ink_optics_tile (C)
 inkwell.draw (F) ──► NIB text (hand model, fills, layout, lettering)
```

## 1. Repository and ownership

| path | owner | contents |
|---|---|---|
| `src/inkwell.h`, `src/iw_internal.h` | core | the ABI; changes only through an ABI RFC |
| `src/iw_core.c` | core | sim lifecycle, tiles, gathers, kv, hashing and noise, ink registry |
| `src/iw_footprint.c` | core | footprint buffers and anti-aliased rasterisers |
| `src/iw_stroke.c` | core | clock, fluid scheduling, stroke runner |
| `src/iw_shade.c` | core | scanner: composition, supersampling, noise, sRGB, dither |
| `src/iw_tools.c` | core | tool registry and the **stub round tool** |
| `src/iw_paper*.c` | **B** | paper generation and appearance |
| `src/iw_fluid*.c`, `src/iw_optics*.c` | **C** | ink parsing, deposition, fluid step, blotting, optics |
| `src/iw_nib*.c`, `src/iw_quill*.c`, `src/iw_techpen*.c` | **D** | pointed, broad, quill, technical |
| `src/iw_brush*.c`, `src/iw_felt*.c`, `src/iw_ball*.c` | **E** | brush, felt, rollerball, ballpoint |
| `inkwell/nib/*`, `inkwell/units.py`, `docs/NIB.md` §1–8 | **A** | the language |
| `inkwell/schema/__init__.py` | core | Param, resolution, registry |
| `inkwell/schema/paper.py` | B | paper params and presets |
| `inkwell/schema/ink.py` | C | ink params and presets |
| `inkwell/schema/tools_nib.py` | D | its four tool types |
| `inkwell/schema/tools_other.py` | E | its four tool types |
| `inkwell/draw/*` | **F** | the illustrator library |
| `inkwell/_lib.py`, `sim.py`, `render.py`, `__main__.py`, `Makefile` | core | glue. Teams append only to their own `*_SRC` line in the Makefile. |
| `tests/test_smoke.py` | core | must always pass |
| `tests/test_<team>_*.py`, `examples/<team>_*.nib`, `docs/<team>_*.md` | each team | their own tests, specimens and notes |

## 2. Units

| quantity | unit | where |
|---|---|---|
| lengths in the paper plane, tool geometry, tooth relief params | **mm** | NIB, JSON, C params, samples |
| field heights and thicknesses (film, absorbed liquid, relief field) | **µm** | paper and wet fields |
| time | **s** | everywhere; the clock is a double |
| force | **N** | `F` channel, stiffness in N/mm |
| contact pressure | **MPa** (= N/mm²) | footprint `pressure` |
| volume | **µL** (= mm³) | reservoirs, flow; 1 µL spread on 1 mm² is 1000 µm |
| viscosity | **mPa·s** | |
| surface tension | **mN/m** | |
| sorptivity | **µm/√s** | Lucas–Washburn `A = S·√t` |
| angles | **deg** in NIB and JSON, **rad** in C | converted in `schema.to_c_kv` and `interp.sample_stroke` |
| colorant | **OD units**: the optical density the colorant would give spread flat on a perfectly sized white surface | wet fields; amounts add |
| light | **linear** RGB reflectance 0..1 until the final sRGB encode | shading |

## 3. Coordinates

Paper frame: origin at the sheet's **top-left** corner, `+x` right, `+y`
**down**, `+z` up out of the paper. `z = 0` is the mean surface, and the
`HEIGHT` field gives the relief about it. Sim pixel `(i, j)` covers
`[i·p, (i+1)·p) × [j·p, (j+1)·p)` mm, where `p = 25.4 / dpi`, and its centre
is at `(i + ½)·p`. Footprint and rasteriser coordinates are in **sim
pixels**; convert with `x_px = x_mm / p`. Angles follow NIB §4: from `+x`
toward `+y`, with azimuth pointing from the tip toward the hand.

## 4. Resolution policy

* The simulation runs at the page `dpi`: **400** for pages (p = 63.5 µm) and **600** for specimens and close-ups (p = 42.3 µm). Override with `--dpi`.
* Output is at sim resolution. `--ss N` (1, 2 or 4) simulates at N× and box-filters down; use it for hero panels and specimen sheets.
* Detail below one pixel, such as single fibers 20–30 µm wide, tooth peaks and pigment grains, appears **statistically**: in coverage, OD variation, edge raggedness and relief shading. Team B must make the 400 dpi paper look right at 400 dpi rather than generate detail that aliases.
* A stroke is sampled so that consecutive samples are **≤ 0.3 sim px and ≤ 2 ms apart** (`interp.sample_stroke`). Deposits are time-weighted (`flow·dt`), so results do not depend on resolution or sample count.
* The fluid substep is `dt ≤ min(cfg.dt_max = 4 ms, iw_fluid_max_dt())` while liquid is mobile. When no tile is active, the clock jumps.

## 5. Simulation state

The sheet is a grid of **64×64-pixel tiles** (`IW_TILE`). Each tile holds two
lazily allocated **SoA float32** field blocks.

### 5.1 Paper fields (`IW_P_*`, generated by Team B, read-only afterwards)

| field | unit | meaning |
|---|---|---|
| `HEIGHT` | µm | surface relief about the mean plane, positive up (tooth, felt marks, laid lines) |
| `FIBER` | rel. | local fiber density: 1 is the sheet mean; formation flocs above 1, voids below 1 |
| `ORIENT_C`, `ORIENT_S` | — | fiber orientation tensor as `a·cos 2θ`, `a·sin 2θ`, with anisotropy `a ∈ [0,1]` along angle θ. Capillary conductivity is `K = K₀[(1+a·cos2θ, a·sin2θ), (a·sin2θ, 1−a·cos2θ)]` (Team C) |
| `SIZING` | 0..1 | hydrophobic sizing; it raises the contact angle and lowers wicking |
| `ABSORB` | µm/√s | effective Lucas–Washburn sorptivity, *before* sizing |
| `CAPACITY` | µm | liquid volume per area the sheet can hold (thickness × porosity) |
| `ALBEDO` | 0..1 | bare-paper luminance reflectance (formation, specks, fiber sheen) |
| `AUX0` | — | Team B's spare field, e.g. pore radius |

### 5.2 Wet layer (`IW_W_*`, semantics owned by Team C)

| field | unit | meaning |
|---|---|---|
| `FILM` | µm | free liquid film on the surface |
| `FILM_PIG`, `FILM_DYE` | OD | pigment suspended and dye dissolved in the film |
| `ABS` | µm | liquid absorbed into the sheet |
| `ABS_PIG`, `ABS_DYE` | OD | colorant carried into the sheet, still mobile |
| `DEP_PIG` | OD | pigment deposited on or near the surface; immobile unless re-wetted (governed by `waterfast`) |
| `STAIN` | OD | colorant fixed in the fibers (dye, fine pigment) |
| `BINDER` | µm | binder solids on the surface, driving tack, gloss and pickup |
| `TDEP` | s | time of the last deposit, used for iron-gall ageing and the tack curve |
| `INK` | id | id of the dominant ink here, -1 for none; properties of mixtures come from it |
| `AUX0`, `AUX1` | — | Team C's spares, e.g. film velocity or wetness age |

### 5.3 Other state

* **Tools** (D, E) keep private state behind the vtable: reservoir, tine splay, bristle positions, felt saturation, ball rotation, wear. `query(key)` exposes it to tests. Standard keys: `reservoir` (µL), `splay` (mm), `saturation` (0..1), `wear` (0..1).
* **Inks** (`iw_ink`) have public fields parsed by Team C's `iw_ink_parse`. Tools may read them, for example viscosity for flow.
* **Clock.** `s->t` is the time of the latest sample. The fluid lags it by less than one substep; `iw_sim_advance(s, t)` brings both exactly to `t`.

## 6. Time stepping

```
for event in doc.events:              # render.py, absolute times from the compiler
  dip/refill: iw_sim_advance(t); tool.load(ink, depth, dwell, wipe)
  wait:       iw_sim_advance(t + dt)            # tools' idle() dry the nib in air
  blot:       iw_sim_advance(t); iw_fluid_blot(...)
  stroke:     samples = sample_stroke(ev, p);  iw_stroke_run(tool, samples)
                for each sample i:  clock = t_i; step fluid while (clock - t_fluid ≥ dt)
                                    tool.footprint(prev, cur, dt, fp) → iw_fluid_apply(fp)
                                    tool.after(fp, picked_up)
final: iw_sim_advance(duration + settle); iw_render(...)
```

* Ink is **deposited** and **picked up** at stamp rate, every sample.
* The fluid physics runs at substep rate on **active tiles only**: absorption, spreading, feathering, evaporation, pigment transport and binding.
* Strokes over wet ink therefore see the true wetness at that moment, which gives smear, pickup and bleeding.
* Drying continues **during** a stroke, because the fluid steps inside `iw_stroke_run`.
* **Fast-forward.** Once the surface film is gone, Team C may take large analytic steps by returning a large `iw_fluid_max_dt`, up to `dt_idle_max = 0.25 s`. Tiles with nothing mobile **deactivate**. A 30 s wait over a dry page costs nothing.

## 7. Sparse tiles and threading

* `iw_sim_tile_paper` generates paper on first touch. `iw_sim_tile_wet` also allocates the wet fields, the first time ink lands in that tile.
* `iw_sim_mark_active` makes a tile part of the fluid step. Team C clears `IW_TF_ACTIVE` when nothing in the tile can move.
* Untouched tiles are **never stored**. At render time their paper is generated **transiently** per tile.
* **Seamlessness.** `iw_paper_generate_tile` must be a pure function of (params, seed, tile coordinates). Anything that crosses tile edges, such as fibers longer than a tile, is generated by hashing global cell coordinates and visiting neighbouring cells. It is called from parallel render loops, so it must be thread-safe and allocation-free, apart from its own malloc and free.
* **Stencils.** `iw_tile_gather_halo(s, t, kind, field, fill, out)` copies a `(64+2·IW_HALO)²` window. Pre-ensure neighbour paper (serial) before an `omp parallel` region: gathers on un-generated paper allocate memory, so they are **serial-only**.
* **Threads.** OpenMP with `num_threads(s->cfg.threads)`, never more than 2. Parallelise over tiles with `schedule(dynamic)`. A tile's own fields may be written only by the thread that owns that tile. Neighbour updates such as spreading fluxes go through double buffers (gather, compute, then write back serially or in two colour passes).

## 8. Shading: the scanner model (core)

For each sim pixel: `R_c = paper_c · 10^(−OD_c) + 0.04 · sheen`.

* `paper_c` is Team B's linear RGB of the bare sheet, including relief lit from `light_dir`. Flatbed scanners light from one side at about 45°, so tooth shows as a faint emboss.
* `OD_c` is Team C's per-channel optical density of everything on and in the paper, at the current time. Iron-gall ageing, wet sheen and dye-under-fiber attenuation are part of it.
* The core then supersamples, adds scanner noise (σ = 0.004 linear), sRGB-encodes, applies a 4×4 ordered dither and quantises to 8 bits.
* MTF blur (σ 0.35 px) is a core TODO; it needs halos across tile seams.
* Render rows are processed in parallel by tile. Grey output is available with `--gray`.

## 9. Interfaces

### 9.1 C (src/inkwell.h is authoritative)

* **Sim and tiles**: `iw_sim_create/destroy`, `iw_sim_tile[_paper|_wet]`, `iw_sim_gather/scatter`, `iw_tile_gather_halo`, `iw_sim_paper_at/wet_at` (bilinear), `iw_sim_mark_active`, `iw_sim_active_tiles`, `iw_sim_advance`.
* **Parameters** cross the ABI as `iw_kv{key, val}` lists, already unit-converted. Each module parses them into a private struct with `iw_kv_get(kv, n, "name", default)`. A team that adds a parameter touches only its schema module and its C file, never the header.
* **Paper (B)**: `iw_paper_set(s, kv, n)`, `iw_paper_generate_tile(s, t)`, `iw_paper_appearance_tile(s, t, light_dir, rgb_lin[3·4096])`.
* **Fluid (C)**:
  * `iw_ink_parse(ink, kv, n)` and `iw_fluid_apply(s, fp, dt) → µL picked up`
  * `iw_fluid_step(s, dt)` and `iw_fluid_max_dt(s)`
  * `iw_fluid_blot(s, x0, y0, x1, y1, MPa, s, absorbency)`
  * `iw_ink_optics_tile(s, t, od_rgb[3·4096], sheen[4096])`
* **Tools (D, E)**: a `const iw_tool_vt` per type, already registered in `iw_tools.c` under its NIB type name.
  * `create(s, kv, n)` returns private state; `destroy`.
  * `load(st, s, ink, depth_mm, dwell_s, wipe)` handles dip and refill.
  * `pen_down(st, s, first_sample)` and `pen_up(st, s, last_sample)`.
  * `footprint(st, s, prev, cur, dt, fp) → 0/1` is the heart of a tool.
  * `after(st, s, fp, picked_ul)` takes back ink picked up and contaminates the tool.
  * `idle(st, s, dt)` dries the tool in air between strokes.
  * `query(st, key, &out)` exposes state to tests.
* **Footprint contract** (`iw_footprint`): the tool calls `iw_fp_begin(fp, x0, y0, w, h)` over a global sim-pixel rect, then fills these arrays:
  * `flow`: µm of wet ink deposited in **this step**. The tool owns volume conservation: Σ flow · p² · 10⁻³ µL equals the reservoir drop.
  * `pressure`: contact pressure in MPa, which Team C uses to squeeze film and compress tooth.
  * `pickup`: fraction 0..1 of the existing surface film taken up this step.
  * `drag`: fraction 0..1 of the surface film smeared by `(sx, sy)` mm.

  It also sets `ink_id`, `pig_scale` and `dye_scale` (for filtering felts and dried-out pens) and `solvent_only` (clear solvent, for blender or dried tips). Rasterisers: `iw_fp_ellipse`, `iw_fp_polygon` (anti-aliased with 4×4 subsamples), `iw_fp_sum`, `iw_fp_scale`. Tools may write the arrays directly.
* **Contact with tooth**: tools sample `iw_sim_paper_at(s, IW_P_HEIGHT, px, py)` to decide which pixels a rigid tip touches. Dry-brush, skipping and railroading come from here.
* **Output**: `iw_render(s, shade_params, ox0, oy0, ow, oh, uint8 out)`.

### 9.2 Python

```python
from inkwell import nib, schema
from inkwell.render import build, render_file
from inkwell.sim import Sim
doc = nib.load("p.nib")                  # NIB or .json -> canonical dict (A)
nib.dumps_json(doc); nib.from_json(text) # canonical I/O (A)
s = build(doc, dpi=None)                 # run all events -> Sim (core)
img = s.render(supersample=1, gray=False, region=None)  # HxWx3 uint8
s.field("film" | "dep_pig" | "height" | ...)  # float32 copy, for tests (names in _lib.py)
s.query(tool_handle, "reservoir")
render_file("p.nib", "out.png", dpi=None, supersample=1, settle=None)
schema.resolve(params, presets, base, overrides, what)  # canonical values
schema.tool_types()  # {type: ToolType(params, presets, default_preset, owner)}
from inkwell.nib.interp import sample_stroke  # canonical stroke -> (n,13) samples
from inkwell.draw import Page                 # (F) emits NIB text
```

CLI: `python3 -m inkwell render|check|json|schema|types`.

## 10. Performance budget

Target: **an A4 page at 400 dpi (3307×4677 = 15.5 Mpx) of dense comic inking in under 60 s wall on 2 cores, with peak RAM under 1.2 GB.**

| stage | budget | notes |
|---|---|---|
| parse, compile, sample (Python and numpy) | 3 s | about 3,000 strokes; sampling is vectorised |
| tool footprints and deposit (C) | 15 s | about 10⁷ stamps at about 1.5 µs each. Tools must not allocate per stamp; reuse `fp`. |
| fluid steps (C, active tiles) | 25 s | about 200 active tiles typical × 4 ms substeps. Large steps once the film is gone. |
| paper generation (C) | 8 s | 15.5 Mpx at about 0.5 µs/px across 2 threads; transient for untouched tiles |
| shading and encode | 5 s | |
| PNG write | 4 s | Pillow, no `optimize` |

Memory: a touched tile costs (9 + 13) × 4 B × 4096 = 90 KB, so an A4 page
fully touched is about 1.3 GB. Typical comic pages touch 30–60% of tiles.
Fully dry tiles may later be compacted (core TODO). Each team keeps a
per-stage micro-benchmark in its tests (marked `slow`), and `make test` stays
under 30 s in total.

## 11. Simulated providence

The render host samples its Unix epoch in nanoseconds. Optional entropy
adds 16 bytes from the OS. One mixed root gives the sheet, NIB expressions,
drawing hand and named streams their variation. This happens at the boundary
of the job. No inner loop samples a clock. Native tools, paper, fluid,
blotting, scanner noise and dithering inherit the effective sheet seed.
See [Release Two](docs/RELEASE_TWO.md) for mode selection, scope and tests.

Dry pigment and stain have independent per-pixel optical coats. A sparse
arena in each affected tile stores ink identity, deposition age, binder,
surface pigment, absorbed stain and rewetting dose. The active fluid is
one mixture. Density is computed per coat, then summed in transmission.
The 13 active wet fields are unchanged. Public gathers of settled pigment,
stain and binder include the underlying coats. The original memory figures
above exclude the additional heads and dynamic coat storage.

## 12. Physics map (who models what)

* **Paper (B)**: fiber network, then `FIBER`, `ORIENT`, `HEIGHT` (felting, calendering and tooth spectra per preset), `ABSORB`, `SIZING` and `CAPACITY` (porosity, thickness, sizing), and `ALBEDO`.
* **Fluid (C)**:
  * thin-film spreading: lubrication `∂h/∂t = ∇·(h³/3μ ∇p)`, with pressure from surface tension and pinning at the contact line on sized paper
  * Lucas–Washburn uptake `dA/dt = S²/2A`, scaled by sizing and pressure
  * anisotropic wicking through the K tensor, plus feathering along fibers
  * evaporation that is faster at the contact line (coffee ring and edge darkening), with pigment advection toward the edge
  * dye penetration against pigment filtration at pores (by particle size)
  * binder skinning and a tack curve over time; pickup and smear from footprints
  * blotting, iron-gall oxidation darkening with `age_tau`, and the optical model
* **Nibs (D)**:
  * tine beam bending (splay from force) and capillary bridge stability (railroading)
  * reservoir and feed; the upstroke catch on fibers (from `ORIENT` and `HEIGHT`) and the spatter it releases
  * broad-edge projection; quill cut shape, flex and wear; technical-pen tilt limits
* **Brush, felt, ball (E)**:
  * bristle clumps as damped elastic rods, belly and tip, splitting as ink depletes, and dry brush on tooth
  * felt Darcy flow with a saturation ODE and chisel geometry
  * ball rolling with friction, flow per revolution, starvation at speed, skipping on tooth, and start-of-stroke blobs and goop
* **Library (F)**: everything an illustrator needs to *write* NIB well.
