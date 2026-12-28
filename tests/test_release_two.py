"""Release Two artist-facing acceptance tests. No shared fixture files are changed."""
import ctypes as C
from pathlib import Path

import numpy as np
from PIL import Image
import pytest

from inkwell import nib, providence
from inkwell._lib import lib, SimConfig
from inkwell.draw import ComicPage
from inkwell.render import render_file
from inkwell.sim import Sim
from examples.ink_specimens import Bench


TINY = '''nib 0
page size=(14mm,8mm) seed=106 dpi=220 settle=15s
paper sheet = watercolor-cold
ink india = india
tool b = sable-2
dip b india
path "M 2 4 L 12 4" duration=0.15s F=0.55N
'''
RANDOM = TINY.replace('path "M 2 4 L 12 4" duration=0.15s F=0.55N',
                      'stroke { @0 x=2 y=rand(2mm,5mm) @0.15 x=12 y=5 }')


def test_epoch_is_default_and_new_on_each_render(tmp_path, monkeypatch):
    monkeypatch.delenv("INKWELL_PROVIDENCE", raising=False)
    ticks = iter([1_800_000_000_000_000_000, 1_800_000_000_000_000_001])
    monkeypatch.setattr(providence.time, "time_ns", lambda: next(ticks))
    src = tmp_path/"card.nib"
    src.write_text(RANDOM)
    a, b = [render_file(src, tmp_path/f"{i}.png") for i in (0, 1)]
    assert a["epoch_ns"] + 1 == b["epoch_ns"]
    assert a["providence"] == b["providence"] == "epoch"
    assert not np.array_equal(Image.open(a["out"]), Image.open(b["out"]))


def test_kernel_entropy_opt_in_and_no_silent_fallback(monkeypatch):
    monkeypatch.setattr(providence.time, "time_ns", lambda: 123000000000)
    calls = []
    def entropy(n):
        calls.append(n)
        return bytes([len(calls)])*n
    monkeypatch.setattr(providence.os, "urandom", entropy)
    assert providence.resolve("epoch").seed(31) == providence.resolve("epoch").seed(31)
    assert not calls
    a, b = providence.resolve("entropy"), providence.resolve("entropy")
    assert a.epoch_ns == b.epoch_ns and a.seed(31) != b.seed(31)
    assert calls == [16,16]
    assert a.seed(31) != a.seed(32) and a.seed(31) != a.seed(31,"drawing")
    def denied(n):
        raise OSError("no kernel entropy")
    monkeypatch.setattr(providence.os, "urandom", denied)
    with pytest.raises(OSError):
        providence.resolve("entropy")
    with pytest.raises(ValueError):
        providence.resolve("bad")


def test_session_covers_compiler_artist_and_native_simulation(monkeypatch):
    ticks = iter([450001, 450002])
    monkeypatch.setattr(providence.time, "time_ns", lambda: next(ticks))
    result = []
    for _ in range(2):
        with providence.session("epoch") as p:
            a = nib.loads(RANDOM)
            assert nib.loads(RANDOM) == a
            pg = ComicPage(seed=106)
            pg.line((11,11),(37,38),tool='pen')
            text = pg.text()
            assert text == pg.text() and 'seed=106' in text.splitlines()[1].split()
            with Sim(5,5,seed=106) as sim:
                assert sim.L.iw_sim_seed(sim.h) == sim.seed == p.seed(106)
                result.append((a["events"][-1]["keys"][0]["y"], text, sim.seed))
    assert all(l != r for l,r in zip(*result))


def test_native_entry_point_observes_policy(monkeypatch):
    dll = lib()
    cfg = SimConfig(width_mm=5,height_mm=4,dpi=240,seed=420,threads=1)
    for mode in ("fixed","epoch","entropy"):
        monkeypatch.setenv("INKWELL_PROVIDENCE",mode)
        s = dll.iw_sim_create(C.byref(cfg))
        try:
            assert s
            assert (dll.iw_sim_seed(s) == 420) == (mode == "fixed")
        finally:
            dll.iw_sim_destroy(s)


def test_fixed_controls_and_stroke_scope(tmp_path):
    def run(prefix):
        src = tmp_path/"p.nib"
        src.write_text(TINY.replace('path "', prefix+'path "'))
        render_file(src,tmp_path/"p.png",providence="fixed")
        return np.asarray(Image.open(tmp_path/"p.png"))
    assert np.array_equal(run(''),run(''))
    assert not np.array_equal(run('seed 11\n'),run('seed 12\n'))


def make_stock(paper, quality="final", dpi=250):
    b = Bench(paper, 7, 5, dpi=dpi, seed=2)
    b.s.set_quality(quality)
    wash = b.ink('india',optical_density=.30,od_per_um=.25,viscosity=2.2,surface_tension=64,
                 tack=.15,pigment_load=.016,binder_load=.009)
    return b, wash


