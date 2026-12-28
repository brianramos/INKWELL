"""Our Lady of the Undertow. A pelagic reliquary."""
from marsh import *
s=Score('Our Lady of the Undertow',138,173,330,8896,'ffdb81',
        {'lapis':(1.18,.79,.002,3.54,.48,34),'vermilion':(.016,.86,1.1,2.4,.46,31),
         'lilac':(.83,.71,.003,.98,.12,18),'abyss':(1.18,1.03,.39,3.45,.43,33)},
        'watercolor-hot','tooth=.58 grain=73 tooth_height=.008 specks=1.1 fiber_contrast=.12')
k='lapis';red='vermilion';ink='abyss';veil='lilac'
r=s.r
def p(d,w=.23,c=k):
    s.path(d,c,w)
def b(d,F=.39,c=k):s.path(d,c,'brush',[.04,F,.05])
def v(d,F=.35,c=k):s.path(d,c,'nib',[.051,F,.08],110)
def drop(P,Q,width,c):
    s.path([P,Q],c,'brush',[.06,width*.6,width*.91,width,width*.8,.18])
def polar(x,y,a,t):return (x+t*cos(a),y+t*sin(a))
def cen(a,t):return polar(69,66,a,t)
def corona(x,y,z,phi=0,c=k):
    # Small staring pearls on the ends of the arms.
    C,S=cos(phi),sin(phi)
    def loc(X,Y):return (x+z*(C*X-S*Y),y+z*(S*X+C*Y))
    D=curve(loc(-1.3,0),loc(-.45,-1.13),loc(.5,-1.1),loc(1.3,0))
    E=curve(loc(-1.3,0),loc(-.6,.89),loc(.5,1.14),loc(1.3,0))
    s.path(D,k,'brush',[.16,.41,.53,.42,.11])
    b(E,.4)
    for i in range(9):
        a=-pi+.3+i*(pi-.6)/8
        X,Y=cos(a),sin(a)
        b([loc(X*1.1,Y*.73),loc(X*(1.55+i%2*.18),Y*(1.24+i%2*.22))],.25)
    s.circle(x,y,.75*z,c,.24)
    s.dot(x,y,1.24*z,red)
    s.dot(x,y,.62*z,ink)
def spiral(x,y,z,a,h=1,c=k):
    def spir(t):return polar(x,y,a+h*tau*t*1.36,z*(1-t*.91))
    pts=[spir(i/48) for i in range(49)]
    s.path(pts,c,'brush',[.55,.61,.45,.28,.11])
    # Smaller suckers at the curling ends.
    for i in range(1,21,2):
        t=i/48
        u,vv=polar(x,y,a+h*tau*t*1.36,z*(1-t*.91)+1.4-t)
        s.dot(u,vv,1.05-1.6*t,c)
    return pts[0]
s.note('The crown of the medusa. A different length of stem for each eye.')
for i in range(15):
    a=pi*.948+pi*1.104*i/14
    u=sin(a)
    F=51.5+2.25*pow(-1,i)+2.8*sin(i*1.7)
    z=2.62+.97*(i%2)+.32*sin(i*2.7)
    T=cen(a,F)
    corona(*T,z,a+pi/2)
    root=cen(a,32.8-7*abs(u)); end=cen(a,F-z*.76)
    M=cen(a+.105*sin(i*3+.4),40)
    C=[root,cen(a-.097,34),M,end]
    D=curve(*C)
    s.path(D,k,'brush',[.26,.68,.59,.31,.54])
    for j in [-1,1]:
        E=[mix(t,cen(a+j*.19,40),.15+.18*sin(pi*ii/18)) for ii,t in enumerate(D)]
        v(E,.47)
    for j in range(8):
        t=(j+.2)/10
        X,Y=cubic(*C,t)
        q=polar(X,Y,a-pi*.43,1.91+2*sin(pi*t))
        v([(X,Y),q],.36 if j%2 else .25)
    if i<14:
        a+=.1237
        root=cen(a,32.8-7*abs(sin(a)))
        point=cen(a,59.7-r.uniform(0,3.8))
        E=curve(root,cen(a+.052,37),cen(a-.052,42),point)
        s.path(E,red,'brush',[.2,.7,.42,.27,.15])
        s.dot(*point,1.24,red)
        for t in (1.7,3.7,5.25):
            s.dot(*polar(*point,a,t),.65 if t>2 else .76,red)
s.note('The underside of the bell')
# Contour-carved surface of the bell, from a shell to the opening of a lid.
mid=(69,66)
left=(35,67);right=(103,67)
top=(left,(49,45),(86,43),right)
low=(left,(53,90),(83,88),right)
upper=curve(*top,N=100);lower=curve(*low,N=100)
def hood(t,index):
    a=pi+pi*t
    X=69+40*cos(a)
    Y=66+(30.2+1.6*sin(14*a+.2)+.3*sin(33*a))*sin(a)
    return mix(cubic(*top,t),(X,Y),index)
def chin(t,index):
    a=pi-pi*t
    X=69+40*cos(a)
    Y=66+(28.8+1.4*cos(15*a-.2))*sin(a)
    return mix(cubic(*low,t),(X,Y),index)
for half in [hood,chin]:
    for j in range(16):
        t=(j+.7)/16
        d=[half(i/100,t) for i in range(101)]
        if j in (1,9,13,15):s.path(d,k,'brush',[.19,.47,.51,.36,.19])
        elif j in (6,7):p(d,.22,red)
        else:p(d,.16 if j%2 else .24)
    for i in range(157):
        h=(i+.13)/157
        u=r.uniform(.09,.55)
        b([half(h,.98),half(h+.0035,u)],r.uniform(.13,.33))
    for j in range(43):
        h=(j+.5)/43
        end=half(h,1)
        s.dot(*end,1.04,k)
    for j in range(17):
        h=(j+.5)/17
        end=half(h,1.1)
        s.circle(*end,.72,red,.26)
