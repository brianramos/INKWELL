"""Tool types owned by Team E: brush, felt, rollerball, ballpoint."""
from . import P, ToolType

brush = ToolType("brush", "E", "Bristle-bundle brush (sable round, synthetic, goat/wolf calligraphy brush).", {p.name: p for p in [
    P("carry", "ratio", 0, 0, 1, "advect newly lifted ink with the moving bundle (final)"),
    P("fringe", "ratio", 0, 0, 1, "asymmetric contact variation along and across the hairs"),
    P("bristles", "count", 600, 10, 20000, "number of hairs simulated (grouped into clumps)"),
    P("length", "length", 14, 2, 60, "out-of-ferrule hair length (mm)"),
    P("diameter", "length", 3.2, 0.3, 30, "diameter at the ferrule (mm)"),
    P("stiffness", "ratio", 0.5, 0, 1, "hair bending stiffness: 0 goat .. 1 stiff synthetic/wolf"),
    P("belly", "ratio", 0.55, 0, 1, "position of maximum thickness along the head (0 ferrule .. 1 tip)"),
    P("belly_size", "ratio", 1.15, 1, 2, "max diameter / ferrule diameter"),
    P("tip", "ratio", 0.85, 0, 1, "point sharpness 0 blunt .. 1 needle point"),
    P("hair", "enum", "sable", enum=("sable", "synthetic", "squirrel", "goat", "wolf", "mixed"),
      doc="hair type: absorbency, spring, surface"),
    P("capacity", "volume", 80, 1, 5000, "ink held when fully charged (uL)"),
    P("split", "ratio", 0.3, 0, 1, "tendency to split into clumps as ink runs low"),
    P("spring", "ratio", 0.6, 0, 1, "shape recovery after lift"),
    P("damping", "ratio", 0.5, 0, 1, "lag of the bundle behind the handle"),
]}, {
    "sable-2": dict(length=11, diameter=2.4, stiffness=0.55, capacity=40, reservoir=40),
    "sable-6": dict(length=18, diameter=4.0, stiffness=0.55, capacity=120, reservoir=120),
    "synthetic-4": dict(length=14, diameter=3.0, stiffness=0.7, hair="synthetic", capacity=50,
                        reservoir=50),
    "goat-large": dict(length=40, diameter=10, stiffness=0.15, hair="goat", capacity=900,
                       reservoir=900, split=0.6),
    "wolf-medium": dict(length=25, diameter=6, stiffness=0.8, hair="wolf", capacity=300,
                        reservoir=300),
}, "sable-2")

felt = ToolType("felt", "E", "Fibre/felt tips: fineliners, brush pens, bullet and chisel markers.", {p.name: p for p in [
    P("tip_shape", "enum", "bullet", enum=("bullet", "chisel", "needle", "brush"), doc="tip geometry"),
    P("tip_diameter", "length", 0.4, 0.03, 15, "bullet/needle diameter (mm)"),
    P("chisel_width", "length", 5.0, 0.5, 30, "chisel edge width (mm)"),
    P("chisel_thickness", "length", 1.5, 0.2, 8, "chisel thickness (mm)"),
    P("chisel_angle", "angle", 45, 0, 80, "chisel bevel angle (deg)"),
    P("porosity", "ratio", 0.6, 0.05, 0.95, "felt void fraction"),
    P("capillary_feed", "volume", 0.3, 0, 50, "max refill flow from reservoir into felt (uL/s)"),
    P("felt_capacity", "volume", 1.0, 0.01, 200, "ink held in the felt itself (uL)"),
    P("compression", "stiffness", 3.0, 0.05, 100, "tip stiffness (N/mm)"),
    P("saturation_recovery", "time", 0.5, 0.01, 60, "time constant to re-wet the felt (s)"),
    P("wear", "ratio", 0.1, 0, 1, "tip mushrooming per metre at high force"),
    P("dryness", "ratio", 0.0, 0, 1, "0 new pen .. 1 dried-out (streaky)"),
]}, {
    "fineliner-005": dict(tip_shape="needle", tip_diameter=0.2, capillary_feed=0.08, felt_capacity=0.05,
                          compression=8, reservoir=800),
    "fineliner-03": dict(tip_shape="needle", tip_diameter=0.4, capillary_feed=0.15, felt_capacity=0.1,
                         compression=6, reservoir=900),
    "fineliner-08": dict(tip_shape="needle", tip_diameter=0.6, capillary_feed=0.3, felt_capacity=0.2,
                         compression=5, reservoir=1100),
    "brush-pen": dict(tip_shape="brush", tip_diameter=1.8, capillary_feed=0.6, felt_capacity=1.5,
                      compression=0.4, reservoir=1500),
    "marker-bullet": dict(tip_shape="bullet", tip_diameter=2.0, capillary_feed=2.0, felt_capacity=6,
                          porosity=0.7, compression=10, reservoir=3000),
    "marker-chisel": dict(tip_shape="chisel", chisel_width=6.0, chisel_thickness=2.0, capillary_feed=4.0,
                          felt_capacity=10, porosity=0.75, compression=12, reservoir=4000),
}, "fineliner-03")

_ball_params = [
    P("ball_diameter", "length", 0.7, 0.18, 2.0, "ball diameter (mm)"),
    P("socket_clearance", "length", 0.003, 0.0002, 0.03, "gap between ball and socket (mm)"),
    P("rolling_friction", "ratio", 0.15, 0, 1, "rolling friction coefficient"),
    P("flow_per_rev", "volume", 0.0015, 0, 0.1, "ink delivered per ball revolution (uL)"),
    P("cone_angle", "angle", 70, 30, 120, "housing cone included angle (deg): limits tilt"),
    P("skip", "ratio", 0.3, 0, 1, "tendency to skip on tooth / at speed"),
    P("blob", "ratio", 0.3, 0, 1, "start-of-stroke blob / gooping tendency"),
]
rollerball = ToolType("rollerball", "E", "Rollerball with liquid or gel ink.",
                      {p.name: p for p in _ball_params}, {
    "roller-05": dict(ball_diameter=0.5, flow_per_rev=0.003, reservoir=1000),
    "gel-038": dict(ball_diameter=0.38, flow_per_rev=0.002, reservoir=700),
    "gel-07": dict(ball_diameter=0.7, flow_per_rev=0.004, reservoir=800),
}, "roller-05")
ballpoint = ToolType("ballpoint", "E", "Oil-paste ballpoint.",
                     {p.name: p for p in _ball_params}, {
    "bic-medium": dict(ball_diameter=1.0, flow_per_rev=0.0022, rolling_friction=0.25,
                       skip=0.4, blob=0.5, reservoir=2000),
    "ballpoint-fine": dict(ball_diameter=0.7, flow_per_rev=0.0015, rolling_friction=0.25,
                           skip=0.45, blob=0.4, reservoir=1500),
}, "bic-medium")

TOOL_TYPES = [brush, felt, rollerball, ballpoint]
