"""One night on the inshore grounds."""
from press import Plate
import math
import numpy as np
rng=np.random.default_rng(8159)
p=Plate(120,180,'The Night Catch',seed=8159)
sin,cos=np.sin,np.cos
def area(x,y,verts):
    inside=np.zeros_like(x,bool)
    for (a,b),(c,d) in zip(verts,verts[1:]+verts[:1]):
        if d!=b: inside^=((y>b)!=(y>d))&(x<a+(y-b)*(c-a)/(d-b))
    return inside
def fishing(x,y,center,level,scale,haul):
    X=(x-center)/scale; Y=(y-level)/scale
    shape=area(X,Y,[(-15,-4.8),(-8,-3.45),(3,-3.2),(11,-4),(16,-5.7),(12,-1),(8,.25),(-10,0)])
    if not haul:
        shape|=area(X,Y,[(-6,-3.2),(-5.3,-8.7),(-4,-10.7),(-2,-11),(0,-8),(3,-6),(4,-4.6),(2,-3)])
        shape|=area(X,Y,[(-2,-9),(.4,-7.3),(4,-8.2),(4.5,-7.2),(.1,-5.7),(-2,-6.8)])
        shape|=area(X,Y,[(-3.9,-4),(1,-5.6),(4,-5.8),(6,-3.4),(4.7,-3.3),(3,-4.5),(0,-3.2)])
        head=(-2.6,-11.55); ang=.05
    else:
        shape|=area(X,Y,[(-7,-3),(-4,-9),(-5.4,-12),(-7,-17.2),(-4,-19),(-1.6,-15),(.8,-13.7),(1,-11),(-.2,-9.6),(4,-8.8),(6,-3.3),(4.8,-3),(2,-7),(-1,-6.5),(-5,-3)])
        shape|=area(X,Y,[(-5,-17),(-2,-15),(.1,-14.5),(2.6,-17),(3.4,-16),(.3,-12),(-4,-12)])
        shape|=area(X,Y,[(-4,-14),(-1.8,-13.4),(2,-15.7),(2.7,-14.6),(-1.8,-11),(-3,-11)])
        shape|=area(X,Y,[(-5,-17),(-9,-16.3),(-12,-17),(-15,-15.5),(-12,-17.8),(-8,-17.3)])
        head=(-5.55,-19.45); ang=-.32
    u=(X-head[0])*cos(ang)+(Y-head[1])*sin(ang); v=-(X-head[0])*sin(ang)+(Y-head[1])*cos(ang)
    shape|=(u/1.53)**2+(v/1.9)**2<1
    shape|=area(u,v,[(-4.3,.15),(-.3,-2.9),(4.3,-.08),(3,.22),(-1,.52)])
    shape|=area(u,v,[(1,-.7),(1.85,.45),(1.23,.54)])
    shape&=~((np.abs(Y+3.1+.006*X**2)<.16)&(abs(X)<10))
    return shape
