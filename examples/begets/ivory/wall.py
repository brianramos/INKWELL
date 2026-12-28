"""Sounding. A total eclipse seen from an inland sea."""
from press import Plate
import math
import numpy as np
from math import sin,cos,pi,hypot,atan2
rng=np.random.default_rng(2160)
p=Plate(212,112,'Sounding',seed=2160)
ox,oy=108,38.2
small,large=5,207
grid=np.linspace(0,212,21201)
# Each mountain is drawn from an unbroken ink line at the ridge,
# down to a taper at the level where water covers it.
layers=[]
for i,(level,rough,profile) in enumerate([
    (67,.52,[(4,33),(19,39),(36,31),(49,39),(65,38),(77,50),(88,55),(93,61),(107,62),(123,60),(132,50),(146,52),(158,42),(164,45),(184,28),(191,30),(208,20)]),
    (69,1,[(4,25),(22,32),(39,50),(45,44),(51,48),(64,45),(69,51),(75,51),(82,57),(89,58),(108,68),(134,58),(140,54),(147,57),(153,46),(168,53),(178,43),(192,47),(208,40)]),
    (73,1.3,[(4,43),(22,26),(30,28),(44,48),(51,51),(59,59),(66,59),(78,64),(84,62),(105,77),(123,66),(137,62),(142,58),(146,60),(157,47),(162,51),(169,42),(186,46),(208,36)]),
    (77,1.5,[(4,50),(19,47),(32,34),(36,38),(42,52),(61,63),(71,65),(85,75),(104,82),(123,75),(137,68),(147,63),(159,60),(175,32),(181,41),(186,40),(208,27)]),
    (82,1.1,[(4,42),(14,48),(23,45),(30,53),(39,46),(47,53),(50,61),(58,67),(74,74),(88,74),(98,80),(109,88),(139,87),(155,71),(173,48),(192,55),(207,45)]),
    (89,.8,[(4,58),(24,63),(37,73),(51,76),(76,90),(102,100),(116,86),(129,84),(143,78),(156,76),(166,64),(179,66),(189,56),(205,51)]),
    (97,.54,[(4,65),(18,72),(34,80),(53,89),(65,90),(81,95),(109,102),(158,102),(174,90),(190,78),(208,74)]),
    (111,.33,[(4,80),(19,86),(35,90),(52,99),(69,103),(84,107),(123,117),(176,107),(186,104),(198,97),(207,95)])
]):
    xx,yy=zip(*profile)
    ridge=np.interp(grid,xx,yy)
    for h in (6.4,3.2,1.6,.8,.4,.2,.1):
        gx=np.arange(0,220,h)
        ridge+=rough*h**.61*.57*np.interp(grid,gx,rng.normal(size=len(gx)))
    layers.append((level,ridge))
def ridge(x,j):return layers[j][1][int(100*x)]
def hid(x,y,j=-1):
    for ii in range(len(layers)-1,j,-1):
        z,f=layers[ii]
        if y<=z and y>=f[int(x*100)]:return True
    return False
def line(x,y,dx,dy,w):
    if 5<x<207 and 5<y<107:
        a=min(1., (min(x-5,207-x)/abs(dx) if dx else 1.),(min(y-5,107-y)/abs(dy) if dy else 1.))
        if a*hypot(dx,dy)>.08:p.line(x-a*dx,y-a*dy,x+a*dx,y+a*dy,w)
# A sun built from short lengths of concentric rings.
for r in np.arange(.15,18.3,.148):
    n=max(5,int(2*pi*r/1.04))
    start=rng.uniform(-pi,pi)
    for j in range(n):
        t=start+2*pi*j/n
        ds=.505*2*pi/n
        # A narrow glint near the lower edge
        w=.31-.215*math.exp(-((r-17.35)/.97)**2)*(max(0,sin(t+.48))**4)
        p.path([(ox+r*cos(t+u),oy+r*sin(t+u)) for u in (-ds,0,ds)],w)
# Solar wind springs from a white corona. Subdivide long rays as they fan out.
for i in range(804):
    t=i*2*pi/804
    first=20.58+1.6*sin(t-.76)+rng.uniform(-.3,.4)+.43*sin(17*t)+.18*sin(89*t)
    br=.14*sin(16*t+.6)+.06*sin(53*t)+.102*sin(108*t+.2)+rng.uniform(-.24,.24)
    g=rng.uniform(29,48)
    b=rng.uniform(55,83)
    for start,end,parts in [(first,g,1),(g,b,2),(b,115,3)]:
        for j in range(parts):
            a=t+(j/parts-.35)*2*pi/804
            xdir,ydir=cos(a),sin(a)
            r=start+rng.uniform(-.3,.4)
            while r<end:
                x,y=ox+r*xdir,oy+r*ydir
                if x<5 or x>207 or y<5 or y>67:break
                if hid(x,y+.32):
                    if ydir>0:break
                    r+=.7
                    continue
                v=min(1,(r-first)/11)
                h=(.51+rng.uniform(-.24,.29)+br*.33)*(.56+.48*v)
                w=max(.1,(.13+.055*v+.11*br+.023*cos(.185*r+.83*sin(13*a))+.027*rng.random()))
                line(x,y,h*xdir,h*ydir,w)
                r+=2*h+.10+rng.uniform(-.142,.19)+.17*(1-v)
