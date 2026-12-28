"""One more tide — a silent strip in four cuts."""
from press import Plate
import math, random
import numpy as np
rng=random.Random(784)
U=rng.uniform
p=Plate(136,200,'One More Tide',seed=783)
pi=math.pi
def arc(a,b,r,s,t,w=.14,sq=1):
    if (t-s)*r<.09:return
    p.path([(a+r*math.cos(z),b+r*sq*math.sin(z)) for z in np.linspace(s,t,max(3,int((t-s)*math.sqrt(r)*3.2)))],w)
def dot(a,b,r):
    n=max(1,int(r*8))
    for j in range(-n,n+1):
        v=j*r/(n+.5)
        u=math.sqrt(r*r-v*v)
        if u>.04:p.line(a-u,b+v,a+u,b+v,.19)
def iris(a,b,r):
    # The limb and the pupil share a vanishing point. Two white lights.
    for j in range(3):arc(a,b,r-j*.10,0,2*pi,.19)
    for j in range(int(r*62)):
        t=j*2*pi/int(r*62)
        s=U(.32,.55)*r
        e=r*(U(.80,.99) if rng.random()<.54 else U(.57,.93))
        f=.055*math.sin(t*21)+.026*math.cos(t*37)
        pts=[(a+rr*math.cos(t+f*k),b+rr*math.sin(t+f*k)) for k,rr in ((0,s),(.32,.65*s+.35*e),(1,e))]
        if min(math.hypot(x-a+.31*r,y-b+.34*r) for x,y in pts)>.15*r and math.dist(pts[0],pts[-1])>.10:p.path(pts,rng.choice([.10,.10,.14,.19]))
    for j in range(round(4*r)):
        t=U(0,2*pi);arc(a,b,U(.86,.99)*r,t,t+U(.05,.4),.14)
    R=.48*r
    for v in np.arange(-R+.03,R,.096):
        u=math.sqrt(R*R-v*v); z=(.16*r)**2-(v+.34*r)**2
        if z>0:
            s=-.31*r-math.sqrt(z);t=-.31*r+math.sqrt(z)
            if s+u>.08:p.line(a-u,b+v,a+s,b+v,.14)
            if u-t>.08:p.line(a+max(t,-u),b+v,a+u,b+v,.14)
        elif u>.05:p.line(a-u,b+v,a+u,b+v,.14)
def lens(x,a,b,r,height):
    t=(x-a)/r
    return b-height*(1-t*t),b+height*(1-t*t)*.89
def eye(a,b,r,h,closed=False):
    for k in range(8 if r>15 else 3):
        q=np.linspace(-1,1,80)
        y=b+(.8*h if closed else -h)*(1-q*q)-.095*k*(1-q*q)**.5
        p.path(list(zip(a+r*q,y)),.26 if r>10 else .14)
    if not closed:
        for j in range(2):
            q=np.linspace(-1,1,80)
            p.path(list(zip(a+r*q,b+(.89*h+.105*j)*(1-q*q))),.19 if r>10 else .14)
        iris(a,b-.058*h,h*.91)
        if r>12:
            for j in range(int(6*r)):
                x=U(-.96,.96)
                g=max(0,1-x*x)
                d=g*h*U(.03,.46)
                if abs(x*r)<h and abs(x*r)**2+(g*h-d-.06*h)**2 < (.94*h)**2: continue
                if d>.095:p.line(a+r*x,b-g*h,a+r*x+d*.27,b-g*h+d,.10)
    if r>11:
        for j in range(43):
            t=U(-.98,.98)
            x=a+r*t;y=b+(.8*h if closed else -h)*(1-t*t)
            d=r*U(.04,.18)
            s=1 if closed else -1
            p.path([(x,y),(x+t*.5*d,y+s*.36*d),(x+t*.85*d,y+s*d)],.14)
        for k in range(3):
            q=np.linspace(-.97,.97,60)
            p.path(list(zip(a+r*q,b+((.8*h if closed else -h)-.92-.32*k)*(1-q*q)-.23)),.14)
