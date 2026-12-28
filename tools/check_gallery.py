"""Check the distributed gallery with Python and Pillow, without a network or compiler."""
import hashlib
import json
import re
from html.parser import HTMLParser
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


def require(test, message):
    if not test:
        raise ValueError(message)


def local(base, path):
    raw = path.split('#')[0]
    require(not raw.startswith('/') and ':' not in raw, path)
    file = (base / raw).resolve()
    require(file.is_relative_to(ROOT) and file.is_file(), f'Missing site file {path}')
    return file


class Links(HTMLParser):
    def handle_starttag(self, tag, attrs):
        for k, v in attrs:
            if k in ('href','src') and not v.startswith('#'):
                local(ROOT, v)


def check():
    Links().feed((ROOT/'index.html').read_text(encoding='utf-8'))
    for url in re.findall(r'url\(([^)]+)\)',(ROOT/'site/ink.css').read_text()):
        local(ROOT/'site',url)
    require((ROOT/'.nojekyll').is_file(), 'No root .nojekyll')
    text = (ROOT/'site/data.js').read_text(encoding='utf-8')
    data = json.loads(text.partition('window.INKWELL = ')[2].strip().removesuffix(';'))
    require(len(data['pulls'])==6,'Incomplete pull data')
    for item in data['pulls']:
        require(round(item['dark_px']*100/item['pixels'],4)==item['dark_pct'],'Strip coverage')
    local(ROOT,'site/pulls.png')
    for stem in ('pressure/f0.12','pressure/f0.48','pressure/f0.95',
                 'studies/instant','studies/cured','providence'):
        for ext in ('.png','.nib'):
            local(ROOT,'examples/'+stem+ext)
    for path in ('examples/providence-entropy.png','examples/papers/watercolor-cold.nib',
                 'examples/begets/walls/Proofs-A4.pdf','examples/catchlight/print/A4-scale-proofs.pdf'):
        local(ROOT,path)
    for name,key,n in [('begets','plates.json',12),('catchlight','catalogue.json',9)]:
        src = ROOT/'examples'/name
        local(src,f'INKWELL-{name.title()}.pdf')
        docs=json.loads((src/key).read_text(encoding='utf-8'))
        rows=[p for p in data['plates'] if p['edition']==name]
        require(len(rows)==len(docs)==n,name)
        for i,(d,p) in enumerate(zip(docs,rows),1):
            require(p['key']==f'{name}-{i:02}' and p['title']==d['title'],p['key'])
            require(p['strokes']==d['strokes'] and p['alt'],p['title'])
            files={k:local(ROOT,p[k]) for k in ('png','nib','py','thumb','view')}
            if p['kind']=='wall':
                local(ROOT,p['pdf'])
            for k,limit in [('thumb',820),('view',1640),('png',None)]:
                with Image.open(files[k]) as im:
                    require(max(im.size)<=limit if limit else list(im.size)==p['size'],str(files[k]))
                    im.verify()
            if name=='begets':
                for k,field in [('nib','score_sha256'),('png','scan_sha256')]:
                    require(hashlib.sha256(files[k].read_bytes()).hexdigest()==d[field],p['key'])
                require(d['inked']==d['unique_paths']==d['strokes']>=100000,p['key'])
        print(f'{name.title()} · {n} works · {sum(p["strokes"] for p in rows):,} strokes')
    print('Gallery files verified.')


if __name__=='__main__':
    check()
