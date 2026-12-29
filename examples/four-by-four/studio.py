"""Re-score the original four drawings, or play a generated linear NIB directly.
Adapter extends the INKWELL Begets streaming example with variable force,
arbitrary instruments, explicit jar events and wet pauses.
"""
import os,sys,math,ctypes as C,subprocess,re,json,time,traceback,importlib.util
from pathlib import Path
from array import array
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
root=Path(__file__).resolve().parent
os.chdir(root)
os.environ.update(OMP_NUM_THREADS='1',INKWELL_THREADS='1',OPENBLAS_NUM_THREADS='1')
engine=Path(os.getenv('INKWELL_ROOT',root.parents[1])).resolve()
sys.path.insert(0,str(engine))
from inkwell import nib,providence
from inkwell.sim import Sim
from inkwell._lib import StrokeStats
from inkwell.inspection import write_scan
from PIL import Image
sources=['ivory','flint','onyx','opal']
rows=['ll','ld','dd','dl']
def build():
    subprocess.run(['gcc','-fPIC','-O3','-shared','keys.c','-I'+str(engine/'src'),str(engine/'lib/libinkwell.so'),'-lm','-o','keys.so'],check=True)

def original(name):
    p=engine/'examples'/'begets'/name/'wall.nib'
    paths=[]
    with p.open() as f:
        next(f)
        w,h=map(float,re.search(r'size=\(([.0-9]+)mm,([.0-9]+)mm',next(f)).groups())
        for line in f:
            if line.startswith('stroke'):
                data=list(map(float,line.partition('rows=[')[2].partition(']')[0].split()))
                paths.append((int(line[13]),list(zip(data[1::3],data[2::3]))))
    return w,h,paths

class Score:
    def __init__(self,w,h,seed,file):
        self.w,self.h,self.seed,self.file=w,h,seed,file
        self.n=0
    def setup(self,body):
        head=f'nib 0\npage size=({self.w}mm,{self.h}mm) dpi=525 title={json.dumps(self.title,ensure_ascii=False)} seed={self.seed} settle=20s\nhand travel=0.1s lift=0.004s tilt=6deg az=30deg\n'+body.strip()+'\n'
        nib.loads(head,providence=providence.resolve('fixed'))
        self.file.write(head)
    def wait(self,seconds):
        self.file.write(f'wait {seconds:.6f}s\n')
    def dip(self,tool,ink,depth=3,dwell=.4,wipe=.3):
        self.file.write(f'dip {tool} {ink} depth={depth:.5f}mm dwell={dwell:.6f}s wipe={wipe:.6f}\n')
    def mark(self,tool,pts,f=.45,speed=178,tilt=6,az=30,gap=.004):
        forces=f if hasattr(f,'__len__') else [f]*len(pts)
        assert len(pts)==len(forces) and len(pts)>1 and speed>0
        us=0
        data=[]
        for j,((x,y),force) in enumerate(zip(pts,forces)):
            if not (0<=x<=self.w and 0<=y<=self.h and 0<=force<=50):raise ValueError((x,y,force))
            if j:us+=max(20,round(math.hypot(x-u,y-v)*1e6/speed))
            data.append(f'{us/1e6:.6f} {x:.5f} {y:.5f} {force:.5f}')
            u,v=x,y
        self.n+=1
        self.file.write(f'stroke tool={tool} interp=linear gap={gap:.6f} tilt={tilt:.4f}deg az={az%360:.4f}deg cols=(t,x,y,F) rows=['+' '.join(data)+'] { }\n')

def compose(row,name):
    folder=Path(row)
    spec=importlib.util.spec_from_file_location('artist',folder/'artist.py')
    artist=importlib.util.module_from_spec(spec);spec.loader.exec_module(artist)
    w,h,paths=original(name)
    with (folder/(name+'.nib')).open('w',encoding='utf8') as fp:
        s=Score(w,h,40981+rows.index(row)*100+sources.index(name),fp)
        artist.remix(s,name,paths)
    (folder/(name+'.json')).write_text(json.dumps(dict(title=s.title,note=s.note,recipe=s.recipe,mm=[w,h],original=len(paths),marks=s.n),ensure_ascii=False,indent=2),encoding='utf8')
    print(row,name,'composed',s.n,flush=True)