def rain(a,b,r):
    # A drop falls from y=b-3r to b+r
    for k in np.arange(-2.95,.99,.102/r):
        v=r*min(math.sqrt(1-k*k) if k>-.34 else .355*(k+3),1)
        if v>.05:p.line(a-v,b+k*r,a+v,b+k*r,.14)
def boat(a,b,r):
    # A lateen sail, pennant and a single seated passenger
    for t in np.arange(.04,1,.1/(r*.92)):
        p.line(a-r*(.98-.31*t),b-r*(.31-.23*t),a+r*(1-.38*t),b-r*(.31-.23*t),.14)
    p.line(a-.14*r,b-.23*r,a-.14*r,b-1.95*r,.26)
    p.path([(a-.14*r,b-1.9*r),(a-.63*r,b-1.82*r),(a-.14*r,b-1.74*r)],.26)
    p.line(a-.14*r,b-1.73*r,a+.72*r,b-.49*r,.14)
    p.line(a-.21*r,b-.43*r,a+.66*r,b-.43*r,.14)
    for i in range(13):
        t=i/13
        p.line(a+r*(-.07+.38*t),b-r*(1.59-.66*t),a+r*(-.07+.46*t),b-.44*r,.1)
    dot(a-.54*r,b-.58*r,.082*r)
    p.line(a-.56*r,b-.55*r,a-.46*r,b-.27*r,.55)
def border(x0,y0,x1,y1):
    p.path([(x0,y0),(x1,y0),(x1,y1),(x0,y1),(x0,y0)],.8)
