"""Half a Second of Winter. A crane carried across a disc of winter sun.
The wall impression uses --quality final --entropy --dpi 600."""
from marsh import *
s=Score('Half a Second of Winter',208,120,300,3781,'fff4d9',
        {'night':(1.02,.91,.76),'flame':(.003,.71,1.08),'reed':(.62,.44,.28,1.2,.18,25),
         'ochre':(.015,.22,.93),'mist':(.41,.19,.13,.8,.084,29)},
         'watercolor-hot','grain=6 tooth=.4 tooth_height=.0055 specks=.45')
k='night';red='flame'; r=s.r
def p(d,w=.26,c=k):s.path(d,c,w)
def f(d,w=.43,c=k):s.fill(d,c,w,edge=.25)
def b(d,F=.39,c=k):s.path(d,c,'brush',[.04,F,.05])
def v(d,F=.45,c=k):s.path(d,c,'nib',[.08,F,.12],105)

# Reserve the wing, face and bent elbow on the right of the disc.
reserve=outline('M72 55 C88 46 98 32 111 33 C115 41 111 44 107 47 C109 49 110 50 112 51 C130 52 144 44 156 44 C161 39.5 166 37 172 40.5 L176 44 L174 48 C172 50 168 51 164 50 C138 53 130 63 119 61 C130 66 137 74 140 77 L145 90 L76 86 Z')
s.note('The red disc. Each course stops at the bird.')
cx,cy,R=125,44,37.4
def cut(y,a,z,mask):
    hits=sorted(u[0]+(w[0]-u[0])*(y-u[1])/(w[1]-u[1]) for u,w in zip(mask,mask[1:]+mask[0:1]) if min(u[1],w[1])<=y<max(u[1],w[1]))
    for l,h in zip([a]+hits[1::2],hits[::2]+[z]):
        if min(z,h)-max(a,l)>.1: yield max(a,l),min(z,h)
for i in range(175):
    y=cy-R+.21+i*.428
    dx=sqrt(max(0,(R-.12)**2-(cy-y)**2))
    if y>cy+R-4 and i%7==3:continue
    for a,z in cut(y,cx-dx,cx+dx,reserve):
        s.line(a,y,z,y,red,.56)
for j in range(9):
    y=r.uniform(18,39)
    x=cx+sqrt((R-.12)**2-(cy-y)**2)
    s.line(x-1,y,x+r.uniform(1,8),y,red,.13)

s.note('Reflected ripples, an almost horizontal wind')
for i in range(91):
    y=r.uniform(79.3,112.8)
    x=r.uniform(132+(y-79)*.53,202)
    l=r.uniform(2,34)*(.97-(y-79)/52)
    if i%4==0:l*=.45
    if i%7==0:l*=1.6
    x=min(203,x+l*.4)
    start=max(133+(y-79)*.12,x-l)
    b([(start,y),(x,y-r.uniform(-.18,.18))],r.uniform(.12,.43),r.choice(['mist','reed','mist',k]))
for i in range(33):
    y=r.uniform(59,76)
    x=r.uniform(4.5,49)
    if y>65 and x>34:continue
    b([(x,y),(x+r.uniform(.4,16),y-.03)],r.uniform(.1,.26),'mist')
# Distant birds. Their broken wings interrupt the ring of the sun.
for x,y,t in [(170,72,.72),(183,63,1.23),(177,67,.74),(192,62,.44),(154,74,.44),(166,69,.38)]:
    b([(x-4*t,y-1.6*t),(x-2.2*t,y-1.45*t),(x,y)],.44*t)
    b([(x,y),(x+1.6*t,y-2.6*t),(x+4*t,y-3*t)],.42*t)
