"""Currents break at a circular reef and rejoin downstream."""
from press import Plate
import numpy as np
rng=np.random.default_rng(4110)
p=Plate(212,112,'Where the Current Divides',seed=4110)
W,H=212,112
R=20.2
cx,cy=124,54
sin,cos,pi=np.sin,np.cos,np.pi
def field(u,v):
    # A slow cross-swell before splitting the current
    v=v+(7*sin(.052*u+.054*v)-3*cos(.09*u-.063*v))*(1-np.exp(-(v/15)**2))
    z=u+1j*v
    z=.5*(z+np.sqrt(z-2*R)*np.sqrt(z+2*R))
    radius=abs(z)
    theta=np.angle(z)
    s=R/radius
    spiral=2.3*s**1.53 + .055*sin(.08*z.real+.11*z.imag) - .16
    z*=np.exp(1j*spiral)
    return z.real+cx,z.imag+cy,radius,theta
def score():
    dx=.83; dy=.165
    m,n=round(160/dy),round(260/dx)
    u,v=np.meshgrid(np.linspace(-155,105,n),np.linspace(-80,80,m))
    u+=rng.uniform(0,dx,(m,1))+rng.normal(0,.05,u.shape)
    v+=rng.normal(0,.016,u.shape)
    u,v=u.ravel(),v.ravel()
    x,y,r,t=field(u,v)
    taper=np.minimum.reduce([x-6,W-6-x,y-6,H-6-y])
    take=taper>0
    x,y,r,t,u,v,taper=[a[take] for a in (x,y,r,t,u,v,taper)]
    roll=v+.75*sin(.12*u+.46*v)+1.5*sin(.046*u+.34*v)
    # Wave trains and countercurrents of three lengths
    value=.61+.34*sin(.236*v+.052*u+.9*cos(.08*u-.09*v))+.12*cos(.95*roll)+.095*sin(1.7*roll+.24*u)+.13*sin(1.03*(r-R)-3*t)
    value+=.21*cos(.065*u-.055*v)
    value+=.35*np.exp(-(r-R)*.08)
    value-=.42*np.exp(-taper/3)
    rnd=rng.random
    value+=.19*(rnd(u.shape)-.5)
    L=dx*np.clip(.7+.4*value+.33*(rnd(u.shape)-.5),.18,1.3)
    A,B,_,_=field(u-L/2,v)
    C,D,_,_=field(u+L/2,v)
    nib=np.clip(.07+.139*value,.1,.38)
    keep=(rnd(u.shape)<.32+.94*value)&(np.hypot(C-A,D-B)>.075)&(np.hypot(C-A,D-B)<3.1)
    for i in np.flatnonzero(keep):
        if (C[i]-A[i])**2+(D[i]-B[i])**2<1.6:
            p.line(A[i],B[i],C[i],D[i],nib[i])
        else:
            p.path([(A[i],B[i]),(x[i],y[i]),(C[i],D[i])],nib[i])
score()
p.save()
