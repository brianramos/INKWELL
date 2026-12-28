"""Night Fishing | Finch. The tale of the borrowed light."""
from studio import Desk,n
from math import *
p=Desk('Night Fishing',(110,165),375,5357,tone='#fff3d8',paper='bristol-vellum',speed=120)
p.ink('pitch',(1,.97,.85),3.12,.29)
p.ink('ember',(.002,.56,.82),3,.275)
p.ink('mist',(.42,.36,.33),2.3,.022)
p.ink('smoke',(.52,.46,.39),2.2,.009)
U=p.rnd
K='p32_pitch'
H='p14_pitch'
R='p24_ember'
B='b160_pitch'
line=p.path

def mass(poly,c='pitch',ang=0,holes=(),d=54):
    p.hatch('p'+str(d)+'_'+c,poly,d*.008,ang,.012,exclusions=holes,swipe=True)
    line('p'+str(max(14,int(d*.79)))+'_'+c,poly)
    if not isinstance(poly,str):
        line('p'+str(max(14,int(d*.79)))+'_'+c,[poly[-2],poly[-1],poly[0],poly[1]])
def disc(x,y,r,c='ember',holes=()):
    path=f'M{n(x-r)} {n(y)} a{r} {r} 0 1 1 {n(2*r)} 0 a{r} {r} 0 1 1 {n(-2*r)} 0'
    mass(path,c,3,holes,44)
    p.oval('p24_'+c,x,y,r)
def swash(d,w=1,key=B):
    line(key,d,f'taper(.13,.41,{w},.055)')
def box(x,y,a,b,w='p55_pitch'):
    line(w,[x,y,a,y,a,b,x,b,x,y])
def speck(x,y,a,b,count,c='pitch',center=False):
    for _ in range(count):
        u=U(0,2*pi)
        q=U(0,1)**(1.7 if center else .62)
        d=p.r.choice([10,14,18,24,29,39,42,61])
        p.dot('p'+str(d)+'_'+c,x+q*a*cos(u),y+q*b*sin(u))
def water(x,y,a,b,count,c='pitch',drift=0):
    for _ in range(count):
        s,t=U(x,a),U(y,b)
        w=U(1,10)
        s=max(x,min(a-w,s))
        p.lineshape('b160_'+c,[(s,t),(s+w*.45,t+U(-.23,.23)),(s+w,t+drift+U(-.18,.18))],[.11,U(.18,.7),.01])
def ring(x,y,r):
    disc(x,y,r,'pitch')
    p.oval('p46_ember',x,y,r+.76)
    p.oval('p24_pitch',x,y,r+1.4)
def cres(x,y,r):
    return f'M{n(x-r)} {n(y)} a{r} {r} 0 1 1 {n(2*r)} 0 a{r} {r} 0 1 1 {n(-2*r)} 0'
def eye(x,y,r):
    disc(x,y,r,'ember')
    disc(x+.08*r,y+.06*r,r*.62,'pitch',[cres(x-.2*r,y-.25*r,r*.34)])
    p.oval('p21_pitch',x,y,r*1.35)
# Alphabet cut for the two captions. A frame three units high.
glyphs={
'A':'M0 3L.85 0 1.7 3 M.35 1.86H1.34',
'B':'M0 3V0Q1.5 -.15 1.5 .72 Q1.5 1.52 0 1.44 Q1.82 1.28 1.67 2.24 Q1.6 3.1 0 3',
'C':'M1.65 .4 Q1.42 -.08 .84 0 Q0 .05 0 1.5 T.85 3 Q1.47 3 1.67 2.57',
'D':'M0 0V3 Q1.72 3 1.72 1.5 T0 0',
'E':'M1.56 0 H0V3H1.56 M0 1.4H1.27',
'G':'M1.66 .32 Q1.5 0 .92 0 Q0 0 0 1.5T.93 3Q1.46 2.99 1.71 2.74V1.6H1.09',
'H':'M0 0V3 M1.66 0V3 M0 1.44 H1.66',
'I':'M.68 0V3 M.1 0H1.3 M.1 3H1.3',
'K':'M0 0V3 M1.71 0 L0 1.65 M.61 1.12L1.7 3',
'L':'M0 0V3H1.57',
'N':'M0 3V0L1.65 3V0',
'O':'M.85 0 Q0 -.04 0 1.5T.85 3T1.7 1.5T.85 0',
'R':'M0 3 V0 Q1.65 -.2 1.65 .79 T0 1.57 M.77 1.51 L1.76 3',
'T':'M0 0H1.75 M.86 0V3',
'U':'M0 0V2 Q0 3 .87 3T1.7 2V0',
'V':'M0 0L.88 3 1.7 0',
'W':'M0 0L.37 3 1.03 1.5 1.57 3 2 0',
'.':'M.4 2.76L.4 3'}
def caption(txt,x,y,w,h):
    adv=lambda c:1.04 if c==' ' else 1.82 if c=='I' else 1.18 if c=='.' else 2.6 if c=='W' else 2.36
    scale=w/sum(map(adv,txt))
    for c in txt:
        if c!=' ':
            p.put(f'group transform="translate({n(x)},{n(y+U(-.065,.065))}) rotate({n(U(-1.3,1.3))}) skewX(-5) scale({n(scale)},{n(h/3)})" {{')
            for d in glyphs[c].split(' M'): line('p29_pitch',d if d.startswith('M') else 'M'+d)
            p.put('}')
        x+=adv(c)*scale

