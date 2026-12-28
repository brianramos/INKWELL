"""A four-panel account of an intruder in the midnight zone."""
from press import Plate
import numpy as np
from numpy import sin,cos,pi,exp,sqrt,abs,hypot,minimum as mn,maximum as mx
N=14073
p=Plate(124,184,'A Star in the Plankton',seed=N)
r=np.random.default_rng(N)
clip=lambda z:np.clip(z,0,1)
sq=lambda a:a*a

def stars(a,b,size,tilt=0,number=4):
    # fold the rays of a white burst about the axis of its fall
    rad=hypot(a,b)/size
    angle=np.arctan2(b,a)-tilt
    ray=.123+.89/(1+53*sq(sin(angle*number/2)))
    return (rad<ray)|((rad<.41/(1+26*sq(cos(angle*number/2)))))

def lantern(x,y,a,b,size,t,w,tilt,phase=0,star=0):
    # a free-swimming bell and its lace of drifting arms, in local radii
    X=((x-a)*cos(tilt)+(y-b)*sin(tilt))/size
    Y=(-(x-a)*sin(tilt)+(y-b)*cos(tilt))/size
    A=abs(X)
    u=Y+.09*sq(X)
    fog=clip(1.02-.84*exp(-.86*(sq(X)+sq(Y+.25))))
    t*=fog
    for i in range(-5,6):
        l=1.96+.93*cos(phase+i*31.12)+.36*sin(phase+i*43)
        g=Y/l
        v=Y*6.4+phase+i*.87
        mid=.164*i*(1-.64*g)+(.086+.11*g)*sin(v)+.23*Y*sin(phase+Y*1.52)
        d=abs(X-mid)
        width=(.018+.016*(cos(i*9.1)+1)+.012*sin(v*1.75))*(1-g*.38)+.075/size
        inside=(Y>-.04)&(Y<l)
        t=np.where(inside&(d<width*1.3),t*.06,t)
        if i%2==0:
            t=np.where(inside&(d<width*.31)&(sin(v*4)>-.47),.58,t)
    # scalloped ruff, transparent dome and radial canals
    rim=.087+.071*cos(18*X)-.112*sq(X)
    cap=hypot(X,(Y+.04)*1.24)
    top=(cap<1)&(Y<rim)
    cuff=(A<.98)&(Y<rim+.053)&(Y>rim-.065)
    f=np.arctan2(X,.36-Y)
    ribs=cos(17*f+1.6*X)
    skin=.08+.46*clip((cap-.6)*3)+.21*sq(cos(8*cap))
    skin*=clip(.66-.58*ribs)
    skin=np.where((cap>.80)&(cap<.86),.83,skin)
    skin=np.where((cap>.914)|(ribs>.94),.01,skin)
    skin=np.where((Y>rim-.098)&(cap<.9),.77,skin)
    skin=np.where((hypot(X*1.2,Y+.29)<.32),.93,skin)
    t=np.where(top,skin,t)
    t=np.where(cuff,.014,t)
    if star:
        glow=hypot(X,Y+.29)
        t=np.where(glow<.46,.99,t)
        t=np.where(stars(X,Y+.29,.6,-tilt),0,t)
    else:
        t=np.where(hypot(X,Y+.29)<.126,0,t)
    w=np.where(top|cuff,.58*w+tilt+.5*X,w)
    return t,w

