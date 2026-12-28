# NIB v0 — the INKWELL stroke markup language

NIB describes **one sheet of paper, the inks and tools on the desk, and every
physical event that happens to the sheet over time**: dipping, waiting,
stroking, blotting, turning the paper. A NIB file is a performance, not a
picture. Every stroke happens at a real time, and ink dries between and during
strokes.

Owner: **Team A** (§1–8). Parameter tables in §9 are generated from the schema
modules (`python3 -m inkwell schema`); those modules are the source of truth,
and each team updates its own rows. **Every ` ```nib ` block in this file is a
complete file that compiles** (`tests/test_nib_docs.py` checks it), so you can
copy any of them as a starting point.

```nib
nib 0
page size=(120mm, 60mm) dpi=400 seed=12 title="ep1 p3"
paper sheet = bristol-vellum { tone=#f4efe2 grain=90deg }
ink   black = india
tool  g     = nikko-g { stiffness=1.4N/mm }
hand  tilt=40deg az=30deg
dip g black depth=3mm dwell=0.4s
stroke {
  @0.00 x=20 y=30 F=0.05N
  @0.12 x=31 y=26 F=0.9N
  @0.35 x=52 y=33 F=0.1N
}
path "M 20 40 C 30 30, 45 50, 60 40" duration=0.6s F=[0:0.05 0.4:1.0 1:0.02]
wait 2s
```

Tools: `python3 -m inkwell.nib check FILE` (errors and warnings),
`... json FILE` (canonical JSON), `... fmt FILE` (canonical NIB),
`... roundtrip FILE`; and `python3 -m inkwell render FILE -o OUT.png`.

---

## 1. Lexical structure

| element | form | notes |
|---|---|---|
| whitespace, newlines | ignored | Statements are self-delimiting: a statement's properties may continue on the next lines. `;` and `,` are optional separators; `;` ends a statement explicitly. |
| comment | `# text` · `// text` | `#` followed by 3 or 6 hex digits and a word boundary is a **colour**, not a comment (`#bad idea` is a colour then a name: write `# bad idea`). |
| number | `12`, `-0.5`, `1e-3`, `.25` | Must be finite. |
| quantity | a number immediately followed by a unit: `3mm`, `40deg`, `0.6N`, `9mPa*s`, `50%`, `2.5mm/s`, `8um/s^0.5` | No space before the unit. The unit must exist (`2sec` is an error that suggests `s`). |
| string | `"..."` | Escapes `\"` `\\` `\n` `\t` `\uXXXX`. Strings close on the same line. |
| colour | `#f4efe2`, `#fff` | sRGB. |
| identifier | `[A-Za-z_][A-Za-z0-9_.-]*` | Hyphens and dots are allowed (`bristol-vellum`, `rotate-paper`); a trailing `-` or `.` is not part of it. |
| variable | `$name` | Defined by `let`, macro parameters, `repeat ... as name`, or built in (§3.3). |
| keyframe marker | `@` | Valid only inside `stroke { }`. |

**Signs and minus.** A `-` or `+` written directly before a digit is a *sign*
when it starts a value: after `=`, `(`, `[`, `,`, `:`, an operator, or after a
space that follows a value. So `rows=[0 10 -5]` is three numbers. Written
between two values without spaces (`$x-4mm`, `3-2`) or with a space after it
(`3 - 2`) it is *subtraction*. `(3 -2)` is an error that tells you to write
`(3 - 2)`. Unicode minus signs, curly quotes and `×` are rejected with a hint.

**Reserved keywords** start statements and cannot name objects: `nib page paper
ink tool use dip refill wipe wait blot rotate-paper hand stroke path group
include macro call let seed at meta repeat`. A keyword followed by `=` is a
property name, as in `ink=black`.

## 2. Grammar (EBNF)

```text
file        = header , { statement } ;
header      = "nib" , NUMBER ;                       (* must be 0, and first *)

statement   = page | define | use | dip | refill | wipe | wait | at | blot
            | rotate | hand | stroke | path | group | include | macro | call
            | let | seed | meta | repeat | ";" ;

page        = "page" , { prop } ;
define      = ( "paper" | "ink" | "tool" ) , IDENT , [ "=" , IDENT ] , ( block | { prop } ) ;
use         = "use" , { prop } ;                     (* paper= tool= ink= *)
dip         = "dip"    , [ value , [ value ] ] , { prop } ;   (* TOOL INK depth= dwell= wipe= at= *)
refill      = "refill" , [ value , [ value ] ] , { prop } ;   (* TOOL INK amount= dwell= at= *)
wipe        = "wipe"   , [ value ] , { prop } ;               (* TOOL amount= at= *)
wait        = "wait" , value , { prop } ;            (* duration [at=] *)
at          = "at" , value ;                         (* absolute clock, >= now *)
blot        = "blot" , { prop } ;                    (* rect= pressure= dwell= absorbency= at= *)
rotate      = "rotate-paper" , [ value ] , { prop } ;   (* about= to= at= *)
hand        = "hand" , { prop } ;
stroke      = "stroke" , { prop } , "{" , { keyframe | prop } , "}" ;
keyframe    = "@" , value , { prop } ;
path        = "path" , STRING , { prop } ;
group       = "group" , { prop } , "{" , { statement } , "}" ;
include     = "include" , STRING ;
macro       = "macro" , IDENT , "(" , [ param , { "," , param } ] , ")" , "{" , { statement } , "}" ;
param       = IDENT , [ "=" , value ] ;
call        = "call" , IDENT , [ "(" , [ arg , { "," , arg } ] , ")" ] ;
arg         = value | prop ;                         (* positional first, then name=value *)
let         = "let" , IDENT , "=" , value ;
seed        = "seed" , value , { prop } ;            (* N [at=] *)
meta        = "meta" , { prop } ;
repeat      = "repeat" , value , [ "as" , IDENT ] , "{" , { statement } , "}" ;

block       = "{" , { prop | "," | ";" } , "}" ;
prop        = IDENT , "=" , value ;
value       = sum , [ ":" , sum ] ;                  (* u:v is a profile point *)
sum         = product , { ( "+" | "-" ) , product } ;
product     = atom , { ( "*" | "/" ) , atom } ;
atom        = QUANTITY | NUMBER | STRING | COLOUR | VARIABLE | IDENT
            | IDENT , "(" , [ arg , { "," , arg } ] , ")"      (* function, no space before "(" *)
            | "(" , value , ")"                                (* expression *)
            | "(" , value , "," , value , { "," , value } , ")"  (* tuple *)
            | "[" , { value } , "]"                            (* list / profile *)
            | block                                            (* dict *)
            | ( "-" | "+" ) , atom | "true" | "false" ;
```

Positional arguments are values that are not keywords and not followed by `=`.
Each statement takes at most the number shown; an extra value is an error that
quotes the statement's usage. A property is given once per statement. Inside a
stroke block, the stroke properties (`tool ink interp at gap frame seed cols
rows`) may appear before or between keyframes.

## 3. Values, units and expressions

### 3.1 Units

A bare number takes the parameter's **base unit**. A quantity is converted
from its own unit. A unit of the wrong kind is an error that lists the right
ones (`viscosity=3mm`: "unit 'mm' is a length unit, not a viscosity unit").

| kind | base (NIB-JSON) | accepted | C ABI |
|---|---|---|---|
| length | mm | mm cm m in pt um µm nm | mm |
| time | s | s ms min h | s |
| force | N | N mN cN gf kgf | N |
| angle | deg | deg ° rad mrad turn grad | **rad** |
| viscosity | mPa·s | mPa*s mPa·s mPas cP Pa*s Pa·s P | mPa·s |
| tension | mN/m | mN/m dyn/cm N/m | mN/m |
| volume | µL (= mm³) | uL µL ul nL pL mL ml mm3 | µL |
| speed | mm/s | mm/s cm/s m/s in/s | mm/s |
| acceleration | mm/s² | mm/s2 m/s2 g | mm/s² |
| pressure | MPa (= N/mm²) | MPa kPa Pa N/mm2 bar | MPa |
| stiffness | N/mm | N/mm N/m gf/mm | N/mm |
| rate | µm/s | um/s µm/s nm/s mm/s | µm/s |
| sorptivity | µm/√s | um/s^0.5 µm/s^0.5 mm/s^0.5 | µm/√s |
| weight | g/m² | gsm g/m2 | g/m² |
| density | g/cm³ | g/cm3 kg/m3 g/mL | g/cm³ |
| ratio | fraction | bare number or `%` | fraction |
| colour | `#rrggbb` sRGB | `#rgb` `#rrggbb` | linear RGB as `name_r/_g/_b` |
| enum | name | listed per parameter | index (float) |

### 3.2 Expressions

Arithmetic works on numbers and quantities and keeps units:

* `+` `-`: equal kinds, converted to the left operand's unit (`1cm + 4mm` is `14mm`), or one side plain.
* `*`: a plain number on at least one side (`2 * 3mm`).
* `/`: `3mm / 2` is `1.5mm`; `1in / 1mm` (same kind) is the plain `25.4`.
* Functions: `sin cos tan` (take angles; a bare number is degrees), `asin acos atan atan2` (return deg), `sqrt abs floor ceil round(x[, step]) min max hypot clamp(x, lo, hi) lerp(a, b, t) mod(x, m)`, and `rand(lo, hi)`: a uniform number derived from the current providence session and the authored seed. See [Release Two](RELEASE_TWO.md).

### 3.3 Variables

`let name = value` defines `$name` in the current scope. Built-ins: `$now` (the
clock, s), `$page_w`, `$page_h` (mm), `$pi`.

```nib
nib 0
page size=(100mm, 60mm) seed=3
ink k = india
tool g = maru
dip g k
let r = 12mm
let cx = ($page_w / 2)
repeat 12 as i {
  let a = ($i * 30deg)
  stroke { @0 x=$cx y=30 F=0.05  @0.15 x=($cx + $r * cos($a)) y=(30 + $r * sin($a)) F=0.6 }
}
stroke { @0 x=(10mm + rand(0mm, 2mm)) y=50 F=0.2  @0.3 x=(1cm + 8cm) y=50 F=0.4 }
```

### 3.4 Profiles

Profiles describe a channel along a path as a function of normalised arc
length `u ∈ [0,1]`:

* a constant: `F=0.6N`
* piecewise-linear points: `F=[0:0.05 0.3:1.0 0.8:0.6 1:0]`, with `u` in 0..1 and values in the channel's unit
* `const(v)`, `linear(a, b)`
* `taper(in, out, peak, base)`: smoothstep ramp-in over the first `in` of the length and ramp-out over the last `out` (named arguments work: `taper(in=0.1, out=0.3, peak=0.9N)`)
* speed shapes for `speed=`: `ease`, `ease-in`, `ease-out`, `ease-in-out`, `flat`. They are relative: with `duration` they are rescaled to fit it, without it their peak is `hand speed`.

## 4. Coordinates and angles

* **Paper frame.** Origin at the sheet's top-left corner. `+x` points right and `+y` points **down** the page, in mm, as in SVG.
* **Angles in the paper plane** are measured from `+x` toward `+y`. That is clockwise as seen, like SVG `rotate()`.
* **`tilt`** is the angle between the pen axis and the paper normal: 0 is vertical; 60deg is a very low brush. It must be in 0..90; 85deg and more is warned.
* **`azimuth`** (`az`) is the direction from the tip toward the hand, projected on the desk. A right-hander usually holds about 30deg, with the pen leaning right and toward the body. A left-hander holds about 150deg (`hand handed=left`). Azimuth and rotation interpolate the short way round (350deg to 10deg passes 0deg).
* **`rotation`** (`rot`) is the barrel roll about the pen's own axis. At 0 the nib's top face points away from the paper and both tines touch evenly. Positive values roll clockwise, seen from the hand end.
* **Broad nibs.** The edge orientation follows from `azimuth` and `rotation`; for a vertical pen it is `azimuth + 90deg + rotation`. Calligraphers' "pen angle 30°", meaning the edge rises to the right, corresponds to an edge direction of `-30deg` in this convention.
* **`z`** is the tip height above the mean paper surface in mm. A key that gives `z` but no `F` means "use z": the tool converts depth to force (`z ≤ 0` pressed, `z > 0` lifted). NIB-JSON writes that as `F = -1`, and you may write `F=-1` yourself.

`rotate-paper A` turns the sheet on the desk by A, clockwise and positive.
Stroke positions stay in paper coordinates. Azimuth is a **desk** quantity, so
the compiler converts it: `az_paper = az_desk - total_rotation`. With
`frame=desk` on a stroke or path, positions are given in desk coordinates too.
`group transform=` moves geometry only and never changes how the hand holds
the pen.

```nib
nib 0
page size=(100mm, 60mm)
ink k = india
tool b = broad-nib { width=2mm }
dip b k
hand az=30deg
rotate-paper 90deg about=(50, 30)
# drawn on the turned sheet: positions in desk coordinates, as the hand sees them
stroke frame=desk { @0 x=40 y=20 F=0.5  @0.4 x=60 y=20 F=0.5 }
rotate-paper to=0deg
```

## 5. Header and page

```nib
nib 0
page size=A4 orientation=landscape dpi=400 seed=7 title="..." author="..." episode=1 settle=30s
meta scene="median, night" take=3
```

| prop | value |
|---|---|
| `size` | `A3 A4 A5 A6 B4 letter tabloid comic card`, or `(w, h)` with lengths (each 0..2000 mm) |
| `orientation` | `portrait` or `landscape` (swaps w and h as needed) |
| `dpi` | simulation and output resolution, 50..2400. Defaults: 400 for pages, 600 for specimens. |
| `seed` | authored seed mixed into the current impression. A fresh render draws new variation by default. |
| `title author episode panel` | metadata, carried into the JSON |
| `settle` | extra drying time before the render (JSON `"settle"`) |

`page` must come before the first event. `meta key=value ...` adds free-form
metadata (`page.meta` in JSON).

## 6. Definitions: `paper`, `ink`, `tool`

```text
paper NAME [= BASE] { prop=value ... }    # BASE: a paper preset or an earlier paper
ink   NAME [= BASE] { ... }               # BASE: an ink preset or an earlier ink
tool  NAME [= BASE] { ... }               # BASE: a tool TYPE, a tool PRESET, or an earlier tool
tool  NAME { type=TYPE ... }              # the same as tool NAME = TYPE
```

Values resolve in this order: schema defaults, then the preset chain, then the
overrides. Every name, preset and parameter is checked, with "did you mean"
suggestions, and every value against the parameter's unit kind and range
(§9). The first `paper` defined becomes the sheet; `use paper=NAME` changes
that before the first stroke. With no paper defined, the sheet is
`bristol-vellum`. A tool's base fixes its **type**; a bare type such as
`tool b = brush` uses that type's default preset. Defining the same name twice
is allowed only with identical values (so a shared include can be included
twice); otherwise derive a new name.

```nib
nib 0
paper cold = watercolor-cold { grain=0deg sizing=0.5 }
ink   thick = india { viscosity=20cP tack=0.6 }
ink   thicker = thick { viscosity=40cP }
tool  g  = nikko-g { stiffness=1.4N/mm }
tool  g2 = g { catch=0.2 }
tool  b  { type=brush length=18mm }
```

**Paper presets** (Team B): `bristol-smooth bristol-vellum watercolor-hot
watercolor-cold xuan newsprint copy-80 marker-layout`.
**Ink presets** (Team C): `india sumi iron-gall ballpoint-paste gel
fineliner-pigment alcohol-marker`.
**Tool types and presets** (Teams D and E):

| type | presets |
|---|---|
| `pointed-nib` | `nikko-g zebra-g hunt-102 gillott-303 maru` |
| `broad-nib` | `speedball-c2 speedball-c4 brause-3mm mitchell-2` |
| `quill` | `goose crow swan` |
| `technical-pen` | `rapido-018 rapido-035 rapido-050 rapido-100` |
| `brush` | `sable-2 sable-6 synthetic-4 goat-large wolf-medium` |
| `felt` | `fineliner-005 fineliner-03 fineliner-08 brush-pen marker-bullet marker-chisel` |
| `rollerball` | `roller-05 gel-038 gel-07` |
| `ballpoint` | `bic-medium ballpoint-fine` |

Full parameter tables are in §9.

## 7. Events and the clock (the timeline)

The compiler keeps one clock `T`, starting at 0 s. Every event carries an
absolute start time `t` in NIB-JSON, and events never overlap. **Every event
statement accepts `at=TIME`**: an absolute start time, which must not be
before the clock (the time in between passes idly).

| statement | effect | time |
|---|---|---|
| `dip [tool] [ink] depth= dwell= wipe=` | Immerses the tool `depth` mm (default 3 mm) into the ink for `dwell` (0.4 s), then wipes on the jar rim. `wipe` 0..1 (0.3) is the fraction of excess removed. The tool is now loaded with this ink. | `t = T + hand.travel`, then `T = t + dwell` |
| `refill [tool] [ink] amount= dwell=` | Charges a cartridge or reservoir pen (felt, ball, technical). `amount` in µL; < 0 (default) fills it. | as for dip (dwell 1 s) |
| `wipe [tool] amount=` | Wipes the tool on a rag, removing that fraction (0.5) of its load. | `t = T` |
| `wait D` | Time passes: ink dries, absorbs and spreads, and tools dry in the air. | `T += D` |
| `at T1` | Waits until the absolute time `T1` (emits a `wait`). | `T = T1` |
| `blot rect=(x,y,w,h) pressure= dwell= absorbency=` | Presses blotting paper (0.02 MPa, 1 s, 1.0) on the rect and lifts the surface film. | `t = T + travel`, then `T = t + dwell` |
| `rotate-paper A [about=(x,y)] [to=A_abs]` | Turns the sheet on the desk (§4). | `T += 1 s` |
| `hand tilt= az= rot= F= lift= travel= speed= handed=right\|left` | Defaults for later strokes. `lift` is the pen-up gap before a stroke (0.15 s), `travel` is the time to reach the jar (0.6 s), `speed` is the default path speed (60 mm/s). | none |
| `use tool= ink= paper=` | Sets the current tool or ink, or picks the sheet. | none |
| `seed N` | Sets the local salt for subsequent rand() and tool variation. The paper stays in place. | `t = T` |
| `stroke ... { }`, `path "..."` | §8. `gap=` overrides `hand lift` for one stroke. | `t0 = T + gap`, then `T = t0 + duration` |

A stroke draws with the ink **loaded on its tool** by the last `dip` or
`refill`; `ink=` on a stroke is only a check, and a mismatch is a warning. A
tool that was never loaded draws dry (warning).

```nib
nib 0
page size=(80mm, 40mm)
ink k = india
tool g = nikko-g
tool f = fineliner-03
hand lift=0.2s travel=0.5s
dip g k                       # t = 0.5 s, the clock moves to 0.9 s
stroke { @0 x=10 y=10 F=0.1  @0.3 x=40 y=10 F=0.8 }   # t = 1.1 s
wait 2s
blot rect=(5, 5, 40, 10) pressure=20kPa dwell=0.5s
refill f k at=10s
stroke tool=f gap=1s { @0 x=10 y=30 F=0.4  @0.4 x=60 y=30 F=0.4 }
at 20s
stroke tool=f at=25s { @0 x=10 y=35 F=0.4  @0.4 x=60 y=35 F=0.4 }
```

## 8. Strokes

### 8.1 Keyframe form

```text
stroke [tool=NAME] [ink=NAME] [interp=MODE | interp={xy=.. F=.. z=.. tilt=.. az=.. rot=.. all=..}]
       [at=ABS_TIME | gap=TIME] [frame=paper|desk] [seed=N] [F= z= tilt= az= rot=] {
  @T  x= y= [z=] [F=] [tilt=] [az=] [rot=] [c1=(x,y)] [c2=(x,y)]
  ...
}
```

* `@T` is the time relative to the stroke start, in seconds (any time unit). Times must strictly increase; the first key is normally `@0` (the stroke is shifted so its first key is at 0). A stroke needs at least two keys.
* **Channels**: `x y` (length), `z` (length), `F` (force; aliases `force`, `pressure`), `tilt`, `az` (`azimuth`), `rot` (`rotation`). A channel missing from a key **holds** its previous value. Missing from the first key, it takes the stroke's own `F= z= tilt= az= rot=` if given, then the `hand` default, then the tool's `default_tilt` and `default_force`.
* **Force or height**: give `F` for a pen on paper (0..50 N; above 5 N is warned). `F=-1` or a key with `z` and no `F` means "use z" (§4).
* **Speed** comes from the keyframes: the pen is wherever the curve says at each time. Faster than 2 m/s between keys is warned.
* **Table form**, the same thing with less text (negative numbers need no parentheses):
  ```nib
  nib 0
  ink k = india
  tool g = nikko-g
  dip g k
  stroke cols=(t, x, y, F) rows=[ 0 10 10 0.1   0.2 30 12 0.8   0.4 50 10 0.05 ] { }
  ```

**Interpolation modes** (per channel; `interp=linear` sets `xy`; `all=` sets every channel):

| mode | definition (per key segment, u = (t − t₀)/h) |
|---|---|
| `linear` | straight line, constant speed |
| `step` | holds the previous key's value until the next key (for `xy` the pen jumps: warned) |
| `smooth` | smoothstep ease `3u² − 2u³`: the channel stops at every key |
| `catmull` | Catmull–Rom: Hermite with `m_i = (v_{i+1} − v_{i−1}) / (t_{i+1} − t_{i−1})` (real time spacing), one-sided at the ends |
| `monotone` | PCHIP (Fritsch–Carlson/Brodlie): never overshoots, flat at local extrema, so a force can never go negative |
| `bezier` | `xy` only: key *i*'s `c1` and `c2` are the cubic control points of the segment ending at key *i*. Missing handles are filled in with the catmull-equivalent ones (`c1 = P₀ + m₀h/3`, `c2 = P₁ − m₁h/3`), so canonical JSON always has explicit handles |

The defaults are `xy=catmull F=monotone z=monotone tilt/az/rot=smooth`.

```nib
nib 0
ink k = india
tool g = nikko-g
dip g k
stroke interp={xy=bezier F=linear} {
  @0   x=10 y=30 F=0.05
  @0.4 x=50 y=30 F=1.0 c1=(20, 5) c2=(40, 5)
  @0.7 x=70 y=20 F=0.1
}
```

### 8.2 Path shorthand

```text
path "SVG path data" [tool=] [ink=] [duration=TIME] [speed=PROFILE] [F=PROFILE] [z=PROFILE]
     [tilt=PROFILE] [az=PROFILE] [rot=PROFILE] [interp=..] [at=|gap=] [frame=] [seed=]
```

* Path data in mm supports `M L H V C S Q T A Z`, absolute and lowercase relative, implicit repetition and packed numbers (`M0,0l10-5.5.5`). `A` is a true elliptical arc (SVG endpoint parameterisation with out-of-range radius correction, packed flags such as `a5,5 0 0110,0` allowed). One path is one continuous pen-down stroke, so only one `M` is allowed; errors point at the exact character inside the string.
* Profiles run over normalised arc length (§3.4).
* **Timing**: `speed` (mm/s, default `hand speed`) integrates to the timing. With `duration`, the speed profile is rescaled to fit it, so `speed=ease duration=0.6s` works.
* The compiler expands a path to keyframes about 0.5 mm apart, plus one at every corner (tangent break), interpolated with `xy=catmull`, so canonical JSON never contains paths.

```nib
nib 0
page size=(100mm, 60mm)
ink k = india
tool g = nikko-g
dip g k
path "M 10 30 C 25 15, 40 45, 55 30 S 75 20, 80 27" duration=0.7s F=[0:0.05 0.3:1.0 0.7:0.6 1:0.02]
path "M 20 50 A 12 6 20 1 1 44 50" speed=ease duration=0.9s F=taper(0.15, 0.3, 0.9N, 0.05N) tilt=linear(35deg, 50deg)
path "M 60 45 h 20 v 8 h -20 z" speed=40mm/s F=0.5N
```

### 8.3 Groups, macros, includes, variables, repeat

```nib
nib 0
page size=(120mm, 60mm)
ink k = india
tool g = maru
dip g k
let w = 4mm
macro dash(x, y, len=8mm) { stroke { @0 x=$x y=$y F=0.05  @0.2 x=($x + $len) y=$y F=0.4 } }
call dash(10, 20)                      # positional
call dash(x=10, y=26, len=5mm)         # or named
group transform="translate(40, 0) rotate(5) scale(0.5)" { call dash(0, 0) }
group transform=[translate(60mm, 30mm), rotate(-10deg)] {
  repeat 5 as i { call dash(0, ($i * 3mm), len=($w * 2)) }
}
include "std/marks.nib"
call hatch(90, 10, 20mm, n=6, angle=30deg)
```

* **Scopes.** `group`, `repeat` iterations and macro calls each open a scope; `let`s inside do not leak out. Macro bodies see their parameters and the variables visible **where the macro was defined** (lexical scope), never the caller's locals. Macros are defined in scope too. Recursion is limited to 40 levels and expansion to 200,000 statements.
* **`call NAME(...)`**: positional arguments first, then `name=value`. Defaults are evaluated in the macro's scope. Errors inside a macro carry a note naming the call site.
* **`group transform=`**: an SVG-style string (`translate rotate(a [cx cy]) scale skewX skewY matrix`, units allowed) or a list of calls. The list applies left to right as in SVG: `translate(...) rotate(...)` rotates first, then translates. `scale()` changes geometry, never tool size; transforms never change how the pen is held.
* **`repeat N [as i] { }`** runs the body N times (0..100000) with `$i` = 0..N−1.
* **`include "file"`** inserts a file's statements in the current scope (definitions, macros and `let`s stay visible). Search order: the including file's directory, then each directory of `$INKWELL_PATH`, then the standard library. `std/NAME` names a standard include directly. Including a file from itself, directly or not, is an error that shows the chain.

**Standard includes** (`inkwell/nib/stdlib/`):

| file | provides |
|---|---|
| `std/racks.nib` | inks `black` (india), `sumi-black`, `gall`; tools `g-pen` (nikko-g), `maru-pen`, `crow` (hunt-102), `round` (sable-2), `big` (sable-6), `liner` (fineliner-03), `liner-05`, `tech` (rapido-035) |
| `std/marks.nib` | macros `dot(x, y, F, dwell)`, `tick(x, y, len, angle, F, dur)`, `hatch(x, y, len, n, spacing, angle, F, dur)`, `crosshatch(x, y, len, n, spacing, angle, F, dry)`, `stipple(x, y, w, h, n, F)` |

```nib
nib 0
page size=(60mm, 40mm) seed=9
include "std/racks.nib"
include "std/marks.nib"
dip maru-pen black
call crosshatch(20, 8, 16mm, n=6, spacing=1mm)
call stipple(36, 6, 20mm, 12mm, n=30)
dip round black
call tick(10, 32, len=25mm, angle=-5deg, F=1.2N, dur=0.3s)
```

### 8.4 NIB-JSON, the canonical form

`python3 -m inkwell json page.nib` prints it, and `inkwell.nib.from_json`
reads it back. The renderer consumes **only** this form. It has includes
inlined, macros, groups, repeats and paths expanded, every key channel
explicit, all values in base units (angles in degrees) and absolute event
times. Its JSON Schema is `docs/nib.schema.json`.

```json
{"nib": 0,
 "page": {"width": 90.0, "height": 50.0, "dpi": 400.0, "seed": 7, "title": "..."},
 "sheet": "sheet",
 "papers": {"sheet": {"base": "bristol-vellum", "params": {"tooth": 0.4, "tone": "#f5f1e6", "...": 0}}},
 "inks":   {"black": {"base": "india", "params": {"viscosity": 9.0, "...": 0}}},
 "tools":  {"g": {"type": "pointed-nib", "base": "nikko-g", "params": {"stiffness": 1.4, "...": 0}}},
 "events": [
   {"op": "dip", "t": 0.6, "tool": "g", "ink": "black", "depth": 3.0, "dwell": 0.4, "wipe": 0.3},
   {"op": "stroke", "t": 1.2, "tool": "g", "ink": "black",
    "interp": {"xy": "catmull", "F": "monotone", "z": "monotone", "tilt": "smooth", "azimuth": "smooth", "rotation": "smooth"},
    "keys": [{"t": 0.0, "x": 10.0, "y": 14.0, "z": 0.0, "F": 0.02, "tilt": 40.0, "azimuth": 30.0, "rotation": 0.0}, "..."]},
   {"op": "wait", "t": 3.1, "dt": 1.5},
   {"op": "blot", "t": 5.0, "rect": [0, 0, 20, 10], "pressure": 0.02, "dwell": 1.0, "absorbency": 1.0},
   {"op": "rotate-paper", "t": 6.0, "angle": 30.0, "total": 30.0, "about": [45.0, 25.0]},
   {"op": "refill", "t": 7.0, "tool": "fl", "ink": "black", "depth": 0, "dwell": 1.0, "wipe": 0, "amount": -1},
   {"op": "wipe", "t": 8.0, "tool": "fl", "amount": 0.5},
   {"op": "seed", "t": 8.0, "seed": 42}
 ],
 "duration": 10.3,
 "warnings": ["page.nib:12:3: ..."]}
```

Optional keys: `"seed"` on a stroke, `"settle"` at the top level (extra drying
time before the render), `"c1"`/`"c2"` on bezier keys, `page.meta`, `author`,
`episode`, `panel`.

* **`nib.from_json(obj_or_text)`** validates everything and reports every problem with its JSON path (`events[3].keys[1].F: expected a number`): structure and types, ops, references to tools and inks, key times (strictly increasing from 0), interpolation modes, non-overlapping event times, and every parameter, re-resolved against the live schemas (new parameters get their defaults). It never mutates its input.
* **`nib.dumps_nib(doc)`** pretty-prints canonical JSON back into NIB: parameters as differences from their preset, every event pinned with `at=`, strokes in table form (keyframe form when they have bezier handles), and azimuths converted back to the desk frame. NIB → JSON → NIB → JSON is a **fixed point** (apart from `warnings`, whose positions refer to the source), and `dumps_nib` itself is idempotent. `python3 -m inkwell.nib fmt FILE` and `roundtrip FILE` expose it.

### 8.5 Errors and warnings

All errors of a file are reported together (at most 20), each as
`file:line:col: error: message`, the source line with a caret under the exact
characters, and a `hint:` with the fix; "did you mean" suggestions cover
keywords, parameters, presets, tools, inks, units, variables, macros,
interpolation modes and include files. Errors inside macros and includes carry
a `note:` naming the call site. Syntax errors are reported first; then the
whole file is compiled, and a failed definition does not cause follow-up
errors where it is used.

```text
hello.nib:8:26: error: unknown pointed-nib tool parameter 'stifness' (did you mean stiffness?)
    8 | tool  g     = nikko-g { stifness=1.4N/mm }
      |                         ^~~~~~~~
  hint: pointed-nib tool parameters: tine_length tine_width stiffness ...
hello.nib:3:27: error: ink viscosity: unit 'mm' is a length unit, not a viscosity unit (use one of: mPa*s, ...)
```

**Warnings** (in `doc["warnings"]` as `file:line:col: message`; the file still
compiles): force above 5 N, pen speed above 2 m/s, tilt of 85° or more, a
stroke outside the sheet, a tool never loaded, a tool wiped clean
(`wipe amount=1`), a dip pen idle for longer than it stays wet (90 s for nibs,
120 s for quills, 300 s for brushes), `ink=` on a stroke that differs from the
loaded ink, a tool with `reservoir=0`, an ink a tool cannot hold (paste in a dip
pen or felt, liquid ink in a ballpoint, paste in a rollerball), `dip` on a
cartridge tool or `refill` on a dip tool, `c1`/`c2` without bezier, and
`xy=step`. `nib.check(text)` returns `(doc, errors, warnings)` without raising.

### 8.6 Sampling (for renderer authors)

`inkwell.nib.interp.sample_stroke(event, px_mm)` turns a canonical stroke into
the C runner's samples (columns `t x y z F tilt azimuth rotation vx vy ax ay
flags`, angles in radians, `t` absolute, velocities and accelerations
analytic). Consecutive samples are **at most 0.3 sim px and 2 ms apart**,
guaranteed by construction: each segment is a cubic Bézier whose speed is at
most 3× its longest control edge per unit parameter, and each segment gets
enough uniform-in-time samples for that bound. 10⁵ keys sample in about 0.4 s.
`interp.evaluate(event, times)` evaluates the channels at arbitrary times.

---

## 9. Parameter tables (generated; base units)

Every tool type also accepts the **common tool parameters** `reservoir`
(µL), `default_tilt`, `default_force`, and the stub-only `stub_flow`,
`stub_flex` and `stub_radius`. Each team deletes its type's stub parameters
once a real model lands.

### paper
| param | kind (base unit) | default | range | meaning |
|---|---|---|---|---|
| `tooth` | ratio () | 0.5 | 0..1 | perceived roughness 0 (plate) .. 1 (rough watercolour): mix of tooth/felt vs fiber relief |
| `tooth_height` | length (mm) | 0.006 | 0..0.3 | RMS surface relief (mm) of the HEIGHT field; 0.002 plate .. 0.06 rough |
| `tooth_scale` | length (mm) | 0.25 | 0.01..10 | dominant tooth / felt-mark wavelength (mm) |
| `grain` | angle (deg) | 0.0 | -180..180 | machine direction of fibers, paper frame (deg) |
| `grain_strength` | ratio () | 0.3 | 0..1 | fiber alignment along grain: the orientation-tensor anisotropy |
| `fiber_length` | length (mm) | 1.2 | 0.1..30 | mean fiber length (mm): hardwood ~0.9, softwood ~2.5, cotton ~2.8, bast (xuan, kozo) 5-15 |
| `fiber_width` | length (mm) | 0.025 | 0.005..0.1 | mean fiber width (mm): cotton/bast ~0.015, hardwood ~0.02, softwood ~0.035 |
| `fiber_density` | ratio () | 1.0 | 0.05..3 | relative number of fibers in the visible surface layer |
| `fiber_curl` | ratio () | 0.35 | 0..1.5 | fiber curvature and kinks (rad/sqrt(mm) of the walk): stiff TMP 0.15, kraft 0.35, cotton 0.6 |
| `fiber_contrast` | ratio () | 0.05 | 0..1 | brightness scatter between fibers: bleached 0.02 .. mechanical pulp 0.35 |
| `fiber_wicking` | ratio () | 0.4 | 0..1 | how much single surface fibers steer capillary flow (feathering along fibers) |
| `formation` | ratio () | 0.3 | 0..1 | flocculation cloudiness (0 perfectly even) |
| `sizing` | ratio () | 0.7 | 0..1 | 0 waterleaf (blotting) .. 1 hard sized |
| `absorbency` | ratio () | 1.0 | 0..10 | multiplier on capillary sorptivity |
| `sorptivity` | sorptivity (um/s^0.5) | 8.0 | 0..200 | Lucas-Washburn coefficient of the unsized sheet (um/sqrt(s)) |
| `weight` | weight (gsm) | 120 | 10..850 | grammage (g/m2); with `scatter` sets opacity |
| `thickness` | length (mm) | 0.15 | 0.02..2 | caliper (mm) |
| `porosity` | ratio () | 0.5 | 0.05..0.95 | void fraction; capacity = thickness*porosity |
| `tone` | color (color) | #f4f1ea |  | paper colour (sRGB hex) |
| `brightness` | ratio () | 1.0 | 0.5..1.2 | albedo multiplier |
| `specks` | number () | 0.0 | 0..100 | dark inclusions (dirt, bark) per cm2 |
| `shives` | number () | 0.0 | 0..50 | unpulped fiber bundles (dark slivers along the grain) per cm2 |
| `laid` | ratio () | 0.0 | 0..1 | strength of laid-line texture (0 = wove) |
| `laid_spacing` | length (mm) | 1.0 | 0.3..5 | laid line spacing (mm); chain lines at 25x |
| `coating` | ratio () | 0.0 | 0..1 | clay coating: fills valleys, hides fibers, slightly brighter |
| `calender` | ratio () | 0.3 | 0..1 | calendering / hot pressing: flattens the peaks into plateaus |
| `felt` | ratio () | 0.0 | 0..1 | share of the tooth made of felt marks (cold press ~0.85) |
| `wire` | ratio () | 0.0 | 0..1 | forming-wire (fourdrinier) weave imprint strength |
| `wire_pitch` | length (mm) | 0.35 | 0.05..2 | forming-wire mesh pitch (mm) |
| `scatter` | number () | 45.0 | 1..200 | Kubelka-Munk light scattering coefficient (m2/kg): cotton 30, kraft 40, newsprint 55 |
| `backing` | ratio () | 0.75 | 0..1 | reflectance of what lies behind the sheet in the scanner (lid) |
| `seed` | count () | 0 | 0..2147483648 | extra seed mixed with the page seed |

presets: `bristol-smooth`, `bristol-vellum`, `watercolor-hot`, `watercolor-cold`, `watercolor-rough`, `xuan`, `newsprint`, `copy-80`, `marker-layout`, `laid`

### ink
| param | kind (base unit) | default | range | meaning |
|---|---|---|---|---|
| `viscosity` | viscosity (mPa*s) | 10 | 0.5..1000000.0 | low-shear viscosity (mPa*s); ballpoint paste ~1e4 |
| `surface_tension` | tension (mN/m) | 45 | 15..75 | surface tension (mN/m); water 72, alcohol ~22 |
| `density` | density (g/cm3) | 1.05 | 0.7..2 | g/cm3 |
| `pigment_load` | ratio () | 0.08 | 0..0.6 | volume fraction of pigment solids |
| `particle_size` | length (mm) | 0.0002 | 1e-05..0.01 | pigment d50 (mm); carbon black ~0.0001-0.0005 |
| `dye_fraction` | ratio () | 0.0 | 0..1 | fraction of colorant that is dissolved dye |
| `binder` | enum (enum) | shellac | none|shellac|gum-arabic|acrylic|resin|glycol|animal-glue | binder chemistry (sets tack curve, gloss, waterfastness) |
| `binder_load` | ratio () | 0.04 | 0..0.6 | volume fraction binder solids |
| `drying_rate` | rate (um/s) | 0.6 | 0..100 | free-film evaporation rate (um/s) at 20C/50%RH |
| `tack` | ratio () | 0.4 | 0..1 | peak stickiness while drying: governs pickup and smear |
| `optical_density` | number () | 2.2 | 0.1..4 | OD of a dried, fully covering layer |
| `od_per_um` | number () | 0.45 | 0.001..5 | colour strength: OD per um of wet film |
| `tint_r` | ratio () | 1.0 | 0..2 | relative OD weight, red channel |
| `tint_g` | ratio () | 1.0 | 0..2 | relative OD weight, green channel |
| `tint_b` | ratio () | 1.0 | 0..2 | relative OD weight, blue channel |
| `age_tau` | time (s) | 0.0 | 0..1000000000.0 | oxidation darkening time constant (s); 0 = none |
| `age_tint_r` | ratio () | 1.0 | 0..2 | OD weight (red) when fully aged |
| `age_tint_g` | ratio () | 1.0 | 0..2 | OD weight (green) when fully aged |
| `age_tint_b` | ratio () | 1.0 | 0..2 | OD weight (blue) when fully aged |
| `waterfast` | ratio () | 0.9 | 0..1 | resistance of dry ink to re-wetting/lifting |
| `shear_index` | ratio () | 1.0 | 0.1..1 | power-law index n (1 Newtonian; gel ~0.3) |
| `volatility` | ratio () | 0.5 | 0..1 | solvent volatility (alcohol markers ~0.95) |
| `age_darken` | ratio () | 0.0 | 0..3 | fractional OD gain when fully aged (iron-gall oxidation) |
| `cure_time` | time (s) | -1 | -1..100000.0 | tack decay time after drying (s); -1 = from binder |
| `gloss` | ratio () | -1 | -1..1 | dry-layer gloss 0 matte .. 1 glossy; -1 = from binder |
| `pinning` | ratio () | 1.0 | 0..5 | contact-line pinning multiplier (advancing angle) |
| `dye_affinity` | number () | 1.0 | 0..50 | dye adsorption rate onto fibers (1/s): chromatography |
| `wicking` | ratio () | 1.0 | 0..10 | multiplier on capillary spreading inside the sheet |

presets: `india`, `sumi`, `iron-gall`, `ballpoint-paste`, `gel`, `fineliner-pigment`, `alcohol-marker`

### tool type `pointed-nib` (Team D)
Split, flexible dip nib (Nikko G, Zebra G, Hunt 102, Gillott 303...).

| param | kind (base unit) | default | range | meaning |
|---|---|---|---|---|
| `tine_length` | length (mm) | 6.5 | 1..20 | free tine length from breather to tip (mm) |
| `tine_width` | length (mm) | 0.9 | 0.1..3 | tine width near the tip (mm) |
| `stiffness` | stiffness (N/mm) | 1.2 | 0.05..20 | force per mm of splay, both tines (N/mm) |
| `slit_width` | length (mm) | 0.006 | 0..0.05 | gap between tines at rest (mm) |
| `max_splay` | length (mm) | 1.2 | 0..4 | maximum tine separation before overflexing (mm) |
| `tip_radius` | length (mm) | 0.03 | 0.005..0.3 | radius of each tine's tip (mm) |
| `grind` | ratio () | 0.5 | 0..1 | tip sharpness / polish: 0 rounded .. 1 needle-sharp |
| `catch` | ratio () | 0.5 | 0..1 | tendency to snag paper fibers on upstrokes |
| `spatter` | ratio () | 0.3 | 0..1 | droplet release on snag or fast flick |
| `feed` | number () | 1.0 | 0..10 | capillary feed conductance multiplier |
| `reservoir` | volume (uL) | 20.0 | 0..5000 | ink the tool can hold (uL) |
| `stub_flow` | number () | 0.15 | 0..100 | stub only: uL/s at full contact |
| `stub_flex` | number () | 0.0 | 0..10 | stub only: footprint radius growth mm per N |
| `stub_radius` | length (mm) | -1 |  | stub only: explicit footprint radius |
| `default_tilt` | angle (deg) | 40.0 | 0..89 | tilt used when strokes omit it |
| `default_force` | force (N) | 0.5 | 0..50 | force used when strokes omit F and z |

presets: `nikko-g`, `zebra-g`, `hunt-102`, `gillott-303`, `maru`

### tool type `broad-nib` (Team D)
Italic/broad edge nib (Speedball C, Brause bandzug, Mitchell roundhand).

| param | kind (base unit) | default | range | meaning |
|---|---|---|---|---|
| `width` | length (mm) | 2.0 | 0.2..15 | edge width (mm) |
| `edge_thickness` | length (mm) | 0.08 | 0.01..0.5 | edge thickness (mm): hairline width |
| `corner_radius` | length (mm) | 0.03 | 0..0.5 | corner rounding (mm) |
| `oblique` | angle (deg) | 0.0 | -45..45 | edge cut angle relative to the slit normal (deg) |
| `stiffness` | stiffness (N/mm) | 8.0 | 0.1..100 | N/mm |
| `slit_width` | length (mm) | 0.008 | 0..0.05 | mm |
| `feed` | number () | 1.0 | 0..10 | capillary feed conductance multiplier |
| `reservoir` | volume (uL) | 20.0 | 0..5000 | ink the tool can hold (uL) |
| `stub_flow` | number () | 0.15 | 0..100 | stub only: uL/s at full contact |
| `stub_flex` | number () | 0.0 | 0..10 | stub only: footprint radius growth mm per N |
| `stub_radius` | length (mm) | -1 |  | stub only: explicit footprint radius |
| `default_tilt` | angle (deg) | 40.0 | 0..89 | tilt used when strokes omit it |
| `default_force` | force (N) | 0.5 | 0..50 | force used when strokes omit F and z |

presets: `speedball-c2`, `speedball-c4`, `brause-3mm`, `mitchell-2`

### tool type `quill` (Team D)
Cut feather quill (goose, swan, crow).

| param | kind (base unit) | default | range | meaning |
|---|---|---|---|---|
| `opening_width` | length (mm) | 0.6 | 0.05..6 | width of the cut tip (mm) |
| `opening_shape` | enum (enum) | round | round|square|oblique|pointed|chisel | tip cut shape |
| `oblique_angle` | angle (deg) | 0.0 | -45..45 | cut angle for oblique/chisel (deg) |
| `slit_length` | length (mm) | 8.0 | 1..25 | slit length (mm): sets flex and feed |
| `flexibility` | ratio () | 0.5 | 0..1 | 0 stiff swan .. 1 soft crow |
| `wall_thickness` | length (mm) | 0.25 | 0.05..1 | keratin wall thickness (mm) |
| `barrel_diameter` | length (mm) | 6.0 | 1..12 | barrel bore (mm): holds the ink |
| `capacity` | volume (uL) | 10 | 1..500 | ink held in the cut barrel (uL); used instead of reservoir. Drains fast: no breather |
| `wear_rate` | ratio () | 0.2 | 0..1 | tip rounding per metre of line |
| `fray` | ratio () | 0.2 | 0..1 | fibrous edge fray producing hairline breakup |
| `reservoir` | volume (uL) | 20.0 | 0..5000 | ink the tool can hold (uL) |
| `stub_flow` | number () | 0.15 | 0..100 | stub only: uL/s at full contact |
| `stub_flex` | number () | 0.0 | 0..10 | stub only: footprint radius growth mm per N |
| `stub_radius` | length (mm) | -1 |  | stub only: explicit footprint radius |
| `default_tilt` | angle (deg) | 40.0 | 0..89 | tilt used when strokes omit it |
| `default_force` | force (N) | 0.5 | 0..50 | force used when strokes omit F and z |

presets: `goose`, `crow`, `swan`

### tool type `technical-pen` (Team D)
Tubular technical pen (Rapidograph/Isograph).

| param | kind (base unit) | default | range | meaning |
|---|---|---|---|---|
| `tube_diameter` | length (mm) | 0.35 | 0.1..2.0 | tube outer diameter = nominal line (mm) |
| `tube_bore` | length (mm) | 0.2 | 0.02..1.5 | inner bore (mm) |
| `tilt_tolerance` | angle (deg) | 12 | 0..45 | tilt beyond which the tube rim skips (deg) |
| `needle_weight` | force (N) | 0.02 | 0..0.2 | cleaning-wire weight (N): flow priming |
| `flow_rate` | volume (uL) | 0.25 | 0..10 | max flow at full contact (uL/s) |
| `default_tilt` | angle (deg) | 8.0 | 0..89 | tilt used when strokes omit it; technical pens are held near vertical |
| `reservoir` | volume (uL) | 20.0 | 0..5000 | ink the tool can hold (uL) |
| `stub_flow` | number () | 0.15 | 0..100 | stub only: uL/s at full contact |
| `stub_flex` | number () | 0.0 | 0..10 | stub only: footprint radius growth mm per N |
| `stub_radius` | length (mm) | -1 |  | stub only: explicit footprint radius |
| `default_force` | force (N) | 0.5 | 0..50 | force used when strokes omit F and z |

presets: `rapido-018`, `rapido-035`, `rapido-050`, `rapido-100`

### tool type `brush` (Team E)
Bristle-bundle brush (sable round, synthetic, goat/wolf calligraphy brush).

| param | kind (base unit) | default | range | meaning |
|---|---|---|---|---|
| `carry` | ratio () | 0 | 0..1 | advect newly lifted ink with the moving bundle (final) |
| `fringe` | ratio () | 0 | 0..1 | asymmetric contact variation along and across the hairs |
| `bristles` | count () | 600 | 10..20000 | number of hairs simulated (grouped into clumps) |
| `length` | length (mm) | 14 | 2..60 | out-of-ferrule hair length (mm) |
| `diameter` | length (mm) | 3.2 | 0.3..30 | diameter at the ferrule (mm) |
| `stiffness` | ratio () | 0.5 | 0..1 | hair bending stiffness: 0 goat .. 1 stiff synthetic/wolf |
| `belly` | ratio () | 0.55 | 0..1 | position of maximum thickness along the head (0 ferrule .. 1 tip) |
| `belly_size` | ratio () | 1.15 | 1..2 | max diameter / ferrule diameter |
| `tip` | ratio () | 0.85 | 0..1 | point sharpness 0 blunt .. 1 needle point |
| `hair` | enum (enum) | sable | sable|synthetic|squirrel|goat|wolf|mixed | hair type: absorbency, spring, surface |
| `capacity` | volume (uL) | 80 | 1..5000 | ink held when fully charged (uL) |
| `split` | ratio () | 0.3 | 0..1 | tendency to split into clumps as ink runs low |
| `spring` | ratio () | 0.6 | 0..1 | shape recovery after lift |
| `damping` | ratio () | 0.5 | 0..1 | lag of the bundle behind the handle |
| `reservoir` | volume (uL) | 20.0 | 0..5000 | ink the tool can hold (uL) |
| `stub_flow` | number () | 0.15 | 0..100 | stub only: uL/s at full contact |
| `stub_flex` | number () | 0.0 | 0..10 | stub only: footprint radius growth mm per N |
| `stub_radius` | length (mm) | -1 |  | stub only: explicit footprint radius |
| `default_tilt` | angle (deg) | 40.0 | 0..89 | tilt used when strokes omit it |
| `default_force` | force (N) | 0.5 | 0..50 | force used when strokes omit F and z |

presets: `sable-2`, `sable-6`, `synthetic-4`, `goat-large`, `wolf-medium`

### tool type `felt` (Team E)
Fibre/felt tips: fineliners, brush pens, bullet and chisel markers.

| param | kind (base unit) | default | range | meaning |
|---|---|---|---|---|
| `tip_shape` | enum (enum) | bullet | bullet|chisel|needle|brush | tip geometry |
| `tip_diameter` | length (mm) | 0.4 | 0.03..15 | bullet/needle diameter (mm) |
| `chisel_width` | length (mm) | 5.0 | 0.5..30 | chisel edge width (mm) |
| `chisel_thickness` | length (mm) | 1.5 | 0.2..8 | chisel thickness (mm) |
| `chisel_angle` | angle (deg) | 45 | 0..80 | chisel bevel angle (deg) |
| `porosity` | ratio () | 0.6 | 0.05..0.95 | felt void fraction |
| `capillary_feed` | volume (uL) | 0.3 | 0..50 | max refill flow from reservoir into felt (uL/s) |
| `felt_capacity` | volume (uL) | 1.0 | 0.01..200 | ink held in the felt itself (uL) |
| `compression` | stiffness (N/mm) | 3.0 | 0.05..100 | tip stiffness (N/mm) |
| `saturation_recovery` | time (s) | 0.5 | 0.01..60 | time constant to re-wet the felt (s) |
| `wear` | ratio () | 0.1 | 0..1 | tip mushrooming per metre at high force |
| `dryness` | ratio () | 0.0 | 0..1 | 0 new pen .. 1 dried-out (streaky) |
| `reservoir` | volume (uL) | 20.0 | 0..5000 | ink the tool can hold (uL) |
| `stub_flow` | number () | 0.15 | 0..100 | stub only: uL/s at full contact |
| `stub_flex` | number () | 0.0 | 0..10 | stub only: footprint radius growth mm per N |
| `stub_radius` | length (mm) | -1 |  | stub only: explicit footprint radius |
| `default_tilt` | angle (deg) | 40.0 | 0..89 | tilt used when strokes omit it |
| `default_force` | force (N) | 0.5 | 0..50 | force used when strokes omit F and z |

presets: `fineliner-005`, `fineliner-03`, `fineliner-08`, `brush-pen`, `marker-bullet`, `marker-chisel`

### tool type `rollerball` (Team E)
Rollerball with liquid or gel ink.

| param | kind (base unit) | default | range | meaning |
|---|---|---|---|---|
| `ball_diameter` | length (mm) | 0.7 | 0.18..2.0 | ball diameter (mm) |
| `socket_clearance` | length (mm) | 0.003 | 0.0002..0.03 | gap between ball and socket (mm) |
| `rolling_friction` | ratio () | 0.15 | 0..1 | rolling friction coefficient |
| `flow_per_rev` | volume (uL) | 0.0015 | 0..0.1 | ink delivered per ball revolution (uL) |
| `cone_angle` | angle (deg) | 70 | 30..120 | housing cone included angle (deg): limits tilt |
| `skip` | ratio () | 0.3 | 0..1 | tendency to skip on tooth / at speed |
| `blob` | ratio () | 0.3 | 0..1 | start-of-stroke blob / gooping tendency |
| `reservoir` | volume (uL) | 20.0 | 0..5000 | ink the tool can hold (uL) |
| `stub_flow` | number () | 0.15 | 0..100 | stub only: uL/s at full contact |
| `stub_flex` | number () | 0.0 | 0..10 | stub only: footprint radius growth mm per N |
| `stub_radius` | length (mm) | -1 |  | stub only: explicit footprint radius |
| `default_tilt` | angle (deg) | 40.0 | 0..89 | tilt used when strokes omit it |
| `default_force` | force (N) | 0.5 | 0..50 | force used when strokes omit F and z |

presets: `roller-05`, `gel-038`, `gel-07`

### tool type `ballpoint` (Team E)
Oil-paste ballpoint.

| param | kind (base unit) | default | range | meaning |
|---|---|---|---|---|
| `ball_diameter` | length (mm) | 0.7 | 0.18..2.0 | ball diameter (mm) |
| `socket_clearance` | length (mm) | 0.003 | 0.0002..0.03 | gap between ball and socket (mm) |
| `rolling_friction` | ratio () | 0.15 | 0..1 | rolling friction coefficient |
| `flow_per_rev` | volume (uL) | 0.0015 | 0..0.1 | ink delivered per ball revolution (uL) |
| `cone_angle` | angle (deg) | 70 | 30..120 | housing cone included angle (deg): limits tilt |
| `skip` | ratio () | 0.3 | 0..1 | tendency to skip on tooth / at speed |
| `blob` | ratio () | 0.3 | 0..1 | start-of-stroke blob / gooping tendency |
| `reservoir` | volume (uL) | 20.0 | 0..5000 | ink the tool can hold (uL) |
| `stub_flow` | number () | 0.15 | 0..100 | stub only: uL/s at full contact |
| `stub_flex` | number () | 0.0 | 0..10 | stub only: footprint radius growth mm per N |
| `stub_radius` | length (mm) | -1 |  | stub only: explicit footprint radius |
| `default_tilt` | angle (deg) | 40.0 | 0..89 | tilt used when strokes omit it |
| `default_force` | force (N) | 0.5 | 0..50 | force used when strokes omit F and z |

presets: `bic-medium`, `ballpoint-fine`

