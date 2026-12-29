"""Light begets Light. Optical descendants in the original pen paths."""
from math import hypot,atan2,pi,cos,sin,exp
from random import Random
series='Borrowed Suns'
works={
'ivory':('A Sounding in Daylight','The boatman now has two depths to reckon with. The second sun rests in the water just beyond the end of his pole.',108,38.2,[(108,38.2,14.7),(108,95,6.1)]),
'flint':('Wake','The current carries a string of small suns out of the parent disc. Upstream, there is still room for one more.',124,54,[(124,54,20.2),(85,40,9.3),(58,38,5.3),(37,42,3.0),(21,48,1.3)]),
'onyx':('The Birds Take Morning East','The flock lifts off with the broken rim of the sun. A line of tiny suns rises with it, each lighter than the last.',89,39,[(89,39,22),(119,19,5.4),(137,23,3.8),(156,20,2.4),(173,14,1.35)]),
'opal':('The Valley Answers','The light divides as it crosses the ridges. Each hollow gathers a little of its own morning.',124,39,[(124,39,14.6),(93,58,8.0),(153,61,6.4),(65,76,4.7),(177,79,3.9),(42,92,2.9),(198,92,2.3)])}

def remix(s,source,paths):
    s.title,s.note,cx,cy,orbs=works[source]
    s.recipe='Laid paper, two teal inks, straw-gold sumi, needle pens and a dipped synthetic round.'
    rng=Random(7081+int(cx*cy));rand=rng.random
    header="""paper sheet = laid { tone=#fffdf1 laid=0.36 grain=35deg }
ink bay = india { drying_rate=97 tint_r=1.34 tint_g=0.60 tint_b=0.48 optical_density=1.66 od_per_um=0.40 }
ink foam = sumi { drying_rate=94 tint_r=1.12 tint_g=0.38 tint_b=0.30 optical_density=0.49 od_per_um=0.12 }
ink pollen = sumi { drying_rate=97 tint_r=0.024 tint_g=0.29 tint_b=1.53 optical_density=1.12 od_per_um=0.28 }
tool round = synthetic-4 { diameter=1.24mm split=0.68 carry=0.55 fringe=0.45 }
"""
    refill=''
    for mode,ink,scale in [('a','bay',.90),('b','foam',.85),('c','pollen',.94)]:
        for i,width in enumerate([.088,.126,.163,.22,.33,.495,.736,1.06,1.45,1.96]):
            header+=f'tool {mode}{i} = fineliner-005 {{ tip_diameter={width*scale:.4f}mm wear=0 felt_capacity=7 capillary_feed=11 reservoir=4500 }}\n'
            refill+=f'refill {mode}{i} {ink}\n'
    s.setup(header+refill)
    # Stagger the pen order along the paper grain to avoid a regular grid in wet areas.
    paths.sort(key=lambda pair:(int((pair[1][0][1]+rand()*2.9+1.6*sin(pair[1][0][0]/3))//2.25),pair[1][0][0]+rand()*2.9))
    for k,pts in paths:
        x,y=(pts[0][0]+pts[-1][0])*.5,(pts[0][1]+pts[-1][1])*.5
        ds=[hypot(x-a,y-b)-r for a,b,r in orbs]
        d=min(ds)
        i=ds.index(d);a,b,r=orbs[i]
        valley=source=='onyx' and not i and y>33 and len(pts)!=3
        if valley:d=18
        if d<.24:continue
        t=atan2(y-b,x-a)
        v=hypot(x-cx,y-cy)
        fan=.46+.2*sin(t*19)+.17*cos(t*51)+.14*sin(t*95)+.11*sin(t*241)
        haze=exp(-d/(r*.73+4.4))
        keep=.98-.31*haze-.14*(.5+.5*cos(.33*v))
        protected=(source=='ivory' and 101<x<114 and 75<y<85) or (source=='onyx' and len(pts)>3)
        if not protected and ((.96<d<1.53 or 3.2<d<3.6) or rand()>keep):continue
        strength=.22+.68*y/s.h+.15*sin(.08*x+.12*y)+.06*cos(v*.59)
        if source=='flint':strength=.57+.18*sin(t*5+.145*v)
        mode='a' if rand()<strength else 'b'
        if d<1.05 or rand()<haze*(.49+.55*fan):mode='c'
        if protected:mode='a'
        if source=='onyx' and y<38 and x>104 and len(pts)>2:mode='c' if rand()<.49 else 'a'
        if source=='ivory' and y>70 and abs(x-cx)<12 and not protected:mode='c'
        if source=='opal' and y<40 and rand()<.54:mode='c'
        if source=='flint' and sin(3*atan2(y-cy,x-cx)+.095*v)>.84+rand()*.21:mode='c'
        if not protected and len(pts)==2:
            dx,dy=pts[-1][0]-x,pts[-1][1]-y
            scale=.59+.51*rand()
            pts=[(x-dx*scale,y-dy*scale),(x+dx*scale,y+dy*scale)]
        f=.25+.18*rand()
        s.mark(mode+str(k),pts,f=[f*(1.12-.52*j/(len(pts)-1)) for j in range(len(pts))],speed=139+77*rand(),tilt=9+11*fan,az=38)
    s.wait(1.2)
    for i,(a,b,r) in enumerate(orbs):
        # Fine radiant rims and split hairs in the wake of each light.
        n=int(65*r)
        for j in range(n):
            t=2*pi*j/n
            if source=='onyx' and not i and sin(t)>.12:continue
            dr=.13+rand()**3*(1.1+.2*r)
            rr=r+.28+.1*sin(22*t)
            q=[(a+rr*cos(t),b+rr*sin(t)),(a+(rr+dr)*cos(t),b+(rr+dr)*sin(t))]
            s.mark('c0',q,f=[.34,.04],speed=119)
        for m in range(2):
            s.dip('round','pollen',depth=3.9-.65*m,dwell=.27+.09*i,wipe=.52+.19*m)
            rr=r*(.965-.048*m)
            for h in range(4):
                start=pi*(1.02+.208*h)+.06*i
                ts=[start+(j/64)*.193*pi for j in range(65)]
                s.mark('round',[(a+rr*cos(t),b+rr*sin(t)) for t in ts],f=[.012+.052*sin(pi*j/64) for j in range(65)],speed=68+9*h,tilt=19,az=25+h*20)
