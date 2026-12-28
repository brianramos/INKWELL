"""Section through a sea of light. All ridges are drawn as parametric curves."""
from press import Plate
import numpy as np
from numpy import sin,cos,pi,exp,sqrt,abs,hypot,minimum as mn,maximum as mx
N=82471
p=Plate(238,112,'Each Hill Has Its Own Dawn',seed=N)
r=np.random.default_rng(N)
clip=lambda z:np.clip(z,0,1)
sq=lambda a:a*a
cx,cy=124,39
L,R,B=5,233,107

def ridge(x,j):
    # Successive ridges shift laterally, like the fold of a length of silk.
    phase=[0,3.8,1.3,4.2,2.4,6.1,3.4,5.3,1.6][j]
    f=phase+x/19.45+.53*sin(x/12.3+j*1.6)
    return 51+8.35*j+(.65+.2*min(j,4))*(7.95*cos(f)+3.19*cos(2*f+.68)+1.55*sin(x/6.1+j))-.00153*sq(x-123)

# radial bunched rays and acoustic rings
a=np.linspace(-pi,pi,1120,endpoint=False)
n=np.arange(0,139,.923)
a,n=np.meshgrid(a,n)
a=a.ravel()
n=n.ravel()+r.random(a.size)*.56
rad=n+15
q=a+.0032*sin(17*a+rad*.29)
x,y=cx+cos(q)*rad,cy+sin(q)*rad
d=hypot(x-cx,y-cy)
sky=(x>L+.35)&(x<R-.35)&(y>5.45)&(y<np.minimum.reduce([ridge(x,j) for j in range(9)])-.36)
t=.46+.28*cos(.14*n)+.19*sin(.58*n)+.24*cos(65*a)+.19*sin(106*a)+.24*sin(19*a)
t=.32+.68*t+.12*cos(n*.087)
t=clip(t*clip((7+n)*.14))
t=np.where((n>4.7)&(n<5.55),0,t)
t=np.where((n>10)&(n<11.15),0,t)
t=np.where((n>27)&(n<27.5),0,t)
select=sky&(r.random(len(x))<clip(1.34*t))
ll=.34+.78*t+r.uniform(-.13,.13,len(x))
dx,dy=.5*ll*cos(q),.5*ll*sin(q)
pen=.079+.00365*rad*t
for xx,yy,u,v,b in zip(x[select],y[select],dx[select],dy[select],pen[select]):
    p.line(xx-u,yy-v,xx+u,yy+v,b)
print('sky',len(p.marks))
# Sweeps across each ridge. Black pools in its lee.
for j in range(9):
    # draw directly on the domain of the visible strata
    a,b=np.indices((132,344))
    t=(a.ravel()+r.uniform(.08,.4,a.size))/119
    x=L+(b.ravel()+r.uniform(-.46,.46,a.size)+.45)*.666
    y0=ridge(x,j)
    thickness=mn(38,mx(11.9,ridge(x,min(8,j+1))-y0+2.6)) if j<8 else np.full_like(x,34.)
    def sweep(x):
        return ridge(x,j)+thickness*(t+.043*sin(pi*t)*cos(x/5.3+2*j+6*t))
    y=sweep(x)
    occ=np.full_like(x,B)
    for k in range(j+1,9):
        occ=mn(occ,ridge(x,k)-.46)
    incl=(ridge(x+.1,j)-ridge(x-.1,j))*5
    sel=(y<occ)&(x>L+.21)&(x<R-.21)
    # From a thin snow-bright edge down into the ink of the valley.
    h=(y-y0)
    d=.29+.42*clip(h*.16)+.31*np.tanh(incl*(x-cx)*.027)+.115*sin(h*1.2+.63*j)+.087*sin(h*4+x*.19)
    d+=.093*sin(x*.13+j)+.047*cos(x*.55+j)
    d*=clip(.068+2.27*h)
    d-=.19*exp(-sq((x-cx-8*cos(h/9))/(17+j*1.5)))
    d=clip(d)
    sel&=r.random(len(x))<clip(d*1.53)
    dx=.216+.232*d+r.uniform(-.07,.07,len(x))
    sy1,sy2=sweep(x-dx),sweep(x+dx)
    xx1,xx2=x-dx,x+dx
    pen=.091+d*(.02+.117*thickness/16)+r.normal(0,.01,len(x))
    for u,v,a,b,w in zip(xx1[sel],sy1[sel],xx2[sel],sy2[sel],pen[sel]):
        p.line(u,v,a,b,w)
print('all',len(p.marks))
p.save()
