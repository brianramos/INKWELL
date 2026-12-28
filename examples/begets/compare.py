from perform import *
from inkwell.render import render_file
import random
r=random.Random(175)
d=dict(w=32,h=22,seed=154,title='Equivalence')
with open('small.marks','w') as f:
 print(json.dumps(d),file=f)
 for j in range(125):
  x=r.uniform(2,27);y=r.uniform(2,18)
  print(j%10,round(x,3),round(y,3),round(x+1.35,3),round(y+.22,3),round(x+2,3),round(y+1.2,3),file=f)
score('small.marks','small.nib',390)
perform(Path('small.nib'),Path('small.png'),'fixed',0)
render_file('small.nib','ref.png',providence='fixed',gray=True)
a=np.asarray(Image.open('small.png')).astype(float)
b=np.asarray(Image.open('ref.png')).astype(float)
print('differences',abs(a-b).max(),abs(a-b).mean(),np.count_nonzero(a-b))
