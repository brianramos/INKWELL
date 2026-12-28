"""Housefly. Execute beside rune.py."""
import rune as g
from rune import frame,turn,path,dot,L,line,seq,sweep,n,note,disc,circle
from math import sin,cos,pi,hypot,sqrt
g.begin('Housefly',152,148,355,83887,tone='#fff5de')
un=g.un
def b(A,B,C,D,t):
    v=1-t
    return tuple(v**3*a+3*v**2*t*b+3*v*t*t*c+t**3*d for a,b,c,d in zip(A,B,C,D))
def lerp(A,B,t):
    return tuple(u+(v-u)*t for u,v in zip(A,B))
def mirrored(S):
    T=lambda x,y:(76+S*x,y)
    def skin(D,W,c='coal'):
        sweep(turn(T,D),W,c)
    def wire(D,w=.23,c='coal'):
        path(turn(T,D),w,c)
    def mark(P,w=.22,c='coal'):
        line([T(*p) for p in P],w,c)

    note('Glass wing, folded fan spars, hooked leading edges.')
    def rib(t,f):
        front=b((15,61),(27,34),(46,-1),(63,9),t)
        rear=b((16,77),(43,66),(80,43),(63,9),t)
        x,y=lerp(front,rear,f)
        return x+6*sin(f*pi)*sin(t*pi),y-6*sin(f*pi)*sin(t*pi)
    def ribline(f,t0=0,t1=1):
        return [rib(t0+(t1-t0)*i/28,f) for i in range(29)]
    for j in range(17):
        f=j/16
        mark(ribline(f,.018,.96),1.83,'pearl')
    for j in range(5):
        f=un(.55,.93)
        mark(ribline(f,.32,.94),.7,'pale')
    skin('M15 61 C27 34 46 -1 63 9',[2.3,1.3,1.1,2.2,2])
    skin('M16 77 C43 66 80 43 63 9',[1.7,.58,1.2,.65,2.2])
    for j,f in enumerate([.067,.17,.4,.58,.75,.91,.973]):
        P=ribline(f,.025,1)
        if j in [1,3,6]: sweep('M'+seq([T(*p) for p in P]),[1.12,.4,.26,1.1])
        else: mark(P,.24)
    for j in range(59):
        t=.05+.91*j/58
        def web(a,d,sign=1,r=.17):
            mark([rib(t,a),rib(t+sign*.007,.5*(a+d)),rib(t+sign*.031,d)],r)
        web(0,.067,1,.21)
        if j%2==0:web(.067,.17,-1,.16)
        web(.91,1,-1,.15)
        if j%2==0:web(.75,.91,1,.14)
        if j%6==0:web(.17,.4,1,.28)
        if j%10==0:web(.4,.58,-1,.26)
        if j%7==0:web(.58,.75,1,.24)
    for j in range(42):
        t=un(.07,.88)
        a=g.R.choice([.2,.28,.435,.662,.83])
        mark([rib(t,a),rib(min(t+un(.035,.12),.96),a-.02)],.14)
    # deep crown, one small rubied node
    for j in range(5):
        mark(ribline(.15+.11*j,.78+j*.018,1),.7+j*.14)
    for j in range(14):
        mark(ribline(.11+j*.06,.023,.09+.17*(j%3)/3),.78)
    dx,dy=T(*rib(.63,.39))
    disc(dx,dy,2.35)
    circle(dx,dy,3.3,.52)
    for j in range(14):
        a=2*pi*j/14
        dot(dx+cos(a)*4.3,dy+sin(a)*4.3,.53)
    for j in range(23):
        f=j/25
        mark(ribline(f,.69+un(.01,.12),.905),.13)
    # trailing membrane and spiracles
    skin('M17 76 Q37 69 57 53 Q72 45 68 56 Q59 73 18 80',[1.4,.75,.53,1.4,.5,.75,1.1])
    for j in range(8):
        wire(f'M18 {n(76.5+j*.46)} Q47 {n(64+j*1.12)} {n(62+j*.72)} {n(51+j*.74)}',.15+j*.033)
    for j in range(18):
        x=31+j*1.86
        t=(x-31)/34
        y=73-16*t
        mark([(x,y-2.6),(x+1,y+1),(x+2.2,y+2.9)],.18)
    note('Eaves and ears.')
    skin('M3 47 Q0 37 7 28 C18 13 7 8 4 17',[1.5,1.3,.48,.59,2.6])
    skin('M7 29 Q19 21 9 11',[.7,.4,.15])
    skin('M4 20 Q0 14 6 11',[.12,.9,.13])
    for j in range(8):
        y=29+j*1.25
        x=6-.66*j
        mark([(x,y),(x+2.5,y-3)],.19)
    for j in range(4):mark([(11+j,51),(11+j,36)],.8)
    mark([(10,36),(15,36)],1.8)
    mark([(10,34.4),(15,34.4)],.55)
    mark([(12.4,34),(12.4,27)],.55)
    dot(*T(12.4,28),1.48,'blood')

    note('Three tibiae. The back pair take the load.')
    for j,(A,B,C,D) in enumerate([
        ((16,83),(43,73),(61,85),(64,100)),
        ((14,88),(39,90),(48,107),(46,118)),
        ((9,92),(23,100),(24,120),(20,128))]):
        def limb(U,V,W):
            sweep('M'+seq([T(*U),T(*V)]),W)
        limb(A,B,[4,3.7,1.35,1.5])
        limb(B,C,[1.54,2.75,2.1,1.38,1.9])
        limb(C,D,[1.8,.78,.85,.58])
        circ=T(*B)
        dot(*circ,2.9)
        circle(*circ,2.5,.51)
        dot(*T(*C),2.75)
        circle(*T(*C),2.09,.32)
        for U,V in [(A,B),(B,C),(C,D)]:
            dx,dy=V[0]-U[0],V[1]-U[1]
            ln=hypot(dx,dy)
            for k in range(12):
                t=un(.07,.97)
                u,v=lerp(U,V,t)
                q=un(1.59,3.95)*g.R.choice([-1,1])
                mark([(u,v),(u+(1.9*dx+q*dy)/ln,v+(1.9*dy-q*dx)/ln)],g.R.choice([.15,.22,.33]))
            mark([(U[0]+1.6,U[1]-1.7),(V[0]+1.3,V[1]-1.15)],.26)
        x,y=D
        for sign in [1,-1]:
            skin('M'+seq([D])+' Q'+seq([(x+2.7*sign,y+2.3),(x+1.6*sign,y+4.5)]),[.47,.85,.12])