p.note('I. The unlit house and the slipping sun.')
# Sunset drawn through the mist.
mass('M71 33 A13 13 0 0 1 97 33 Z','ember')
water(73,33,96,47,63,'ember')
water(36,33.6,58,47,35)
water(64,34,73,47,17)
water(95,34,104,47,14)
for i in range(7):
    y=33.1+U(0,2)
    swash([U(25,34),y,52,y-.26,U(55,60),y],U(.3,.83))
for a,b in [(24,51),(52,70),(70,104)]: line(K,[a,33,b,33])
p.hatch('p12_mist',[5.4,14.4,48,14.4,48,6.6,104.7,6.6,104.7,20.2,5.4,24],.79,-2,.2)
# Light clouds, drawn with a soft goat and a clean, translucent binder.
for j,(x,y,x2) in enumerate([(53,12,100),(9,20,99),(102,24.2,40),(9,28,63)]):
    p.lineshape('wash_smoke',[(x,y),(x*.51+x2*.49,y+1),(x2,y+.2)],[.035,.3,.01])
p.put('wait 15s')
for x,y,l in [(70,11,26),(47,17,36),(74,24,15),(35,28,13),(65,19,31),(7,19,11),(90,27,15)]:
    swash([x,y,x+l*.56,y-.24,x+l,y-.49],.56,'b160_mist')
# Lighthouse.
mass([5.4,39,10,37,11,34.4,16,34.2,18.3,31.7,25,32,28,35,32,35.6,35,39.6,41,40,47,44,55,47.6,5.4,47.6])
for j in range(20):
    x=U(7,38)
    swash([x,35+abs(x-21)*.26,x+3,39.9,x+U(3,8),43],.66)
mass([17,32.4,18,23.1,22.4,23.1,23.7,32.4])
mass([15.7,24,15.7,23.3,24.8,23.3,24.8,24,22.6,25.8,17.6,25.8])
box(18,19.5,22.4,23.3,K)
line(K,'M20.2 19.5V23.2')
mass([16,19.5,20,16.9,24.4,19.5])
line(K,'M20.2 17.5V15.8')
p.dot('p71_pitch',20.2,15.8)
box(16,21.5,24.6,23.6,'p16_pitch')
for x in [17,19,21.4,23.5]:line(H,[x,21.5,x,23.6])
# Watcher.
mass('M43 40 Q46 35 50 32 Q53 29 55 31 Q54 28 56 26 Q60.5 21 59 20 Q57 19 56.9 18.5 C59 15 62 16 63 17 L71 20.4 L62.2 18.9 C61 22 62 23 58.2 27.1 C56 30 60 32.7 57 35.4 Q54 38.3 48 38 L42 41 L45 37 Z',holes=[cres(61.2,17.55,.65),'M48 35.7 Q49.4 30.9 54 31.7 Q50 32.8 48 35.7 Z','M46 37 Q49 32.6 53.8 33 Q50 34.2 46 37 Z'])
p.dot('p39_pitch',61.32,17.6)
for i in range(6): swash([59,16.85,56,17.13+i*.18,51+i*.78,16.93+i*.5],U(.33,.69))
for x,y in [(51,36),(54,35)]:
    line('p54_pitch',[x,y,x+1.4,39.7,x+.67,44])
    line(K,[x+.63,43.8,x+4.4,44.1])
