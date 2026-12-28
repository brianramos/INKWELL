"""A nocturnal specimen, with its wings fully open."""
from press import Plate
import numpy as np
rng=np.random.default_rng(8190)
sin,cos,pi=np.sin,np.cos,np.pi
p=Plate(166,149,'The Watcher Emerges',seed=8190)
def curve(pt,steps):
    out=[pt]
    for b,c,d in steps:
        a=np.array(out[-1]); b,c,d=map(np.array,(b,c,d))
        for t in np.arange(1,11)/10:out.append(tuple((1-t)**3*a+3*t*(1-t)**2*b+3*t*t*(1-t)*c+t**3*d))
    return out
front=curve((1,51),[
    ((20,32),(48,20),(71,14)),
    ((80,12),(78,19),(75,25)),
    ((71,33),(72,39),(69,43)),
    ((69,49),(67,52),(65,53)),
    ((66,57),(63,60),(61,60)),
    ((61,64),(59,67),(56,67)),
    ((54,73),(51,74),(48,73)),
    ((38,80),(18,73),(1,67))])
back=curve((3,62),[
    ((17,49),(36,52),(53,64)),
    ((59,73),(57,82),(52,84)),
    ((52,90),(48,92),(45,92)),
    ((46,96),(42,99),(40,98)),
    ((31,114),(24,145),(19,142)),
    ((13,141),(23,129),(25,105)),
    ((20,108),(16,103),(16,100)),
    ((10,101),(4,84),(3,62))])
def inside(x,y,pts):
    take=np.zeros_like(x,bool)
    for (a,b),(c,d) in zip(pts,pts[1:]+pts[:1]):
        if d!=b:take^=((y>b)!=(y>d))&(x<a+(y-b)*(c-a)/(d-b))
    return take
def draw(X,Y,V,A,S,side,base):
    n=len(X)
    quality=V+.32*(rng.random(n)-.5)
    nib=np.where(quality>.87,.19,np.where(quality>.49,.14,.10))
    length=(.71+.56*rng.random(n))*np.clip(.24+.87*quality,.16,1.3)*S*base
    shift=A+.27*(rng.random(n)-.5)
    U=length*cos(shift)*.5
    Z=length*sin(shift)*.5
    active=(rng.random(n)<.07+1.35*V)&(length>.078)
    for i in np.flatnonzero(active):
        p.line(83+side*(X[i]-U[i]),Y[i]-Z[i],83+side*(X[i]+U[i]),Y[i]+Z[i],nib[i])