# The island chain. Roughness, distance, and the mark left by a falling shale
# chip give each cliff its direction.
for i,(level,f) in enumerate(layers):
    for x in np.arange(5.1,207,.211):
        y=f[int(100*x)];d=min(107,level)-y
        if d<.08:continue
        side=-1 if x<108 else 1
        slope=(f[int(100*x+95)]-f[int(100*x-95)])*.5
        a=.31*side-.23*math.atan(slope)
        depth=rng.uniform(.02,.31)
        while depth<d:
            Y=y+depth
            ratio=depth/(level-y)
            X=x+depth*(.077*side)+.28*sin(.18*depth+.18*x)
            value=.15+.091*i+.14*side*math.atan(slope)+.16*sin(x*1.83+y*.22)+.121*cos(x*.78-depth*.16)+rng.uniform(-.18,.18)
            value*=1-.94*ratio**1.38 if i<6 else 1-.6*ratio
            value+=.021*max(0,i-4)
            h=.097+.56*min(1,max(.02,value))+.094*rng.random()
            if (Y<=66 or abs(X-108)>7.1) and 5<X<207 and Y>=ridge(X,i)-.06 and not hid(X,Y,i):
                b=a+.17*cos(.18*depth+.18*x)
                line(X,Y,h*sin(b),h*cos(b),max(.10,.065+.24*value))
            depth+=(.83 if i<6 else 1.03)+rng.uniform(-.21,.17)
# The water folds up the sky, but misses the moon's shadow down the middle.
for y in np.arange(67.04,107,.201):
    x=5+rng.random()
    while x<207:
        wr=.56*sin(.32*x+.62*y)+.19*cos(.72*x+y*1.59)+.14*sin(2.2*x+.47*y)
        d=abs(x-ox+wr*4)
        val=min(1,d/63)+.09*(y-86)/18+.14*wr+rng.uniform(-.15,.18)
        h=rng.uniform(.22,.62)
        if not hid(x,y) and val>.215:
            line(x,y,h*(.42+.77*val),.021*wr,.092+.095*val)
        x+=2*h+rng.uniform(.09,.27)
# Evergreens in the foreground. Each branch droops and forks.
def fir(x,y,h,lean):
    if x<6+h*.22 or x>206-h*.22:return
    q=lean*h
    def trunk(t):return x+q*t*t+.013*h*sin(5*t)
    for k in range(7):
        a,b=k/7,(k+1)/7
        p.line(trunk(a),y-h*a,trunk(b),y-h*b,max(.10,h*.056*(1-a)))
    for k in range(round(5.6*h)):
        t=rng.uniform(.18,1)
        sign=1 if k%2 else -1
        span=h*(.022+.19*(1-t))*(.36+.77*rng.random())
        x0=trunk(t);y0=y-t*h
        dx=span*sign;dy=span*(.14+.68*rng.random())
        if span<.095:continue
        p.path([(x0,y0),(x0+dx*.6,y0+dy*.82),(x0+dx,y0+dy)],min(.44,.108+.14*span))
        if h>6 and k%2:
            for a in [.46,.72,1.]:
                u=x0+dx*a;v=y0+dy*a**.67
                if abs(dx)>.35:p.line(u,v,u+dx*.29,v-.19*span,.116)
for i,n,H in [(4,210,2.1),(5,175,4.14),(6,113,6.1),(7,135,13.2)]:
    for x in rng.uniform(6,206,n):
        y=ridge(x,i)
        if y>106 or y>layers[i][0]-.48 or hid(x,y,i):continue
        fir(x,y+.46,H*rng.uniform(.39,1.2),rng.uniform(-.133,.118))
for x,h in [(14,36),(26,26),(30,18),(195,23),(200,34)]:
    fir(x,ridge(x,7)+.62,h,.01)
# A sounding pole, a skiff and its only passenger, left very small.
x,y=107,81.4
for d in np.arange(0,.84,.115):
    p.path([(x-5+2*d,y-.7+d),(x-3.2+d,y+d),(x+3.1-d,y+d),(x+5-2*d,y+d-.82)],.17)
p.path([(x-1.6,y),(x-.92,y-2.36),(x-.45,y-2.39),(x,y)],.48)
p.line(x-.93,y-2.89,x-.87,y-2.64,.8)
p.line(x-.54,y-1.88,x+.71,y-1.34,.33)
p.line(x+.16,y-3.6,x+2.2,y+2,.16)
for j in range(19):
    a=rng.uniform(-3.3,3.3)
    line(x+a,y+1.12+rng.random()*1.41,.4*rng.random()+.12,.01,.14)
p.save()
