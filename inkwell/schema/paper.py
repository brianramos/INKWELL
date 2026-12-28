"""Paper parameters and presets.  OWNER: Team B.

Values are in base units (see inkwell/units.py); strings with units are
accepted too. C receives them via iw_paper_set (colour `tone` arrives as
tone_r/tone_g/tone_b linear RGB; angles in radians).

The model (src/iw_paper.c):

* a seamless procedural **fiber network** of curved ribbons (lognormal length
  and width, bounded random-walk curl with kinks, wrapped-Cauchy orientation
  about a wandering machine direction), plus formation flocs;
* **relief** = fiber ridges + tooth fBm + felt marks + forming-wire weave +
  laid/chain lines, then calendering and coating; normalised so that the RMS
  of the HEIGHT field equals `tooth_height`;
* **capillarity**: local porosity from fiber density, pore radius from the
  Kozeny hydraulic radius (AUX0, um), sorptivity `ABSORB ~ phi*sqrt(r)` with
  a boost along surface fibers, `CAPACITY = caliper * porosity`, and an
  orientation tensor that follows both the smoothed fiber field and the
  individual surface fibers (`fiber_wicking`), so feathering runs along fibers;
* **appearance**: Kubelka-Munk reflectance of the local grammage over the
  scanner lid (`scatter`, `backing`: thin sheets show their formation), fiber
  brightness scatter, specks and shives, and relief lit by the scanner lamp.
"""
from . import P

PAPER_PARAMS = {p.name: p for p in [
    P("tooth", "ratio", 0.5, 0, 1, "perceived roughness 0 (plate) .. 1 (rough watercolour): mix of tooth/felt vs fiber relief"),
    P("tooth_height", "length", 0.006, 0, 0.3, "RMS surface relief (mm) of the HEIGHT field; 0.002 plate .. 0.06 rough"),
    P("tooth_scale", "length", 0.25, 0.01, 10, "dominant tooth / felt-mark wavelength (mm)"),
    P("grain", "angle", 0.0, -180, 180, "machine direction of fibers, paper frame (deg)"),
    P("grain_strength", "ratio", 0.3, 0, 1, "fiber alignment along grain: the orientation-tensor anisotropy"),
    P("fiber_length", "length", 1.2, 0.1, 30, "mean fiber length (mm): hardwood ~0.9, softwood ~2.5, cotton ~2.8, bast (xuan, kozo) 5-15"),
    P("fiber_width", "length", 0.025, 0.005, 0.1, "mean fiber width (mm): cotton/bast ~0.015, hardwood ~0.02, softwood ~0.035"),
    P("fiber_density", "ratio", 1.0, 0.05, 3, "relative number of fibers in the visible surface layer"),
    P("fiber_curl", "ratio", 0.35, 0, 1.5, "fiber curvature and kinks (rad/sqrt(mm) of the walk): stiff TMP 0.15, kraft 0.35, cotton 0.6"),
    P("fiber_contrast", "ratio", 0.05, 0, 1, "brightness scatter between fibers: bleached 0.02 .. mechanical pulp 0.35"),
    P("fiber_wicking", "ratio", 0.4, 0, 1, "how much single surface fibers steer capillary flow (feathering along fibers)"),
    P("formation", "ratio", 0.3, 0, 1, "flocculation cloudiness (0 perfectly even)"),
    P("sizing", "ratio", 0.7, 0, 1, "0 waterleaf (blotting) .. 1 hard sized"),
    P("absorbency", "ratio", 1.0, 0, 10, "multiplier on capillary sorptivity"),
    P("sorptivity", "sorptivity", 8.0, 0, 200, "Lucas-Washburn coefficient of the unsized sheet (um/sqrt(s))"),
    P("weight", "weight", 120, 10, 850, "grammage (g/m2); with `scatter` sets opacity"),
    P("thickness", "length", 0.15, 0.02, 2, "caliper (mm)"),
    P("porosity", "ratio", 0.5, 0.05, 0.95, "void fraction; capacity = thickness*porosity"),
    P("tone", "color", "#f4f1ea", doc="paper colour (sRGB hex)"),
    P("brightness", "ratio", 1.0, 0.5, 1.2, "albedo multiplier"),
    P("specks", "number", 0.0, 0, 100, "dark inclusions (dirt, bark) per cm2"),
    P("shives", "number", 0.0, 0, 50, "unpulped fiber bundles (dark slivers along the grain) per cm2"),
    P("laid", "ratio", 0.0, 0, 1, "strength of laid-line texture (0 = wove)"),
    P("laid_spacing", "length", 1.0, 0.3, 5, "laid line spacing (mm); chain lines at 25x"),
    P("coating", "ratio", 0.0, 0, 1, "clay coating: fills valleys, hides fibers, slightly brighter"),
    P("calender", "ratio", 0.3, 0, 1, "calendering / hot pressing: flattens the peaks into plateaus"),
    P("felt", "ratio", 0.0, 0, 1, "share of the tooth made of felt marks (cold press ~0.85)"),
    P("wire", "ratio", 0.0, 0, 1, "forming-wire (fourdrinier) weave imprint strength"),
    P("wire_pitch", "length", 0.35, 0.05, 2, "forming-wire mesh pitch (mm)"),
    P("scatter", "number", 45.0, 1, 200, "Kubelka-Munk light scattering coefficient (m2/kg): cotton 30, kraft 40, newsprint 55"),
    P("backing", "ratio", 0.75, 0, 1, "reflectance of what lies behind the sheet in the scanner (lid)"),
    P("seed", "count", 0, 0, 2**31, "extra seed mixed with the page seed"),
]}

