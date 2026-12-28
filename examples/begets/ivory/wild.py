"""Phototaxis. A nocturnal specimen, with bleached eye spots."""
from press import Plate
import numpy as np
from math import pi
s,c,exp,abs=np.sin,np.cos,np.exp,np.abs
rand=np.random.default_rng(35857)
p=Plate(186,163,'Phototaxis',seed=35857)
def fore(x):
    t=(x/83).clip(.0,1.)
    a=50-39*s(t*pi*.56)**.72+3.1*s(t*2*pi)-.8*s(t*4*pi)
    b=71+5.5*s(t*pi)-26*t**2-32*t**12-1.6*abs(c(9*pi*t))**7
    return a,b
def hind(x):
    t=(x/65).clip(0,1)
    a=65-12*t+6*t**3
    b=96+16*s(t*pi)+36*exp(-((t-.672)/.102)**2)-36*t**9-2.25*abs(c(9*pi*t))**7
    return a,b
# A carpet of curved scales. Each rises off the paper in its own direction.
for sign in [-1,1]:
    gy,gx=np.mgrid[8:150:.171,1:84:.647]
    x=gx.ravel();y=gy.ravel()
    x+=(np.arange(x.size)//gx.shape[1]%2-.5)*.303+rand.uniform(-.094,.094,x.size)
    y+=rand.uniform(-.051,.051,x.size)
    u,v,r=rand.random((3,x.size))
    A,B=fore(x)
    C,D=hind(x)
    front=(y>A)&(y<B)&(x<83)
    back=(y>C)&(y<D)&(x<65)&~front
    length=np.hypot(x,y-59)
    angle=np.arctan2(y-59,x)
    theta=angle+.13*s(.068*length)+.04*s(x*.31+y*.15)
    cell=abs(s(theta*15+.38*c(length*.153)))
    # Narrow white roads fork around the eyes, broadening into the trailing hem
    de=np.minimum(y-A,B-y)
    f=np.minimum(y-C,D-y)
    f=np.where(back,np.minimum(f,abs(y-B)),de)
    scallop=f+.59*c(1.7*angle)+.82*s(17*angle+.1*x)
    tone=.52+.17*c(.36*length+2.25*s(8*angle))+.21*cell+.29*s(theta*5)
    tone+=.08*s(2.5*x-.22*y)+.12*s(angle*73)
    tone=np.where(cell<.119,.09,tone)
    tone=np.where(cell<.042,-.25,tone)
    tone+=.17*(length<14)
    tone=np.where(scallop<8,.99,tone)
    tone=np.where((scallop>3.1)&(scallop<5.7)&(cell>.64),-.27,tone)
    tone=np.where((f>1.38)&(f<2.1),-.28,tone)
    tone[f<1.17]=1.01
    tone[(f>8)&(f<9)]=.07
    # Lower eyespots. An annular eclipse surrounded by fine concentric waves.
    X,Y=x-31,y-88
    R=np.hypot(X,1.08*Y)
    phi=np.arctan2(Y,X)
    spiral=R+.95*s(5*phi+.18*R)+.36*s(16*phi)
    q=back&(spiral<20)
    theta[q]=phi[q]+pi/2
    tone[q]=(.57+.36*s(spiral[q]*2.7)+.27*s(phi[q]*23))
    tone[back&(R<14)]=.92
    tone[back&(R<12.97)]=0
    tone[back&(R<11.63)]=.45+.31*c(80*phi[back&(R<11.63)])
    theta[back&(R<12)]=phi[back&(R<12)]
    tone[back&(R<9.5)]=-.33
    tone[back&(R<7.7)]=1.
    tone[back&(np.hypot(X+3.4,Y-5.8)<1.9)]=-.38
    # An upper ocellus blinks back. The two eyes look in the same direction.
    X,Y=x-37.3,y-45.5
    U=.962*X-.274*Y;V=.274*X+.962*Y
    al=np.arctan2(V,U)
    lid=13.75*(1-abs(U/22)**1.92)
    low=10.4*(1-abs(U/22)**1.7)
    d=np.minimum(V+lid,low-V)
    orbit=np.hypot(U,V*1.35)
    z=orbit+.76*s(al*5+.09*orbit)+.41*s(al*21)
    a=front&(z<29.4)
    theta[a]=al[a]+1.31
    tone[a]=(.62+.23*c(z*1.48)+.22*s(35*al)+.22*c(al*9+z*.44))[a]
    tone[front&(z>24.9)&(z<26.2)]=-.31
    tone[front&(d>-3.73)]=.98
    tone[front&(d>-6.7)&(d<-5.0)&(V<1)]=.07
    tone[front&(d>0)]=-.4
    # The upper lid cuts a shadow across the globe.
    q=front&(d>0)&(V+lid<3.6)
    tone[q]=.13+.25*(1-(V[q]+lid[q])/3.6)
    X=x-36.5-sign*1.75;Y=y-44.3
    rho=np.hypot(X,Y)
    arg=np.arctan2(Y,X)
    iris=front&(d>0)&(rho<11.71)
    theta[iris]=arg[iris]
    tone[iris]=(.51+.17*c(arg*55+rho*.41)+.21*s(arg*97)+.14*c(arg*141+.78*rho)+.07*s(rho*4.2))[iris]
    tone[iris&(rho>10.23)]=1.08
    tone[iris&(rho<6.65+.49*s(26*arg))]=.84
    tone[iris&(rho<5.94)]=1.09
    tone[iris&((np.hypot(X+sign*3.1,Y+4.32)<2.32)|(np.hypot(X+sign*.2,Y+6.01)<.77)|(np.hypot(X-sign*4.5,Y-4.01)<.91))]=-.33
    # Distinct half-moon scales with slight hand variation.
    theta+=.46*(r-.5)
    strength=(tone+.24*(v-.5)).clip(0,1)
    L=.078+.278*strength+.082*(r-.5)
    w=.096+.19*strength**1.59+.046*(u-.5)
    mask=(front|back)&(tone>-.16)&(x>3.1)&(L>.043)
    dx=L*c(theta);dy=L*s(theta)
    for X,Y,dx1,dy1,wid in zip(x[mask],y[mask],dx[mask],dy[mask],w[mask]):
        p.path([(93+sign*(X-dx1),Y-dy1),(93+sign*(X-.21*dy1),Y+.21*dx1),(93+sign*(X+dx1),Y+dy1)],wid)
    # A thin, continuous vein at the leading edge
    for func,m in [(fore,83),(hind,65)]:
        xg=np.linspace(3,m,540)
        lo,hi=func(xg)
        show=hi>lo
        if func==fore:p.path(list(zip(93+sign*xg[show],lo[show])),.43)
        p.path(list(zip(93+sign*xg[show],hi[show])),.36)
    # Antennal combs
    def vane(t):return np.array([93+sign*(2+28*t**1.52),45-38*s(1.46*t)+3.5*t**4])
    p.path([vane(t) for t in np.linspace(0,1,100)],.43)
    for i in range(157):
        t=(i+1)/159
        x,y=vane(t)
        dx,dy=vane(t+.001)-vane(t)
        l=np.hypot(dx,dy)
        for side in (-1,1):
            h=(.38+4.29*s(t*pi)**1.38)*rand.uniform(.91,1.04)/l
            a,b=(dx*.52-dy*side)*h,(dy*.52+dx*side)*h
            p.path([(x,y),(x+.48*a+dx*h*.29,y+.48*b+dy*h*.29),(x+a,y+b)],.132)
# Abdomen and the head, made of interlocking tufts and bands.
for y in np.arange(39,108,.107):
    width=5.1*np.sqrt(max(0,1-((y-72)/36)**2))+.73*s(y*.92)
    if y<66:width=max(width,7.23*np.sqrt(max(0,1-((y-55)/15)**2)))
    if y<48:width=max(width,4.76*np.sqrt(max(0,1-((y-44)/5)**2)))
    for x in np.arange(-width,width,.34):
        h=.22+.29*rand.random()
        direction=.19*x+rand.uniform(-.25,.25)
        b=.2+.061*c(y*1.4-.09*x*x)-.081*c(.71*x+.09*y)
        if y>65 and s(y*1.4+.12*x*x)>.73:b=.10
        p.line(93+x,y,93+x+h*s(direction),y+h*c(direction),b)
p.save()
