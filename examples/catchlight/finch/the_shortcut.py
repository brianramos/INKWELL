"""The Shortcut | Finch. A divided highway through the soft palate."""
from studio import Desk,outline,n
from math import *
import numpy as np
from scipy.interpolate import CubicSpline
p=Desk('The Shortcut',(116,154),340,12167,tone='#ffdfd2',paper='watercolor-hot',speed=145)
p.ink('bruise',(.65,1.33,.42),3.7,.32)
p.ink('cherry',(.002,1.12,.235),2.85,.238)
p.ink('coral',(.001,.49,.38),2.42,.196)
p.ink('iris',(.34,.48,.045),2,.15)
p.ink('clay',(.39,.89,.06),2.1,.022)
p.ink('dust',(.28,.61,.082),1.8,.008)
p.ink('mud',(.21,1,.29),2.3,.065)
K='p32_bruise'
H='p14_bruise'
B='b160_bruise'
I='p21_iris'
P=p.path
U=p.rnd

def hull(shape,c,holes=(),diam=58,angle=0,edge=True):
    p.hatch(f'p{diam}_'+c,shape,.00755*diam,angle,.012,exclusions=holes,swipe=True)
    if edge:
        pen='p'+str(max(18,int(diam*.74)))+'_'+c
        P(pen,shape)
        if not isinstance(shape,str): P(pen,[*np.reshape(shape,(-1,2))[-1],*np.reshape(shape,(-1,2))[0]])
def fade(shape,w=.72,pen=B):
    P(pen,shape,f'taper(.25,.57,{w},.06)')
def spray(x,y,a,b,count,c='bruise'):
    for j in range(count):
        r=sqrt(U(0,1))
        t=U(0,2*pi)
        q=x+a*r*cos(t)
        z=y+b*r*sin(t)
        if 5<q<111 and 4<z<149:
            p.dot('p'+str(p.r.choice([8,12,15,19,21,24,31,37,48]))+'_'+c,q,z)
def mirror(shape):
    a=outline(shape)
    a[:,0]=116-a[:,0]
    return a
def reflect(pts): return [(116-x,y) for x,y in pts]

p.note('First, the sky and the roadside. Low hills beyond the wires.')
# Slashes of distant weather.
for s in (False,True):
    for i in range(24):
        y=82-i*1.12
        z=U(5,20)*(1-i/27)+4
        if s:
            fade([110.9,y,116-z,y-.3],U(.23,.45),'b160_clay')
        else:
            fade([5.1,y,z,y+.24],U(.21,.56),'b160_clay')
    for j in range(14):
        y=10+j*1.7
        a=min(27,30-j*1.42)
        pts=[(5.2,y),(U(6,a),y)]
        fade((reflect(pts) if s else pts),U(.24,.57),'b160_dust')
left=[5,88,8,86,10,87,11.8,84,14,85,19,82,22,82,24.5,86,24.8,92,5,92]
right=[58.6,92,76,87,81,86,83,83,86,85,91,80,96,79,99,81,102,79,107,84,111,85,111,92]
for shape in [left,right]:
    hull(shape,'iris',diam=36)
    p.hatch('p18_bruise',shape,.64,119,.15)
# Clipped terrain lies against the inked edges of the road.
ys=[65,73,79,84,89,95,101,107,115,123,136,149]
l=[36,35,32,28,25,30,44,55,54,43,23,5.4]
r=[80,78,73,61,51,65,87,97,101,98,93,105]
L=CubicSpline(ys,l,bc_type='natural')
R=CubicSpline(ys,r,bc_type='natural')
Y=np.linspace(65,149,140)
at=lambda y,u: L(y)*(1-u)+R(y)*u
def trace(y0,y1,u,count=42):
    ys=np.linspace(y0,y1,count)
    return list(zip(at(ys,u),ys))
for side in [0,1]:
    border=5.1 if side==0 else 110.9
    for i in range(125):
        y=92+i*.45
        x=at(y,side)
        gap=abs(x-border)-.8
        if gap<.5: continue
        sign=1 if side==0 else -1
        start=border+sign*U(0,.1)*gap
        end=border+sign*gap*U(.22,1)
        p.lineshape('b160_'+p.r.choice(['iris','dust','clay','clay','dust']),[(start,y),(start*.47+end*.53,y+U(-.23,.23)),(end,y)],[U(.17,.61),U(.21,.8),.05])
    for i in range(110):
        y=U(94,147.2)
        x=at(y,side)
        if abs(x-border)<5:continue
        s=U(border,x)
        if s<5.7 or s>109: continue
        fade([s,y,min(s+U(.1,2.4),110),y-U(.01,.56)],U(.18,.59))
    for j in range(12):
        y=U(95,139)
        x=at(y,side)
        if abs(x-border)<9: continue
        spray(U(border,x),y,3.8,1,7)
