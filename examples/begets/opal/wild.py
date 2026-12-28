"""Lepidopteran with borrowed organs of sight. A cabinet specimen from a dream."""
from press import Plate
import numpy as np
from numpy import sin,cos,pi,exp,sqrt,abs,hypot,minimum as mn,maximum as mx
N=581912
p=Plate(186,159,'The Lamp That Saw You First',seed=N)
r=np.random.default_rng(N)
clip=lambda z:np.clip(z,0,1)
sq=lambda a:a*a

def eyes(x,y,cx,cy,angle,size):
    # twin canthi and a radiating iris seen through each cutout of the wing
    a=((x-cx)*cos(angle)+(y-cy)*sin(angle))/size
    b=(-(x-cx)*sin(angle)+(y-cy)*cos(angle))/size
    c=np.arctan2(b,a)
    d=hypot(a,b)
    almond=abs(b-.02)+.52*(a*a)**.65
    iris=.36+.23*sin(c*63+3*d)+.18*cos(c*99)+.17*sin(37*d+2*cos(28*c))
    iris+=.45*clip((d-.30)*16)
    iris=np.where((d<.204)|(d>.369),1,iris)
    iris=np.where((hypot(a+.103,b+.11)<.089)|(hypot(a-.111,b+.062)<.028),0,iris)
    g=np.where(d<.4,iris,.13*sq(a)+.082*clip(13*abs(b)))
    g=np.where(almond<.468,g,.96)
    g=np.where((almond>.601)&(almond<.674),.01,g)
    g=np.where((almond>.688)&(almond<.83),.54+.46*cos(82*c+9*d),g)
    return almond<.84,clip(g),np.where(d<.4,c,c+pi/2)

def marks(x,y,t,w,length=.393,bold=.154):
    t=clip(t)
    sel=(r.random(len(x))<clip(1.37*t))&(t>.019)
    x,y,t,w=x[sel],y[sel],t[sel],w[sel]
    for s in [-1,1]:
        ll=length*(.45+.73*t)*r.uniform(.82,1.15,len(x))
        f=w+r.normal(0,.085,len(x))
        dx,dy=ll*cos(f)*.5,ll*sin(f)*.5
        pen=.075+bold*t+r.normal(0,.012,len(x))
        for a,b,c,d,e in zip(x,y,dx,dy,pen):
            p.line(93+s*(a-c),b-d,93+s*(a+c),b+d,e)

def grid(W,H):
    a,b=np.indices((int(W/.304),int(H/.241)))
    return (a.ravel()+r.random(a.size)*.86)*.304,(b.ravel()+r.random(a.size)*.84)*.241

x,y=grid(89,154)
# Arched forewing and its scalloped outer margin
f=np.arctan2(y-59,x)
arm=hypot(x,y-59)
scallop=.5+.5*cos(42*f+.051*arm)
upper=55-1.10*x+.0063*sq(x)+.65*sin(x*.13)
lower=72+4.5*sin(x*.062)-.32*x+4*sin(x*.031)
outer=x+sq((y-11)/13.7)+9*sq(clip((y-23)/24))-1.6*scallop
ed=mn(mn(y-upper,lower-y),83.3-outer)
fore=(ed>0)&(x>3)
# lower wing broadens into the tail of a comet
d=hypot((x-32)/31,(y-85)/38)
g=np.arctan2(y-85,x-32)
rim=(1-d)*31+1.6*cos(14*g)+.7*cos(28*g)
lobe=mx(0,1-(y-112)/40)*(7+2*sin(.19*y))
tail=mn(lobe-abs(x-27-6*sin(y*.14)),mn(y-107,151-y))
rim=mx(rim,tail)
hind=(rim>0)&(ed<-.67)&(x>4.5)&(y>60)
k=fore|hind
x,y,ed,rim,fore,arm,f=x[k],y[k],ed[k],rim[k],fore[k],arm[k],f[k]
# Interlaced bands and veins on the upper wing
ang=42*f+.051*arm
bar=arm+2.6*cos(ang)+1.2*sin(ang*2)+7*sin(f*3)
a=.57+.18*sin(arm*.3+f)+.23*cos(ang)+.18*cos(bar*.67)
a=np.where((bar>60)&(bar<65),.98,a)
a=np.where((bar>65)&(bar<67),.055,a)
a=np.where((bar>67)&(bar<74),.59+.42*sin(bar*1.52),a)
a=np.where(abs(sin(ang*.5))<.137,.05,a)
a=np.where((arm<29)&(arm>25),.09,a)
a=np.where((arm<24),.4+.33*cos(74*f)+.46*cos(arm*.51),a)
a=np.where(ed<5.6,.8+.22*sin(ed*3.1),a)
a=np.where((ed<3.66)&(ed>2.65),.017,a)
a=np.where(ed<1.6,.99,a)
# Rays fan out in the hindwings, where the smaller eyes repeat
g=np.arctan2(x-4,y-61)
w=39*g+arm*.2
z=arm-2*cos(w)+4*sin(5*g)
b=.63+.28*sin(w)+.27*cos(1.22*z)
b=np.where((z<27)|(z>52),.87,b)
b=np.where(abs(sin(.5*w))<.20,.04,b)
b=np.where((z>44)&(z<47),.02,b)
b=np.where(rim<5,.92+.16*sin(1.5*rim),b)
b=np.where((rim<2.1)&(rim>1.3),.02,b)
t=np.where(fore,a,b)
u=np.where(fore,f,1.57-g)
for cx,cy,angle,size in [(46,43,-.23,18.3),(30,91,.38,12.4),(49.4,81,-.43,5.6),(26,111,.54,4.7)]:
    sel,eye,direction=eyes(x,y,cx,cy,angle,size)
    t=np.where(sel,eye,t)
    u=np.where(sel,direction+angle,u)
body=mn(hypot(x*.93,(y-64)*.62)-7.35,hypot(x,(y-78)*.217)-5.27-.37*cos(y*1.93+.126*x*x))
marks(x,y,np.where(body<.22,0,t),u,.414,.166)
print('wings',len(p.marks))
# Velvet central body, with its segmented abdomen and divided thorax
x,y=grid(10,110)
h=hypot(x*.86,y-54)
chest=hypot(x*.93,(y-64)*.62)
tail=hypot(x,(y-78)*.217)
q=cos(y*1.93+.126*x*x)
d=mn(mn(h-5.22,chest-7.3),tail-5.27-.26*q*clip((100-y)/.9))
k=d<0
x,y,h,chest,tail,d,q=x[k],y[k],h[k],chest[k],tail[k],d[k],q[k]
t=.54+.42*q+.25*sin(x*.63)
w=np.full_like(x,1.57)
t=np.where(chest<7.3,.57+.31*sin(.91*y-.43*x)+.22*cos(.7*x),t)
t=np.where(h<5.22,.95,t)
t=np.where(d>-.5,.015,t)
t=np.where(hypot(x-4.1,y-51)<1.9,1,t)
t=np.where(hypot(x-4.32,y-50.41)<.53,0,t)
marks(x,y,t,w,.5,.18)
for s in [-1,1]:
    def feeler(t):
        return 93+s*(3+18*sin(1.66*t)-8*t*t+5*t**5),50-42*t
    p.path([feeler(t) for t in np.linspace(0,1,77)],.56)
    for t in np.linspace(.07,.96,131):
        a,b=feeler(t)
        for e in [1,-1]:
            l=r.uniform(2.9,4.2)*sin(t*pi)**.65
            p.path([(a,b),(a+.52*l*s*e,b-.47*l),(a+s*e*l,b-1.1*l)],.104)
p.save()