mass([43,47.5,49,44,56,43.3,59,45.3,62,45,68,47.8])
for x,y in [(33,21),(37,19),(45,16),(40,23)]:
    swash(f'M{x} {y} q1.5 -.1 2 .87 q.56 -1.32 2.38 -1.14',.59)
box(5.2,6,47.8,14.1,'p44_pitch')
caption('OUR LIGHT WENT OUT.',8.1,8.52,37.7,3.05)
box(5,6,105,48)

p.note('II. The strike.')
# Broken second sun.
for i in range(26):
    y=84+i*.58
    a=sqrt(max(0,13**2-(y-95.6)**2))
    p.lineshape('p'+str(p.r.choice([25,36,45,56,65,68]))+'_ember',[(36-a+U(-1.4,1.4),y),(36+a+U(-1.4,1.4),y+U(-.4,.4))])
for j in range(20):
    x=U(25,46)
    y=U(83,98)
    swash([x,y,min(52,x+U(2,9)),y+U(-.21,.21)],.74,'b160_ember')
water(5.6,85,25,99,44)
for j in range(21):
    x=U(22,51)
    line('p19_mist',[x,52.4,min(52.4,x+U(3,9)),U(59,76)])
mass('M5.35 52.3 L11 52.3 C16 54 19 54 22.7 59.4 Q25.6 62 25.8 67 L44.6 94 L22.4 70.7 Q19 71.8 15 69 Q9 64 5.35 68 Z',ang=55,holes=[cres(19.2,63,3.43)])
eye(19.2,63,2.13)
swash('M5.6 68 Q12 62 16 70',1.08)
swash('M5.4 69 Q9 64 16 71',.63)
swash('M5.4 70.5 Q9.2 66 13.6 69.8',.39)
line(K,'M23 70 L42.9 94.8 L19 70.5')
for j in range(10):
    a=U(7,16)
    swash([a,68.3+U(-1,.35),a+2.3,69.3,a+U(3,8),U(71,75)],U(.18,.51))
for j in range(31):
    t=U(0,2*pi)
    x=42+11*cos(t)
    y=94+10*sin(t)
    if 27<x<52 and 75<y<94:
        p.lineshape('b160_ember',[(42+5*cos(t),94+4*sin(t)),(x,y),(min(52,x+5*cos(t)),y+7*sin(t))],[.12,U(.14,.66),.01])
speck(43,83,8,7,48,'ember')
speck(34,93,15,5,45,'pitch')
box(5,52,53,100)

p.note('III. The lift.')
# Tilted currents of rain emerge from behind the crown.
p.hatch('p16_mist',[57.6,52.6,104.7,52.6,104.7,95,88,92,77,69,57.6,65],.91,111,.16)
disc(70.7,79,9.65)
mass('M104.6 55.8 Q98 55 94 56.7 Q87 57.4 85.3 63.5 L65.4 69.8 Q79 69 88.4 69.5 Q91 72.7 97.4 72 Q101 72 104.6 77.8 Z',ang=-11,holes=[cres(91.4,64.4,3.8)])
eye(91.4,64.4,2.35)
mass('M89.5 69.4 L87.3 71.4 Q83.1 78.9 72.5 89.2 Q84 81.8 91.9 69.2 Z',ang=-39,d=34)
for j in range(7):
    q=U(0,2.5)
    swash([92-j*.26,70.7,97,72.7+q,104.45,79+j*1.3],U(.42,1.11))
for j in range(5): swash([90.6,57.7,97,56-j*.23,104.2,54.1-j*.3],U(.38,.86))
for i in [0,1,2]: line(H,[82+i*1.1,72+i*.5,90.4,68.6])
for x,y,r in [(67,91,.83),(71,94,1.4),(73.5,90,.52),(64,95,.65),(75,96,.44),(78,89,.63),(82,84,.28)]:
    mass(f'M{x} {n(y-2.66*r)} Q{n(x-r*.85)} {y} {n(x-r*.85)} {n(y+r*.15)} a{n(r*.85)} {n(r*.85)} 0 1 0 {n(1.7*r)} 0 Z','ember',d=24)