def panel(x0,y0,W,H,n,step=.54,gap=.226):
    # short, overlapping hatches follow an undulating wave front
    ii,jj=np.indices((int(H/gap)+35,int(W/step)+35))
    x,y=(jj.ravel()-16+r.random(ii.size)*.6+(ii.ravel()%2)*.5)*step,(ii.ravel()-16+r.random(ii.size)*.28)*gap
    y+=.58*sin(x*.13+y*.28)+.11*sin(.57*x-.25*y)
    valid=(x>.06)&(x<W-.06)&(y>.06)&(y<H-.06)
    x,y=x[valid],y[valid]
    w=.12*cos(.13*x+.29*y)+.065*cos(.57*x-.25*y)
    t=.969+.043*sin(y*.22+x*.12)+.035*sin(.53*y+.17*x)
    if n==0:
        X,Y=x-69,y-21
        v=Y-.398*X
        t*=1-.62*exp(-sq(v/5.1)-sq(X/18))
        t*=1-.4*exp(-sq(v/2.5))*(X<0)
        t=np.where((X<0)&(abs(v)<.8+.013*X),0,t)
        for j in [-1,1]:
            t=np.where((X<0)&(abs(v-j*(1.55-X*.017))<.145),.025,t)
        t=np.where(stars(X,Y,10.2,.13),0,t)
        for i in range(66):
            a,b=r.uniform(0,W),r.uniform(0,27)
            s=.09+r.random()**4*.88
            t=np.where(hypot(x-a,y-b)<s,0,t)
        for i in range(3):
            wave=29.3+4.4*i+1.38*sin(x*.211+i*2.35)+.63*sin(.54*x+i)+.245*cos(1.1*x+i*.4)
            h=y-wave
            refl=clip(1.2-abs(x-69-3*sin(7*y))/(9+1.2*(y-29.2)+.005))
            sea=.65+.35*sin(h*1.66-.62)+.245*sin(6.6*h+x*.41)
            t=np.where(h>0,clip((sea+.21-1.6*exp(-sq(h/.52)))*(1-.9*refl)),t)
            w=np.where(h>0,.23*cos(x*.211+i*2.35)+.18*cos(.54*x+i),w)
    if n==1:
        X,Y=x-27,y-21
        u=abs(X)
        wave=.84*sin(x*.64)-4*exp(-sq((u-7)/2.7))+1.36*cos(x*.32)
        h=Y-wave
        t=np.where(h<0,1-.86*exp(-sq(h/7)),.82+.17*cos(.85*h)+.14*sin(3*h))
        t=np.where(abs(h)<1.07,0,t)
        for i in range(18):
            s=(-1)**i
            l=r.uniform(4.3,18.3)
            q=clip(-Y/l)
            mid=s*(r.random()*7+q*q*r.uniform(4,13)+q*2+.38*sin(Y))
            t=np.where((abs(X-mid)<(.17+1.37*(1-q)))&(Y<1)&(Y>-l),0,t)
        for i in range(102):
            a,b=r.normal(0,10),r.uniform(-20,11)
            s=r.uniform(.12,.77)
            t=np.where(hypot(X-a,Y-b)<s,0,t)
        t*=1-.66*exp(-sq(X/2.3)-sq((Y-8)/9.3))
        t=np.where((abs(X)<.43)&(Y>0)&(Y<11),0,t)
        t=np.where(stars(X,Y-11,7.15),0,t)
        w=np.where(h<0,w,w+.17*sin(x*.43))
    if n>=2:
        t*=.78+.22*clip(y/11)+.09*sin(.21*x+.05*y)
        for _ in range(143 if n==3 else 36):
            a,b=r.random()*W,r.random()*H
            s=r.uniform(.14,.46)
            t=np.where(hypot(x-a,y-b)<s,0,t)
        if n==2:
            t,w=lantern(x,y,28,21,19,t,w,-.22,.7,1)
            for i in range(14):
                a,b=r.normal(5,2.4),r.uniform(0,44)
                t=np.where(hypot(x-a,y-b)<r.uniform(.12,.86),0,t)
        else:
            for a,b,s,f in [(13,10,5.3,-.23),(37,14,9.0,.41),(60,8,4.2,-.08),(86,12,8,-.4),(108,18,4.9,.2),(20,36,13,.1),(77,31,6.6,.33),(102,44,12,-.09),(51,39,22,-.31),(80,65,13,.34),(4,69,11,.48)]:
                t,w=lantern(x,y,a,b,s,t,w,f,a,s>5)
    t=clip(t)
    select=r.random(len(x))<clip(1.52*t)
    x,y,t,w=x[select],y[select],t[select],w[select]
    length=step*(.55+.81*t)*r.uniform(.88,1.14,len(x))
    w+=r.normal(0,.039,len(x))
    dx,dy=length*cos(w)/2,length*sin(w)/2
    pen=.09+.196*t+r.normal(0,.024,len(x))
    for a,b,c,d,e in zip(x+x0,y+y0,dx,dy,pen):
        p.line(a-c,b-d,a+c,b+d,e)
    p.path([(x0,y0),(x0+W,y0),(x0+W,y0+H),(x0,y0+H),(x0,y0)],.49)
panel(6,6,112,42,0)
panel(6,51,54.5,46,1)
panel(63.5,51,54.5,46,2)
panel(6,100,112,78,3)
p.save()
