"""Bycatch. All lettering, bubbles, gestures and marks written as pen strokes."""
from marsh import *
s=Score('Bycatch',110,165,350,5061,'fff4de',
  {'pitch':(1.05,.82,.59,3.55,.52,48),'blue':(1.03,.65,.29,2.4,.36,42),
   'foam':(.76,.27,.11,.73,.11,29),'tangerine':(.001,.69,.97),'honey':(.002,.126,1.05)},
   'bristol-vellum','specks=.43')
k='pitch'; blue='blue'; foam='foam'; red='tangerine'; amber='honey'; r=s.r
def p(d,w=.24,c=k):s.path(d,c,w)
def b(d,F=.39,c=k):s.path(d,c,'brush',[.04,F,.05])
def f(d,c=k,w=.32,holes=()):s.fill(d,c,w,holes=holes,edge=.23)
def nib(d,F=.53,c=k):
    s.path(d,c,'nib',[.1,F,.055],110)
def frame(x,y,u,v):p([(x,y),(u,y),(u,v),(x,v),(x,y)],.64)

# Single-stroke alphabet, written on a six by ten grid.
glyphs={
'A':'0 10 2.8 0 6 10/1.1 6.7 5.2 6.5','C':'6 1 Q0 -2 0 5 Q0 12 6 9',
'E':'6 0 0 0 .1 10 6 10/.2 4.7 4.6 4.7','G':'6 1 Q0 -2 0 5 Q0 12 6 9 L6 5.3 3.6 5.3',
'H':'0 0 .2 10/6 0 6 10/0 4.6 6 4.6','I':'1 0 5 0/3 0 3 10/1 10 5 10',
'L':'0 0 0 10 6 10','M':'0 10 0 0 3 6 6 0 6 10','N':'0 10 0 0 6 10 6 0',
'O':'2.8 0 Q0 0 0 5 Q0 10 3 10 Q6 10 6 5 Q6 0 2.8 0','P':'0 10 0 0 Q6 -.6 6 2.6 Q6 5.7 0 5.7',
'S':'6 .8 Q1 -1 0 2 Q-.5 4 3.7 5 Q7.2 6.2 5.7 8.6 Q3.8 11 0 9.3',
'T':'0 0 6 0/3 0 3 10','!':'3 0 3 7/3 9.6 3 10','.':'2 9.4 2 10'}
def words(t,x,y,h,c=k,angle=0):
    a=cos(angle);d=sin(angle); w=h/10
    size=lambda g: 5 if g in ' .!' else 9.15
    off=-sum(map(size,t))/2+1.5
    for g in t:
        if g!=' ':
            jig=r.uniform(-.22,.22)
            for D in glyphs[g].split('/'):
                mapped=[]
                for u,v in outline(D):
                    u=(u+off-.06*v)*w;v=(v+jig-5)*w
                    mapped.append((x+u*a-v*d,y+v*a+u*d))
                p(mapped,.34 if h<3.6 else .49,c)
        off+=size(g)
def wave(x0,x1,y0,y1,N):
    for i in range(N):
        y=r.uniform(y0,y1);x=r.uniform(x0,x1)
        l=min(r.uniform(.5,11),x1-x)
        if l<.25:continue
        color=r.choice([k,blue,foam,foam,blue])
        b([(x,y),(x+l*.42,y+r.uniform(-.36,.1)),(x+l,y-r.uniform(-.3,.3))],r.uniform(.13,.41),color)
