"""Warm. Execute beside rune.py."""
import rune as g
from rune import frame,turn,path,dot,L,line,seq,sweep,n,note,disc,circle
from math import sin,cos,pi,hypot,sqrt
g.begin('Warm',120,180,360,49573,tone='#fff5dc')
un=g.un
def roll(a,b):return g.R.randint(a,b)
letters={
'A':'06 20 46/14 34','B':'06 00 30 41 32 03 33 44 45 36 06','C':'41 30 10 01 05 16 36 45',
'D':'06 00 20 41 45 26 06','E':'40 00 06 46/03 33','F':'06 00 40/03 33',
'G':'41 30 10 01 05 16 36 45 43 23','H':'00 06/03 43/40 46','I':'10 30/20 26/16 36',
'K':'00 06/40 04/13 46','L':'00 06 46','M':'06 00 23 40 46','N':'06 00 46 40',
'O':'10 30 41 45 36 16 05 01 10','P':'06 00 30 41 42 33 03',
'R':'06 00 30 41 42 33 03/13 46','S':'41 30 10 01 02 34 44 45 36 16 05',
'T':'00 40/20 26','U':'00 05 16 36 45 40','V':'00 26 40','W':'00 06 23 46 40',
'Y':'00 23 40/23 26','?':'01 10 30 41 42 23 24/26 26','!':'20 24/26 26',
"'":'20 12',',':'26 17','.':'26 26'}
def lettering(text,x,y,height=3,w=.35,angle=0,c='coal',lean=.05):
    scale=height/6
    def advance(char):
        return 3.2 if char in "!.,' " else 6.25
    left=-sum(advance(i) for i in text)*.5
    T=frame(x,y,scale,angle)
    for char in text:
        if char!=' ':
            for a in letters[char].split('/'):
                q=left+(advance(char)-4)*.5
                pts=[T(q+int(pt[0])-lean*(int(pt[1])-3)+un(-.068,.068),int(pt[1])-3+un(-.091,.091)) for pt in a.split()]
                if a in ['26 26']:dot(*pts[0],w*1.25,c)
                else:
                    if w<=.51:
                        k='letter'+str(int(w*100))
                        if k not in g.tools:
                            g.tools.add(k)
                            g.defs.append(f'tool {k} = rapido-035 {{ tube_diameter={n(w)} flow_rate=.8 reservoir=90 }}')
                            g.marks.append(f'refill {k} coal')
                        g.marks.append(f'path "M{seq(pts)}" tool={k} ink=coal speed=70 tilt=4')
                    else:line(pts,w,c)
        left+=advance(char)
def box(x0,y0,x1,y1,w=.65):
    line([(x0,y0),(x1,y0),(x1,y1),(x0,y1),(x0,y0)],w)

def pine(x,y,h):
    L(x,y,x,y-h,.26)
    for j in range(5):
        h1=h*(.99-j*.16)
        m1=h*(.08+j*.026)
        for s in [-1,1]:
            xs=x+s*m1*un(.66,1.3)
            sweep('M'+seq([(x,y-h1),(xs,y-h1+h*.32)]),[.11,h*(.05+j*.014),.16])
def crest(P,y0,c='pale',w=1):
    for (x,y),(xx,yy) in zip(P,P[1:]):
        z=int((xx-x)/w)+1
        for j in range(z):
            t=j/z
            u=x+(xx-x)*t
            v=y+(yy-y)*t
            L(u,v+un(-.5,.4),u,y0,w*1.1,c)
def sea(x1,x2,y1,y2,count,red=None):
    for j in range(count):
        x=un(x1+.9,x2-1.6)
        y=un(y1,y2)
        r=min(un(.6,9),x2-.45-x)
        a=g.R.choice(['coal','pale','pale','pale'])
        if red and abs(x+r*.5-red[0])<un(red[1]*.3,red[1]*1.18):a='blood'
        d='M'+seq([(x,y)])+' Q'+seq([(x+r*.41,y+un(-.47,.47)),(x+r,y+un(-.2,.2))])
        W=[.13,un(.2,.82),.12]
        if x1==5 and x2==47 and 75<y<86 and x<32 and x+r>21: continue
        sweep(d,W,a)
