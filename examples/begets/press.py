"""Small score writer for the twelve commissioned INKWELL plates."""
from pathlib import Path
import math,json,sys
from bisect import bisect_left
WIDTH=(.10,.14,.19,.26,.38,.55,.80,1.20,1.80,2.60)
MID=[(a+b)/2 for a,b in zip(WIDTH,WIDTH[1:])]
def fmt(x):
    return str(round(float(x),4))
class Plate:
    def __init__(self,width_mm,height_mm,title,seed=1):
        self.w,self.h=float(width_mm),float(height_mm)
        self.title,self.seed=title,int(seed)
        self.marks=[]
    def line(self,x1,y1,x2,y2,width=.16):
        self.path(((x1,y1),(x2,y2)),width)
    def path(self,points,width=.16):
        a=[]
        for x,y in points:
            x,y=round(float(x),4),round(float(y),4)
            if not (math.isfinite(x) and math.isfinite(y)):raise ValueError((x,y))
            if not a or (x,y)!=a[-1]:a.append((x,y))
        if len(a)>1:self.marks.append((bisect_left(MID,width),a))
    def save(self,out=None):
        out=Path(out or Path(sys.argv[0]).with_suffix('.marks'))
        info=dict(title=self.title,w=self.w,h=self.h,seed=self.seed,count=len(self.marks))
        with out.open('w') as f:
            print(json.dumps(info),file=f)
            for k,ps in self.marks:
                f.write(str(k)+' '+' '.join(str(x)+' '+str(y) for x,y in ps)+'\n')
        print(out,info)
def read(f):
    for line in f:
        v=line.split()
        yield int(v[0]),[(float(v[i]),float(v[i+1])) for i in range(1,len(v),2)]
def preview(src,out,size=1500):
    """Geometric planning view only. For ink use the separate perform command."""
    from PIL import Image,ImageDraw
    with open(src) as f:
        d=json.loads(next(f))
        S=3*size/max(d['w'],d['h'])
        im=Image.new('L',(round(S*d['w']),round(S*d['h'])),255)
        draw=ImageDraw.Draw(im)
        for k,ps in read(f):
            draw.line([(round(x*S),round(y*S)) for x,y in ps],fill=0,width=max(1,round(WIDTH[k]*S)))
        im.resize((im.width//3,im.height//3),Image.Resampling.LANCZOS).save(out,quality=95)
if __name__=='__main__' and sys.argv[1]=='preview':
    preview(*sys.argv[2:4],int(sys.argv[4]) if len(sys.argv)>4 else 1500)