def boat(x,y,t):
    # The angler in a vermilion coat.
    def P(d):return [(x+u*t,y+v*t) for u,v in outline(d)]
    d=P('M-14 -4 Q-3 -1.5 13 -5 L8 -.3 Q1 1 -10 0 Z')
    f(d,k,.32)
    p(P('M-14 -5 Q-2 -2.6 13 -6'),.3)
    p(P('M-9 .7 Q-2 2 9 .2'),.25)
    for i in [-10,-8,-6,5,7,9]:
        p(P([(i,-4),(i+.5,-3)]),.18)
    f(P('M-4 -3 L-3.5 -8.5 Q-1 -10 1 -8 L4 -3 Z'),red)
    p(P('M-4 -3 L-3.5 -8.5 Q-1 -10 1 -8 L4 -3'),.28)
    p(P('M-1 -8 L1 -5 L5 -6'),.61)
    p(P('M-1 -7 L.4 -4 L5 -5.2'),.26)
    f(P('M-3.5 -10 Q-3.4 -12 0 -12 L1 -10 2.4 -9.5 1 -7 -.7 -6.5 -2 -8.3 Z'),k)
    f(P('M-4 -10.6 Q-5 -14 .4 -14 Q2 -13.6 1.4 -11 L-4 -10.6 Z'),red)
    p(P('M-4 -10.6 L1.6 -11'),.33)
    s.dot(x-2.9*t,y-13.72*t,1.05,red)
    s.dot(x+.32*t,y-10.23*t,.6,amber)
    p(P('M-11 -4 L-6 -7'),.3)
    p(P('M-7 -7 L-5 -7'),.42)
    for i in range(7):
        a,b1=P([(r.uniform(-11,5),r.uniform(1,2.9)),(r.uniform(6,10),r.uniform(1.6,3.1))])
        b([a,b1],r.uniform(.1,.32),blue)

s.note('I. The last drift')
# A field of dark strokes stops at the stars, moon and balloon.
moon=outline('M89.6 10.1 C81 8 76.2 18.4 82.4 22.8 Q88.6 27.1 93.3 20.5 C84 23.1 81.9 13.2 89.6 10.1 Z')
balloon=outline('M11 12 Q14 6 26 7 Q42 7 42 13 Q42 19 29 18.8 L30.7 22.7 L25.6 18.8 Q10 19 11 12')
stars=[]
for _ in range(95):
    x=r.uniform(6.6,103.3);y=r.uniform(6.3,25.9)
    if (x<44 and y<21) or (x<38 and y>20) or (44<x<73 and y>20) or (78<x<96 and 8<y):continue
    if any(hypot(x-X,y-Y)<1.9 for X,Y in stars): continue
    stars.append((x,y))
starholes=[arc(x,y,r.uniform(.36,.82),N=10) for x,y in stars]
# The silhouette of the fisher rises only as far as the base of this sky.
sky=outline('M5 5 L105 5 L105 28 Q88 30 74 28 C65 20 57 19 48 24 Q43 27 37 26 Q26 20 18 27 L5 30 Z')
s.fill(sky,blue,.56,[balloon,moon]+starholes)
p(moon,.24,amber)
s.fill(moon,amber,.31)
words('ONE LAST',26.6,11.1,2.74);words('CAST.',26.6,15.2,2.74)
p(balloon,.32)
s.command('wait 9s')
wave(5.5,104.7,30,42.6,130)
for i in range(19):
    l=r.uniform(1,8)
    b([(84-l,30+i*.62),(86+l,30+i*.62)],r.uniform(.18,.37),amber)
boat(30,38.6,.96)
s.path('M32 34 Q50 19.8 63 26',k,'brush',[.51,.19,.04])
p('M62.9 25.9 Q67 28 72.7 35.6',.22)
s.dot(72.5,35.6,1.6,red)
s.circle(72.5,35.8,2.9,k,.2,.77)
for i in range(7):
    a=r.uniform(5.3,98)
    if 16<a<61:continue
    b([(a,r.uniform(27.5,31)),(a+6,30)],r.uniform(.22,.44),blue)
frame(5,5,105,43)

s.note('II. A bite')
wave(5.4,36.5,71,83.5,72)
for a in [0,1.2,2.7]:
    s.circle(20,73+a*.9,6.6+2.7*a,blue,.27,1.5+.51*a)
