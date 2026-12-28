"""A streaming reader for this edition's compact, linear, constant-pressure NIB dialect."""
import sys,os,time,math,ctypes as C,subprocess,json
from array import array
from pathlib import Path
import numpy as np
from PIL import Image
from inkwell import nib,providence
from inkwell.sim import Sim
from inkwell._lib import StrokeStats
from inkwell.inspection import write_scan
from press import WIDTH,read

def header(d,dpi):
    s=['nib 0',f'page size=({d["w"]}mm,{d["h"]}mm) dpi={dpi} title='+json.dumps(d['title'],ensure_ascii=False)+f' seed={d["seed"]} settle=20s',
       'paper white = bristol-smooth { tone=#ffffff }',
       'ink black = india { drying_rate=96 waterfast=1 tint_r=1 tint_g=1 tint_b=1 age_tint_r=1 age_tint_g=1 age_tint_b=1 optical_density=3.1 od_per_um=0.62 }',
       'hand lift=0.004s tilt=6deg az=30deg']
    for i,w in enumerate(WIDTH):
        s.append(f'tool p{i} = fineliner-03 {{ tip_diameter={w*.94:.4f}mm wear=0 felt_capacity=8 capillary_feed=12 reservoir=4500 }}')
    for i in range(len(WIDTH)):s.append(f'refill p{i} black')
    return '\n'.join(s)+'\n'

def native():
    root=Path(__file__).resolve().parent
    core=Path(nib.__file__).resolve().parents[2]
    lib=root/'linear.so'
    if not lib.exists() or lib.stat().st_mtime < (root/'linear.c').stat().st_mtime:
        dest=lib.with_suffix('.so.'+str(os.getpid()))
        subprocess.run(['gcc','-fPIC','-O3','-shared',str(root/'linear.c'),'-I'+str(core/'src'),str(core/'lib/libinkwell.so'),'-lm','-o',str(dest)],check=True)
        dest.replace(lib)
    fn=C.CDLL(str(lib)).trace
    fn.argtypes=[C.c_void_p,C.c_void_p,C.c_void_p,C.c_int,C.c_double,C.c_double,C.POINTER(StrokeStats)]
    fn.restype=C.c_int
    return fn
def start(head,mode='entropy',quality='final'):
    impression=providence.resolve(mode)
    d=nib.loads(head,providence=impression)
    pg=d['page']
    s=Sim(pg['width'],pg['height'],pg['dpi'],int(pg['seed']),providence=impression, threads=int(os.getenv("INKWELL_THREADS",1)))
    s.set_quality(quality)
    s.set_paper(d['papers'][d['sheet']]['params'])
    for k,i in d['inks'].items():s.define_ink(k,i['params'])
    for k,t in d['tools'].items():s.tool(t['type'],t['params'],k)
    for e in d['events']:
        s.advance(e['t']);s.load(s.tools[e['tool']],s.inks[e['ink']],e['depth'],e['dwell'],e['wipe'])
    return s

def score(marks,out,dpi):
    """Emit every stroke explicitly. Within each 3 mm block keep composition order."""
    with open(marks) as f:
        d=json.loads(next(f))
        data=list(read(f))
    data.sort(key=lambda pair:(int(pair[1][0][1]//3),int(pair[1][0][0]//3)))
    seen=set()
    with open(out,'w') as f:
        f.write(header(d,dpi))
        for k,ps in data:
            if not all(0<=x<=d['w'] and 0<=y<=d['h'] for x,y in ps):
                raise ValueError(f'path outside paper {ps[:4]}')
            key=(k,min(tuple(ps),tuple(reversed(ps))))
            if key in seen:continue
            seen.add(key)
            x,y=ps[0];rows=[f'0 {x} {y}']
            us=0
            for u,v in ps[1:]:
                us+=max(20,round(math.hypot(u-x,v-y)*1e6/178))
                rows.append(f'{us/1e6:.6f} {u} {v}')
                x,y=u,v
            f.write(f'stroke tool=p{k} interp=linear gap=0.004 F=0.45 cols=(t,x,y) rows=['+' '.join(rows)+'] { }\n')
    print(d,'distinct',len(seen),flush=True)

def perform(src,out,mode='entropy',minimum=100000):
    trace=native()
    wall=time.time()
    with open(src) as f:
        head=''.join(next(f) for i in range(5+2*len(WIDTH)))
        s=start(head,mode)
        doc=nib.loads(head,providence=s.providence)
        cursor=round(doc['duration']*1e6)
        stats=StrokeStats()
        counts=[0]*len(WIDTH)
        inked=n=0
        length=volume=0.
        for line in f:
            if not line.startswith('stroke tool=p'):raise ValueError('not a linear edition file')
            i=int(line[13]); tool=s.tools['p'+str(i)]
            vals=array('d',map(float,line.split('rows=[')[1].split(']')[0].split()))
            assert len(vals)%3==0 and vals[0]==0
            cursor+=4000
            ok=trace(s.h,tool,vals.buffer_info()[0],len(vals)//3,cursor/1e6,s.px_mm,C.byref(stats))
            if ok<=0:raise RuntimeError('ink stroke failed')
            cursor+=round(vals[-3]*1e6)
            counts[i]+=1
            n+=1
            length+=stats.length_mm
            volume+=stats.deposited_ul
            inked+=int(stats.deposited_ul>0 and stats.length_mm>0)
            if n%25000==0:print(n,inked,round(time.time()-wall,2),round(s.memory_bytes/1e6),flush=True)
        s.advance(cursor/1e6+20)
        info=dict(size=[s.W,s.H],extent=[s.W,s.H],origin=[0,0],mm=[s.width_mm,s.height_mm],dpi=s.dpi,quality='final',
                  providence=s.providence.mode,epoch_ns=s.providence.epoch_ns,strokes=n,inked=inked,by_pen=counts,
                  length_mm=round(length,3),deposited_ul=round(volume,6),duration_s=cursor/1e6)
        print(info,flush=True)
        if inked<minimum:raise ValueError('fewer than the required ink-bearing strokes')
        im=Image.fromarray(s.render(gray=True))
        s.close()
    write_scan(im,out,info)
    print(out,round(time.time()-wall,2),flush=True)
if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('source',type=Path)
    parser.add_argument('--dpi',type=int,default=400)
    parser.add_argument('--score-only',action='store_true')
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    src=args.source
    if src.suffix=='.marks':
        dst=src.with_suffix('.nib')
        score(src,dst,args.dpi)
        src=dst
    if not args.score_only:
        perform(src,args.output or src.with_suffix('.png'))