s.command('wait 16s')
s.note('Toe joints and the two legs trailing in the wind')
for j,(y,dy) in enumerate([(77.4,-1.7),(81.4,.15)]):
    xb=19-2*j
    for i in range(3):
        q=y+(i-1)*1.6
        b([(xb,y),(xb-6,q),(xb-9-i,q+.5+i*.54)],.43)
        p([(xb-9-i,q+.5+i*.54),(xb-10-i,q+.24+i*.54)],.17)
    b([(xb+4,y-.6),(xb,y),(xb-3,y-1.5)],.34)
    s.path([(xb,y),(38,74+j*3),(51,71.3+j*2.9),(76,63+j*3.1)],k,'brush',[.34,.53,.44,.67,.67])
    s.path([(xb+.3,y+.32),(38,74.55+j*3),(51,71.85+j*2.9),(76,63.55+j*3.1)],k,.18)
    s.dot(51,71.3+j*2.9,1.65,k)
    s.dot(xb,y,1.4,k)
    for i in range(14):
        a,b0=mix((xb,y),(38,74+j*3),i/14)
        s.line(a,b0-.53,a+.25,b0+.5,k,.14)

s.note('The far wing. Primary feathers receive a pressure swell along the vane.')
def vane(root,tip,bend,weight,end=.075,color=k):
    x,y=root; u,vv=tip
    a=mix(root,tip,.30);d=mix(root,tip,.77)
    d1=(a[0]+bend[0],a[1]+bend[1])
    d2=(d[0]+bend[0]*.9,d[1]+bend[1]*.9)
    D=f'M{xy(root)} C{xy(d1)} {xy(d2)} {xy(tip)}'
    s.path(D,color,'wide',[.12,weight*.47,weight*.7,weight*.81,weight*.72,weight*.51,end])
    return (root,d1,d2,tip)
tops=[(14,32),(13,26.8),(14,21.7),(16.6,17.1),(20.3,13.4),(26.2,9.5),(33.7,7.3),(42,6.6),(50,6.2),(57.6,6.3),(65.7,6.7),(74.2,7.8),(82,9.3),(89.1,11.3),(95.7,14.4),(101,18.3),(106.1,22.4),(110.2,27),(113,31.9),(115,35.6)]
ribs=[]
for i,t in enumerate(tops):
    root=(62+i*2.46,49-i*.44+sin(.22*i)*1.65)
    a=i/19
    D=vane(root,t,(6.4-3*a,-4.2-5.3*a),.77+.065*sin(pi*a)+r.uniform(-.07,.045))
    ribs.append(D)
    side=(.92+.24*a,-1.65+1.66*a)
    l=tuple((u+side[0],v+side[1]) for u,v in D)
    b(curve(*l)[4:18],.27 if i%3 else .38)
    for j in range(1 if i<9 else 0):
        u,vv=cubic(*l,.58+j*.068)
        b([(u,vv),(u+2,vv+.4-1.6*a)],.19)
# Long, loosely interleaved pale coverts
for i in range(19):
    a=i/18
    D=ribs[i]
    end=cubic(*D,.38+.115*sin(a*pi)+r.random()*.054)
    u,vv=end
    root=(75+31*a,55-8*a)
    side=(2.7,-3.3+2*a)
    b(curve(root,(root[0]+3,root[1]-3),(u+7,vv+1),end),.36 if i%4 else .48)
    b(curve(end,(u+.5,vv-.3),(u+3,vv+.25),(u+4,vv+1.5)),.19)
    for j in range(6):
        t=(j+.6)/8
        X,Y=mix((root[0]+1,root[1]-1),end,t)
        b([(X,Y),(X+1.5-2*t,Y-2.4)],r.uniform(.1,.22),'reed')
# Silhouetted trailing edge, flow into tail and neck
for i in range(7):
    vane((89+i,53.8+i*1.6),(35+i*2.7,52+i*2.82),(6,-5+i*.39),.72-.016*i)
for i in range(7):
    x=50+i*3; y=59+i*1.65
    b([(79,59+i*.84),(x+12,y-2),(x,y)],.35)
# Negative body feathers bound the lower silhouette.
p('M42 67 Q50 69 67 68 C76 69 83 63 96 68',.36)
p('M104 42 Q110 50 112 51 C130 52 144 44 156 44 C161 39.5 166 37 172 40.5',.44)
for j in range(4):
    b(f'M{48+j*2} {68+j*.52} Q{80+j} {71+j*.27} {89+j} {64+j*.36}',.36)
for i in range(46):
    a=r.uniform(0,1)
    x=56+46*a; y=49.5+11.5*r.random()+(1-a)*3.2
    b([(x-2,y+r.uniform(-1,1.2)),(x,y+.4),(x+r.uniform(1.2,6),y-r.uniform(.1,2.1))],r.uniform(.11,.29),r.choice(['reed','mist',k]))