p('M12.4 46 L18.7 61.2',.24)
s.circle(19.9,66.1,4.35,k,.41)
f('M15.6 66.2 Q15.4 61.9 19.7 61.7 Q23.1 61.5 24.3 64.9 Z',red,.26)
p('M19 61.7 L18.1 58.9',.48)
p('M21 70.7 L22.1 75',.37)
for i in range(12):
    a=i*pi/11; x=20+8*cos(a); y=72-3*sin(a)
    if 15<x<25:continue
    nib([(x,y),(x+3*cos(a),y-r.uniform(2,7))],r.uniform(.42,.98),blue)
    s.dot(x+3.1*cos(a),y-r.uniform(5,9),r.uniform(.34,.78),blue)
words('PLIP',25.3,53.35,4.25,blue,-.21)
frame(5,46,37,84)
s.note('III. The weight')
# A strong diagonal of knuckles, knitted cap and bowed fishing rod.
for i in range(43):
    y=r.uniform(47.6,82)
    b([(104.7-r.uniform(1,16),y+1.1),(104.7,y)],r.uniform(.11,.29),foam)
# Oilskin shoulder, knit cap, profile and beard.
coat='M40 84 L40 71 Q43 65 51 65 L61 69 70 84 Z'
f(coat,red,.41)
p(coat,.51)
for i in range(17):
    q=i/17
    b([(40.4+i*.52,76.4-i*.38),(42+i*.92,80+i*.09),(43+i*.97,83.9)],.31,k)
f('M46 63 L48 55 L60 55 Q60 57 61 59 L64 60 L63.7 62 61.1 62.4 62.2 65 59 69 L49 66 Z','honey',.28)
p('M60 56 L60.4 58.5 L64.6 60.2 64.2 61.6 61 62.5 61 64',.36)
f('M46 58 Q42 66 48 69 L54 71 53 73 58 72 56 74 62 73 61 75 Q68 73 66 67 Q63 62 60 62 L56 63 Q54 61 54 58 L51 58 L49 61 Q48 57 46 58 Z')
f('M44 58 C42 50 51 44 58 50 L61.4 54 Z',red)
p('M44 58 C42 50 51 44 58 50 L61.4 54',.39)
f('M43 58 L62 52.3 63 55.8 44 61.3 Z',red)
p('M43 58 L62 52.3 63 55.8 44 61.3 Z',.46)
for i in range(15):
    p([(44.3+i*1.17,58.4-i*.36),(45.25+i*1.17,60.9-i*.36)],.23)
for i in range(4):nib(f'M{45+i} {56-.4*i} q.35 -4.7 5.5 -6',.33)
s.dot(45.4,49.8,4.5,red)
s.circle(45.4,49.8,2.22,k,.31)
s.dot(58.8,59.55,1.22,k)
p('M56 59 Q57 56 60.7 57.8',.52)
p('M51 62 Q49 58 48.4 62 Q49.5 64 51.4 64',.32)
for i in range(9):b([(44+i*.35,62),(42+i*.66,64+i*.39),(42.3+i*.72,65+i*.42)],.28)
s.path('M62.5 83 C77 62 91 56 104.8 79',k,'brush',[.8,.65,.45,.28,.13])
p('M80 68 Q91 61.6 104.8 80.4',.24)
s.circle(76,75,3.7,k,.6);s.circle(76,75,2.4,k,.39)
p('M76 75 L81 77.5',.41);s.dot(81.2,77.5,1.12,k)
# Bent arm and hand in the foreground
f('M64 74 Q67 70 70.1 69 Q70.6 69 71 70 L74.8 71 Q77 72 72 76 L69.2 78 L66 77.7 Z',amber)
p('M64 74 Q67 70 70.1 69 Q70.6 69 71 70 L74.8 71 Q77 72 72 76 L69.2 78 L66 77.7 Z',.43)
for i in range(3):p(f'M{70-i} {70.4+i*1.5} q2.8 .4 3.4 2.1',.26)
f('M47 75 Q51 73 56 77 L64 72 L69 78.9 61.5 84 L49 84 Z',red)
p('M47 75 Q51 73 56 77 L64 72 L69 78.9 61.5 84',.54)
p('M62 73 L66.8 80',.48)
for i in range(8):nib(f'M{46+i*.38} {76+i*.6} l{6.5-i*.43} 2.9',.42)
for i in range(5):
    u,vv=69+i*1.35,67-sin(i/5*pi)*1.7
    b([(u,vv),(u-1+i*.7,vv-2-i%2)],.21)
