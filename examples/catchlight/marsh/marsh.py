"""Marsh's score-writing tools. Python standard library only.
Each trace or hatch line is performed by a loaded tool in INKWELL.
Run each artwork script next to this module to regenerate the .nib score.
"""
from pathlib import Path
from math import *
import re
from random import Random

def n(a):
    s=f"{a:.3f}".rstrip('0').rstrip('.')
    return '0' if s=='-0' else s

def mix(p,q,t):
    return tuple(a*(1-t)+b*t for a,b in zip(p,q))
def cubic(p,q,r,s,t):
    return mix(mix(mix(p,q,t),mix(q,r,t),t),mix(mix(q,r,t),mix(r,s,t),t),t)
def curve(p,q,r,s,N=18):
    return [cubic(p,q,r,s,i/N) for i in range(N+1)]

def outline(d):
    """Expand absolute cubics and lines into a guide for inked contours."""
    if type(d)!=str: return d
    v=iter(re.findall(r'[MLCQZ]|[-+]?(?:\d*\.)?\d+',d))
    get=lambda:(float(next(v)),float(next(v)))
    out=[]
    for z in v:
        if z in 'ML': out.append(get())
        elif z=='Z': out.append(out[0])
        elif z=='C': out.extend(curve(out[-1],get(),get(),get())[1:])
        elif z=='Q':
            u,w=get(),get()
            out.extend(curve(out[-1],mix(out[-1],u,2/3),mix(w,u,2/3),w)[1:])
        else: out.append((float(z),float(next(v))))
    return out

def arc(x,y,a,b=None,start=0,end=tau,N=64,phi=0):
    b=a if b is None else b
    c,s=cos(phi),sin(phi)
    return [(x+cos(t)*a*c-sin(t)*b*s,y+cos(t)*a*s+sin(t)*b*c) for t in (start+(end-start)*i/N for i in range(N+1))]
def xy(p):
    return n(p[0])+' '+n(p[1])

class Score:
    def __init__(self,title,w,h,dpi,seed,tone,palette,paper='bristol-vellum',tex=''):
        self.r=Random(seed)
        self.head=[f'nib 0\npage size=({w}mm,{h}mm) dpi={dpi} title="{title}" author="Marsh" seed={seed} settle=18s',
            f'paper stock = {paper} {{ tone=#{tone} {tex} }}']
        self.a=[]
        self.loaded=set()
        self.command('hand tilt=8 az=16 lift=.022s travel=.08s speed=175mm/s')
        for name,(r,g,b,*spec) in palette.items():
            od,k,dr=(spec+[3.1,.42,35][len(spec):])
            self.head.append(f'ink {name} = india {{ tint_r={r} tint_g={g} tint_b={b} waterfast=1 optical_density={od} od_per_um={k} drying_rate={dr} }}')
    def tool(self,c,w):
        t=c+str(w).replace('.','x')
        if t in self.loaded: return t
        self.loaded.add(t)
        if w=='nib':
            self.head.append(f'tool {t} = nikko-g {{ reservoir=180 feed=2 catch=.04 spatter=.15 }}')
            self.command(f'dip {t} {c} dwell=.6s')
        else:
            if w=='brush': s='tip_shape=brush tip_diameter=3.3 compression=.65'
            elif w=='wide': s='tip_shape=brush tip_diameter=8 compression=.55'
            else: s=f'tip_shape=needle tip_diameter={n(w*.93)}'
            self.head.append(f'tool {t} = felt {{ {s} wear=.003 reservoir=420 felt_capacity=2.2 capillary_feed=9 saturation_recovery=.06 }}')
            self.command(f'refill {t} {c} dwell=.45s')
        return t
    def command(self,x): self.a.append(x)
    def note(self,x): self.a.append('\n# '+x)
    def path(self,d,c,w=.25,F=None,v=None):
        if type(d)!=str:
            if len(d)<2:return
            d='M'+' '.join(map(xy,d))
        if not d.startswith("M"):d="M"+d
        t=self.tool(c,w)
        if F is None:
            F=.25 if w!='nib' else .45
        if type(F) in (list,tuple):
            F='['+' '.join(f'{n(j/(len(F)-1))}:{n(f)}' for j,f in enumerate(F))+']'
        a=f'path "{d}" tool={t} ink={c} F={F}'
        if w=='nib':a+=' tilt=37 az=58'
        if v:a+=f' speed={v}'
        self.command(a)
    def line(self,x,y,u,v,c,w=.25,*args):
        self.path([(x,y),(u,v)],c,w,*args)
    def circle(self,x,y,r,c,w=.25,b=None):
        b=r if b==None else b
        self.path(f'M{xy((x+r,y))} A{n(r)} {n(b)} 0 1 1 {xy((x-r,y))} A{n(r)} {n(b)} 0 1 1 {xy((x+r,y))}',c,w)
    def dot(self,x,y,d,c):
        if d<2.1:
            w=max(.1,round(d*10)/10)
            self.line(x-.025,y,x+.025,y,c,w)
        else:self.fill(arc(x,y,d/2),c,.44)
    def hatch(self,shells,c,w=.35,step=None,ang=0,rough=0,taper=False):
        """Draw parallel ruled strokes up to an even-odd collection of outlines."""
        if step==None:step=w*.76
        cs,sn=cos(ang),sin(ang)
        convert=lambda p:(p[0]*cs+p[1]*sn,-p[0]*sn+p[1]*cs)
        inv=lambda x,y:(x*cs-y*sn,x*sn+y*cs)
        edges=[]
        for d in shells:
            s=list(map(convert,outline(d)))
            edges+= [(p,q) for p,q in zip(s,s[1:]+s[:1]) if p[1]!=q[1]]
        a=min(min(p[1],q[1]) for p,q in edges); b=max(max(p[1],q[1]) for p,q in edges)
        for i in range(ceil((b-a)/step)):
            y=a+(i+.45)*step
            xs=sorted(p[0]+(q[0]-p[0])*(y-p[1])/(q[1]-p[1]) for p,q in edges if min(p[1],q[1])<=y<max(p[1],q[1]))
            for x1,x2 in zip(xs[::2],xs[1::2]):
                if x2-x1<.035:continue
                l=inv(x1+self.r.uniform(-rough,rough),y)
                r=inv(x2+self.r.uniform(-rough,rough),y+self.r.uniform(-.15,.15)*rough)
                if i%2: l,r=r,l
                if taper:self.path([l,r],c,'brush',[.04,w,.08])
                else:self.path([l,r],c,w)
    def fill(self,d,c,w=.38,holes=(),edge=None,ang=0):
        self.hatch([d]+list(holes),c,w,ang=ang)
        if edge:
            for shape in [d]+list(holes):
                s=outline(shape); self.path(s+[s[0]],c,edge)
    def save(self,name):
        f=Path(__file__).with_name(name+'.nib')
        f.write_text('\n'.join(self.head+['']+self.a)+'\n')
        print(name,len(self.a),'events')
