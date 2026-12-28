"""In the Lee of Nothing | Finch."""
from studio import Desk,spline
import numpy as np
from math import sin,cos,pi
P=Desk('In the Lee of Nothing',(202,96),600,4964,'#fff8e4',speed=156)
P.ink('trench',(1.31,.91,.46),3.3)
P.ink('ultramarine',(1.14,.508,.082))
P.ink('glaze',(.718,.247,.088),2.7,.155)
P.ink('salt',(.425,.122,.069),2.05,.036)
P.ink('signal',(.002,.58,1.03))
U=P.rnd
rng=P.r

def braid(A,B,count,palette,weight=1):
    a,b=spline(A,280),spline(B,280)
    for j in range(count):
        u=(j+U(-.18,.18))/(count-1)
        pts=(1-u)*a+u*b
        m=rng.choice(palette)
        t=np.linspace(0,1,len(pts))
        if j%5==4: m='trench'
        if j%8==0: m='glaze'
        peak=weight*U(.43,1.1)
        w=U(4.5,10)
        phase=U(-pi,pi)
        ripple=U(.56,1.25)
        C=np.cos(t*w*2*pi+phase)
        F=peak*(.79+.18*C+.12*np.sin(t*35+u*6*pi))
        # Little eddies in the sheets of current.
        k=pi*(5*u+U(-.1,.1)+t*5)
        pt=pts+.13*np.c_[C,np.sin(t*2*w*pi+phase)]*ripple+.26*np.c_[np.sin(k*1.52),np.cos(k*1.52)]
        pa=int(U(0,24))
        pb=int(U(247,280))
        cuts=[]
        for _ in range(rng.choice([0,1,1,1,2,2,3,4])):
            i=rng.randrange(30,232)
            cuts.append((i,i+rng.randrange(1,13)))
        cuts.sort()
        for i,h in cuts+[(pb,pb)]:
            if i-pa>4:
                force=F[pa:i].copy()
                ramp=min(9,len(force)//2)
                force[:ramp]*=np.linspace(.12,1,ramp)
                force[-ramp:]*=np.linspace(1,.08,ramp)
                P.lineshape('b160_'+m,pt[pa:i],force)
            pa=h
def breakers(a,b,count,amp,color):
    A=spline(a,count)
    B=spline(b,count)
    for j,(s,d) in enumerate(zip(A,B)):
        r=U(.085,.65)
        if sin(j*.3)<-.2: r*=.3
        c=rng.choice(color)
        scale=amp*U(.08,1.3)
        p=d-s
        v=p/max(.05,np.linalg.norm(p))
        y,x=v
        tangent=np.array([-x,y])
        if rng.random()<.54:
            P.lineshape('b160_'+c,[s,s+p*r*.52+tangent*scale*.43,s+p*r+tangent*scale*1.6],np.array([.14,U(.3,.9),.09]))
        for _ in range(rng.randrange(3,8)):
            z=s+p*U(.1,r*1.6)+tangent*U(-scale,scale)
            if 3.4<z[1]<91 and 4<z[0]<198:
                P.dot('p'+str(rng.choice([12,18,24,27,31,34,35,42,64,88]))+'_'+c,*z)

P.note('The deep flood passes under the curl.')
a=[6,70,42,58,74,28,101,12,127,7,153,16,165,36,161,58,135,74,103,75,82,62,81,44,93,30,113,26,130,33,133,44]
b=[6,89,51,80,86,42,102,28,120,23,141,29,149,43,142,56,126,61,104,61,91,55,91,46,99,38,116,35,126,39,129,44]
c=[8,90,47,83,79,72,93,75,115,78,147,72,171,51,189,39,197,36]
d=[8,91,48,90,83,88,102,89,137,88,158,83,181,70,191,59,197,52]
under=['trench','ultramarine','trench','glaze','trench']
braid(c,d,31,under,1.32)
P.note('The long overfall, turning in on itself.')
braid(a,b,37,['ultramarine','ultramarine','ultramarine','glaze','salt'],1.15)
P.note('Feathering of the back of the wave.')
breakers(a[:16],[6,59,41,49,71,20,98,6,129,2,158,8,173,35,168,61],127,4,['ultramarine','glaze','salt'])
breakers(c,[8,90,47,83,79,65,93,68,115,74,147,66,167,42,187,32,197,26],65,3,['trench','ultramarine','glaze'])
# Frayed lines cross the unprinted zones like the filaments inside a feather.
def hairlines(lo,hi,n):
    r=spline(lo,190)
    s=spline(hi,190)
    for k in range(n):
        u=(k+U(-.19,.19))/n
        t=np.linspace(0,1,190)
        pts=r*(1-u)+s*u+.15*np.c_[np.sin(38*t+5*u),np.cos(50*t+u*6)]
        for l,h in [(rng.randrange(0,32),rng.randrange(71,107)),(rng.randrange(110,135),rng.randrange(160,190))]:
            if k%4==0: continue
            P.lineshape('p'+str(rng.choice([9,11,15,19]))+'_'+rng.choice(['glaze','salt','ultramarine']),pts[l:h])
hairlines(a[:14],[7,53,37,48,66,23,99,10,128,5,157,12,175,27],7)
hairlines(c,[8,90,47,83,79,67,93,73,115,76,147,70,169,45,189,33,197,26],10)
hairlines([8,90,47,83,79,71,93,75],[7,90,51,80,74,59,80,47],16)
hairlines([8,90,43,86,80,82,121,84,175,68,198,49],[7,92,44,91,78,91,122,92,182,79,198,64],10)
hairlines([96,29,116,24,141,30,149,43,144,54,132,59],[94,31,115,27,137,35,140,43,138,52,129,53],7)
P.note('One sail in the lee.')
P.put('wait 15s')
P.hatch('p45_signal','M114 38.3 Q111 46 106 52.3 L114.6 51.5 Z',.37,92)
P.hatch('p45_signal','M115 39.1 Q122.4 44 123.3 52.7 Q118 51 115.3 51.3 Z',.37,88)
P.path('p38_signal','M114 38.3 Q111 46 106 52.3 L114.6 51.5 Z')
P.path('p38_signal','M115 39.1 Q122.4 44 123.3 52.7 Q118 51 115.3 51.3 Z')
P.path('p21_trench','M115.6 54 L114.5 37.7')
P.path('p29_signal','M114.5 37.8 q-1.6 -.8 -3.2 0')
P.hatch('p39_trench','M105.5 53 Q113 54.4 124.3 53 Q123.1 55.8 119.5 55.8 L110 55 Q107 54.6 105.5 53',.26,3)
P.path('p33_trench','M105.5 53 Q113 54.4 124.3 53 Q123.1 55.8 119.5 55.8 L110 55 Q107 54.6 105.5 53')
for j in range(25):
    x=U(100,127); y=U(56,60)
    P.lineshape('b160_'+rng.choice(['ultramarine','signal','glaze']),[(x,y),(x+1,y+.14),(x+U(2,5),y)], [.07,U(.14,.55),.08])
P.save('lee')
