"""INKWELL · The Transit. Each old sun leaves a train of smaller eclipses."""
from math import sin,cos,pi,hypot,sqrt,exp
from random import Random

STUDIES={
'ivory':((108,38.2,18.3),'The Depth Below', 'The echo of the eclipse sounds the water before the pole can reach it. Each smaller sun sinks a little closer to the hull.'),
'flint':((124,54,17.4),'Black Tide', 'A dark body rolls into the white eye of the vortex. Its offspring follow the bend of the undertow.'),
'onyx':((89,39,31.3),'The Flock Returns', 'The birds carry the sun away in fragments. Over the farther pass those fragments begin to gather weight again.'),
'opal':((124,39,13.4),'The Ninth Evening', 'Dusk travels west, one ridge at a time. In the last folds of the hills a procession of small, dark suns descends.'),
}

def remix(s,source,paths):
    (cx,cy,r),s.title,s.note=STUDIES[source]
    s.recipe='Indigo sumi and carbon India ink on blue-grey laid paper, with needle pens and a dipped sable.'
    rng=Random(5500+list(STUDIES).index(source))
    h=['paper slate = laid { tone=#a9bacc grain=12deg laid=0.46 }',
       'ink abyss = india { drying_rate=96 optical_density=3.7 od_per_um=0.81 waterfast=1 }',
       'ink dusk = sumi { drying_rate=95 optical_density=1.84 od_per_um=0.39 tint_r=1.6 tint_g=0.88 tint_b=0.47 waterfast=0.94 }',
       'tool shadow = sable-2 { fringe=0.56 carry=0.16 diameter=1.5mm }']
    pens=[.085,.134,.18,.244,.36,.52,.76,1.12,1.69,2.4]
    for q in 'ab':
        for k,d in enumerate(pens[:7]):
            h.append(f'tool {q}{k} = fineliner-03 {{ tip_diameter={d}mm wear=0 felt_capacity=8 capillary_feed=12 reservoir=4500 }}')
    for q,ink in [('a','abyss'),('b','dusk')]:
        for k in range(7):
            h.append('refill '+q+str(k)+' '+ink)
    s.setup('\n'.join(h))
    # A sequence of bodies in diminishing perspective, following a different orbit on each wall.
    bodies={
       'ivory':[(108,64.4,4.2),(108,72.0,1.65),(108,75.6,.7),(108,77.4,.28)],
       'flint':[(93,54,7.5),(79.5,64,4.0),(78,74,2.1),(82,80,.97),(86,83,.52),(89,84.6,.28)],
       'onyx':[(134,22,6.6),(155,19,3.8),(171,14,2),(183,13,1.1),(193,10,.63),(202,8,.35)],
       'opal':[(93,43,9.3),(71,48,6.25),(55,54,4.1),(44,61,2.8),(36,68,1.74),(30,74,1.12),(25,80,.70),(21,85,.44)]
    }[source]
    # Give the dark satellites a milled halo, narrower as they fall away.
    def keep(x,y):
        for a,b,v in bodies:
            if abs(a-x)<v*1.25+1.6 and hypot(x-a,y-b)<1.17*v+.80:return False
        return True
    for k,pts in paths:
        x=(pts[0][0]+pts[-1][0])*.5
        y=(pts[0][1]+pts[-1][1])*.5
        d=hypot(x-cx,y-cy)
        if not keep(x,y):continue
        parent=d<r
        if parent and source=='ivory':continue
        if source=='onyx' and parent and len(pts)==3 and k==1:
            s.mark('a2',pts,f=.53,speed=170,tilt=9)
            continue
        emph=(source=='ivory' and 101<x<114 and 77.5<y<84.3) or (source=='onyx' and len(pts)>=4 and y<29 and x>104)
        if not emph and rng.random()<.14:continue
        if emph:
            s.mark('a'+str(min(k,6)),pts,f=.53,speed=142,tilt=6)
            continue
        # The lower the mark, the more frequently a second, blacker ink takes over.
        t=y/s.h
        m=sin(x*.094+sin(y*.17))*cos(y*.092+.5*sin(x*.13))
        bar=.13+.63*t**1.5+.18*m
        if source=='flint':bar=.1+.66*exp(-abs(d-r)/28)
        q='a' if rng.random()<bar else 'b'
        # Break narrow etched highlights through the deeper parts of the picture.
        if source=='opal' and d<15.9:continue
        if source=='flint' and d<21:continue
        if source=='ivory' and d<20:continue
        if source=='onyx' and y>57 and k<3:k+=1
        if source in ('opal','ivory','flint') and rng.random()<.30:k-=1
        k=min(6,max(0,k))
        f=.25+.22*(m+1)*.5+.12*t
        s.mark(q+str(k),pts,f=f,speed=132+53*(1-t)+20*m,tilt=10+7*t,az=28)
    s.wait(1.25)
    def rim(x,y,v,pen='b0',portion=1,start=0):
        n=max(14,int(v*portion*12))
        points=[(x+cos(start+2*pi*i*portion/n)*v,y+sin(start+2*pi*i*portion/n)*v) for i in range(n+1)]
        for j in range(0,n,38):
            s.mark(pen,points[j:j+39],f=.35,speed=124)
    def disk(x,y,v):
        # Close-set horizontal chords, then a wet edge on the downstroke.
        n=max(3,int(v*2/.20))
        for i in range(n):
            dy=v*(2*(i+.5)/n-1)
            dx=sqrt(max(0,v*v-dy*dy))
            # A band of midnight blue within the carbon deepens where the brush crosses.
            pen='b3' if v>2.5 and .33*v<dy<.92*v else 'a3'
            s.mark(pen,[(x-dx,y+dy),(x+dx,y+dy)],f=.51,speed=156)
        rim(x,y,v,'a2')
        if v>2.5:
            s.dip('shadow','abyss',depth=3.1+.08*v,dwell=.27,wipe=.63)
            angles=[pi*(.14+.68*i/40) for i in range(41)]
            pts=[(x+(v-1.6)*cos(z),y+(v-1.6)*sin(z)) for z in angles]
            s.mark('shadow',pts,f=[.024+.12*sin(i*pi/40)**2 for i in range(41)],speed=72,tilt=7,az=90)
    if source!='onyx':
        disk(cx,cy,r)
        rim(cx,cy,r+.73,'b0')
        rim(cx,cy,r+1.16,'a0',.69,pi*.07)
    else:
        # Arc stops as the edge frays into the first birds.
        rim(cx,cy,r+.88,'b0',.335,pi*1.05)
        rim(cx,cy,r+1.52,'a0',.235,pi*1.15)
    for i,(x,y,v) in enumerate(bodies):
        disk(x,y,v)
        if v>.5:rim(x,y,v*1.11+.23,'b0')
        if v>2:
            rim(x,y,v*1.14+.4,'a0',.57,pi*.77)
            # Quiet outriders, thrown off as the new black sun condenses.
            for j in range(25):
                a=rng.uniform(0,2*pi)
                z=v*(1.27+rng.random()**3*.49)+.39
                x0,y0=x+z*cos(a),y+z*sin(a)
                s.mark('b0',[(x0,y0),(x0-.28*sin(a),y0+.28*cos(a))],f=.38,speed=108)
