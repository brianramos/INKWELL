"""Generate two NIB comparison cards in this folder. All dimensions in mm."""
import argparse
import math
from pathlib import Path

def card(stock, dry=120, speed=80):
    if not (math.isfinite(dry) and dry >= 0 and math.isfinite(speed) and speed > 0):
        raise ValueError("Use a nonnegative drying time and positive brush speed.")
    lines = ["""nib 0
page size=(62mm,92mm) dpi=400 seed=188 title=""" + '"Paper study / ' + stock + '" settle=90s', f"paper sheet = {stock}", """ink fast = india { waterfast=1 }
ink soluble = india { waterfast=0 binder=gum-arabic dye_fraction=0.8 dye_affinity=0.35 }
ink wash = india { pigment_load=0.016 binder_load=0.009 optical_density=0.30 od_per_um=0.25 viscosity=2.2 surface_tension=64 tack=0.15 binder=shellac }
tool g = nikko-g
tool w = goat-large
tool b = sable-6
hand tilt=25deg az=30deg lift=0.2s
# Two waterproof lines followed by two water-soluble lines."""]
    for x, ink, force in [(12,"fast",.27),(23,"fast",.50),(35,"soluble",.27),(46,"soluble",.50)]:
        lines += [f'dip g {ink} depth=3mm dwell=0.8s wipe=0.1',
                  f'path "M {x} 1 L {x} 45" speed=65mm/s F={force}N']
    lines += [f"wait {dry:g}s", "# Three bands. Allow each coat to dry before returning."]
    for coat in range(3):
        for y in (9,23,37)[coat:]:
            lines += ['dip w wash depth=7mm dwell=0.9s wipe=0.45',
                      f'path "M 5 {y} L 56 {y}" speed={speed:g}mm/s F=0.5N']
        lines.append(f'wait {dry:g}s')
    lines += ['# Six pulls with a single load, no re-dip.', 'dip b fast depth=8mm dwell=0.4s wipe=0.6']
    for y in (50,55,60,65,70,75):
        lines.append(f'path "M 6 {y} L 48 {y}" speed=110mm/s F=0.35N tilt=55deg az=20deg')
    lines += ['# One pressure swell, returning to a hairline.',
              'dip g fast depth=3mm dwell=0.8s wipe=0.1',
              'path "M 5 85 L 57 85" duration=0.95s F=[0:0.03 0.5:1.15 1:0.03] tilt=40deg']
    return '\n'.join(lines)+'\n'

if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("-o", "--output", type=Path, default=Path(__file__).parent)
    cli.add_argument("--dry", type=float, default=120, help="seconds after lines and between coats")
    cli.add_argument("--speed", type=float, default=80, help="wash brush speed in mm/s")
    args = cli.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    for paper in ('bristol-smooth', 'watercolor-cold'):
        try:
            src = card(paper, args.dry, args.speed)
        except ValueError as exc:
            cli.error(str(exc))
        (args.output / (paper + '.nib')).write_text(src, encoding="utf-8")