PAPER_PRESETS = {
    # plate bristol: calendered and coated, bright, fibers only at a glance
    "bristol-smooth": dict(tooth=0.08, tooth_height=0.0025, tooth_scale=0.15, sizing=0.95,
                           absorbency=0.5, weight=270, thickness=0.33, porosity=0.35,
                           grain_strength=0.35, fiber_length=1.1, fiber_width=0.022, fiber_curl=0.3,
                           fiber_contrast=0.02, fiber_wicking=0.2, formation=0.15,
                           coating=0.5, calender=0.9, scatter=45, tone="#f7f6f1"),
    # vellum bristol: fine eggshell tooth, takes graphite and dry brush
    "bristol-vellum": dict(tooth=0.4, tooth_height=0.007, tooth_scale=0.22, felt=0.45, sizing=0.85,
                           absorbency=0.7, weight=270, thickness=0.36, porosity=0.42,
                           grain_strength=0.3, fiber_length=1.2, fiber_width=0.024, fiber_curl=0.35,
                           fiber_contrast=0.03, fiber_wicking=0.3, formation=0.2, calender=0.25,
                           scatter=45, tone="#f5f3ec"),
    # cotton hot press: long curly cotton, felt marks ironed nearly flat
    "watercolor-hot": dict(tooth=0.3, tooth_height=0.006, tooth_scale=0.7, felt=0.6, sizing=0.8,
                           absorbency=1.2, weight=300, thickness=0.45, porosity=0.55,
                           fiber_length=2.8, fiber_width=0.018, fiber_curl=0.6, fiber_contrast=0.02,
                           fiber_wicking=0.4, grain_strength=0.1, formation=0.3, calender=0.75,
                           scatter=30, tone="#f6f2e6"),
    # cotton cold press: pebbly felt marks ~1 mm
    "watercolor-cold": dict(tooth=0.85, tooth_height=0.035, tooth_scale=1.0, felt=0.85, sizing=0.75,
                            absorbency=1.4, weight=300, thickness=0.55, porosity=0.6,
                            fiber_length=2.8, fiber_width=0.018, fiber_curl=0.6, fiber_contrast=0.02,
                            fiber_wicking=0.4, grain_strength=0.05, formation=0.35, calender=0.08,
                            scatter=30, tone="#f5f1e4"),
    "watercolor-rough": dict(tooth=1.0, tooth_height=0.06, tooth_scale=1.6, felt=0.9, sizing=0.75,
                             absorbency=1.4, weight=300, thickness=0.6, porosity=0.62,
                             fiber_length=2.8, fiber_width=0.018, fiber_curl=0.6, fiber_contrast=0.02,
                             fiber_wicking=0.4, grain_strength=0.05, formation=0.35, calender=0.0,
                             scatter=30, tone="#f4f0e3"),
    # xuan (shengxuan): unsized, thin, cloudy, long bast fibers, huge wicking
    "xuan": dict(tooth=0.3, tooth_height=0.01, tooth_scale=0.5, sizing=0.02, absorbency=4.0,
                 sorptivity=40, weight=30, thickness=0.09, porosity=0.8, fiber_length=6.0,
                 fiber_width=0.012, fiber_density=0.6, fiber_curl=0.45, fiber_contrast=0.08,
                 fiber_wicking=0.85, grain_strength=0.25, formation=0.75, calender=0.2,
                 scatter=38, backing=0.7, tone="#f1ece0"),
    # newsprint: groundwood, grey, shives and flecks, feathers fast
    "newsprint": dict(tooth=0.4, tooth_height=0.008, tooth_scale=0.2, sizing=0.15,
                      absorbency=2.0, weight=45, thickness=0.075, porosity=0.6,
                      fiber_length=1.6, fiber_width=0.03, fiber_curl=0.15, fiber_contrast=0.35,
                      fiber_wicking=0.8, grain_strength=0.55, formation=0.6, specks=3.0, shives=0.6,
                      wire=0.3, calender=0.5, scatter=55, brightness=0.92, tone="#e6dfcf"),
    "copy-80": dict(tooth=0.3, tooth_height=0.005, tooth_scale=0.18, sizing=0.7,
                    absorbency=1.0, weight=80, thickness=0.1, porosity=0.45,
                    fiber_length=0.9, fiber_width=0.02, fiber_curl=0.35, fiber_contrast=0.03,
                    fiber_wicking=0.4, grain_strength=0.5, formation=0.35, wire=0.15, calender=0.6,
                    scatter=50, tone="#f4f5f6"),
    # bleedproof layout: thin, coated, translucent
    "marker-layout": dict(tooth=0.1, tooth_height=0.002, tooth_scale=0.12, sizing=0.98,
                          absorbency=0.3, weight=70, thickness=0.08, porosity=0.3,
                          fiber_length=0.9, fiber_width=0.02, fiber_curl=0.3, fiber_contrast=0.02,
                          fiber_wicking=0.15, grain_strength=0.45, formation=0.25,
                          coating=0.3, calender=0.8, wire=0.05, scatter=40, tone="#f6f7f6"),
    # laid drawing paper (Ingres type): laid and chain lines, soft tooth
    "laid": dict(tooth=0.45, tooth_height=0.012, tooth_scale=0.35, felt=0.3, laid=0.6, laid_spacing=0.9,
                 sizing=0.7, absorbency=1.0, weight=100, thickness=0.14, porosity=0.5,
                 fiber_length=1.8, fiber_width=0.022, fiber_curl=0.4, fiber_contrast=0.04,
                 grain_strength=0.2, formation=0.4, calender=0.2, scatter=42, tone="#efe8da"),
}
