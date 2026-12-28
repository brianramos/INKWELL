"""Tool types owned by Team D: pointed-nib, broad-nib, quill, technical-pen.

Physics lives in src/iw_nib.c. Reservoir volumes are realistic dip loads:
a Nikko G dipped to the vent carries ~5-8 uL and writes ~20-40 cm of line.
`query` keys: reservoir bead splay railroad width starve snags crust
(quill: wear; technical pen: prime skip).
"""
from . import P, ToolType

pointed = ToolType("pointed-nib", "D", "Split, flexible dip nib (Nikko G, Zebra G, Hunt 102, Gillott 303...).", {p.name: p for p in [
    P("tine_length", "length", 6.5, 1, 20, "free tine length from breather to tip (mm)"),
    P("tine_width", "length", 0.9, 0.1, 3, "tine width near the tip (mm)"),
    P("stiffness", "stiffness", 1.2, 0.05, 20, "force per mm of splay, both tines (N/mm)"),
    P("slit_width", "length", 0.006, 0, 0.05, "gap between tines at rest (mm)"),
    P("max_splay", "length", 1.2, 0, 4, "maximum tine separation before overflexing (mm)"),
    P("tip_radius", "length", 0.03, 0.005, 0.3, "radius of each tine's tip (mm)"),
    P("grind", "ratio", 0.5, 0, 1, "tip sharpness / polish: 0 rounded .. 1 needle-sharp"),
    P("catch", "ratio", 0.5, 0, 1, "tendency to snag paper fibers on upstrokes"),
    P("spatter", "ratio", 0.3, 0, 1, "droplet release on snag or fast flick"),
    P("feed", "number", 1.0, 0, 10, "capillary feed conductance multiplier"),
]}, {
    "nikko-g": dict(tine_length=6.5, stiffness=1.6, max_splay=1.0, tip_radius=0.03, reservoir=8),
    "zebra-g": dict(tine_length=6.8, stiffness=1.3, max_splay=1.2, tip_radius=0.028, reservoir=8),
    "hunt-102": dict(tine_length=5.5, stiffness=0.9, max_splay=0.9, tip_radius=0.018, reservoir=4,
                     grind=0.8, catch=0.7),
    "gillott-303": dict(tine_length=5.0, stiffness=0.7, max_splay=0.8, tip_radius=0.012,
                        reservoir=3, grind=0.9, catch=0.8),
    "maru": dict(tine_length=7.5, stiffness=1.1, max_splay=1.4, tip_radius=0.025, reservoir=10),
}, "nikko-g")

broad = ToolType("broad-nib", "D", "Italic/broad edge nib (Speedball C, Brause bandzug, Mitchell roundhand).", {p.name: p for p in [
    P("width", "length", 2.0, 0.2, 15, "edge width (mm)"),
    P("edge_thickness", "length", 0.08, 0.01, 0.5, "edge thickness (mm): hairline width"),
    P("corner_radius", "length", 0.03, 0, 0.5, "corner rounding (mm)"),
    P("oblique", "angle", 0.0, -45, 45, "edge cut angle relative to the slit normal (deg)"),
    P("stiffness", "stiffness", 8.0, 0.1, 100, "N/mm"),
    P("slit_width", "length", 0.008, 0, 0.05, "mm"),
    P("feed", "number", 1.0, 0, 10, "capillary feed conductance multiplier"),
]}, {
    "speedball-c2": dict(width=2.6, reservoir=16), "speedball-c4": dict(width=1.5, reservoir=10),
    "brause-3mm": dict(width=3.0, reservoir=18), "mitchell-2": dict(width=1.6, stiffness=4.0, reservoir=7),
}, "speedball-c4")

quill = ToolType("quill", "D", "Cut feather quill (goose, swan, crow).", {p.name: p for p in [
    P("opening_width", "length", 0.6, 0.05, 6, "width of the cut tip (mm)"),
    P("opening_shape", "enum", "round", enum=("round", "square", "oblique", "pointed", "chisel"),
      doc="tip cut shape"),
    P("oblique_angle", "angle", 0.0, -45, 45, "cut angle for oblique/chisel (deg)"),
    P("slit_length", "length", 8.0, 1, 25, "slit length (mm): sets flex and feed"),
    P("flexibility", "ratio", 0.5, 0, 1, "0 stiff swan .. 1 soft crow"),
    P("wall_thickness", "length", 0.25, 0.05, 1, "keratin wall thickness (mm)"),
    P("barrel_diameter", "length", 6.0, 1, 12, "barrel bore (mm): holds the ink"),
    P("capacity", "volume", 10, 1, 500, "ink held in the cut barrel (uL); used instead of reservoir. Drains fast: no breather"),
    P("wear_rate", "ratio", 0.2, 0, 1, "tip rounding per metre of line"),
    P("fray", "ratio", 0.2, 0, 1, "fibrous edge fray producing hairline breakup"),
]}, {
    "goose": dict(opening_width=0.8, flexibility=0.5, capacity=9),
    "crow": dict(opening_width=0.25, flexibility=0.8, capacity=4, barrel_diameter=3, opening_shape="pointed",
                 fray=0.1),
    "swan": dict(opening_width=1.4, flexibility=0.3, capacity=14, barrel_diameter=8, opening_shape="chisel",
                 oblique_angle=-8),
}, "goose")

techpen = ToolType("technical-pen", "D", "Tubular technical pen (Rapidograph/Isograph).", {p.name: p for p in [
    P("tube_diameter", "length", 0.35, 0.1, 2.0, "tube outer diameter = nominal line (mm)"),
    P("tube_bore", "length", 0.2, 0.02, 1.5, "inner bore (mm)"),
    P("tilt_tolerance", "angle", 12, 0, 45, "tilt beyond which the tube rim skips (deg)"),
    P("needle_weight", "force", 0.02, 0, 0.2, "cleaning-wire weight (N): flow priming"),
    P("flow_rate", "volume", 0.25, 0, 10, "max flow at full contact (uL/s)"),
    P("default_tilt", "angle", 8.0, 0, 89, "tilt used when strokes omit it; technical pens are held near vertical"),
]}, {
    "rapido-018": dict(tube_diameter=0.18, tube_bore=0.1, flow_rate=0.12, reservoir=1000),
    "rapido-035": dict(tube_diameter=0.35, tube_bore=0.2, flow_rate=0.25, reservoir=1000),
    "rapido-050": dict(tube_diameter=0.5, tube_bore=0.3, flow_rate=0.4, reservoir=1000),
    "rapido-100": dict(tube_diameter=1.0, tube_bore=0.6, flow_rate=0.9, reservoir=1000),
}, "rapido-035")

TOOL_TYPES = [pointed, broad, quill, techpen]
