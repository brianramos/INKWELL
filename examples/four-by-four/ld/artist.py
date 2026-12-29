"""Light begets Darkness. Four times the red light falls across the edge of a shadow."""
from math import hypot, sin, cos, atan2, pi, sqrt
from random import Random

def remix(s,source,paths):
    cx,cy,R,s.title,s.note = {
        'ivory':(108,38.2,18.3,'The Sound of Totality','A thin crescent lends its colour to the water. Only the boatman can tell how much light is left.'),
        'flint':(124,54,20.2,'The Undertow','The sea closes in two turns. In the slack between them a red sun gives birth to a smaller, darker one.'),
        'onyx':(89,39,31.3,'The First Black Wing','The birds begin as a red nick at the rim of the sun. They take on the colour of the distant mountains as they fly.'),
        'opal':(124,39,14.4,'The Longest Shadow','The first rim of light touches the hills. Each bright crest draws a longer shadow from the one behind it.')
    }[source]
    s.recipe='Hot-pressed cotton, vermilion-tinted India ink, blue-black sumi, felt pens and dipped sable'
    header="""paper stock = watercolor-hot { tone=#fff1d5 }
ink coal = sumi { drying_rate=96 tint_r=1.28 tint_g=0.88 tint_b=0.62 optical_density=2.6 od_per_um=0.55 }
ink fire = india { drying_rate=96 tint_r=0.04 tint_g=0.68 tint_b=1.22 optical_density=2.0 od_per_um=0.37 }
tool hair = sable-2 { fringe=0.56 carry=0.4 split=0.6 }"""
    refills=[]
    for a,ink in [('c','coal'),('r','fire')]:
        for i,d in enumerate([.070,.119,.172,.252,.36,.53,.74]):
            header+=f'\ntool {a}{i} = fineliner-005 {{ tip_diameter={d}mm wear=0 felt_capacity=8 capillary_feed=12 reservoir=4500 }}'
            refills.append('refill '+a+str(i)+' '+ink)
    s.setup(header+'\n'+'\n'.join(refills))
    rng = Random(502)
    u = rng.random
    # In the two white suns lay a new plate of scarlet and coal.
    if source=='flint':
        # The vortex pulls into the luminous hole, leaving a red whorl.
        for j in range(129):
            r=0.14+j*.149
            n=max(6,int(r*5))
            a=u()*2*pi
            for i in range(n):
                t=a+2*pi*i/n
                swing=sin(2*t+r*.245)
                colour='r' if r>5.9 and (swing < (r/19)**.5*.8 or r>17.75) else 'c'
                pts=[(cx+r*cos(t+z*pi/n),cy+r*sin(t+z*pi/n)) for z in (-1,0,1)]
                s.mark(colour+'3',pts,f=[.34,.52,.33],speed=139)
    if source=='opal':
        for j in range(157):
            h=(j-78)*.183
            half=sqrt(R**2-h**2)
            pts=[(cx+v,cy+h+2.6*(1-(h*h+v*v)/(R*R))*sin(v*.27-.39)) for v in (-half,-.8*half,-.6*half,-.4*half,-.2*half,0,.2*half,.4*half,.6*half,.8*half,half)]
            s.mark('c3' if h<3.7+.3*sin(j) else 'r3',pts,f=[.44]*10+[.32],speed=160)
    # Stagger the work blocks so deposits can meet across the original square tile edges.
    scatter=Random(104).uniform
    def working_order(pair):
        x,y=pair[1][0]
        return (int((y+scatter(-.85,.85))/3),int((x+scatter(-.85,.85))/3))
    for k,pts in sorted(paths,key=working_order):
        x=(pts[0][0]+pts[-1][0])*.5
        y=(pts[0][1]+pts[-1][1])*.5
        dx=x-cx;dy=y-cy
        d=hypot(dx,dy)
        a=atan2(dy,dx)
        keep=1.; scarlet=False; size=k; stretch=1.; charge=.4
        if source=='ivory':
            if d<18.5:
                scarlet=hypot(dx-6.75,dy+2.6)>17.95
            elif y>66 and abs(dx)<7.1 and y<85 and y>77:
                size=min(6,k+1) if k>=2 else k
            elif abs(pts[-1][1]-pts[0][1])<.034 and y>66:
                scarlet=abs(dx+3*cos(.67*y))<39
                stretch=1.19
            elif y<64 and abs(dx*(pts[-1][1]-pts[0][1])-dy*(pts[-1][0]-pts[0][0]))<.42:
                # Quench the sky progressively outward from the hot edge.
                scarlet=(d<35+8*sin(a*7)+4*sin(29*a)+2*u())
                keep=.3+.65*min(1,(d-18)/64)
                size=max(0,k-1)
                stretch=.82+.4*u()
            else:
                size=max(0,k-(1 if y<66 else 0))
                keep=.68 if y<70 else .94
        elif source=='flint':
            seam=sin(.119*d+2*a+.35*cos(.125*y))
            scarlet=seam>.59+.21*u() and d<45+17*cos(3*a)+u()*26
            keep=.52+.36*cos(d*.124+a*2)**2
            size=max(0,k-int(d>55 and u()<.54))
            stretch=1.15+.18*sin(9*a)
        elif source=='onyx':
            if len(pts)==3 and d<31.4 and k==1 and y<48:
                scarlet=dy<12 and (dx < -1.6*dy+12+2*sin(.42*dy) or d>29)
                if scarlet and dy>2: keep=.76
            elif len(pts) in (4,5,3) and y<38 and x>104:
                scarlet=x<137+7*sin(y*.75)+u()*7
                size=min(5,k+1)
            else:
                # Ragged folds of light at differing altitudes.
                scarlet=54+8*sin(x*.057) < y < 58+10*sin(x*.057)
                keep=.84 if y<68 else .9
                stretch=1.2
                if y>76 and u()<.47: size=0
        else:
            isray=abs(dx*(pts[-1][1]-pts[0][1])-dy*(pts[-1][0]-pts[0][0]))<.08
            if isray:
                scarlet=d<26 or (sin(a*15+.3*sin(d*.48))>.58 and d<70)
                keep=.84 if d<26 else .5
                size=max(0,k-1)
            else:
                scarlet=k<2 and dy<42 or (dy<22 and k<3)
                # A broad swath of shadow tilts into the foreground.
                shade=abs(dx+.73*dy)<.59*max(dy,0)
                if shade: scarlet=False
                keep=.97 if shade else .59
                size=min(k+1,4) if shade else max(0,k-1)
                stretch=1.14 if shade else .92
        if u()>keep:continue
        if stretch!=1 and len(pts)==2: pts=[(x+(px-x)*stretch,y+(py-y)*stretch) for px,py in pts]
        f=charge+.09*cos(.16*y+.04*x)
        s.mark(('r' if scarlet else 'c')+str(min(6,size)),pts,f=[f*.73]+[f]*(len(pts)-2)+[f*1.19],speed=114+87*u(),tilt=12,az=49)
    s.wait(1.0)
    # A rim of sable, heavy at its origin, exhausted at the end of the arc.
    for i in range(3):
        s.dip('hair','fire',depth=3.1,dwell=.28,wipe=.66+i*.085)
        base={'ivory':2.65,'flint':.83,'onyx':3.3,'opal':3.16}[source]+.09*i
        length={'ivory':2.17,'flint':1.68,'onyx':1.45,'opal':2.72}[source]-.22*i
        rad=R+.94+i*.81
        pts=[]
        for j in range(92):
            t=base+length*j/91
            r=rad+.12*sin(7*t)+.002*j
            pts.append((cx+r*cos(t),cy+r*sin(t)))
        s.mark('hair',pts,f=[.018+.12*(1-j/91)**1.5 for j in range(92)],speed=73+i*20,tilt=19,az=41)