def hull(cx,cy,s):
    T=frame(cx,cy,s)
    for d,w in [
        ('M-43 -3 Q-19 2 38 -2 Q30 5 27 7 Q4 10 -32 7 Z',.8),
        ('M-41 -2 Q-25 3 35 -1',.47),
        ('M-38 1 Q-26 5 34 1',.74),
        ('M-36 3 Q-26 7 32 3',1.8),
        ('M-34 5 Q-26 9 29 5',2.2),
        ('M-32 6 Q-9 10 28 6',2.2)]:
        path(turn(T,d),max(.15,round(w*s,2)))
    sweep(turn(T,'M-40 -2 Q-8 3 37 -1'),[.15,.84*s,.11])
    sweep(turn(T,'M-37 7 Q-9 11 41 7'),[.11,1.2*s,1.6*s,.11])
def dad(x,y,s,angle=0,brim=True,arms='cast'):
    T=frame(x,y,s,angle)
    def draw(d,w,c='coal'):
        sweep(turn(T,d),[z*s for z in w],c)
    # profile, collar and back
    draw('M-3 -17 Q-4 -9 -10.2 -1',[6,10,8.35])
    draw('M-2 -15 Q-2 -6 0 -2',[6,7,5])
    draw('M-9 -6 L5 -4 Q8 -2 9 1',[7.6,5.8,4.2,2])
    draw('M-10 -1 L8 0',[4,5,4])
    draw('M-3 -24 L-4 -16',[5,4,4])
    draw('M-4 -24 Q-1 -23 2 -22 L1 -20',[5.3,5.8,4.8,3.2])
    draw('M1 -24 L4.9 -21.8 L1 -21.4',[3.5,.25,1])
    draw('M0 -21 Q2.5 -19 1.4 -18',[3.5,3.1,1.77])
    draw('M-6 -23 L-5 -18 L-2 -20',[3.5,3.8,2])
    if brim:
        draw('M-13 -23 Q-5 -27 9 -23',[.22,2.1,1.87,.15])
        draw('M-7 -26 Q-3 -32 2 -26',[2.7,4.7,2.4])
        draw('M-8 -25 Q-4 -29 3 -25',[1.9,3.8,1.36])
        # fishing flies
        path(turn(T,'M-5 -27 Q-13 -36 -13 -28'),.22)
        draw('M-6 -28 L-15 -32',[.13,1.1,.13])
    draw('M-5 -17 Q-10 -18 -14 -16 Q-16 -15 -19 -18',[2,2.8,2.2,.1],'blood')
    draw('M-5 -17 Q-13 -16 -18 -11',[2.3,1.7,.11],'blood')
    draw('M-6 -15 Q0 -15 2 -17',[2.2,2.5,.1],'blood')
    if arms=='cast':
        draw('M-2 -14 L4 -8 L13 -11',[3.7,3.5,3.7,2.7,1])
        draw('M1 -15 L8 -11 L11 -14',[3.7,3,1.7])
    if arms=='tug':
        draw('M-1 -14 L7 -8 L14 -16',[4.2,4.4,3.7,2.8,1])
        draw('M1 -15 L7 -13 L16 -19',[3.7,3.4,2.4])
        draw('M12 -16 Q14 -17 14 -14',[1.1,2.6,.15])
        draw('M16 -20 Q18 -19 17 -17',[2.5,2,.55])
        draw('M7 -2 Q10 1 11 8 L14 9',[4.8,3.8,2.4,.15])
    if arms=='warm':
        draw('M-5 -14 Q0 -3 13 -7 L15 -8',[4.8,4.7,3.7,2.6,2.12])
        draw('M-2 -14 Q2 -7 11 -14',[3.5,3,1.5])
        draw('M13 -7 Q16 -7 16 -11',[2.2,1.6,.12])
        draw('M10 -13 Q11 -14 11 -17',[2.2,1.6,.14])
        for i in range(3):
            path(turn(T,f'M10 -13 Q11 -14 {n(12+.33*i)} {n(-14-i*.76)}'),.32)
        for i in range(4):
            path(turn(T,f'M14 -7 Q16 {n(-6.5-i*.36)} {n(17.3+.44*i)} {n(-7-i*.78)}'),.41)