speck(84,88,5,7,35,'ember')
water(86,95,104,99.5,16)
water(57.6,97,82,99.1,11,'ember')
box(57,52,105,100)

p.note('IV. The loan.')
# The lamp's conical beam widens beyond the page.
for i in range(42):
    u=i/41
    p.lineshape('b160_ember',[(5.6,106+35.5*u),(20.5,115.6+20*u),(39.2,123.6+4*u)],[U(.32,.92),U(.33,.89),U(.12,.42)])
for j in range(14):
    y=106+U(0,8)
    swash([U(55,67),y,78,y-.85,102,y+.2],U(.15,.55),'b160_mist')
line(K,[5.3,146,104.7,146])
water(5.5,147.2,35,158.4,77)
water(45,146.5,104,151,35)
# Tiny ship gets a course back.
mass([8,144,20,144,19,146,11,146],d=35)
box(12,142,17,144,K)
line(K,'M14.4 142V137.44L17 138.9H14.6')
line(H,'M9 144 L14.4 138 L20 144')
# Tower in close-up.
mass([29,158.6,32.2,137,47.7,137,51.4,158.6],holes=[[36,143,39.3,143,39.3,149.5,36,149.5]])
mass([26,134.5,54.3,134.5,54,136.2,47.2,140,32.6,140,26,136.2])
mass('M27 117 Q33 115.9 35.6 113 C38 108.7 42 108.7 44.6 113 Q48 116 53.1 117 L53.1 119 L27 119 Z')
line('p66_pitch','M40.1 110.6V105.8')
p.dot('p120_pitch',40.1,106.7)
for x in [30,49.8]:line('p81_pitch',[x,118,x,134.8])
disc(40,126.6,6.55)
for x in [31.8,47.8]: line('p25_pitch',[x,118,x,134.8])
line('p52_pitch','M26 134.5 V130.4 H54.2 V134.6')
for x in [28,33,35,37,39,41,43,45,47,52]:line('p27_pitch',[x,130.4,x,134.7])
# Gull-black head with a burnished eye. Wings outstretched for the landing.
head='M45.3 127 L64.4 122.2 Q66 117.3 73 120 Q76 121.6 76.6 125.8 Q78 130 82.4 130.3 L83 135.7 C76.7 136.5 74.4 132 72.2 128 Q71.1 125.6 68.2 125.7 L65 125.7 Z'
mass(head,ang=12,holes=[cres(68.1,122.4,1.26)])
p.dot('p85_ember',68.1,122.4)
line(H,'M46 127.6 L63.7 126.7 L65 125.7')
for j in range(4): swash([68,119.7,74,119.7-j*.3,81.4,118.3+j*.42],U(.23,.72))
mass('M79 131 C83 123 82 115 86.8 110.4 L92.1 106.3 Q90.2 109.9 89 114 Q94.6 108 100 105.5 Q95 111 92 116 Q100 110 104.4 109 Q99.2 113 95.1 119 Q101 116 104.4 115.3 L96.3 123.6 L104.4 120.5 Q99 126.5 95.2 129 L104.5 126.7 L96 133.6 L104.45 138.6 L96.6 137 Q88 139.6 81.4 135.4 Z',ang=-38,holes=[
'M83 131 Q89 125 95 126.2 Q90 127.2 83 131Z',
'M84 128 Q88 121.5 95 120 Q89 123.4 84 128Z',
'M84 126 Q84.5 121.5 90 117 Q87.5 121.7 84 126Z',
'M86 131.5 Q89 128.5 96 129 Q92 130.3 86 131.5Z',
'M89 133 Q91 131 96 132 Q93 133 89 133Z'])
for j in range(8):
    x=81+j*1.5
    swash([x,132.5,x-3,136,x-6,138+U(-1,2.1)],U(.28,.65))
for j in range(2):
    x=83+j*4.4
    line('p48_pitch',[x,135,x-7,142+j*.5,x-15,143.5+j*1.5])
    for k in range(3): line(K,[x-15,143.5+j*1.5,x-18,143+j*1.5+k*.65])
box(56,151.2,105,159,'p44_pitch')
caption('WE GAVE IT BACK AT DAWN.',58.55,153.6,44.36,2.89)
box(5,104,105,159)
p.save('night_fishing')