def frame(i,L,T,R,B,A,C,r,S):
    stars=[]
    for j in range(int((S-T)*(R-L)*.035)):
        x=U(L+1,R-1);y=U(T+1,S-1)
        if math.hypot(x-A,y-C)>r+2:stars.append((x,y,U(.18,.50)*(2.75 if rng.random()<.09 else 1)))
    eyes=[]
    if i==4:
        eyes=[(18,162,9),(43,157,6),(72,167,10),(102,162,8),(121,155,4),(33,180,13),(56,174,4),(98,183,16),(122,173,4),(12,189,4),(68,189,8)]
    if i==1:ship=(79,43,6.1)
    elif i==4:ship=(48,153,5.25)
    else:ship=None
    x=np.arange(L+.08,R-.07,.047)
    # Each row follows the tide. Breaks and ragged ends score the water.
    for y in np.arange(T+.10,B-.04,.157):
        h=y-S
        if h<0:
            grain=(np.sin(x*.14+y*.083)+.46*np.cos(x*.32-y*.15))*min(.36,(y-T)*.42,(S-y)*.51)
            Y=y+grain
            dist=np.hypot(x-A,Y-C)
            on=dist>r
            val=np.full(len(x),.26)
            # Fine rays cut through the firmament
            v=np.mod(dist-r,.93)
            on &= ~((v<.17)&(dist<r+6.6)&(dist>r+.46))
            band=np.sin(.65*y+x*.031)+np.cos(.118*x-y*.08)+.15*np.cos(x*.4-y*.18)
            if i in (1,4):
                gap=(band>1.17)&(np.mod(y*.72+x*.002,.24)<.052)
                on &= ~gap
            for a,b,z in stars:
                if abs(y-b)<z+.7:
                    on &= ((np.abs(x-a)+.065*z)*(np.abs(Y-b)+.065*z)>.102*z*z)
        else:
            amp=min(1.,h/14.,(B-y)*.26)
            Y=y+amp*(1.65*np.sin(.18*x+.17*y)+.73*np.cos(.44*x-.18*y)+.22*np.sin(.86*x)+.58*np.cos(.27*x+.57*y))
            val=np.full(len(x),.26)
            # fractured column of moonlight
            on=np.abs(x-A)>U(.05,1.35)*(r*.53+.21*h)
            if rng.random()<.34:on[:]=True
            if rng.random()<.22:
                on &= (np.sin(x*.22+.15*y)+np.sin(x*.74-y*.14)>.6)
            for a,b,z in eyes:
                if abs(y-b)<z+3:
                    upper,lower=lens(x,a,b,z,z*.47)
                    on &= ~((Y>=upper-.04)&(Y<=lower+.04))
        if ship:
            a,b,z=ship
            t=(b-Y)/z
            l=(x-a)/z
            on &= ~(((l>-.24)&(l<.17+.59*(1.91-t))&(t<2.02)&(t>.18))|(((l+.40)/.38)**2+((t-1.82)/.2)**2<1)|((l/1.15)**2+((t-.25)/.29)**2<1)|(((l+.54)/.225)**2+((t-.44)/.39)**2<1))
        if i==4 and h<0:
            for a,b,z in [(68,142,1.6),(68,149,1),(60,143,.62),(77,145,.77)]:
                on &= ~(((np.abs(x-a)<(.34*(Y-b+z*3.35)+.14))&(Y>b-z*3.35)&(Y<b-z*.18))|((x-a)**2+(Y-b)**2<(z*1.24+.08)**2))
        edges=np.flatnonzero(np.diff(np.r_[False,on,False]))
        for k,m in zip(edges[::2],edges[1::2]):
            m-=1
            while m-k>2:
                e=min(m,k+rng.randint(10,26))
                if h>=0 and rng.random()<.087: k=e+2;continue
                q=(k+e)//2
                w=(.26 if rng.random()>.28 else .14) if h<0 else (.26 if rng.random()>.44 else .14)
                p.path([(x[k],Y[k]),(x[q],Y[q]),(x[e],Y[e])],w)
                k=e+(rng.randint(3,10) if rng.random()<(.065 if h<0 else .30) else 0)
    # ring hatching around the lit face
    for j in range(int(23*r)):
        t=U(0,2*pi)
        s=r-U(.2,1.0)*r*.13
        d=U(.09,1.1)
        if C+r*math.sin(t)<min(B,S)-.4 and C+r*math.sin(t)>T+.35 and L+.4<A+r*math.cos(t)<R-.4:
            p.line(A+r*math.cos(t),C+r*math.sin(t),A+s*math.cos(t+d*.007),C+s*math.sin(t+d*.007),.10)
    # Powdered moondust falls away from the lower left limb
    for _ in range(round(1.7*r*r)):
        u=U(0,2*pi)
        q=r*(1-rng.random()**2*.48)
        x=A+q*math.cos(u);y=C+q*math.sin(u)
        if i>1 and abs(x-A)<r*.83 and abs(y-C)<r*.55:continue
        if not (T+.6<y<min(S,B)-.67 and L+.6<x<R-.6):continue
        if rng.random()>.60-.33*math.cos(u+.65):continue
        s=U(.12,.49)
        p.line(x,y,x-s*math.sin(u),y+s*math.cos(u),.10)
    if ship:boat(*ship)
    if i==2: eye(A,C-2,20,5,True)
    if i==3:
        eye(A,C-2,20,8.9)
        rain(A,C+12,1.55)
    if i==4:
        eye(A,C-1.4,19.5,10.6)
        rain(A,C+14.9,1.58)
        for a,b,z in [(68,142,1.6),(68,149,1),(60,143,.62),(77,145,.77)]:rain(a,b,z)
        for a,b,z in eyes:eye(a,b,z,z*.47)
    border(L,T,R,B)
frame(1,5,5,131,51,81,21,13.3,36)
frame(2,5,54,66.5,94,35.75,74,25,95)
frame(3,69.5,54,131,94,100.25,74,25,95)
frame(4,5,97,131,195,68,120,21,149)
p.save()
