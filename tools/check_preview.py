"""Reproduce the two region regressions without storing any new release assets."""
import json
from pathlib import Path
import sys
import tempfile

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from inkwell.render import render_file
from inkwell.inspection import inspect_scan

def main():
    source = ROOT / 'examples/papers/watercolor-cold.nib'
    strip = '9,73.65,36,2.7'
    report = {}
    with tempfile.TemporaryDirectory() as work:
        for label, region in [('full', None), ('wide', '0,72,62,6'), ('tight', strip)]:
            p = Path(work)/'sheet.png'
            capture = render_file(source,p,crop=region,quality='final',providence='fixed')
            tile = Path(work)/'tile.png'
            info = inspect_scan(p,strip,tile,paper='10,88,42,3' if not region else None)
            rgb = np.asarray(Image.open(tile))
            if region is None:
                baseline = rgb.copy()
                cutoff = info['cutoff']
            delta = int(np.count_nonzero(np.any(rgb != baseline,axis=2)))
            report[label] = dict(strokes=capture['strokes'], pixels=info['pixels'],
                                 different_pixels=delta, cutoff=cutoff,
                                 dark_pct=float(np.mean(rgb.mean(2)<cutoff)*100))
    print(json.dumps(report,indent=2))
    if any(v['different_pixels'] for v in report.values()):
        raise SystemExit('Region mismatch')

if __name__ == '__main__':
    main()
