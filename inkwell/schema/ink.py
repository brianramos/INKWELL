"""Ink parameters and presets.  OWNER: Team C.

Only black inks: the tint_* channel weights express warm/cool black
(sumi brown-black, iron-gall blue-black ageing to brown-black).
"""
from . import P

BINDERS = ("none", "shellac", "gum-arabic", "acrylic", "resin", "glycol", "animal-glue")

INK_PARAMS = {p.name: p for p in [
    P("viscosity", "viscosity", 10, 0.5, 1e6, "low-shear viscosity (mPa*s); ballpoint paste ~1e4"),
    P("surface_tension", "tension", 45, 15, 75, "surface tension (mN/m); water 72, alcohol ~22"),
    P("density", "density", 1.05, 0.7, 2, "g/cm3"),
    P("pigment_load", "ratio", 0.08, 0, 0.6, "volume fraction of pigment solids"),
    P("particle_size", "length", 0.0002, 0.00001, 0.01, "pigment d50 (mm); carbon black ~0.0001-0.0005"),
    P("dye_fraction", "ratio", 0.0, 0, 1, "fraction of colorant that is dissolved dye"),
    P("binder", "enum", "shellac", enum=BINDERS, doc="binder chemistry (sets tack curve, gloss, waterfastness)"),
    P("binder_load", "ratio", 0.04, 0, 0.6, "volume fraction binder solids"),
    P("drying_rate", "rate", 0.6, 0, 100, "free-film evaporation rate (um/s) at 20C/50%RH"),
    P("tack", "ratio", 0.4, 0, 1, "peak stickiness while drying: governs pickup and smear"),
    P("optical_density", "number", 2.2, 0.1, 4, "OD of a dried, fully covering layer"),
    P("od_per_um", "number", 0.45, 0.001, 5, "colour strength: OD per um of wet film"),
    P("tint_r", "ratio", 1.0, 0, 2, "relative OD weight, red channel"),
    P("tint_g", "ratio", 1.0, 0, 2, "relative OD weight, green channel"),
    P("tint_b", "ratio", 1.0, 0, 2, "relative OD weight, blue channel"),
    P("age_tau", "time", 0.0, 0, 1e9, "oxidation darkening time constant (s); 0 = none"),
    P("age_tint_r", "ratio", 1.0, 0, 2, "OD weight (red) when fully aged"),
    P("age_tint_g", "ratio", 1.0, 0, 2, "OD weight (green) when fully aged"),
    P("age_tint_b", "ratio", 1.0, 0, 2, "OD weight (blue) when fully aged"),
    P("waterfast", "ratio", 0.9, 0, 1, "resistance of dry ink to re-wetting/lifting"),
    P("shear_index", "ratio", 1.0, 0.1, 1, "power-law index n (1 Newtonian; gel ~0.3)"),
    P("volatility", "ratio", 0.5, 0, 1, "solvent volatility (alcohol markers ~0.95)"),
    P("age_darken", "ratio", 0.0, 0, 3, "fractional OD gain when fully aged (iron-gall oxidation)"),
    P("cure_time", "time", -1, -1, 1e5, "tack decay time after drying (s); -1 = from binder"),
    P("gloss", "ratio", -1, -1, 1, "dry-layer gloss 0 matte .. 1 glossy; -1 = from binder"),
    P("pinning", "ratio", 1.0, 0, 5, "contact-line pinning multiplier (advancing angle)"),
    P("dye_affinity", "number", 1.0, 0, 50, "dye adsorption rate onto fibers (1/s): chromatography"),
    P("wicking", "ratio", 1.0, 0, 10, "multiplier on capillary spreading inside the sheet"),
]}

