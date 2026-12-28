"""Widow's brood. An impossible pinned specimen."""
from press import Plate
import math,random
import numpy as np
rng=random.Random(741)
U=rng.uniform
p=Plate(196,188,"Widow’s Brood",seed=741)
pi=math.pi
def mirror(pts,w):
    p.path([(98+x,y) for x,y in pts],w)
    p.path([(98-x,y) for x,y in pts],w)
def ray(x,y,t,z):
    return x+z*math.cos(t),y+z*math.sin(t)
def circle(x,y,r,w):mirror([ray(x,y,t,r) for t in np.linspace(0,2*pi,68)],w)
def ocellus(x,y,r):
    # pearly double rim
    for z in [.97,.88,.84,.72,.69]:circle(x,y,z*r,.14 if r<6 else .26)
    for i in range(round(32*r)):
        t=i*2*pi/round(32*r)
        a,b=U(.3,.57),U(.62,.73)
        if r*(b-a)>.09:mirror([ray(x,y,t,r*a),ray(x,y,t+U(-.042,.042),r*b)],rng.choice([.10,.14,.19]))
    for i in range(round(14*r)):
        t=U(0,2*pi)
        mirror([ray(x,y,t,.92*r),ray(x,y,t,r*U(.98,1.12))],.14)
    # Glassy pupil with a hard glint
    for v in np.arange(-r*.40,r*.40,.10):
        s=math.sqrt(max(0,(.4*r)**2-v*v))
        d=(.112*r)**2-(v+.16*r)**2
        if d>0:
            a=.21*r-math.sqrt(d);b=.21*r+math.sqrt(d)
            if a+s>.08:mirror([(x-s,y+v),(x+a,y+v)],.14)
            if s-b>.08:mirror([(x+b,y+v),(x+s,y+v)],.14)
        elif s>.045:mirror([(x-s,y+v),(x+s,y+v)],.14)
# A moth's two wing-pairs are ruled from different hinges.
def wing(base,profile,eyes,N):
    x,y=base
    t0,t1=profile[0][0],profile[-1][0]
    K=np.linspace(t0,t1,2401)
    import bisect
    def length(t):
        j=min(len(profile)-2,max(0,bisect.bisect_right(profile,(t,200))-1))
        a,b=profile[j];c,d=profile[j+1]
        q=(t-a)/(c-a)
        n=N*(t-t0)/(t1-t0)
        return b+(d-b)*q-1.42*(.5+.5*math.cos(2*pi*n))**4
    def at(t,z):return ray(x,y,t,z)
    for z in [0,.45,1.3]:
        for i in range(0,len(K)-1,12):
            mirror([at(t,length(t)-z) for t in K[i:i+13:3]],.38 if z==0 else .19)
    for i in range(N+1):
        t=t0+(t1-t0)*i/N
        lim=length(t)
        for z in np.arange(2,lim-1,.87):
            if all(math.dist(at(t,z),(a,b))>r*1.14+.6 for a,b,r in eyes):
                mirror([at(t,z),at(t,z+.91)],.19)
    # Pigment decides the weight and angle of every overlapping scale.
    for i in range(round(4.48*N*1000)):
        t=U(t0,t1)
        z=math.sqrt(rng.random())
        L=length(t)
        q=z*L
        if q<1 or rng.random()>L/96:continue
        X,Y=at(t,q)
        n=(t-t0)/(t1-t0)*N
        v=abs(n-round(n))
        d=(1-z)*L
        if d<.45:continue
        f=min(math.hypot(X-a,Y-b)/r for a,b,r in eyes)
        if f<1.10:continue
        band=z+.019*math.sin(3*t)+.026*math.cos(2*pi*v)
        if .68<band<.76 and f>1.3 and rng.random()<.92:continue
        if .90<band<.925 and rng.random()<.6:continue
        if v<.038:continue
        if f<1.23:
            w=.55
        elif z>.80:w=.26 if v<.23 else .19
        elif z<.35:w=.26
        elif .44<band<.55 and rng.random()<.52:w=.14
        elif v<.13:w=.26
        else:w=.26
        h=U(.37,1.06)*(1.55 if z<.64 else 1)
        alpha=t+.57*math.sin(2*pi*n)+U(-.12,.12)
        mirror([ray(X,Y,alpha,-h*.64),(X,Y),ray(X,Y,alpha+.36,h*.45)],w)
    for a,b,r in eyes:ocellus(a,b,r)
wing((5,74),[(-1.24,10),(-1.14,23),(-1.0,41),(-.83,65),(-.71,86),(-.615,103.6),(-.59,103),(-.46,92),(-.22,79),(.03,69),(.18,57),(.25,42),(.30,18)],[(51,52,13),(27,64,5.6),(77,28,2.1),(63,70,3.8)],14)
wing((5,83),[(.148,46),(.23,61),(.35,68),(.52,71),(.75,66),(.92,60),(1.05,64),(1.15,101),(1.19,96),(1.24,55),(1.33,46),(1.51,30),(1.56,16)],[(35,114,10.8),(54,103,4.2),(21,125,4.4)],12)
# abdomen, with jointed annuli
for i in range(4500):
    t=U(0,1)
    x=U(-1,1)*5.1*(1-t*t)**.54
    y=87+49*t
    v=math.sin((y+.08*x*x)*1.57)
    if v<-.86 or (abs(x)<1.02 and rng.random()<.6):continue
    p.line(98+x,y,98+x+x*.14,y+U(.32,1.02),.26)
# collar and head
for y,s,h in [(79,9,16),(62,6,6)]:
    for i in range(round(s*h*20)):
        u=U(0,2*pi)
        d=math.sqrt(rng.random())
        a=s*math.cos(u)*d;b=h*math.sin(u)*d
        if s>7 and ((a/6.2)**2+((b+2)/7.0)**2<1 or (abs(a)<3.45 and 0<b<8)):continue
        if s<7 and abs(a)>2.58 and -4.8<b<1.46:continue
        p.line(98+a,y+b,98+a+a*.23,y+b+U(.45,2.8),.26)
ocellus(4.8,61,2.48)
ocellus(2.77,78.5,2.23)
for i in range(10):
    mirror([(.28,81.3),(.81+i*.041,82.48)],.14)
for i in [.47,1.43,2.37,3.1]:
    mirror([(i,85.5),(i+.11,87.7)],.19)
for i in range(126):
    t=U(0,pi)
    mirror([(5.9*math.sin(t),77+6.6*math.cos(t)),(5.2*math.sin(t),77+5.88*math.cos(t))],.1)
# plume antennae
for i in range(165):
    u=i/165
    x=2.6+26*u**1.3;y=58-31*math.sin(1.76*u)
    w=math.sin(pi*u)**.7*(1+4*u)
    a=math.atan2(-31*1.76*math.cos(1.76*u),33.8*u**.3)
    mirror([(x,y),ray(x,y,a,.46)],.38)
    if w>.19:
        for j in [-1,1]:
            mirror([(x,y),ray(x,y,a+j*1.12,w*.55),ray(x,y,a+j*.92,w)],.14)
p.save()