@pytest.mark.parametrize("paper",["bristol-smooth","watercolor-cold"])
@pytest.mark.parametrize("quality",["draft","final"])
def test_wash_deepens_over_three_dry_passes(paper,quality):
    b,k = make_stock(paper,quality)
    levels = []
    for _ in range(3):
        b.stamp(k,3.5,2.5,1.9,10.)
        b.wait(120)
        levels.append(float(b.s.render(noise=0)[21:28,30:39].mean()))
    assert levels[0] > levels[1]+18 > levels[2]+36, levels
    # Reading the same finished simulation twice cannot add another glaze.
    assert b.s.render(noise=0)[21:28,30:39].mean() == levels[-1]


@pytest.mark.parametrize("order",["line-first","wash-first"])
@pytest.mark.parametrize("quality",["draft","final"])
def test_thin_line_crossing(order,quality):
    # The crossing straddles the native tile boundary at x=64.
    b,k = make_stock("bristol-smooth",quality,dpi=480)
    line = b.ink("india",waterfast=1)
    def mark():
        b.line(line,[(3.4,.4),(3.4,4.6)],.4,6,taper=False)
    def glaze():
        b.line(k,[(.5,2.5),(6.5,2.5)],1.9,14,drag=.3,taper=False)
    for step in ((mark,glaze) if order=="line-first" else (glaze,mark)):
        step()
        b.wait(90)
    img=b.s.render(noise=0)
    assert img[41:54,63:66].mean() < img[41:54,39:46].mean() - 70


def test_reactivation_depends_on_cure_and_solubility():
    def cross(fast,age):
        b,k = make_stock("bristol-smooth",dpi=240)
        i=b.ink("india",waterfast=fast,cure_time=2.,dye_fraction=.7,binder="gum-arabic")
        b.line(i,[(3,.5),(3,4.5)],.4,6,taper=False)
        b.wait(age)
        baseline=b.stats()[4]
        b.line(k,[(.5,2.5),(6,2.5)],1.8,14,drag=.3,taper=False)
        b.wait(80)
        return b.stats()[4]-baseline,b.s.render(noise=0)[21:26,27:30].mean()
    cured, dark=cross(1,60)
    fresh,_=cross(1,6)
    soluble,light=cross(0,60)
    assert soluble > fresh > cured
    assert light > dark+60


def test_dry_coats_conserve_colorant_and_liquid():
    b,k=make_stock("bristol-smooth")
    totals=[]
    for _ in range(4):
        b.stamp(k,3.5,2.5,1.9,8.)
        b.wait(90)
        b.s.render(noise=0)
        totals.append(sum(b.s.field(name).sum(dtype=float) for name in
                          ("dep_pig","stain","film_pig","film_dye","abs_pig","abs_dye")))
    assert np.allclose(totals, totals[0]*np.arange(1,5),rtol=0.002)
    dep,gone,blot,pick=b.stats()[:4]
    assert abs(dep-gone-blot-pick-b.s.field("film").sum()-b.s.field("abs").sum()) < .01*dep


@pytest.mark.parametrize("i", [1, 2, 3])
def test_panel_linework_precedes_dilution(i):
    scene=Path(__file__).parents[1]/f"examples/panels/signal-{i}.nib"
    text=scene.read_text()
    assert [r.split()[1] for r in text.splitlines() if r.startswith("ink ")] == ["india","dusk"]
    assert text.index("stroke tool=pen ") < text.index("wait 75s") < text.index("dip sky dusk")
    assert nib.load(scene)["page"]["dpi"] == 400