INK_PRESETS = {
    "india": dict(viscosity=9, surface_tension=48, pigment_load=0.09, particle_size=0.0003,
                  dye_fraction=0.0, binder="shellac", binder_load=0.05, drying_rate=0.7,
                  tack=0.55, optical_density=2.3, od_per_um=0.5, waterfast=0.95),
    "sumi": dict(viscosity=6, surface_tension=55, pigment_load=0.05, particle_size=0.00012,
                 dye_fraction=0.0, binder="animal-glue", binder_load=0.04, drying_rate=0.5,
                 tack=0.35, optical_density=1.9, od_per_um=0.32, tint_r=0.96, tint_g=1.0,
                 tint_b=1.06, waterfast=0.7),
    "iron-gall": dict(viscosity=3, surface_tension=60, pigment_load=0.0, dye_fraction=1.0,
                      binder="gum-arabic", binder_load=0.03, drying_rate=0.6, tack=0.2,
                      optical_density=1.6, od_per_um=0.12, tint_r=1.15, tint_g=1.0, tint_b=0.72,
                      age_tau=3600, age_tint_r=0.95, age_tint_g=1.0, age_tint_b=1.08,
                      waterfast=0.8, age_darken=0.9, dye_affinity=1.5),
    "ballpoint-paste": dict(viscosity=12000, surface_tension=38, pigment_load=0.02,
                            dye_fraction=0.85, binder="resin", binder_load=0.3,
                            drying_rate=0.05, tack=0.8, optical_density=1.5, od_per_um=0.6,
                            shear_index=0.6, waterfast=0.6, volatility=0.1, pinning=2.0),
    "gel": dict(viscosity=2500, surface_tension=42, pigment_load=0.07, particle_size=0.0002,
                dye_fraction=0.0, binder="acrylic", binder_load=0.06, drying_rate=0.4,
                tack=0.5, optical_density=2.0, od_per_um=0.4, shear_index=0.3, waterfast=0.95),
    "fineliner-pigment": dict(viscosity=4, surface_tension=38, pigment_load=0.06,
                              particle_size=0.00015, dye_fraction=0.0, binder="acrylic",
                              binder_load=0.03, drying_rate=0.9, tack=0.3,
                              optical_density=1.9, od_per_um=0.35, waterfast=0.98),
    "alcohol-marker": dict(viscosity=2.5, surface_tension=23, pigment_load=0.0, dye_fraction=1.0,
                           binder="resin", binder_load=0.02, drying_rate=4.0, tack=0.1,
                           optical_density=1.5, od_per_um=0.08, waterfast=0.2, volatility=0.95,
                           dye_affinity=0.4, wicking=1.5),
}


# ---------------------------------------------------------------- quality
QUALITIES = ("draft", "final")


def set_quality(sim, quality: str = "final") -> None:
    """Choose the wet-physics quality of a Sim (Team C).

    'final': full wet physics (film flow, wicking and feathering, edge darkening,
             smear and pickup, timed drying).
    'draft': every deposit resolves at once into its dried state (Lucas-Washburn
             uptake against evaporation, pigment filtration, dye penetration); no
             fluid steps, no smears. For fast previews.
    The default comes from $INKWELL_QUALITY (draft|final), else 'final'."""
    import ctypes as C
    if quality not in QUALITIES:
        raise ValueError(f"quality must be one of {QUALITIES}, not {quality!r}")
    f = sim.L.iw_fluid_set_quality
    f.restype, f.argtypes = None, [C.c_void_p, C.c_int]
    f(sim.h, QUALITIES.index(quality))


def fluid_timing(sim) -> dict:
    """Seconds spent in the fluid step, real fluid calls and tile-steps so far."""
    import ctypes as C
    f = sim.L.iw_fluid_timing
    f.restype, f.argtypes = None, [C.c_void_p, C.POINTER(C.c_double)]
    out = (C.c_double * 8)()
    f(sim.h, out)
    return {"fluid_s": out[0], "calls": int(out[1]), "tile_steps": int(out[2]),
            "quality": QUALITIES[int(out[3])], "hot_steps": int(out[4]),
            "lazy_integrations": int(out[5]), "fast_front_extensions": int(out[6])}