def wings(sign):
    a=.416
    I,J=np.meshgrid(np.arange(0,79,a),np.arange(12,143,.157))
    n=I.size
    x=I.ravel()+rng.uniform(-.48,.48,n)*a
    y=J.ravel()+rng.uniform(-.061,.061,n)
    f=inside(x,y,front)
    keep=(f|inside(x,y,back))&(((x/5.6)**2+((y-64)/12)**2)>1)&(((x/3.5)**2+((y-78)/15)**2)>1)
    x,y,f=x[keep],y[keep],f[keep]
    # The forewing with scalloped primary coverts
    radius=np.hypot(x-1,y-59)
    angle=np.arctan2(y-59,x-1)
    k=angle+.045*sin(radius*.074+angle*2)+.014*sin(radius*.21)
    vein=abs(sin(k*17+1.4))
    t=radius+18*k+1.1*cos(k*17+1.4)**2
    distance=(x-38)**2+(y-47)**2
    tone=.78+.12*sin(.35*t)+.18*cos(9*k+.1*t)+.19*vein
    tone=np.where((t>51)&(t<53),.14,tone)
    tone=np.where((t>55)&(t<57),.48,tone)
    tone=np.where((t>59)&(t<61.5),-.11,tone)
    tone=np.where((t>63)&(t<69),.35+.61*cos(17*k+1.4)**2,tone)
    tone=np.where(vein<.10,.10,tone)
    tone=np.where((vein<.045)&(radius>52),1.1,tone)
    rake=angle+.17*sin(radius*.29+angle)
    # A hindwing stiffened by fan ribs and two lunar markings
    r=np.hypot(x-2,y-66)
    ka=np.arctan2(y-66,x-2)+.12*sin(.092*r)
    rib=abs(sin(ka*21))
    d=r+5*sin(ka*2)+.81*rib
    lower=.70+.28*cos(.46*d+3*ka)+.18*sin(.77*d)*rib
    lower=np.where((d>40)&(d<43),.12,lower)
    lower=np.where((d>49)&(d<50.5),.09,lower)
    lower=np.where(rib<.11,.18,lower)
    stream=x-30+.31*(y-101)
    lower=np.where(y>102+.04*(x-30)**2,.66+.53*cos(.94*stream+.1*sin(y)),lower)
    lower=np.where((y>104)&(abs(stream)<.85),.08,lower)
    lower=np.where((y>111)&(y>127+.44*stream-.32*stream**2),1.08,lower)
    disc=np.hypot(x-30,(y-88)*1.12)
    lower=np.where(disc<11,1.12,lower)
    lower=np.where(disc<9.3,.02,lower)
    lower=np.where(disc<8.5,1.1,lower)
    lower=np.where(disc<7,-.15,lower)
    lower=np.where(np.hypot(x-28,(y-87)*1.12)<5.9,1.22,lower)
    V=np.where(f,tone,lower)
    A=np.where(f,rake,np.where(y<103,ka,1.9))
    # Eyespot, lid and fine radial fibres
    u=(x-39)*.966-(y-47)*.2588
    v=(x-39)*.2588+(y-47)*.966
    r=np.hypot(x-39,y-47)
    a=np.arctan2(y-47,(x-39)*sign)
    arch=(u/19.8)**2+np.where(v<0,-v/11.8,v/9.7)
    taper=.5+.4*cos(u*.08)
    V=np.where((arch>1.3)&(arch<1.38),.06,V)
    V=np.where(arch<1.26,1.22,V)
    V=np.where(arch<1.0,.07+.63*(abs(u)/20)**3,V)
    V=np.where((arch<1.0)&(r<10.65),1.26,V)
    iris=.47+.12*sin(119*a+.5*sin(r))+.16*cos(47*a+.12*r)+.28*cos(.77*r+2.35)+.14*sin(16*a)+.15*cos(r*.11)
    iris+=.45*np.maximum(0,-v/12)
    V=np.where((arch<1)&(r<9.4),iris,V)
    V=np.where(r<5.55,1.4,V)
    glint=(((x-39)*sign+3.9)/2.4)**2+((y-42.7)/2.4)**2
    V=np.where((glint<1)|(np.hypot((x-39)*sign+6.6,y-45.5)<.97),-.2,V)
    A=np.where(arch<1.24,np.arctan2(y-47,x-39),A)
    S=np.where((arch<1.25)&(r>5)&(r<10),1.22,1.)
    draw(x,y,V,A,S,sign,.56)
    for pts in (front,back):
        # The lower contour vanishes beneath the front wings
        s=[(u,v) for u,v in pts if u>4.9] if pts is front else [v for v in pts if v[1]>73]
        p.path([(83+sign*u,v) for u,v in s],.38)
    for t in [-1,1]:
        p.path([(83+sign*(39+.966*h+.2588*t*(1-(h/19.8)**2)*(11.8 if t<0 else 9.7)),47-.2588*h+.966*t*(1-(h/19.8)**2)*(11.8 if t<0 else 9.7)) for h in np.linspace(-19.8,19.8,80)],.55)
for s in [-1,1]:
    wings(s)
    stem=[]
    for t in np.linspace(.0,1,135):
        # antennal comb
        X=2+5*t+19*t*t
        Y=54-62*t+17*t*t+2*t**4
        m=.54*sin(t*pi)+.2
        stem.append((83+s*X,Y))
        if t>.14:
            for z in (-1,1):
                d=(36*t+5)/50
                p.path([(83+s*X,Y),(83+s*(X+z*m*2),Y-1+z*m*d),(83+s*(X+z*m*4.4+.98),Y-2.2+z*m*2*d)],.14)
    p.path(stem,.38)
# Velvet jacket, eyes and segmented abdomen
n=12400
x=rng.uniform(-7,7,n)
y=rng.uniform(46,102,n)
rad=(x/6.7)**2+((y-63)/13)**2
tail=(x/4.7)**2+((y-80)/19)**2
skull=(x/4.3)**2+((y-52)/4.3)**2
z=np.minimum.reduce([rad,tail,skull])<1.02
V=.72+.3*sin(y*1.35+.09*x*x)+.22*cos(.78*x)
V=np.where(rad<1,.31+.72*rad+.2*cos(.91*x+.19*y),V)
V=np.where(skull<1,1.11,V)
V=np.where(np.hypot(abs(x)-3.5,y-51)<1,.13,V)
draw(x[z],y[z],V[z],1.61-.066*x[z],1,1,.46)
p.save()