# Left descending line of utility poles and their sagging wires.
poles=[(10.2,68,132,5.7),(19.2,77.7,111,3.3),(23.9,82.6,101.2,1.9),(24.85,85.6,96.8,1.3)]
for j,(x,y,e,w) in enumerate(poles):
    hull([x-w*.1,y,x+w*.07,y,x+w*.14,e,x-w*.20,e],'bruise',diam=29)
    for k in (1,1.77):
        P('p'+str(round(w*13))+'_bruise',[x-.82*w,y+w*k,x+.83*w,y+w*k])
        for h in [-.67,.66]:
            s=x+h*w
            P('p'+str(round(w*10))+'_bruise',[s,y+w*k,s,y+w*(k-.22)])
            p.dot('p'+str(round(w*19))+'_bruise',s,y+w*(k-.22))
            if j<len(poles)-1:
                b,z,_,ww=poles[j+1]
                end=b+h*ww
                beta=z+ww*(k-.22)
                P('p'+str(round(w*2.7+6))+'_bruise',f'M{n(s)} {n(y+w*(k-.22))} Q{n((s+end)*.5)} {n(beta+2*w)} {n(end)} {n(beta)}')
    fade([x+w*.15,e-.14,x+w*2.71,e+.27],w*.17)
for j in range(3):
    P('p21_bruise',f'M5.2 {n(58+j*4.4)} Q6.5 68 {n(6.4+j*3.8)} {n(72.5+j*2)}')
P('p18_bruise','M5 92H24.6')
P('p18_bruise','M56.5 92H111')
# A few distant travellers in the heat.
for x,y in [(86,76),(91,74),(98,71),(96,66),(84,80)]:
    fade(f'M{x} {y} q1.45 -.5 2 .65 q.42 -1.32 2.24 -1.35',.66)

p.note('The floating mouth. Crowns are shaped individually and reserved on the warm sheet.')
top='M7 47 C11 32 30 10 43 10.1 Q51 10.2 58 14 Q67 9 74 10.5 C87 11 105 32 109 47 Q78 18 58 26 Q35 17 7 47 Z'
sheen='M17 33 Q30 12 46 12.5 Q30 14.5 17 33 Z'
sheen2='M66 14 Q79 8 93 26 Q82 16 75 15.8 Z'
hull(top,'cherry',[sheen,sheen2],angle=88)
P('p57_bruise',top)
for side in [0,1]:
    for j in range(55):
        u=(j+U(-.12,.12))/55
        t=np.array([7,47])*(1-u)**2+2*u*(1-u)*np.array([35,17])+u*u*np.array([58,26])
        dx=U(.3,1.8)
        f=U(.3,.91)*min(1.0,4*u)
        pts=[tuple(t),tuple(t+np.array([dx,-3.3])*f),tuple(t+np.array([dx*1.6,-7.2])*f)]
        if side:pts=reflect(pts)
        fade(pts,U(.27,.64),'b160_mud')
leftlip='M7 47 Q10 67 32 78.9 Q36.6 72 36.2 65 Q19 62 7 47 Z'
rightlip='M109 47 Q105 69 70.7 80.4 L79.9 65.3 Q97 62 109 47 Z'
for lip in [leftlip,rightlip]:
    hull(lip,'cherry',angle=65)
    P('p62_bruise',lip)
    p.hatch('p25_bruise',lip,.72,54,.05)