for i in range(8):
    b([(58+i*.68,63.4+i*.52),(65+i*.37,65.6+i*.63),(67.5-.55*i,67+i*.9)],.18)
p('M64 74 Q66 71 68.5 71 Q70.6 71.4 69 73.3 L67.8 74.4',.27)
p('M65.6 76.6 Q70.8 73 71.8 76',.26)
p('M57 58.2 L60 58.6',.19)
p('M50 74 Q52 72.9 55.8 75.4',.33)
p('M45.4 74.7 Q49 71 53 73.6',.23)
for i in range(5):
    b([(54+i*.47,77+i*.18),(57.3+i*.63,78+i*.26)],.2)
words('NNGH!',82.1,55.6,5,k,-.21)
frame(40,46,105,84)
s.note('IV. A professional judgement')
# Pearl scallops made by leaving the tooth enamel completely dry.
fish=outline('M39 124 C40 110 56 98 68 98 Q70 94 74 91 L75 97 Q79 91 83 90 L82 97 Q88 92 94 91 L92 97 L100 95 L98 100 L105 98 L105 146 Q96 142 90 148 L85 146 Q79 151 71 148 L67 152 Q52 149 46 143 L39 136 Q42 133 50 135 Q48 132 45 131 C41 129 38 127 39 124 Z')
s.command('wait 15s')
wave(5.5,104.7,148.8,159.6,126)
# Sunburst marks that stop before the speech.
for i in range(27):
    x=6.4+1.24*i
    if x<33: continue
    y=r.uniform(87.8,91.1)
    nib([(x,y),(x*.59+27,109+r.uniform(-4,1))],r.uniform(.13,.41),foam)
for i in range(10):
    y=127+i*1.6
    nib([(5.2,y),(10+r.uniform(1,6),y+1)],.32,foam)
teeth=[]
for i in range(13):
    p1=(44,125.35); p2=(60,134); p3=(78,123.5)
    point=lambda t:mix(mix(p1,p2,t),mix(p2,p3,t),t)
    a=point(i/13);q=point((i+1)/13)
    teeth.append([a,(a[0]+1.5,a[1]+(1.59+3.46*sin(i*pi/13))),q])
for i in range(11):
    p1=(47,138);p2=(65,144);p3=(77,127)
    point=lambda t:mix(mix(p1,p2,t),mix(p2,p3,t),t)
    a=point(i/11);q=point((i+1)/11)
    teeth.append([a,(a[0]+.3,a[1]-(1.84+2.2*sin(i*pi/11))),q])
eye=arc(63,113.9,10.15,9.3)
gills=[]
for i in range(6):
    x=78+i*3.7
    gills.append(outline(f'M{x} 102 Q{x+17-i*.3} 117 {x+1} {141-i*.88} Q{x+13.5-i*.1} 117 {x} 102'))
stars=[]
for i in range(125):
    x=r.uniform(41,104);y=r.uniform(101,143)
    if 76<x<103 or (x<76 and y>122) or hypot(x-63,y-113)<11.6 or x<55 and y<112 or (x<45 and y<116):continue
    if any(hypot(x-u,y-v)<1.9 for u,v in stars): continue
    stars.append((x,y))
starholes=[arc(x,y,r.uniform(.36,1),N=12) for x,y in stars]
# Lift the pen around each tooth. The eye is ringed separately.
seams=[outline('M42 123 Q60 132.4 78 121.4 Q60 134 42 123'),
       outline('M48 139.8 Q67 146.4 78 126 Q68 148.2 48 139.8'),
       outline('M43 121 Q49 102 66 100 Q51 103 43 121'),
       outline('M50 143 Q66 149 77 137 Q66 151 50 143')]