for S in [-1,1]:
    mirrored(S)

note('Paint the front red. Leave a bare almond of paper at the upper window.')
for j in range(31):
    y=42.4+j*1.57
    x=min(15.85,(y-39)*.9)
    aperture= 12.5*(1-((y-62)/7.6)**2)
    if aperture>0:
        q=12.4*sqrt(1-abs(y-62)/8)+.5
        for S in [-1,1]:
            L(76+S*q,y,76+S*x,y,2,'blood')
    else:L(76-x,y,76+x,y,2,'blood')
g.marks.append('wait 4s')
for S in [-1,1]:
    x=lambda d:76+d*S
    for i in range(4):
        L(x(i*.9),39,x(19+i*.9),60,1.1)
    L(76,45,x(15.7),63,.6)
    for j in range(14):
        L(x(j+1),42+(j+1)*1.12,x(j+1),44+(j+1)*1.12,.22)
    L(76,38,x(21.3),60,2.2)
    L(x(16.7),56,x(16.7),92,1.45)
    L(x(15.25),62,x(15.25),92,.42)
    for i in range(16):
        y=62+1.8*i
        L(x(14.4),y,x(16.8),y,.41)
        if i>5:
            L(x(7.7),y,x(15),y,.21)
    # narrow side windows
    for i in range(4):
        L(x(9+i),77,x(9+i),85,1.1)
    for y in (75.9,86.2): L(x(8),y,x(13.1),y,.74)
    for j in range(10):
        L(x(8+j*1.15),92,x(6+j*1.1),95-j*.24,.44)
L(58.4,91.4,93.6,91.4,1.48)
circle(76,50.6,1.92,.74)
dot(76,50.6,1.5)
path('M63 62 Q76 48 89 62 Q76 76 63 62',.78)
sweep('M63 62 Q75 49 89 62',[.35,1.98,1.3,.8,.24])
sweep('M63 62 Q76 74 89 62',[.09,.75,.44,.17])
for i in range(15):
    x=65+i*1.6
    y=55+(x-76)**2*.041
    L(x,y,x+(x-76)*.23,y-un(1.8,3.72),.34)
circle(76,61.9,6.42,.51)
circle(76,61.9,5.75,.24)
for i in range(60):
    a=2*pi*i/60
    L(76+cos(a)*3.1,61.9+sin(a)*3.1,76+cos(a)*un(4.5,6.2),61.9+sin(a)*un(4.5,6.2),.186)
for j in range(17):
    y=58.6+j*.43
    dx=sqrt(max(0,3.73**2-(y-62)**2))
    glint=1.23**2-(y-60.55)**2
    if glint<0: L(76-dx,y,76+dx,y,.54)
    else:
        L(74.6+sqrt(glint),y,76+dx,y,.54)
        if dx>1.5+sqrt(glint): L(76-dx,y,74.6-sqrt(glint),y,.54)
# tower doorway and staircase
path('M69.5 90 L69.5 76 Q75 66 82.5 76 L82.5 90',.75)
for j in range(11):
    x=j-5
    L(76+x,73.2+abs(x)*.68,76+x,90.75,1.16)
for j in range(14):
    d=5+j*.58
    y=92+j*1.67
    L(76-d,y,76+d,y,.84)
    L(76-d,y+.47,77+d,y+.47,.17)
    for s in [-1,1]:L(76+s*d,y,76+s*d,y+1.67,.54)
for s in [-1,1]:
    L(76+s*4.9,92,76+s*12.3,114,.35)
    for i in range(7):
        d=12-i*.94
        y=116+i*1.2
        L(76+s*d,y,76-s*d,y,.84)
sweep('M76 121 L76 131',[10,6.2,4.2,.08])
note('Where the house would stand.')
for j in range(19):
    y=136+j*.24
    rx=29*sqrt(1-((j-9)/10)**2)
    L(76-rx*un(.5,1.2),y,76+rx*un(.52,1.2),y,.2,'pale')
g.save('housefly')
