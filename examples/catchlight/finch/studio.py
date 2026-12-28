"""Finch | A tray of charged pens for writing physical NIB scores.
Run each work script in Python with numpy, scipy and svgpathtools installed.
The resulting .nib files need only INKWELL. No image processing.
"""
from pathlib import Path
import math
import numpy as np
from random import Random
from svgpathtools import parse_path

def n(x):
    return str(round(float(x),3)).rstrip('0').rstrip('.')

def spline(vertices, count=240):
    from scipy.interpolate import CubicSpline
    p=np.asarray(vertices,float).reshape((-1,2))
    t=np.r_[0,np.cumsum(np.linalg.norm(np.diff(p,axis=0),axis=1)**.65)]
    return CubicSpline(t/t[-1],p,bc_type='natural')(np.linspace(0,1,count))

def outline(data):
    part=parse_path(data)
    return np.array([[z.real,z.imag] for seg in part for z in [seg.point(f) for f in np.linspace(0,1,max(2,int(seg.length()/.28)+1))]])

class Desk:
    def __init__(self,title,size,dpi,seed,tone='#fff5e3',paper='watercolor-hot',speed=95):
        self.lines=['nib 0',f'page size=({size[0]}mm,{size[1]}mm) dpi={dpi} title="{title}" author="Finch" seed={seed} settle=16s',f'paper sheet = {paper} {{ tone={tone} specks=.22 fiber_contrast=.068 }}',
            f'hand lift=.045s travel=.18s speed={speed} tilt=15deg az=25deg']
        self.r=Random(seed)
        self.rnd=self.r.uniform
        self.names={}
        self.loaded=set()
        self.speed=speed
        self.head=[]
    def ink(self,name,tints,od=3,weight=.29,other=''):
        self.head.append(f'ink {name} = india {{ tint_r={tints[0]} tint_g={tints[1]} tint_b={tints[2]} optical_density={od} od_per_um={weight} drying_rate=22 waterfast=1 {other} }}')
    def pen(self,key):
        if key in self.loaded: return
        profile,ink=key.split('_')
        if profile in ('flex','hair'):
            what='nikko-g { feed=2 catch=.24 spatter=.15 }' if profile=='flex' else 'maru { feed=2.3 catch=.16 }'
        elif profile=='wash':
            what='goat-large { carry=.56 fringe=.74 diameter=6 }'
        elif profile=='sable':
            what='sable-2 { fringe=.57 carry=.14 }'
        elif profile.startswith('b'):
            d=float(profile[1:])/100
            what=f'brush-pen {{ tip_diameter={n(d)} compression=1 wear=.001 reservoir=950 felt_capacity=8 capillary_feed=11 }}'
        else:
            d=float(profile[1:])/100
            what=f'fineliner-03 {{ tip_shape=needle tip_diameter={n(d)} wear=.001 reservoir=950 felt_capacity=4 capillary_feed=10 }}'
        self.head.append('tool '+key+' = '+what)
        self.loaded.add(key)
        self.reload(key)
    def reload(self,key):
        profile,ink=key.split('_')
        self.lines.append(('dip ' if profile in ('flex','hair','sable','wash') else 'refill ')+key+' '+ink)
    def note(self,text):
        self.lines.extend(['','# '+text])
    def put(self,line):
        self.lines.append(line)
    def path(self,key,data,F=.4,extra=''):
        self.pen(key)
        if isinstance(data,str): data=data.strip()
        else: data='M'+' '.join(n(v) for v in np.asarray(data).ravel())
        self.put(f'path "{data}" tool={key} ink={key.split('_')[-1]} F={F} {extra}'.rstrip())
    def lineshape(self,key,points,F=.5,speed=None,linear=False):
        self.pen(key)
        p=np.array(points).reshape((-1,2))
        t=0
        speed=speed or self.speed
        body=[]
        profile=hasattr(F,'__len__')
        for i,(x,y) in enumerate(p):
            if i>0:
                dt=math.hypot(*(p[i]-p[i-1]))/speed
                t+=max(.0015,dt)
            body.append(f'{n(t)} {n(x)} {n(y)} {n(F[i] if profile else F)}')
        interp='linear' if linear else 'catmull'
        self.put(f'stroke tool={key} ink={key.split('_')[-1]} interp={interp} cols=(t,x,y,F) rows=['+'  '.join(body)+'] {}')
    def oval(self,key,x,y,rx,ry=None,F=.4):
        ry=ry or rx
        self.path(key,f'M{n(x-rx)} {n(y)} a{n(rx)} {n(ry)} 0 1 1 {n(2*rx)} 0 a{n(rx)} {n(ry)} 0 1 1 {n(-2*rx)} 0',F)
    def dot(self,key,x,y):
        self.lineshape(key,[(x-.036,y),(x+.036,y)])
    def hatch(self,key,poly,step=.54,ang=0,swell=.02,f=.4,exclusions=(),margin=0,swipe=False):
        # Parallel passes. Every enclosure, including each hole, is cut at the tip.
        cr,si=math.cos(math.radians(ang)),math.sin(math.radians(ang))
        transform=np.array([[cr,-si],[si,cr]])
        polys=[(outline(p) if isinstance(p,str) else np.array(p).reshape(-1,2))@transform for p in (poly,*exclusions)]
        a=np.vstack(polys)
        b=np.vstack([np.roll(p,1,axis=0) for p in polys])
        yb,yt=min(polys[0][:,1]),max(polys[0][:,1])
        for j,y in enumerate(np.arange(yb+step*.5,yt,step)):
            m=((a[:,1]>y)!=(b[:,1]>y))
            l,r=a[m],b[m]
            xs=np.sort(l[:,0]+(r[:,0]-l[:,0])*(y-l[:,1])/(r[:,1]-l[:,1]))
            for u,v in zip(xs[::2],xs[1::2]):
                if v-u<margin*2+.06: continue
                q=u+self.rnd(-swell,swell)+margin
                s=v+self.rnd(-swell,swell)-margin
                if s<=q: continue
                pts=np.array([(q,y+self.rnd(-swell,swell)),(s,y+self.rnd(-swell,swell))])@transform.T
                if swipe and j%2: pts=pts[::-1]
                self.lineshape(key,pts,f)
    def save(self,name):
        dest=Path(__file__).with_name(name+'.nib')
        dest.write_text('\n'.join(self.lines[:4]+self.head+self.lines[4:])+'\n')
        print(dest.name,len(self.lines),'events')