def girl(x,y,s,angle=0,ask=False):
    T=frame(x,y,s,angle)
    def draw(d,w,c='coal'):
        sweep(turn(T,d),[z*s for z in w],c)
    # girl faces left
    draw('M2 -13 Q2 -8 6 -1',[4.5,6.6,7.8])
    draw('M1 -8 Q-1 -6 -3 -1',[3.7,5.6,3])
    draw('M3 -2 L-9 -2 Q-10 -1 -10 1',[6.5,3.7,4.5,1.6])
    A=T
    if ask:T=lambda u,v:A(-u,v)
    draw('M1 -17 L2 -11',[4,3.8])
    draw('M4 -16 Q1 -19 -3 -16 L-3 -14',[4.6,7.5,4.1,2.5])
    draw('M-3 -16 L-5.6 -15 L-3 -14',[2.5,.1,1.4])
    draw('M0 -14 L-2.8 -13',[4.4,3.24])
    draw('M2 -18 Q9 -23 12 -17 Q13 -15 16 -17',[2,5.2,4.2,2.27,.15])
    draw('M6 -19 Q10 -16 8 -13',[1.1,2,.11])
    draw('M5 -17 L4 -22',[1,3.6,.12],'blood')
    T=A
    if ask:
        draw('M3 -11 L10 -14 L18 -22',[3,2.6,1.8,.47])
        draw('M0 -9 L-6 -5 L-12 -8',[3,1.9,1.2])
    else:
        draw('M1 -10 L-5 -8 L-11 -13',[3.1,2.8,2.3,1.6])
        draw('M2 -8 L-5 -5 L-12 -7',[2.7,2.6,1.7,1.5])
        for i in range(3):
            path(turn(T,f'M-10 -12 Q-12 -13 {n(-11.8+.65*i)} {n(-14.6-i*.6)}'),.42)
            path(turn(T,f'M-10 -6 Q-12 -6 {n(-13.8+.04*i)} {n(-6.9-i*.53)}'),.41)
def moon(x,y,r):
    # The full face is cut from a single spiral. There is no join on the horizon.
    P=[]
    for i in range(261):
        a=i*.142
        ri=(r-1.97)*i/260
        P.append((x+cos(a)*ri,y+sin(a)*ri))
    line(P,3.8,'blood')
    circle(x,y,r-1.77,3.6,'blood')
    # curl clots on the moon's lower bank
    for j in range(17):
        a=un(.5,2.7)
        q=un(.46,.93)*r
        dot(x+cos(a)*q,y+sin(a)*q,g.R.choice([.24,.35,.8,1.3]),'blood')
note('I. A question across the water.')
moon(87,23.5,14.4)
crest([(5.7,35),(19,29.5),(28,36),(38,30.5),(55,37),(70,32),(87,40),(108,29),(114.3,30)],41,'pearl',1.45)
crest([(5.7,30),(10,32),(20,38),(33,40),(42,41),(60,42),(79,41),(95,40),(104,36),(114,28)],42,'pale',1)
for j in range(43):
    x=un(9.5,20) if j%2 else un(100,110.5)
    pine(x,41.5,un(.5,1)*(5+(abs(x-60)-39)*1.24))
sea(5,115,42,57,177,(87,11))
g.defs.append('tool foam = sable-2 { carry=.35 fringe=.48 }')
g.marks.append('dip foam pale depth=5')
for j in range(14):
    y=48+j*.63
    x=un(6,84)
    v=min(113,x+un(14,32))
    g.marks.append(f'path "M{n(x)} {n(y)} Q{n((x+v)/2)} {n(y+.54)} {n(v)} {n(y)}" tool=foam ink=pale F=[0:.017 .43:.27 1:.01] speed=90')
for j in range(8):
    y=42.3+j*1.9
    sweep('M'+seq([(un(74,84),y),(un(92,99),y)]),[.08,un(1.1,1.6),.14],'blood')
dad(31,45,.51)
girl(48,45,.52,.11,True)
hull(37,45,.54)
path('M35 41 Q50 18 68 32',.38)
path('M68 32 Q69 42 72 46',.16)
dot(72,46,1.26,'blood')
for x,y,w in [(57,14,7),(61,18,14),(65,19,6),(93,9,12),(104,10,7),(74,28,4),(92,32,14)]:
    sweep(f'M{x} {y} h{w}',[.09,.71,.12],'pale')
path('M36 24 C15 26 7 22 7 15.5 C7 9 14 7 30 7 C45 7 54 9 54 15 C54 21 51 24 40 24 L44 28.5 Z',.42)
lettering('PAPA, CAN I',30.5,13,3.25,.39)
lettering('HAVE THE MOON?',30.5,18.6,2.91,.36)
box(5,5,115,58)

