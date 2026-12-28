"""Audit each Begets score and cross-check its original INKWELL scan receipt."""
from pathlib import Path
from PIL import Image
import os,json,sys,math,re,hashlib
from collections import Counter
import csv
agents={'ivory':'Light begets Darkness','flint':'Darkness begets Light','onyx':'Darkness begets Darkness','opal':'Light begets Light'}
cats={'page':'Graphic novel page','wall':'Wall installation','wild':'Open work'}
def inspect(base):
    src=base.with_suffix('.nib')
    pic=base.with_name(base.name+'-final.png')
    with Image.open(pic) as img:
        m=json.loads(img.info['inkwell.sheet'])
        assert img.mode=='L' and img.size==tuple(m['size']) and m['providence']=='entropy'
        img.load()
    w,h=m['mm']
    n=0
    shortest=float('inf')
    seen=set()
    counts=Counter()
    pat=re.compile(r'stroke tool=p([0-9]) interp=linear gap=0\.004 F=0\.45 cols=\(t,x,y\) rows=\[([. 0-9]+)\] \{ \}')
    with src.open(encoding='utf-8') as f:
        head=[next(f).strip() for j in range(25)]
        assert head[0]=='nib 0' and head[1].startswith(f'page size=({w}mm,{h}mm) dpi={int(m["dpi"])} ')
        assert head[2]=='paper white = bristol-smooth { tone=#ffffff }'
        assert head[3]=='ink black = india { drying_rate=96 waterfast=1 tint_r=1 tint_g=1 tint_b=1 age_tint_r=1 age_tint_g=1 age_tint_b=1 optical_density=3.1 od_per_um=0.62 }'
        assert head[15:]==['refill p%d black'%i for i in range(10)]
        for line in f:
            pen,rows=pat.fullmatch(line.strip()).groups()
            nums=tuple(map(float,rows.split()))
            times=nums[::3]
            assert len(nums)%3==0 and len(times)>=2 and times[0]==0 and all(t<u for t,u in zip(times,times[1:]))
            pts=tuple(zip(nums[1::3],nums[2::3]))
            assert all(0<=x<=w and 0<=y<=h for x,y in pts)
            shortest=min(shortest,sum(math.dist(a,b) for a,b in zip(pts,pts[1:])))
            seen.add(min(pts,pts[::-1]))
            counts[int(pen)]+=1
            n+=1
    assert n==m['inked']==m['strokes'] and len(seen)>=100000 and shortest>0
    assert m['by_pen']==[counts[j] for j in range(10)]
    print(str(base),n,len(seen),round(shortest,5),flush=True)
    return dict(m,unique_paths=len(seen),shortest_mm=round(shortest,7),ink='black India',score_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),scan_sha256=hashlib.sha256(pic.read_bytes()).hexdigest())
if __name__=='__main__':
    if not __debug__:raise SystemExit('Run without -O')
    args=sys.argv[1:] or [a+'/'+k for a in agents for k in cats]
    for path in args:inspect(Path(path))