def play(row,name,draft=False):
    fpath=Path(row)/name
    start=time.monotonic()
    trace=C.CDLL(str(root/'keys.so')).trace
    trace.argtypes=[C.c_void_p,C.c_void_p,C.c_void_p,C.c_int,C.c_double,C.c_double,C.c_double,C.c_double,C.POINTER(StrokeStats)]
    trace.restype=C.c_int
    import gzip
    score=fpath.with_suffix('.nib')
    with (score.open(encoding='utf8') if score.exists() else
          gzip.open(score.with_suffix('.nib.gz'),'rt',encoding='utf8')) as f:
        head=''
        for line in f:
            if line.startswith(('stroke ','wait ','dip ')):break
            head+=line
        mode=providence.resolve('fixed')
        doc=nib.loads(head,providence=mode)
        p=doc['page']
        s=Sim(p['width'],p['height'],175 if draft else p['dpi'],int(p['seed']),providence=mode,threads=1)
        s.set_quality('draft' if draft else 'final')
        s.set_paper(doc['papers'][doc['sheet']]['params'])
        for k,i in doc['inks'].items():s.define_ink(k,i['params'])
        for k,i in doc['tools'].items():s.tool(i['type'],i['params'],k)
        for e in doc['events']:
            s.advance(e['t']);s.load(s.tools[e['tool']],s.inks[e['ink']],e['depth'],e['dwell'],e['wipe'])
        cursor=round(doc['duration']*1e6)
        stats=StrokeStats();length=volume=0.; inked=n=dips=0
        counts=Counter()
        from itertools import chain
        for l in chain([line],f):
            if l.startswith('stroke'):
                a,b=l.split('rows=[')
                _,key,_,gap,tilt,az,_=a.split()
                key=key[5:]
                vals=array('d',map(float,b.partition(']')[0].split()))
                cursor+=round(float(gap[4:])*1e6)
                assert trace(s.h,s.tools[key],vals.buffer_info()[0],len(vals)//4,cursor/1e6,s.px_mm,math.radians(float(tilt[5:-3])),math.radians(float(az[3:-3])),C.byref(stats))>0
                cursor+=round(vals[-4]*1e6)
                counts[key]+=1;n+=1
                length+=stats.length_mm;volume+=stats.deposited_ul
                inked+=int(stats.deposited_ul>0 and stats.length_mm>0)
                if n%25000==0:print(row,name,n,inked,round(time.monotonic()-start,1),round(s.memory_bytes/1e6),flush=True)
            elif l.startswith('wait'):
                cursor+=round(float(l.strip()[5:-1])*1e6);s.advance(cursor/1e6)
            elif l.startswith('dip'):
                _,k,i,d,dt,w=l.split();cursor+=100000; s.advance(cursor/1e6)
                s.load(s.tools[k],s.inks[i],float(d[6:-2]),float(dt[6:-1]),float(w[5:]));cursor+=round(float(dt[6:-1])*1e6);dips+=1
            else:raise ValueError(l)
        s.advance(cursor/1e6+20)
        info=dict(size=[s.W,s.H],extent=[s.W,s.H],origin=[0,0],mm=[s.width_mm,s.height_mm],dpi=s.dpi,quality=s.quality,
             providence=mode.mode,epoch_ns=mode.epoch_ns,strokes=n,inked=inked,by_pen=dict(counts),dips=dips,
             length_mm=round(length,3),deposited_ul=round(volume,6),duration_s=cursor/1e6)
        im=Image.fromarray(s.render(gray=False));s.close()
        write_scan(im,str(fpath)+('-proof.png' if draft else '.png'),info)
        print(row,name,'DONE',inked,'/',n,round(time.monotonic()-start,2),flush=True)
def job(jobargs):
    row,name,task=jobargs
    try:
        if task in ('proof','score','both'):compose(row,name)
        if task!='score':play(row,name,task=='proof')
        return True
    except Exception:
        print('ERROR',row,name,flush=True);traceback.print_exc();return False
if __name__=='__main__':
    task,selection=sys.argv[1:3]
    if not Path('keys.so').exists() or Path('keys.so').stat().st_mtime<Path('keys.c').stat().st_mtime:build()
    jobs=[(row,name,task) for row in selection.split(',') for name in (sys.argv[3:] or sources)]
    with ProcessPoolExecutor(max_workers=min(len(jobs),int(os.environ.get('JOBS',6)))) as pool:
        if not all(list(pool.map(job,jobs))):sys.exit(1)
