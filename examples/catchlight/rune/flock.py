"""Updraft, a single broad sheet. Execute beside rune.py."""
import rune as g
from rune import frame,turn,path,dot,L,line,seq,sweep,n,note,disc,circle
from math import sin,cos,pi,hypot
g.begin('Updraft',192,96,301,27539,tone='#fff1cf')
g.identify=False  # preserve original plate notation
un=g.un
xc,yc=126,47
note('The day burns away in concentric turns.')
for j in range(11):
    r=31-3*j
    a=j*2.35
    x,y=cos(a)*r,sin(a)*r
    arc=' A'+str(r)+' '+str(r)+' 0 1 1 '
    path('M'+seq([(xc+x,yc+y)])+arc+seq([(xc-x,yc-y)])+arc+seq([(xc+x,yc+y)]),4,'blood')
g.marks.append('wait 15s')

def swift(x,y,span,angle,flex,skew,lean):
    u=span/2
    T=frame(x,y,u,angle)
    # central body, head then beak
    W=lambda scales:[max(.1,u*z) for z in scales]
    sweep(turn(T,'M -.4 0 Q -.1 .01 .185 0 L .295 0'),W([.03,.12,.19,.175,.01]))
    for S in [-1,1]:
        t=frame(x,y,u,angle,S)
        flexi=flex+S*skew
        w=1+S*lean
        pt=t(-flexi,w)
        d='M'+seq([t(.008,.015)])+' C'+seq([t(.08,.38*w),t(.02-.24*flexi,.76*w),pt])
        sweep(d,W([.08,.226,.199,.126,.025]))
        line([t(-.149,.013),t(-.415,.101)],.24 if span>9 else .17)
def hero(x,y,angle,s):
    note('Closest passage. Leave a line of air between the primaries.')
    T=frame(x,y,s,angle)
    def body(d,W,c='coal'):
        sweep(turn(T,d),[z*s for z in W],c)
    # leading edge, head, body, tail
    body('M-28 1 C-14 3 6 -4 13 -1 L17 -.3',[.1,3.8,7.4,8.2,6,.1])
    body('M-18 2 C-7 1 0 5 10 2 L14 1',[.1,3.7,4.2,3.5,.1])
    body('M-4 -1 C-14 -1 -26 -4 -36 -7',[6,5.3,4,1.7,.1])
    body('M-6 2 C-11 5 -19 6 -34 11',[4.3,4,2.2,1.1,.1])
    body('M-10 2 Q-19 4 -29 8',[3,1,.1])
    body('M-4 -.5 Q-17 .3 -29 -3.1',[4.4,1.7,.1])
    body('M3 -2 Q10 -8 13.8 -.8',[1,3.5,2])
    body('M8 3 Q12 1 15 .2',[1,1,.2])
    body('M10 .5 Q15 -.1 18 2',[1.7,1.5,.1])
    for wingSide in [-1,1]:
        F=frame(x,y,s,angle+(.11 if wingSide>0 else 0),wingSide)
        def wing(d,W):
            sweep(turn(F,d),[z*s for z in W])
        wing('M3 0 C8 21 3 34 -30 51',[4,8.6,9,7.4,4.4,.15])
        wing('M-2 0 Q1 21 -10 34 L-28 51',[7.6,9.1,9.7,7.7,3.7,.14])
        wing('M-5 0 Q-3 15 -14 33 L-23 45',[5.9,7.3,7.4,5.6,.15])
        wing('M-10 0 Q-4 9 -15 30',[2.7,6,5.5,.15])
        wing('M-11 1 Q-9 10 -16 22',[.2,4.5,.15])
        wing('M-9 2 Q-14 8 -16 14',[3.5,2.4,.15])
        for i in range(5):
            p1=F(-5-i,27-3.1*i)
            p2=F(-13-i,45-4.1*i)
            p3=F(-31+2.35*i,50-5.7*i)
            sweep('M'+seq([p1])+' Q'+seq([p2,p3]),[a*s for a in [2.4,3.15,1.55,.14]])
        for i in range(3):
            p1=F(-7-2*i,13-1.6*i)
            p2=F(-13-1.5*i,25-3*i)
            p3=F(-19+.18*i,26-4*i)
            sweep('M'+seq([p1])+' Q'+seq([p2,p3]),[1.4*s,1.5*s,.1])
    # secondaries in motion, rust-coloured throat
    body('M4 5 Q10 8 15 1.8',[.16,2.7,.1],'blood')
    body('M4 6 Q7 8.1 12 6',[.1,1,.1],'blood')

note('A draught curls around the solar disc.')
def orbit(t,a=0):
    # path from apex left through the sun, then around the far side
    if t<0:
        q=t+1
        return (8+117*q,20+49*q*q+11*sin(q*pi*2.15)-5*q+a)
    return (125+(50+a)*sin(t*pi),30+(38+a)*cos(t*pi))
# finer hairlines following thermal curves
for j in range(8):
    a=un(-6,10)
    t0=un(.11,.42)
    t1=un(1,1.25)
    P=[]
    for i in range(55):
        t=t0+(t1-t0)*i/54
        x,y=orbit(t,a)
        y=y+6*t
        if y<3:break
        P.append((x,y))
    if len(P)>2:line(P,.12 if j%3 else .21)
occupied=[]
def group(t,a,span,dx=0):
    x,y=orbit(t,a)
    x+=dx
    if min(x,192-x,y,96-y)<span*.64:return
    if x<61 and y>5:return
    if any((x-x0)**2+(y-y0)**2<(.34*span+.42*z)**2 for x0,y0,z in occupied): return
    occupied.append((x,y,span))
    x0,y0=orbit(t-.01,a)
    x1,y1=orbit(t+.01,a)
    from math import atan2
    angle=atan2(y1-y0,x1-x0)+un(-.42,.42)
    swift(x,y,span,angle,un(.28,.82),un(-.16,.16),un(-.34,.34))
for vals in [(.263,13,22),(-.21,-.5,19),(-.25,16,24),(-.32,-14,23),(-.125,-24,14),(.405,-6,16),(.42,6,12),(.02,17,15),(-.52,-13,15),(-.44,6,12),(-.03,1,11)]:
    group(*vals)
for i in range(258):
    t=un(-1,1.1)
    group(t,g.R.gauss(3 if t>0 else 0,7.5),un(2.4,10.5)*(1-.32*abs(t)),un(-1,1))
note('Traces carried away in the first gust.')
for i in range(170):
    t=un(-.97,.91)
    a=un(-10,11)
    x,y=orbit(t,a)
    if min(x,192-x,y,96-y)<3:continue
    if x<61:continue
    x1,y1=orbit(t+un(.001,.012),a)
    if abs(x1-x)<6 and min(x1,192-x1,y1,96-y1)>1:
        L(x,y,x1,y1,g.R.choice([.12,.15,.23,.33]))
for j in range(12):
    a=un(-1,7)
    t0=un(.32,.54)
    t1=un(.54,.9)
    P=[]
    for i in range(35):
        q=t0+(t1-t0)*i/34
        x=7+124*q
        y=68-19*sin(q*4.3)+a
        if x>42:P.append((x,y))
    if len(P)>2:line(P,.12 if j%5 else .22)
hero(44,43,-.29,.87)
g.save('updraft')
