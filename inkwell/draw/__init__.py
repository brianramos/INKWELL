"""inkwell.draw: the illustrator's library. It writes NIB.  OWNER: Team F.

Illustrator agents describe a comic page in Python. The library turns every
mark into a physical pen performance (hand model: speed from curvature,
pressure, tremor, flicks, dips, drying waits) and emits NIB for the simulator.

    from inkwell.draw import ComicPage, Region, fills, Camera
    pg = ComicPage(seed=7, title="E01 p1")
    a, b, c = pg.tiers([1.2, 1, 1])
    pg.borders()
    a.balloon("WHERE ARE YOU, BRIAN?", at=(40, 12), tail=(55, 35))
    a.line((10, 50), (80, 40), tool="pen", F=0.8)
    a.hatch(Region.rect(90, 10, 50, 40), angle=40, spacing=0.9)
    a.spot(Region.ellipse((120, 50), 14, 9))
    pg.render("out/p1.png", dpi=200)

Modules: hand (Hand, STYLES), geom (Region, curves, clipping), page (Page,
Canvas), layout (ComicPage, Panel), fills, lettering, balloons, perspective.
See docs/DRAW.md for the cookbook.
"""
from __future__ import annotations

from . import balloons, fills, geom, hand, lettering, perspective
from .geom import Region
from .hand import STYLES, Hand
from .layout import ComicPage, Panel
from .page import RACK, Canvas, Page
from .perspective import Camera, Perspective
from .fills import along, around, gradient, radial, sphere_tone

__all__ = ["Page", "Canvas", "ComicPage", "Panel", "Region", "Hand", "STYLES", "RACK",
           "Camera", "Perspective", "geom", "fills", "hand", "lettering", "balloons",
           "perspective", "around", "radial", "along", "gradient", "sphere_tone"]