s.note('The black throat, crown and cutting bill')
f('M108 59 C124 58 145 47 159 46 C166 46 170 44.6 174.5 44.6 Q172.5 47.8 168.5 49.8 C145 50.2 134 61.6 118 62.4 Z',.46)
p('M113 53 C131 53 146 44 157 45 Q165 40 170 40',.26)
f('M160.7 42.6 C164 36.3 171 37.2 173.6 41 L169 40 Q164.1 39.5 160.7 42.6',.35,red)
f('M172.5 41.3 C176.5 42.4 192.4 40.8 203 41.7 Q187 42.7 173.6 44.2 Z',.32)
p('M171.8 46.4 Q189 43.4 201.4 42.3',.21)
for i in range(15):
    s.line(174+i*.81,45.38-.14*i,174.8+i*.81,46.2-.17*i,k,.15)
for i in range(11):
    x=127+i*2.3
    Y=57.6+cos((x-124)*.081)*5
    b([(x,Y-4.2),(x+3,Y-6),(x+9,Y-6.4)],.33)
# Deliberately show the paper around the eye by inking an aureole above the stripe.
s.dot(168.4,42.8,2.4,'ochre');s.circle(168.4,42.8,1.39,k,.22)
s.dot(168.65,42.7,1.19,k)
s.note('Near wing drops toward the viewer')
tips=[(35,81),(39,86),(44,91.6),(50.5,97.3),(58.6,103),(67.2,107.8),(76.5,110.8),(86,112.4),(94.6,113.1),(103,113.5),(110.5,112.8),(117.7,111.1),(124,108.7),(130,105.1),(135.5,100),(139,95),(141.3,89),(141.7,83.5),(140.8,78.5)]
near=[]
for i,tip in enumerate(tips):
    a=i/(len(tips)-1)
    root=(85+43*a,60.9+10*a-1.8*cos(pi*a))
    D=vane(root,tip,(8.1+1.7*a,4.6-.32*i),.72+.14*sin(pi*a)+r.uniform(-.05,.05))
    near.append(D)
    l=tuple((u-1.95,vv-1.48) for u,vv in D)
    b(curve(*l)[6:18],.38)
    for j in range(i%4):
        u,vv=cubic(*l,.66+j*.063)
        b([(u,vv),(u-2.1,vv+2.31)],.23)
for i,D in enumerate(near):
    a=i/(len(tips)-1)
    end=cubic(*D,.29+.154*sin(a*pi)+.04*r.random())
    u,vv=end
    base=(78+34*a,57+6*a)
    b(curve(base,(base[0]+8,base[1]+2),(u+2,vv-4),end),.38)
    b(curve(end,(u-.5,vv+1),(u-2,vv-1.6),(u-4,vv-4)),.26)
    for j in range(5):
        h=(j+.2)/6
        X,Y=cubic(base,(base[0]+8,base[1]+2),(u+2,vv-4),end,h)
        b([(X,Y),(X-2.8,Y+1.8)],r.uniform(.1,.2),'reed')
b('M100 54 C110 56 131 67 140 77',.6)
for i in range(12):
    b(f'M{104+i*2.13} {55+i*1.25} q2.9 1.05 5.2 4.7',.27)
for i in range(34):
    a=r.uniform(0,1)
    x=77+31*a; y=57+10*r.random()+1.8*a
    b([(x-1.4,y-.3),(x+1,y+.2),(x+r.uniform(1.1,6),y+r.uniform(1.2,3.8))],r.uniform(.1,.25),r.choice(['reed','mist',k]))
s.note('The pearl edge of the secondaries and a last narrow striation')
for i,D in enumerate(near[:14]):
    if i<2: continue
    E=near[i+1]
    v([mix(cubic(*D,t/20),cubic(*E,t/20),.5) for t in range(7,18)],.22,'reed')
for i,D in enumerate(ribs[:15]):
    E=ribs[i+1]
    v([mix(cubic(*D,t/20),cubic(*E,t/20),.5) for t in range(8,18)],.25,'reed')
v('M168 41 C170 41 172 42 173 45',.43)
v('M158 46 Q160 44 164 43',.49)
v('M156 48 Q161 46 165 44',.38)
s.save('crossing')
