"""Roost. A black sun coming apart above eight successive passes."""
from press import Plate
import math,random
import numpy as np
rng=random.Random(4798)
U=rng.uniform
p=Plate(222,108,'Roost',seed=4798)
pi=math.pi
x=np.arange(5,217.001,.075)
# Eight different profiles, each built along its own fault lines
H=[]
for i in range(8):
    a=1+i*.11
    y=44+5.9*i+np.sin(.049*x+i*1.35)*5.5+np.sin(.091*x+1.6*i)*2.1
    y-=np.abs((x-102)/105)**1.7*(15 if i<2 else 11)
    y+=np.exp(-((x-(85+3*i))/29)**2)*4
    for j in range(14):
        y+=np.cos(U(.13,.25)*1.5**j*x+U(-pi,pi))*U(.8,2.1)*.745**j
    if i:y=np.maximum(y,H[-1]+.3)
    H.append(y)
# Begin with the black, hand-spun disk
a,b,r=89.,39.,31.3
for j in range(401):
    z=r-j*.078
    t=U(-pi,pi)
    end=t+2*pi
    while t<end:
        e=t+U(.86,1.94)/z
        if t>=end:break
        e=min(end,t+(e-t))
        if (e-t)*z<.1:break
        pts=[]
        for s in [t,(e+t)*.5,e]:
            g=z+U(-.019,.019)
            pts.append((a+g*math.cos(s),b+g*math.sin(s)))
        X,Y=pts[1]
        cut=H[0][round((X-5)/.075)]-.43
        # The upwind edge breaks apart into longer and longer flecks
        if Y<cut and not(X>a+6 and Y<b and z>25 and rng.random()<((z-25)/6.7)**2*.52):
            p.path(pts,.14)
        t=e
def crow(X,Y,sz,t):
    c=math.cos(t);s=math.sin(t)
    def xy(x,y):return X+sz*(x*c-y*s),Y+sz*(x*s+y*c)
    ext=U(.48,1.18)
    amp=U(-1.3,1.2)
    for n in (-1,1):
        m=1 if n<0 else ext
        p.path([xy(0,.1),xy(n*.20*m,-.19),xy(n*.56*m,-.30*amp),xy(n*.78*m,-.47*amp),xy(n*m,-.81*amp)],max(.1,sz*.114))
        if sz>.63:p.path([xy(0,0),xy(n*.27*m,-.03),xy(n*.54*m,-.18*amp),xy(n*.84*m,-.57*amp)],max(.1,.135*sz))
    p.path([xy(-.16,.19),xy(0,-.078),xy(.16,.19)],max(.1,sz*.21))
# A flock splitting off into three wind currents
for j in range(1920):
    u=rng.betavariate(.87,2.0)
    X=104+109*u
    Y=23+7*math.sin(u*6.2)-8*math.cos(u*2.7)+rng.gauss(0,2.4+u*5)+4*math.cos(u*16)*rng.choice([-1,1])
    sz=.2+u*.36+(rng.random()**10)*(.64+u*1.55)
    if 5+sz*2<Y and Y+sz*2<H[0][round((X-5)/.075)]-2 and (X-a)**2+(Y-b)**2>(r-2)**2:
        crow(X,Y,sz,U(-.8,.78))
for X,Y,z,t in [(152,11,2.6,.24),(176,10,1.92,-.38),(190,18,3,.32),(200,11,1.3,-.25),(143,16,1.7,-.3)]:crow(X,Y,z,t)
for i,y in enumerate(H):
    # All marks fall from an individual summit into the evening mist
    cap=np.min(np.stack(H[i+1:]),axis=0)-.36 if i<7 else np.full(len(x),102.5)
    for k in range(0,len(x)-1,7):
        e=min(k+8,len(x))
        p.path(list(zip(x[k:e],y[k:e])),.10 if i<4 else .19)
    for k in range(5,len(x)-5):
        d=(cap[k]-y[k])
        if d<.24:continue
        slope=np.clip((y[k+4]-y[k-4])/.6,-1.8,1.8)
        f=.17+i*.077+.10*math.cos(x[k]*.22-i)+.065*slope
        v=0
        while v<d-.18:
            u=min(v+U(.36,1.21),d-.01)
            depth=(v+u)/(2*d)
            shade=(f*(1-depth)**1.04+.034) if i<7 else (.78+.18*math.cos(x[k]*.22+v*.18))
            if rng.random()<shade:
                # Small following strokes slant with the nearest fold
                m=int(np.clip(round(slope*1.3),-3,3))
                if y[k+m]+.01<y[k]+u<cap[k+m]-.04:
                    p.line(x[k]+U(-.018,.018),y[k]+v,x[k+m]+U(-.018,.018),y[k]+u,.10 if i<4 else (.14 if i<7 else .19))
            v=u+U(.018,.19)
# Coniferous ridge. Broken branches seen against the mist
for _ in range(660):
    k=rng.randint(48,len(x)-48)
    X=x[k]
    s=U(.25,.68)+.35*math.cos(.23*X)**2
    z=(1.3+8.9*(abs(X-110)/110)**1.6)*s
    Y=H[7][k]+.12
    p.line(X,Y,X,Y-z,.14)
    for t in np.arange(.15,.98,.132/z):
        f=rng.choice((-1,1))
        w=U(.08,.26)*z*t**.7
        if w>.076:p.path([(X,Y-(1-t)*z),(X+f*w*.66,Y-(1-t)*z+w*.53),(X+f*w,Y-(1-t)*z+w*.65)],.14)
p.save()
