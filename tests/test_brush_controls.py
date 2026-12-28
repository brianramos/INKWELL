"""Check the authored controls at the output, including their zero defaults."""
from pathlib import Path
import pytest
import numpy as np
from PIL import Image
from inkwell import nib
from inkwell.render import render_file
from tools.drift import measure

ROOT=Path(__file__).resolve().parents[1]/'examples'

def test_drifts(tmp_path):
    for case in ('still','east','west'):
        src=ROOT/'drift'/f'{case}.nib'
        dest=tmp_path/f'{case}.png'
        render_file(src,dest,quality='final',providence='fixed')
        got=measure(dest)
        if case=='still':
            assert got['right']<100 and got['left']<100
        else:
            assert (1 if case=='east' else -1)*(got['right']-got['left'])>100

def test_brush_controls_default_off():
    tool=nib.load(ROOT/'providence.nib')['tools']['tide']['params']
    assert tool['fringe']==tool['carry']==0
    src=(ROOT/'drift'/'east.nib').read_text()
    with pytest.raises(nib.NibError):
        nib.loads(src.replace('carry=1','carry=1.5'))

def test_contact_edge_variation(tmp_path):
    edges=[]
    for stem in ('plain','fringe'):
        dst=tmp_path/(stem+'.png')
        render_file(ROOT/'studies'/(stem+'.nib'),dst,quality='draft',dpi=180,providence='fixed')
        a=np.asarray(Image.open(dst)).mean(axis=2)
        edges.append(np.argmax(a[:,70:-70]<220,axis=0).std())
    assert edges[1]>edges[0]+.25