cavity='M7 47 Q35 17 58 26 Q78 18 109 47 Q97 62 79.9 65.3 C77 50 66 44 58 50 C46 44 39 53 36.2 65 Q19 62 7 47 Z'
teeth=[
'M11 45.3 Q14 41 18.5 38 Q20 39.9 21.3 44.4 Q19.3 48 16.8 49.4 Z',
'M19.4 37.2 Q24 32.9 28.1 31.7 L30.9 40.2 Q28.6 45.4 25.5 45.7 Q21.9 43 19.4 37.2 Z',
'M29.1 31.3 Q34.3 27.1 41.3 27.1 Q42.1 34.1 43.1 38.1 Q41.7 40.7 34.4 41.3 Q30 39 29.1 31.3 Z',
'M42 27 Q49 25 57.4 27 Q58 35 57 39.3 Q50.1 40.9 44.3 39 Q42.1 32 42 27 Z',
'M16 53 Q19 49.2 23 48.9 L27.2 60.2 Q19 57.1 16 53 Z',
'M24.4 49.6 Q28 47.4 32.5 49 L35.7 63.5 Q27 62 24.4 49.6 Z']
teeth+=list(map(mirror,teeth))
hull(cavity,'bruise',teeth,58,-4)
for j,shape in enumerate(teeth):
    P('p39_bruise',shape)
    pts=outline(shape) if isinstance(shape,str) else shape
    lo,hi=np.min(pts,axis=0),np.max(pts,axis=0)
    # Violet scratches crowd the edge toward the corners of the smile.
    p.hatch('p13_clay',pts,.79,69 if j<6 else 111,.045)
    x=lo[0]+1.3 if j<6 else hi[0]-1.3
    y=lo[1]+1.7
    for k in range(5):
        d=k*.44*(1 if j<6 else -1)
        fade([x+d,y,x+d*1.3+(1 if j<6 else -1),y+U(1.2,4.2)],U(.12,.36),'b160_iris')
for x,y,a,b,count in [(21,42,4,6,40),(31,31,7,5,56),(94,40,4,5,30),(82,31,8,5,45)]: spray(x,y,a,b,count,'clay')
p.note('The tongue unrolls into asphalt. Reserve the broken line and the car windows.')
def lane(y0,y1,a,b):
    return trace(y0,y1,.5-a)+trace(y1,y0,.5+b)
marks=[lane(y,y+w,.018+.003*k,.018+.003*k) for k,(y,w) in enumerate([(65.7,1),(69.3,1.3),(74,1.6),(79,2),(84,2.7),(90,3.5),(97,4.8),(106.5,6.1),(124.3,5.1),(137,11)])]
tip=outline('M36 65 C39 53 46 44 58 50 C66 44 77 50 80 65')
road=trace(149,65,0,115)+[tuple(t) for t in tip]+trace(65,149,1,125)
window='M66.8 115.1 Q68.8 114.2 76.4 115.1 L78.1 118.2 L64.6 118 Z'
lights=[[63.2,120,67.1,120.4,67.6,121.5,63.4,121.1],[76,120.4,80.3,120.2,80.1,121.3,76.4,121.6]]
hull(road,'coral',marks+[window]+lights,51,0)
P('p63_bruise',road)
P('p72_bruise',[5.4,149,105,149])
for shape in marks:P('p33_coral',shape+shape[:1])
for side in [0,1]:
    for j in range(11):
        u=(j+U(.1,1))/103
        if side:u=1-u
        pts=trace(65+U(.3,3.5),148.7,u,86)
        p.lineshape('b160_'+p.r.choice(['cherry','mud','bruise']),pts,(.22+U(.05,.4))*np.minimum(1,np.linspace(.095,17,len(pts))))
    P('p47_bruise',trace(78,148.7,.146 if not side else .854,96))
for j in range(36):
    x=U(40,76)
    t=(x-58)/18
    start=50.4+5.9*t*t+U(-1,2.3)
    fade([x,start,x-t*.7,start+1.6,x-t*1.2,start+U(2,6)],U(.24,.56),'b160_mud')
for x,y,a,b,count in [(55,56,11,6,230),(69,55,7,6,117),(42,61,4,6,61),(77,64,3,7,50)]:spray(x,y,a,b,count,'mud')
P('p27_bruise','M58 50 Q55 53 57.9 59')
fade('M57.6 57 Q59.2 60 58 64.7',.77,'b160_mud')
p.note('A small late-model saloon just past the bend.')
car='M62 122.8 L61.4 118.2 L63.7 118.8 L66 114.1 Q70 113.1 77.3 114.4 L79.1 118.8 L81.6 118.1 L81.1 122.9 Q72.2 124 62 122.8 Z'
hull(car,'bruise',[window]+lights+[[62.75,122,80.8,122.25,80.6,122.85,63,122.65]],24,-1)
hull([62.7,122.4,65,122.4,65,124,62.8,124],'bruise',diam=24)
hull([78,122.5,80.4,122.4,80.3,124.4,78,124.5],'bruise',diam=24)
for pts in lights:P('p23_cherry',pts)
P('p21_bruise','M67 115 Q66.8 117.6 67.5 118.2')
p.oval('p121_bruise',75.4,117.7,.8,.67)
fade('M59 124.3 Q71 123.6 85 125.1',1.18)
fade('M62 125.3 L78.4 125.9',.43)
for j in range(17):
    x=U(62,83)
    fade([x,126,x+U(-4,1),127+U(0,4)],U(.2,.48),'b160_mud')
p.save('the_shortcut')
