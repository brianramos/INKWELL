# 2.1.0

## Changes to existing scores

* All earlier strokes count when rendering a rectangle. Existing NIB programs
  need no edits. Region jobs formerly used as cheap simulations may now need
  the same memory and time as a whole page. Save a full PNG once and use
  `inspect` for multiple windows in that impression.
* Region endpoints now round on the actual page grid, including a partial
  final pixel at the edges. A region can differ in size by one pixel from
  older output. Out-of-bounds requests return an error. The internal
  stroke-pruning helper `crop_doc` has been removed.
* Default epoch variation and optional kernel entropy are unchanged. The two
  brush options default to zero. A PNG records its page geometry and mode.
  Existing scans without those tags can be read using their embedded dpi or
  an explicit `--dpi` override. Files are single-impression records.
* The agent brief, four-critic harness, Fieldnotes, original panel set,
  directional and timed Bristol cards and inspection controls travel with the
  source. The instrument is separate from the comic production archive.
  No binary build is required to read the specimen set or the field notes.

## Validation and limits

The release checks include a fresh C rebuild, fixed-control RGB equality for
both sixth-pull crops, a nested saved detail, a random stroke inside an
entropy session, RGB and gray supersampling, invalid regions, optional brush
direction, variable contact and a local review packet round trip.

On the test host the extended two-thread fluid speed check exceeded its
15 ms per 200 active tiles target. An initial run took 19.6 ms. The same
budget was also missed by the preceding build on this host. This check is in
`make test-all`. No timing threshold has been relaxed. Use `make test` for
the normal suite. For machine comparisons, run benchmarks without other work.

Use final mode to assess liquid transport. Direction is easiest to see before
the mark cures, with a lightly tinted wash. On a dry line the effect can be
subtle. No physical calibration, stable frame rate or real-time simulation is
claimed.

## Gallery distribution

This repository pairs the 2.1.0 engine with both artist collections, three
pressure profiles under fixed providence, and an interactive overview. The C engine and NIB
reader are unchanged. In the packaging environment all 316 standard tests and
eight of nine optional tests passed. The isolated fluid timing test measured
about 34.1 ms per 200 active tiles against the 15 ms target on that machine.
This measurement depends on the host. See [gallery setup](docs/PAGES.md).
