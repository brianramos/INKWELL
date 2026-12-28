"""Last Watch. A silent story in three cuts, for an ink plotter."""
from press import Plate
import numpy as np
from math import pi
s,c,exp,abs=np.sin,np.cos,np.exp,np.abs
rand=np.random.default_rng(74613)
p=Plate(120,188,'Last Watch',seed=74613)
for panel,(top,H,hz,lx,ly,k) in enumerate([(7,45,33,19,10,1),(55,34,29,5,14,5.4),(92,89,71,18,31,1.53)]):
    # The registration of the two ends of each cut is deliberately uneven.
    gy,gx=np.mgrid[.13:H:.170,.14:108:.724]
    x=gx.ravel();y=gy.ravel()
    x+=(np.arange(x.size)//gx.shape[1]%2-.5)*.331+rand.uniform(-.135,.135,x.size)
    y+=rand.uniform(-.04,.04,x.size)
    r,u=rand.random((2,x.size))
    z=y/hz
    storm=s(x*.1+y*.28)+.55*c(y*.47-x*.21)+.16*c(x*.71+y*.9)
    # Rain folds over the rock, with a bank of illuminated cloud at the horizon
    a=-.23-.13*s(.039*x)-.1*z
    l=.81-.31*z+.13*r
    w=.25-.14*z+.03*storm+.054*u
    l=np.where(z>.6+.05*storm,l*(.4+.68*u),l)
    if panel==1:
        w+=.026
    else:
        halo=exp(-((x-lx)**2+(y-ly+1*k)**2)/(10*k)**2)
        w-=.144*halo
        l*=1-.64*halo
    if panel==0:
        q=np.hypot(x-76,y-11)
        w-=.06*exp(-q/11)
        w[(q<5.7)&(np.hypot(x-74,y-9)>5.15)]=0
        for star in range(34):
            X,Y=rand.uniform(1,107),rand.uniform(.3,20)
            w[abs(x-X)+abs(y-Y)*.83<rand.uniform(.29,.83)]=0
    # Churning combers, heavily inked on their undersides
    surf=hz+.62*s(x*.31)+.17*s(x*1.65)+.08*s(x*5.2)
    if panel==2:surf-=4*exp(-((x-47)/10)**2)
    ocean=y>=surf
    t=y-hz
    swell=.63*s(x*.27-t*.41)+.29*s(x*.55+t*.54)+.12*s(x*1.22+t*.44)
    cut=s(t*2.7+.25*x+swell*3+.6*s(.28*x-t))
    l[ocean]=.23+.46*r[ocean]+.19*cut[ocean]
    w[ocean]=.14+.09*cut[ocean]+.05*swell[ocean]+.08*u[ocean]
    a[ocean]=.17*c(x[ocean]*.27-t[ocean]*.41)+.10*c(x[ocean]*.55+t[ocean]*.54)
    # A black rocky promontory
    edge=hz-8*k+.28*(x-lx)+.027*(x-lx)**2/k+.52*s(x)+.36*c(x*2.44)+.12*s(x*8)
    if panel==1:edge[:]=60
    cliff=(y>edge)&(x<lx+18*k)
    a[cliff]=-1.07+.22*s(x[cliff]*.65)
    l[cliff]=.56+.28*u[cliff]
    w[cliff]=.109+.25*(s(2*x[cliff]+y[cliff]+.4*s(x[cliff]))>-.58)
    if panel==2:
        # The visitor. Two long jaws meet at the angle of the operculum.
        fore=6.8+.010*(x-76)**2-.22*(x-76)+.42*s(x*.43)
        lip=34.3+.38*(x-39)+1.15*s(x*.24)+.23*s(x*1.51)
        chin=65.7-.36*(x-42)+1.31*s(x*.15)+.25*s(x*1.28)
        brow=40+.02*(y-29)**2+5.9*exp(-((y-11)/9)**2)
        snout=(x>brow)&(y>fore)&(y<lip)
        lower=(x>46+.47*(y-63))&(y>chin)&(y<surf+4*s(x*.27)+2+swell)
        gill=(x>83-4*s(y*.087))&(y>fore)&(y<surf+4*s(x*.27)+2+swell)
        # Scalloped spines
        h=fore-y
        fin=(x>58)&(h>0)&(h<5*(1-((x-.59*h)%5)/5))
        body=lower|snout|gill|fin
        tx,ty=x-69,y-23
        rho=np.hypot(tx,ty*1.08)
        theta=np.arctan2(ty,tx)
        ridges=s(2.2*rho+2*s(3*theta)+.18*tx+2*s(.58*ty))
        detail=s(.71*x+.39*y+1.9*s(.29*y-.43*x))+.37*c(2.2*x+y)
        a[body]=(theta+pi/2+.24*s(.55*ty))[body]
        l[body]=(.61+.12*ridges+.13*detail+.13*r)[body]
        w[body]=(.193+.074*detail+.046*ridges+.117*u)[body]
        w[fin]=.24
        w[snout&(y<fore+1.55)]=0
        w[snout&(y<fore+.61)]=.37
        w[(rho<12.5)&(rho>11.35)]=.42
        w[rho<=11.35]=0
        iris=(rho<9.3)&(rho>6)
        a[iris]=theta[iris]
        l[iris]=.34+r[iris]*.33
        w[iris]=.126+.07*s(67*theta[iris])+.06*r[iris]
        w[(rho>9.2)&(rho<9.85)]=.33
        w[rho<6.45]=.44
        l[rho<6.45]=.87
        w[(np.hypot(tx+3,ty+3)<1.9)|(np.hypot(tx+.3,ty+4.4)<.72)]=0
        mouth=(y>=lip)&(y<=chin)&(x>42+.23*(y-34)+2.35*s(.11*(y-34)))
        w[mouth]=.4;l[mouth]=.93;a[mouth]=.36
        # The crescent-shaped fangs are cut directly out of the midnight of the throat
        w[snout&(y>=lip-1.6)&(x<80)]=0
        w[lower&(y<=chin+1.45)&(x<80)]=0
        for side in (0,1):
            for j in range(10):
                X=(43.5 if not side else 49)+j*3.13
                d=chin-y if side else y-lip
                L=(10.9 if side==0 else 8.6)*(1-j*.066)*(.8+.34*rand.random())
                T=d/L
                fang=mouth&(d>-.3)&(T<1)&(abs(x-X-3.5*T*T)<1.31*(1-np.maximum(0,T)**1.39))
                w[fang]=0
        w[((x-46.3)**2/1.82**2+(y-28.6)**2/1.14**2)<1]=0
    # A brittle, triangular shaft. Its source is the Fresnel lens.
    X,Y=(x-lx)/k,(y-ly)/k
    if panel:
        ray=(X>0)&(abs(y-ly+.165*(x-lx))<k*.85+(.104 if panel==1 else .206)*(x-lx))
        if panel==2:ray&=~(body|mouth)
        w[ray]=0
        if panel==1:
            # Tiny bird crossing the blaze
            for xx,yy,K in [(65,7,1),(78,11,.48),(73,4,.34)]:
                t=(x-xx)/K
                v=(y-yy)/K-.17*t+2.35*s(pi*abs(t)/8)
                wing=(abs(t)<6.8)&(abs(v)<(.19+.067*(6.8-abs(t))))
                w[wing]=.33;l[wing]=.88;a[wing]=.12
    # Whitewashed tower and lantern
    R=2.24+.064*(Y-2)
    tower=(Y>2)&(y<edge)&(abs(X)<R)
    w[tower]=0
    shade=tower&(X/R<-.26)
    l[shade]=.61;w[shade]=.119;a[shade]=.14*X[shade]
    w[tower&((abs(X)>R-.32)|((Y+.57*X)%8<2.86))]=.36
    for A,B in [(0,7),(0,15)]:
        pane=tower&(abs(X-A)<.46)&(abs(Y-B)<1.02)
        w[pane]=.4
    cap=(abs(X)<3.54)&(Y>1.45)&(Y<2.41)
    roof=(Y<-1.58)&(Y>-3.75+.68*abs(X))
    w[cap|roof]=.39;l[cap|roof]=.84
    lamp=(abs(X)<2.57)&(abs(Y)<1.53)
    w[lamp]=0 if panel else .131
    if panel==1:
        band=(np.hypot(1.05*X,Y)*5.5)%1
        w[lamp&(band<.34)&(abs(X)>.49)]=.13
        a[lamp]=np.arctan2(Y[lamp],X[lamp])+pi/2
        l[lamp]=.44
    # Bursts of spray where the sea breaks
    if panel!=1:
        for xx,yy,kk in [(lx+12*k,hz-.55*k,2.95*k),(lx+16*k,hz+2*k,2*k)]+([(48,66,6),(68,72,5.4),(94,76,6)] if panel==2 else []):
            d=(x-xx)/kk;e=(y-yy)/kk
            splash=np.hypot(d+.5*e,e)+.13*s(x*3+y*2)+.18*c(x*2.2-y*3)
            w[(splash<.61+.56*r)&(u>.11)]=0
            w[(splash<1.65)&(u>.89)]=0
    ok=(w>.073)&(l>.09)&(x>.44)&(x<107.56)&(y>.33)&(y<H-.33)
    print(panel,ok.sum())
    dx=l*.5*c(a);dy=l*.5*s(a)
    for (x0,y0,x1,y1,b) in zip((6+x-dx)[ok],(top+y-dy)[ok],(6+x+dx)[ok],(top+y+dy)[ok],w[ok]):
        p.line(x0,y0,x1,y1,b)
    def hand(pts,b=.19):
        pts=[(6+lx+X*k,top+ly+Y*k) for X,Y in pts]
        for (x,y),(xx,yy) in zip(pts,pts[1:]):
            dx,dy=xx-x,yy-y
            lo,hi=0,1
            for g,d,m,M in [(x,dx,6,114),(y,dy,top,top+H)]:
                if d==0:
                    if g<m or g>M:hi=-1
                else:
                    A,B=sorted([(m-g)/d,(M-g)/d]);lo=max(lo,A);hi=min(hi,B)
            if (hi-lo)*np.hypot(dx,dy)>.08:p.line(x+dx*lo,y+dy*lo,x+dx*hi,y+dy*hi,b*k**.69)
    hand([(0,-5.22),(0,-3.3)],.27)
    hand([(-2.87,-1.58),(2.87,-1.58)],.3)
    for v in [-2.57,-1.54,1.54,2.57]:hand([(v,-1.6),(v,1.56)],.21)
    hand([(-3.65,1.59),(-3.65,.43),(3.65,.43),(3.65,1.59)],.16)
    for v in np.arange(-3.65,3.8,.72):hand([(v,.44),(v,1.67)],.11)
    p.path([(6,top),(114,top),(114,top+H),(6,top+H),(6,top)],.55)
p.save()
