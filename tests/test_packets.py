from io import BytesIO
import json
from zipfile import ZipFile
from PIL import Image
import pytest
from tools import review

def test_packet_roundtrip(tmp_path):
    dest=tmp_path/'blind'
    review.prepare(dest)
    with pytest.raises(FileNotFoundError):
        review.consolidate(dest)
    for i,slot in enumerate(review.SLOTS):
        with ZipFile(dest/(slot+'.zip')) as z:
            r=json.loads(z.read('response.json'))
            assert len(z.namelist())==10
            assert not Image.open(BytesIO(z.read('I-L.png'))).info
        for d in ['observations','scores','evidence']:
            for k in r[d]:
                r[d][k]=i if d=='scores' else 'test'
        for k in ['own_trial','limitation','keep','priority','verdict']:
            r[k]='test'
        f=dest/'returns'/(slot+'.json')
        f.write_text(json.dumps(r))
    result=review.consolidate(dest)
    assert result['overall']['mean']==1.5 and result['variation']['spread']==3
    r['scores']['iteration']=True
    f.write_text(json.dumps(r))
    with pytest.raises(ValueError):
        review.consolidate(dest)
    r['scores']['iteration']=4
    r['code']='other'
    f.write_text(json.dumps(r))
    with pytest.raises(ValueError):
        review.consolidate(dest)
