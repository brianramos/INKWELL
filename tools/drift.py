"""Count dark marks on both sides of the 400 dpi wet crossing."""
import json
from pathlib import Path
import numpy as np
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
def measure(path):
    with Image.open(path) as im:
        if im.size!=(426,221):
            raise ValueError('This measurement template expects the 400 dpi Drift card')
        a=np.asarray(im.convert('RGB')).mean(axis=2)
    # Half-open, aligned strips outside the footprint of the black line.
    return {side:int(np.count_nonzero(a[70:155,start:start+29]<127))
            for side,start in [('left',163),('right',238)]}

if __name__=='__main__':
    print(json.dumps({stem:measure(ROOT/'examples/drift'/f'{stem}.png')
                      for stem in ('still','east','west')},indent=2))