def panel(x0,y0,w,h,H,k):
    # A row travels the whole breadth of sea, carrying the reflected light.
    a,b=.632,.138
    J,I=np.mgrid[0:int(h/b),0:int(w/a)+1]
    n=I.size
    def rand():return rng.random(n)
    x=(I.ravel()+rng.random(len(I))[J.ravel()])*a
    y=(J.ravel()+.57)*b
    x+=.04*(rand()-.5); y+=.033*(rand()-.5)
    L=a*(.78+.65*rand()); thick=.19+rand()*.04
    water=y>=H
    q=y/H
    sky=1.05-.64*q-.69*q**2
    if k==3:
        sky=1.06-.22*q-1.10*q**3
    sky+=.08*sin(y*.67+x*.066)+.04*sin(x*.21-y*1.35)
    lum=sky
    # Sky flecked with moving lights
    ix=np.floor(x/4.5); iy=np.floor(y/4.5)
    def hashval(c):return np.mod(sin(ix*76.347+iy*37.65+c)*52647.86,1)
    sx=x-(ix+.22+.56*hashval(3))*4.5; sy=y-(iy+.2+.6*hashval(4))*4.5
    R=.23+.5*hashval(8)**5
    star=((sx**2+sy**2<R*R)|((abs(sx)+abs(sy)<2.7*R)&(abs(sx)*abs(sy)<.28*R**2)))&(hashval(7)>.24)
    lum=np.where(star,0,lum)
    if k in [0,3]:
        for idx,(freq,amp,base,val) in enumerate([(1,9,12,.27),(1.4,6,8,.52),(2.2,5,4,.83)]):
            t=freq*x+idx*31
            off=abs(x/w-.41)*2
            m=H-(base+amp*(.43*sin(.19*t)+.27*sin(.32*t)+.16*sin(.7*t)+.1*sin(1.42*t)+.08*sin(4*t)+.04*sin(8*t)))*off**1.65
            lum=np.where(y>m,val*(.99-.34*(y-m)/np.maximum(H-m,.1)),lum)
        if k==3:
            cx=74; cy=H-7; r=22.3
            rad=np.hypot(x-cx,y-cy)
            theta=np.arctan2(y-cy,x-cx)
            beam=sin(77*theta+sin(25*theta)*3)+sin(163*theta)
            lum=np.where(rad<r+1.6,.98,lum)
            lum=np.where((rad>r+2)&(rad<r+24)&(beam>.91+(rad-r)*.032),lum*.21,lum)
            lum=np.where(rad<r,0,lum)
        X,C,S=(30,H+1,.75) if k==0 else (24,H+4.4,1.22)
        tx=X+S*(3 if k==3 else 4); ty=C-S*(16 if k==3 else 7.8)
        ex,ey=(74,cy-r) if k==3 else (65,H-.8)
        tipx,tipy=(57,6) if k==3 else (65,12)
        bend=12 if k==3 else 4
        f=(x-tx)/(tipx-tx)
        rod=y-(ty+(tipy-ty)*f-4*bend*f*(1-f))
        mast=((f>-.09)&(f<1.01))
        if k==3:
            # Cubic curve of the cane bending under the load
            rod=y-(ty-40*f+2*f*f+f**3*(tipy-ty+38))
            tipy=6
            link=(x>tipx)&(x<ex)&(abs(y-(tipy+(ey-tipy)*(x-tipx)/(ex-tipx)))<.41)
        else:
            link=(y>tipy)&(y<ey)&(abs(x-tipx)<.43)
        pole=mast&(abs(rod)<((.84-.40*f) if k==3 else (.48-.19*f)))
        lum*=1-.97*np.exp(-((x-X)/(13*S))**2-((y-C+15*S)/(9*S))**2)
        lum=np.where(link|pole,np.where(lum>.49,0,1.15),lum)
        if k==3: lum=np.where(link,0,lum)
    else:
        lum*=.37
    # Long flat swells become progressively shorter at the horizon
    d=(y-H)/(h-H)
    wav=(.35*sin(x*.75+y*2.7)+.21*sin(x*1.18-y*3.35)+.16*sin(1.98*x+y*.65)
          +.37*sin(y*5.36+.84*sin(x*.32+y*.77))+.2*sin(y*9.95+sin(.39*x)))
    if k==3:
        ref=np.exp(-((x-cx)/(r*(.96-.3*d)))**4)
        wet=.72+.31*d+wav*.62-ref*(.79-.19*d)
    elif k==0:
        wet=.42+.53*d+wav*.54
    else:
        wet=.35+.44*d+wav*.54
    lum=np.where(water,wet,lum)
    if k in (0,3):
        hull=fishing(x,y,X,C,S,k==3)
        lum=np.where(hull,1.3,lum)
        under=(y>C)&(np.abs(x-X+2*wav)<(14-(y-C)*.35)*S)
        lum=np.where(under,np.maximum(lum,.69+wav),lum)
        if k==0:
            lum=np.where(((x-ex)/.87)**2+((y-ey)/1.23)**2<1,1.1,lum)
    else:
        f=1 if k==1 else -1
        z=x-w*.5; g=y-H
        for radius in [8,12.5,19,26]:
            ripple=np.hypot(z,5*(g-.39))
            lum=np.where(abs(ripple-radius)<.66,1,lum)
            lum=np.where((ripple-radius>.66)&(ripple-radius<1.52),0,lum)
        if k==1:
            u=z+.18*g; v=g-.18*z
            lum=np.where((abs(z-2.37-.27*(g+13.25))<.39)&(g<-12.7),1,lum)
            body=(u/4.2)**2+((v+2)/7.6)**2<1
            lum=np.where(body,1,lum)
            lum=np.where(body&(((v<-2.4)&(v>-4.3))|(((u+1.2)/.85)**2+((v+6)/1.7)**2<1)),0,lum)
            lum=np.where((abs(u)<.56)&(v>-13.5)&(v<-8),1,lum)
            lum=np.where((abs(u)<.4)&(v>5)&(v<10),1,lum)
        else:
            # Fan of foaming water, moving faster than the cork
            u=z+.37*g
            shaft=(abs(u)<.39)&(g<4)
            lum=np.where(shaft,1,lum)
            for s in (-1,1):
                for a1,b1,r1 in [(4,14,.8),(7,8,.65),(14,11,.93),(20,5,.55),(22,9,.3)]:
                    a1*=1.08 if s<0 else .92
                    b1*=.72 if s<0 else 1.16
                    A=z*s
                    t=(A-1)/(a1-1)
                    top=-b1*(2*t-t*t)
                    jet=(t>0)&(t<1)&(g>top)&(g<top+np.maximum(0,1-t)**1.65*6)
                    lum=np.where(jet,1,lum)
                    drop=(((A-a1*1.13)+g*.19+b1*.19)/r1)**2+((g+b1*1.1)/(r1*1.65))**2<1
                    lum=np.where(drop,1,lum)
            lum=np.where((u/2.5)**2+((g-4.3)/4.3)**2<1,1,lum)
            lum=np.where(((u+.6)/.83)**2+((g-3)/1.2)**2<1,0,lum)
    take=(rand()<lum)&(x>.05)&(x<w-.05)
    # Broken nib edges in open air, wider in shadow
    L*=np.clip(.76+.4*lum,.56,1.24)
    left=np.maximum(x-L/2,.045); right=np.minimum(x+L/2,w-.045)
    tilt=.055*(rand()-.5)+.028*sin(x*.48+y*.33)
    thick=np.where(lum>.87,.19,np.where(lum<.4,.1,.14))
    for ix in np.flatnonzero(take&(right-left>.075)):
        p.line(x0+left[ix],y0+y[ix],x0+right[ix],y0+y[ix]+tilt[ix],thick[ix])
    p.path([(x0,y0),(x0+w,y0),(x0+w,y0+h),(x0,y0+h),(x0,y0)],width=.55)
panel(5,5,110,45,33,0)
panel(5,53,53.5,37,22,1)
panel(61.5,53,53.5,37,22,2)
panel(5,93,110,82,52,3)
p.save()