# The lids
s.path(upper,k,'brush',[.16,.63,.77,.94,.76,.61,.09])
s.path(lower,k,'brush',[.11,.45,.6,.51,.41,.21])
for j in range(57):
    t=(j+1)/59
    l=cubic(*top,t);q=cubic(*low,t)
    if l[0]<50 or l[0]>88:
        v([l,mix(l,q,r.uniform(.22,.52))],.24,veil)
    if q[0]<51 or q[0]>87:
        v([q,mix(q,l,r.uniform(.23,.48))],.21,veil)
s.note('Rubies and radial incisions')
s.command('dip lapisnib lapis dwell=.72s')
glints=[arc(63.6,63.5,1.78),arc(66.2,62.2,.68)]
s.fill(arc(69,65.6,15.2),red,.42,glints)
for j in range(2):
    s.circle(69,65.6,15.48+j*.81,k,.33 if j else .75)
for i in range(117):
    a=i*tau/117
    v([polar(69,65.6,a,r.uniform(7.7,10.3)),polar(69,65.6,a+.06,r.uniform(11,14.95))],r.uniform(.13,.33),k)
for i in range(37):
    a=i*tau/37
    s.dot(*polar(69,65.6,a,13.83),.54,k)
# A horizontal pupil and two reflected lights.
s.fill(arc(69,65.65,10.95,6.17),ink,.43,holes=glints)
s.circle(69,65.65,11.38,k,.47,6.77)
for i in range(6):
    x=69+(-1)**i*(27.6+i)
    y=67-(-1)**i*.5
    b([(x,y),(x+(-1)**(i+1)*6.21,y+(-1)**i*1.36*i)],.27,red)
for offset in [-1,1]:
    for j in range(3):
        q=64+j*2
        s.dot(69+offset*19.7,q,.77 if j!=1 else 1.49,red)
s.note('Eight recurving feeding arms, on two sides of the altar')
for side in [-1,1]:
    def X(u,Y):return (69+side*u,Y)
    def branch(a,b,c,d):return curve(X(*a),X(*b),X(*c),X(*d),N=32)
    for j in range(4):
        # The tips coil back toward their roots.
        center=X(56.6-j*7.9,87+j*14.1+side*.8)
        start=spiral(*center,6.7+j*.33,pi*(1 if side==1 else 0),-side)
        P=branch((35-j*3.1,72+j*4.8),(46-j*2.1,70+j*6.4),(43-j*5.7,82+j*12.4),(abs(start[0]-69),start[1]))
        s.path(P,k,'wide',[.34,.53,.57,.45,.38,.27])
        for h in [-1,1]:
            E=[(x+(1.33+1.1*sin(pi*i/32))*h*side,y-1.6*h) for i,(x,y) in enumerate(P)]
            s.path(E,k,'brush',[.15,.41,.33,.15,.09])
        for i in range(4,30,2):
            u,vv=P[i]
            w=(1.74+.98*sin(i/32*pi))
            s.circle(u+w*side,vv-1.66,.35+.42*sin(i/32*pi),k,.19)
    for i in range(4):
        a=[25.1,19.5,14.4,8.5][i]
        t=[99,115,128,142][i]
        q=.5*sin(side*(i+3))+.37
        A=X(a+i*.13,t+1.4*side*q)
        def cord(z):
            return X(a-1.85*sin(pi*z*2.2)*sin(pi*z)+.13*i*z,(1-z)*(84+i*3)+z*A[1])
        P=[cord(j/37) for j in range(36)]
        s.path(P[:34],k,'brush',[.11,.4,.21,.26,.28])
        for j in range(4,31,4):
            x,y=P[j];s.dot(x,y,1.26,k);s.circle(x,y,1.13,k,.17)
        if i%2==1:
            corona(*A,3.51-i*.1,.16*side)
            s.path([X(a+.13*i,A[1]+3.3),X(a+.13*i,A[1]+11)],red,'brush',[.08,.29,.55,.09])
        else:
            s.circle(*A,2.9,k,.33)
            s.circle(*A,2.43,k,.15)
            s.dot(*A,3.58,red)
            for u in [-1,0,1]:
                start=X(a+.13*i+1.27*u,A[1]+2.5)
                drop(start,X(a+.13*i+u*3,A[1]+9-abs(u)*1.6),.42,red)
# A central falling tear and its wake.
s.path('M69 94 C78 113 62 126 69 143',k,'brush',[.31,.69,.32,.54,.07])
p('M66.7 94 C76 113 59 126 67.7 143',.21)
p('M71 94 C81 113 64 126 70.7 143',.26)
for i in range(12):
    x,y=cubic((69,94),(78,113),(62,126),(69,143),i/12)
    s.circle(x,y,1.24,k,.31)
s.fill('M69 144 C69 148 76 155 73 159 Q69 164 65 159 C62 155 69 148 69 144 Z',red,.39)
s.dot(69,165,1.6,red)
s.dot(69,168,.67,red)
s.note('Loose plankton around the tips')
for sign in [-1,1]:
    for i in range(4):
        x=69+sign*[60,54.1,44.5,23.8][i];y=[99,117,131,150][i]
        for j in range(6-i):
            a=r.uniform(-.6,.6)
            C=(x+r.uniform(-4.2,4.2),y+r.uniform(-1.5,4.1))
            s.dot(*C,r.choice((.41,.63,.94,1.4)),red)
        s.circle(x,y,.9,red,.25)
s.save('votive')
