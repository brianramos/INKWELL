"""Darkness begets Light. Two inks meet at a seam that opens in each print.
All distances are in the original score's mm. No bitmap is consulted.
"""
import random
from math import hypot, sin, cos, atan2, pi, exp

series = 'The Seam of Night'
statement = ('Where indigo gives way, copper gathers on the edge. The light itself is a break in the score. A strip of bare cotton becomes a sounding line, a turning current, a fault in a dark sun and a path across the hills.')
cards = {
   'ivory': (108,38.2,18.3,'A Plumb Line of Fire',
      'A thread cuts the eclipse in two. Below the boat its reflection breaks into loose lengths of copper.'),
   'flint': (124,54,20.2,'The Eye of the Tide',
      'Two bright seams twist in opposite places along the current. Follow either one upstream until it disappears into bare paper.'),
   'onyx': (89,39,31.3,'Sparks with Wings',
      'A burning crescent sheds its colour into the flock. Look for the birds that still carry night on their wings.'),
   'opal': (124,39,15,'A Furnace Under Snow',
      'The first burst catches each hill in a different place. Small traces of sunlight work their way into the folds below.')
}

def remix(s,source,paths):
    a,b,R,s.title,s.note = cards[source]
    s.recipe='Indigo India ink and copper-tinted sumi on hot-pressed cotton, fineliners and dipped sable.'
    rng=random.Random(3017+int(a+b))
    rnd=rng.random
    header = """paper stock = watercolor-hot { tone=#fff3d4 grain=12deg }
ink night = india { drying_rate=96 tint_r=1.38 tint_g=0.78 tint_b=0.39 optical_density=1.73 od_per_um=0.42 }
ink spark = sumi { drying_rate=92 tint_r=0.048 tint_g=0.53 tint_b=1.65 optical_density=1.02 od_per_um=0.36 }
tool wick = sable-2 { diameter=1.4mm split=0.42 fringe=0.41 carry=0.25 }
"""
    refill=''
    for label,jar,widths in [('n','night',[.091,.134,.185,.25,.355,.53,.78,1.10]),
                             ('g','spark',[.107,.145,.207,.28,.39,.57,.79,1.1])]:
        for i,width in enumerate(widths):
            tool=label+str(i)
            header+=f'tool {tool} = fineliner-03 {{ tip_diameter={width}mm wear=0 felt_capacity=8 capillary_feed=12 reservoir=4500 }}\n'
            refill+=f'refill {tool} {jar}\n'
    s.setup((header+refill).strip())
    # Break down the 3 mm block boundaries of the source performance.
    # A scattered, wavy traverse varies the time between adjacent contacts.
    stagger=random.Random(809)
    def traverse(item):
        x,y=item[1][0]
        x+=stagger.gauss(0,.32)
        y+=1.3*sin(x*.21)+.53*cos(.41*x-.1*y)+stagger.gauss(0,.37)
        swath=int(y/1.94)
        return (swath, x if swath%2 else -x)
    for k,pts in sorted(paths,key=traverse):
        x,y=pts[len(pts)//2] if len(pts)%2 else ((pts[0][0]+pts[-1][0])*.5,(pts[0][1]+pts[-1][1])*.5)
        u,v=x-a,y-b
        r=hypot(u,v)
        t=atan2(v,u)
        lit=0
        weight=1.
        if source=='ivory':
            # Braid an aperture through the disc and interrupt its image on the lake.
            boat=101<x<113 and 77.5<y<84.3
            if not boat:
                w=.42+1.3*exp(-((v-8)/7)**2)+max(0,v-18)*.17
                offset=0 if y<66 else 3*sin(y*1.41)+1.2*sin(4*y)
                seam=abs(u-offset)-w
                if seam<0:continue
                lit=max(1.11-seam/(3+.15*w),1.06-abs(r-R)/(6+2*sin(4*t)))
                if y>=66:lit=max(lit,1-abs(u-offset)/35)
                weight=.78+.22*min(1,r/43)
        elif source=='flint':
            # The white opening feeds the two inlets.
            arc=abs(sin(t-1.43-2.8*(R/r)**1.5))
            d=arc*r
            if d<1.6*exp(-(r-R)/36):continue
            lit=max(1.18-d/(10+3*sin(.29*r)),1.44-(r-R)/5.5)
            weight=.85+.15*cos(t*2+.15*r)
        elif source=='onyx':
            # The first gap on the eastern limb grows into a feather.
            if len(pts)==3 and r<R+.1 and y<46:
                edge=R-hypot(u+6,v+1.4)
                if .25<edge<1.23 and u>1 and v<1:continue
                lit=max(0, .98-max(edge,0)/4) if u>0 and v<0 else 0
                if 3<edge<5 and v<0 and u>4:lit=0
            elif x>104 and len(pts) in (3,4,5) and y<35:
                lit=.66+.31*sin(.205*x+.32*y)
            if y>48 and k==0:lit=.45
            weight=.89
        else:
            # Let the rays refract down the hills in a widening fan.
            z=abs(u-6*sin(v*.16))/(13+.58*abs(v))
            lit=max(1.27-(r-R)/17,1.16-z*.96)
            if y<42:
                lit=max(lit,.68+.64*sin(11*t+.033*r)-r/120)
            elif z<1.6 and abs(sin(8*z-.05*v))<.18:continue
            weight=.81+.18*min(1,z)
        amber=rnd()<lit
        speed=142+58*rnd()+15*sin(t*8)
        f=(.34+.16*rnd())*weight
        # Taper toward the opening; leave the boat and all birds intact.
        if source in ('opal','flint') and rnd()>.91:continue
        if source in ('flint','opal') and len(pts)==2:
            x0,y0=pts[0];x1,y1=pts[1]
            pts=[(x0,y0),(x0+(x1-x0)*weight,y0+(y1-y0)*weight)]
        s.mark(('g' if amber else 'n')+str(min(7,k)),pts,f=f,speed=speed,tilt=9+4*sin(t*3),az=26)
    s.wait(1.8)
    # The last stroke is a loose gilt arc, laid down in segments with a
    # varying dip. The bare paper between its ends is the brightest point.
    for j in range(3):
        s.dip('wick','spark',depth=4-j*.6,dwell=.44,wipe=.51+.12*j)
        for i in range(6):
            if source=='ivory': start=-pi/2+pi*(i//3)+(i%3)*.07; finish=start+.050; rr=R+1.2+j*.39
            if source=='flint': start=i*.99;finish=start+.89;rr=R-1.2-j*.68
            if source=='onyx': start=-1.52+i*.21;finish=start+.185;rr=R+1+j*.43
            if source=='opal': start=3.28+i*.47;finish=start+.44;rr=R-1.0-j*.48
            n=max(4,int(rr*(finish-start)*3))
            ts=[start+(finish-start)*m/n for m in range(n+1)]
            traj=[(a+rr*cos(t),b+rr*sin(t)) for t in ts]
            s.mark('wick',traj,f=[.018+.046*sin(pi*m/n) for m in range(n+1)],speed=61+14*j,az=30,tilt=13)