def test_studio_reports_unmeasured_references(tmp_path):
    import csv
    from tools.compare_papers import main
    main(["--output", str(tmp_path)])
    with (tmp_path/"measurements.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows)==2 and all(r['source']=="Simulation" for r in rows)
    for r in rows:
        a,b,c = (float(r[f"coat_{i}_RGB"]) for i in [1,2,3])
        assert a>b>c
        # A pale skip beside a soluble line can raise its local contrast.
        # Compare the cores directly on the same scan for this material test.
        for band in [1,2,3]:
            assert float(r[f"fast_{band}_core_RGB"]) < float(r[f"soluble_{band}_core_RGB"])
            assert float(r[f"fast_{band}_contrast"]) > 80
    assert (tmp_path/"comparison.html").read_text().count("No physical scans")==2


def test_studio_rejects_simulation_as_reference(tmp_path):
    from tools.compare_papers import main
    root=Path(__file__).parents[1]
    with pytest.raises(SystemExit) as exc:
        main(["--output", str(tmp_path), "--cold", str(root/"out/release-two/watercolor-cold.png")])
    assert exc.value.code==2


def test_wet_contact_does_not_invent_dry_coats():
    b,k=make_stock("bristol-smooth")
    for _ in range(3):
        b.stamp(k,3.5,2.5,1.9,5.)
    b.wait(120)
    assert b.s.render(noise=0)[21:28,30:39].mean() > 150


def test_underdrawing_keeps_its_own_tint_and_age():
    def cross(delay):
        b,w=make_stock("bristol-smooth")
        k=b.ink("iron-gall",waterfast=1.,age_tau=300.,age_darken=1.5,
                age_tint_r=.45,age_tint_b=1.42,od_per_um=.13)
        b.stamp(k,3.5,2.5,1.3,4.)
        b.wait(90)
        b.stamp(w,3.5,2.5,1.9,8.)
        b.wait(delay)
        return b.s.render(noise=0)[21:28,30:39,:].mean(axis=(0,1))
    young, old = cross(50), cross(1200)
    assert old[2] < young[2]-15 and old[0] > old[2]


def test_nested_impression_scope_and_reset():
    # The ink geometry is chosen by NIB rand(), before the paper exists.
    with providence.session("epoch") as p:
        result = nib.loads(RANDOM)
        with providence.session("fixed") as fixed:
            assert fixed is providence.resolve()
            assert nib.loads(RANDOM) == nib.loads(RANDOM)
        assert p is providence.resolve() and nib.loads(RANDOM)==result


def test_studio_timing_changes_wash_contact():
    from examples.papers.generate import card
    paper = "bristol-smooth"
    default = card(paper)
    assert default == (Path(__file__).parents[1]/f"examples/papers/{paper}.nib").read_text()
    def wash_times(src):
        events = nib.loads(src)["events"]
        return [e['dt'] for e in events if e["op"] == "wait"], [
            e["keys"][-1]["t"] - e["keys"][0]["t"]
            for e in events if e["op"] == "stroke" and e["tool"] == "w"]
    pauses, slower = wash_times(card(paper, dry=8, speed=40))
    assert set(pauses)=={8} and len(slower)==6
    assert np.allclose(slower, np.array(wash_times(default)[1])*2)
    with pytest.raises(ValueError):
        card(paper, speed=0)


@pytest.mark.parametrize("stock", ["bristol-smooth", "watercolor-cold"])
def test_wetting_time_at_constant_wash_volume(stock):
    # The virtual nib keeps the same spacing and film thickness at both speeds.
    # This isolates time from a brush's changing feed and pressure.
    def trial(fast, speed):
        b, wash = make_stock(stock, dpi=240)
        try:
            ink = b.ink("india", waterfast=fast, cure_time=2., dye_fraction=.7, binder="gum-arabic")
            b.line(ink, [(3,.5),(3,4.5)], .4, 6, taper=False)
            b.wait(120)
            before = b.stats()
            b.line(wash, [(.5,2.5),(6.5,2.5)], 1.8, 14, drag=.3, taper=False, speed=speed)
            b.wait(80)
            after = b.stats()
            return after[0]-before[0], after[4]-before[4], b.s.render(noise=0)[21:26,27:30].mean()
        finally:
            b.s.close()
    quick, slow = (trial(0, speed) for speed in [110, 40])
    assert quick[0] == pytest.approx(slow[0], rel=1e-6)
    assert slow[1] > quick[1] and slow[2] > quick[2]+10
    fast_quick, fast_slow = (trial(1, speed) for speed in [110, 40])
    assert abs(fast_quick[2]-fast_slow[2]) < 3
    assert fast_slow[2] < slow[2]-70


def test_studio_summarises_three_repeats(tmp_path, monkeypatch):
    # Test the aggregation and duplicate handling without presenting any mocks as marks.
    import tools.compare_papers as study
    def reading(file):
        return {"test_core_RGB": int(file.stem) if file.stem.isdigit() else 0}, "image/png"
    monkeypatch.setattr(study, "analyse", reading)
    monkeypatch.setattr(study, "figure", lambda *args: "")
    refs = []
    for value in (8, 41, 12):
        src = tmp_path / f"{value}.png"
        src.write_text(f"Test double {value}")
        refs.append(str(src))
    study.main(["--output", str(tmp_path), "--bristol", *refs])
    html = (tmp_path/"comparison.html").read_text()
    assert "<td>12.00</td><td>8.00 – 41.00</td>" in html
    assert html.count("No physical scans") == 1
    with pytest.raises(SystemExit):
        study.main(["--output", str(tmp_path), "--cold", refs[0], refs[0]])


def test_matched_cards_slow_pass():
    from tools.compare_papers import analyse
    from examples.papers.generate import card
    root = Path(__file__).parents[1]/"out/release-two"
    for stock in ("bristol-smooth", "watercolor-cold"):
        assert (root / "slow" / f"{stock}.nib").read_text() == card(stock, speed=40)
        base, _ = analyse(root/f"{stock}.png")
        slow, _ = analyse(root/"slow"/f"{stock}.png")
        assert slow["fast_3_contrast"] > slow["soluble_3_contrast"]
        assert slow["soluble_3_core_RGB"] > base["soluble_3_core_RGB"] + 5
        assert slow["fast_3_core_RGB"] == base["fast_3_core_RGB"]