s.fill(fish,k,.42,[eye]+teeth+gills+starholes+seams)
p(fish,.35)
for x in teeth:p(x,.22)
for x in gills:p(x,.17,blue)
s.fill(arc(62.65,114,8.52),amber,.41)
s.circle(62.65,114,8.55,k,.35)
s.fill(arc(60.4,115.5,5.7),red,.29)
s.circle(60.4,115.5,5.7,k,.41)
hole=arc(58,114.35,1.2)
s.fill(arc(60.24,115.7,4.4),k,.33,[hole,arc(60.2,113.2,.53)])
for i in range(25):
    a=pi*.95+i*.128
    p(arc(62.65,114,7.92,7.92,a,a+.045,4),.42,red)
# A hook set in the giant's lip.
s.path('M23.3 144 Q32 118 39.5 124.3',k,'brush',[.45,.13,.06])
p('M38 123.6 Q38 129 41.3 128.5',.41)
s.circle(39,124,.87,red,.41)
boat(20,151.1,.94)
# Mimic the checked float of panel II.
s.path('M59 102 C49 86 31 85.9 28.7 99.3',k,'brush',[.85,.54,.35,.27])
p('M59 102 C49 86 31 85.9 28.7 99.3',.21)
s.circle(28.7,103,4.04,k,.42)
f('M24.73 102.6 C24.8 98.2 32.6 97.4 32.6 103.5 Z',red)
p('M24.73 102.6 L32.6 103.5',.27)
for i in range(8):
    a=i*.555
    b([(28.7+5*cos(a),103+5*sin(a)),(28.7+7.7*cos(a),103+7.7*sin(a))],.23,amber)
# Wake and spray
for i in range(31):
    x=r.uniform(38,103); y=151.3+r.uniform(0,4)
    h=r.uniform(2.4,13.5);z=x-r.uniform(-1,9)
    s.path(f'M{n(x)} {n(y)} Q{n((x+z)/2)} {n(y-h)} {n(z)} {n(y-h)}',blue,'brush',[.58,.26,.03])
    s.dot(z-.4,y-h-r.uniform(.3,1.8),r.uniform(.35,1),blue)
for i in range(17):
    x=r.uniform(33,98); y=r.uniform(150,156)
    b([(x-2,y),(x+6,y+.31)],r.uniform(.13,.57),k)
bubble='M7 118 Q6 111 18 110 C28 109 33 113 31 119 Q30 124 23 125 L20 134 L19 125 Q7 124 7 118 Z'
p(bubble,.43)
words('TOO',19.1,114.85,3.35);words('SMALL.',19.1,120.24,3.26)
frame(5,87,105,160)
s.note('The second tide. The linework has cured before a pale wash crosses the skiff.')
s.head.extend(['ink wake = sumi { tint_r=.91 tint_g=.31 tint_b=.018 pigment_load=.026 binder_load=.024 optical_density=.62 od_per_um=.063 waterfast=.23 drying_rate=3.5 }',
               'tool fan = sable-6 { carry=.67 fringe=.78 diameter=3.95 split=.55 }'])
s.command('wait 120s')
for strokes in [
    ('M7.4 39 Q35 40 60 39.1','M12 41 Q47 39.3 77 41.3','M44 37 Q62 36 83 36.3','M93 38 Q98 38 102 37.4'),
    ('M7.5 76 Q21 74.4 35 76','M9 78 Q23 79 32 78.6','M8 81 Q19 80 34 81'),
    ('M7.8 154.1 Q36 152.2 70 153.5','M9 157 Q36 155.2 67 157','M57 155 C64 154 84 154 102.5 155.1','M46 157.4 Q80 156 99 157.7')]:
    s.command('dip fan wake depth=6mm dwell=.68s wipe=.15')
    for d in strokes:s.command(f'path "{d}" tool=fan ink=wake tilt=22 az=13 F=[0:.08 .24:.4 .76:.29 1:.016] speed=108')
s.save('bycatch')
