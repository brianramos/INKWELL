"""Region replay and saved-impression regressions."""
from pathlib import Path

import numpy as np
from PIL import Image
import pytest

from inkwell import providence
from inkwell.inspection import inspect_scan as inspect, parse_crop
from inkwell.render import render_file

ROOT = Path(__file__).resolve().parents[1]
CARD = ROOT / "examples/papers/watercolor-cold.nib"
STRIP = "9,73.65,36,2.7"

@pytest.mark.parametrize("gray,ss,quality", [(False,1,"final"),(True,2,"final"),(False,4,"draft")])
def test_crop_is_full_history(tmp_path,gray,ss,quality,monkeypatch):
    # A distant call to rand, depletion and a late pass in the same impression.
    src=tmp_path/"marks.nib"
    src.write_text('''nib 0
page size=(30mm,26mm) dpi=200 seed=17 settle=14s
paper sheet = watercolor-cold
ink carbon = india
tool b = sable-2
dip b carbon depth=3mm wipe=0.8
repeat 4 {
 stroke { @0 x=2 y=rand(2mm,5mm) @0.2 x=26 y=3 }
}
wait 8s
path "M 3 21 L 27 21" speed=80mm/s F=0.35N
''')
    a,b,c = [tmp_path/(x+".png") for x in "abc"]
    rect = "8.9,19,17,4"
    with providence.session("entropy") as impression:
        args=dict(gray=gray,supersample=ss,quality=quality,providence=impression)
        one=render_file(src,a,**args)
        two=render_file(src,b,crop=rect,**args)
    assert one["strokes"]==two["strokes"]==5
    monkeypatch.setattr(providence,"resolve",lambda *a: pytest.fail("fresh draw"))
    receipt=inspect(a,rect,c)
    assert receipt['providence']=="entropy"
    assert np.array_equal(Image.open(c), Image.open(b))
    assert inspect(b)['sheet_box_px']==receipt['sheet_box_px']
    with pytest.raises(ValueError):
        inspect(b,"0,0,1,1")

@pytest.mark.parametrize("bad",["2,0,0,2","nan,0,9,8","-1,2,3,4","1,0,3","1,2,inf,2",""])
def test_bad_box(bad):
    with pytest.raises(ValueError):
        parse_crop(bad)

def test_legacy_and_protection(tmp_path):
    p=tmp_path/"legacy.png"
    Image.new("L",(100,90),color=130).save(p)
    with pytest.raises(ValueError):
        inspect(p,"1,1,1,2")
    with pytest.raises(ValueError):
        inspect(p,out=p,dpi=254)
    assert inspect(p,"1,1,1,2",dpi=254)["dark_px"]==200
    with pytest.raises(ValueError):
        inspect(p,"9,5,3,2",dpi=254)

@pytest.mark.slow
def test_sixth_pull_exact_fresh_and_nested(tmp_path):
    whole=tmp_path/"full.png"
    render_file(CARD,whole,providence="fixed")
    target=tmp_path/"strip.png"
    info=inspect(whole,STRIP,target,paper="10,88,42,3")
    assert 20 < info["dark_pct"] < 90
    for rect in (STRIP, "0,72,62,6"):
        crop=tmp_path/"fresh.png"
        render_file(CARD,crop,providence="fixed",crop=rect)
        inside=tmp_path/"inside.png"
        inspect(crop,STRIP,inside)
        assert np.array_equal(Image.open(inside),Image.open(target))