note('II. Into the reflection.')
sea(5,47,74,102,87,(28,13))
for j in range(10):
    y=77+2.36*j
    p=un(9,17)
    v,yend,mx=45-un(1,9),y+un(-.4,.4),un(1.4,2.7)
    if y<86:
        sweep('M'+seq([(p,y),(20,yend)]),[.14,mx*.74,.12],'blood')
        sweep('M'+seq([(32,y),(v,yend)]),[.14,mx*.76,.12],'blood')
    else:
        sweep('M'+seq([(p,y),(v,yend)]),[.14,mx,.12],'blood')
path('M8 61 Q16 65 25 76',.25)
sweep('M25 76 L27 81',[.28,.66,.85])
sweep('M26 79 L27 81',[2.7,4.2,4.98,3.8],'blood')
path('M28.7 85 Q22 80 25 78 Q29 76 29 85 Z',.48)
path('M25.4 81 Q27 80 28.7 79',.37)
sweep('M26 82 Q28 81 28.8 81',[.16,.94,.18])
for j in [5,8,13,17]:
    circle(28,85,j,.27,'coal',.25*j)
for a in [-2.7,-2.36,-1.11,-.57,-.3]:
    dx,dy=cos(a),sin(a)
    sweep('M'+seq([(28+8*dx,85+5*dy),(28+14*dx,85+9*dy)]),[.2,1.2,.08])
lettering('PLOP!',33.6,69.25,4.3,.74,-.21,'coal',.2)
box(5,61,47,104)

note('III. A great weight.')
dad(73,96,.74,-.24,True,'tug')
sweep('M77 92 L81 80 C86 64 105 64 109 88',[1.6,1.27,.79,.48,.21])
path('M86 71 Q99 60 108 77',.23)
path('M95 65 Q102 64 107 72',.14)
circle(80.4,86.5,1.75,.48)
dot(80.4,86.5,1.1)
path('M109 88 L109 101',.29)
for j in range(18):
    x=un(90,114)
    y=un(91,103.3)
    sweep('M'+seq([(108,103),(x,y)]),[.32,un(.48,1.45),.12],g.R.choice(['pale','blood','coal']))
for j in range(22):
    x=un(51,60)
    y=un(84,101)
    L(x,y,x+un(3,8),y-1,g.R.choice([.16,.22,.38]))
path('M69 72.8 C49 73.8 50 62 70 63 C88 62 89 72.8 73 72.8 L74 76 Z',.41)
lettering('HOLD ON!',69.5,68,3.4,.41)
sweep('M51 99 Q73 103 96 95',[.12,2.1,3.1,.22])
sweep('M51 102 Q75 104 96 96',[.1,2.55,.18])
box(50,61,115,104)

note('IV. The catch comes aboard.')
for j in range(98):
    a=un(pi*1.04,pi*1.95)
    z=un(22,31)
    C,S=cos(a),sin(a)
    out=min((47 if C<0 else 49)/max(.001,abs(C)),(35 if C<.3 else 31)/abs(S))
    if z+3<out and C<.14:
        v=un(z+2,out)
        L(60+z*C,143+z*S,60+v*C,143+v*S,g.R.choice([.13,.19,.28]),'pale')
crest([(5.6,137),(21,142),(45,153),(61,156),(94,149),(109,141),(114,142)],156,'pearl',1.36)
for j in range(28):
    x=un(10.2,13.4) if j%2 else un(104.7,109.4)
    pine(x,152.4,un(.45,1)*(5+(abs(x-60)-38)*1.28))
sweep('M98 154 Q106 152 114.2 152',[.11,1.5,1.34,.1])
sweep('M5.5 152 Q11 152 16 153',[.1,1.45,.11])
sea(5,115,155,174,157,(60,18))
moon(59.5,140,17.1)
dad(31,154,1.1,.14,True,'warm')
girl(88,154.6,1.035,-.16,False)
hull(63,156,1.19)
g.marks.append('dip foam pale depth=5')
for j in range(12):
    y=165+j*.61
    x=un(6,87)
    v=min(113,x+un(14,32))
    g.marks.append(f'path "M{n(x)} {n(y)} Q{n((x+v)/2)} {n(y+.54)} {n(v)} {n(y)}" tool=foam ink=pale F=[0:.017 .43:.26 1:.01] speed=90')
path('M90 123 C64 126 60 108 88 109 C114 109 116 125 94 123 L90 129 Z',.48)
lettering("IT'S WARM.",88,116.3,3.84,.49)
box(5,107,115,175)
g.save('warm')
