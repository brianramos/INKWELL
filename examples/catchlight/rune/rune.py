"""Reissue Rune's hand scores. Run with Python 3, then use INKWELL render on each NIB.
Intended as a drawing program. Nothing here reads or writes image data.
"""
import math as m, random, re
from pathlib import Path
from math import sin,cos,pi,sqrt,hypot
here=Path(__file__).parent
def n(x):
    return str(round(x,3)).rstrip('0').rstrip('.') if '.' in str(round(x,3)) else str(x)

def begin(title,w,h,dpi,key,tone='#fff3d4',texture='bristol-vellum'):
    global marks,tools,defs,R,un,identify
    identify=True
    R=random.Random(key)
    un=R.uniform
    tools=set()
    marks=[]
    defs=[f'''nib 0
page size=({w},{h}) dpi={dpi} title="{title}" author="Rune" seed={key} settle=4s
paper linen = {texture} {{ tone={tone} grain=18deg specks=0.25 }}
ink coal=india {{ waterfast=1 drying_rate=84 tint_r=1.06 tint_g=.9 tint_b=.75 od_per_um=1.1 }}
ink blood=india {{ waterfast=1 drying_rate=84 tint_r=.034 tint_g=.68 tint_b=.89 od_per_um=1.1 }}
ink pale=india {{ waterfast=1 drying_rate=72 tint_r=.254 tint_g=.108 tint_b=.065 od_per_um=.3 }}
ink pearl=india {{ waterfast=1 drying_rate=75 tint_r=.061 tint_g=.036 tint_b=.02 od_per_um=.2 }}
hand tilt=6 speed=166 lift=.045 travel=.12''']
def save(name):
    (here/(name+'.nib')).write_text('\n'.join(defs+marks)+'\n')
    print(name,len(marks))
def note(txt):
    marks.append('\n# '+txt)
def instrument(width,color):
    k=color+str(int(round(width*100))) if width else color+'quill'
    if k not in tools:
        tools.add(k)
        if width:
            defs.append(f'tool {k} = fineliner-03 {{ tip_shape=needle tip_diameter={n(width*.88)} compression=3 wear=.005 reservoir=460 capillary_feed=20 felt_capacity=2 saturation_recovery=.027 }}')
        else:
            defs.append(f'tool {k} = brush-pen {{ tip_diameter=12 compression=1.5 wear=.001 reservoir=640 capillary_feed=40 felt_capacity=5 saturation_recovery=.04 }}')
        marks.append(f'refill {k} {color} dwell=.5')
    return k
def path(d,w=.24,c='coal',F=None,speed=None):
    k=instrument(w,c)
    adj=(f' ink={c}' if identify else '')+(f' F={F}' if F else '')+(f' speed={speed}' if speed else '')
    marks.append(f'path "{d}" tool={k}{adj}')
def seq(P):
    return ' '.join(n(u)+' '+n(v) for u,v in P)
def line(P,w=.24,c='coal',**kwargs):
    path('M'+seq(P),w,c,**kwargs)
def L(x,y,u,v,w=.24,c='coal',**kwargs):
    line([(x,y),(u,v)],w,c,**kwargs)
def circle(x,y,rx,w=.25,c='coal',ry=None):
    if ry is None: ry=rx
    a=' A'+n(rx)+' '+n(ry)+' 0 1 1 '
    path('M'+seq([(x-rx,y)])+a+seq([(x+rx,y)])+a+seq([(x-rx,y)]),w,c)
def dot(x,y,d=.38,c='coal'):
    L(x-.021,y,x+.022,y,d,c,speed=14)
def disc(x,y,r,c='coal'):
    if r<2.1: dot(x,y,round(r*2,2),c);return
    width=min(4,r*2/3)
    steps=m.ceil((r-width/2)/(.8*width))
    for j in range(steps+1):
        radius= (r-width/2)*(1-j/(steps+.27))
        circle(x,y,radius,round(width,2),c)
def force(w):
    # reverse the pressure law on the flexible felt
    return n(.018+3.68*(.5-sin(m.asin(1-2*min(1,max(0,(w-.12)/12)))/3)))
def pressure(W):
    if type(W[0]) in (tuple,list):
        return '['+' '.join(str(u)+':'+force(z) for u,z in W)+']'
    return '['+' '.join(n(i/(len(W)-1))+':'+force(z) for i,z in enumerate(W))+']'
def sweep(d,W,c='coal',speed=None):
    path(d,0,c,F=pressure(W),speed=speed)
def frame(x=0,y=0,s=1,angle=0,mirror=1):
    ca,sa=cos(angle),sin(angle)
    return lambda u,v:(x+s*(u*ca-v*mirror*sa),y+s*(u*sa+v*mirror*ca))
def turn(T,D):
    def tr(mo):
        a,b=mo[0].split()
        return seq([T(float(a),float(b))])
    return re.sub(r'-?[\d.]+\s+-?[\d.]+',tr,D)
