"""Private packets for four isolated critics. Local files only, no calls to a model."""
import argparse
import json
from pathlib import Path
import math
import secrets
from statistics import mean
from zipfile import ZipFile, ZIP_DEFLATED
from io import BytesIO

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
AXES = ('visual_impact','control','material_behavior','variation','language',
        'inspection','iteration','documentation')
FAMILIES = {
    'I': ['providence','providence-entropy'],
    'II': ['studies/instant','studies/cured'],
    'III': ['drift/east','drift/west'],
    'IV': ['studies/plain','studies/fringe']
}
SLOTS = ('A','B','C','D')
def dump(o):
    return json.dumps(o,indent=2,ensure_ascii=False,allow_nan=False)+'\n'

def prepare(dest):
    dest.mkdir(parents=True,exist_ok=False)
    (dest/'returns').mkdir()
    key={}
    for slot in SLOTS:
        code = secrets.token_hex(6)
        order={}
        with ZipFile(dest/(slot+'.zip'),'x',ZIP_DEFLATED) as z:
            z.writestr('FIRST.md', (ROOT/'docs/BLIND.md').read_bytes())
            for name,ids in FAMILIES.items():
                pair=ids.copy()
                secrets.SystemRandom().shuffle(pair)
                for side,source in zip(('L','R'),pair):
                    tag=name+'-'+side
                    order[tag]=source
                    with Image.open(ROOT/'examples'/(source+'.png')) as im:
                        # Re-encode losslessly without mode, timing, DPI or file identifiers.
                        buf = BytesIO()
                        clean = Image.frombytes(im.mode, im.size, im.tobytes())
                        clean.save(buf,format="PNG")
                        z.writestr(tag+'.png',buf.getvalue())
            template = {'slot':slot,'code':code,'observations':{k:"" for k in FAMILIES},
                        'scores':dict.fromkeys(AXES),'evidence':dict.fromkeys(AXES,""),
                        'own_trial':"", 'limitation':"", 'keep':"", 'priority':"", 'verdict':""}
            z.writestr('response.json',dump(template))
        key[slot]=dict(code=code,order=order)
    (dest/'private-key.json').write_text(dump(key))
    print('Give each critic only their packet for phase one. Keep private-key.json with the coordinator.')

def require_text(x):
    return isinstance(x,str) and bool(x.strip())

def read_reports(dest):
    key=json.loads((dest/'private-key.json').read_text())
    reports=[]
    for slot in SLOTS:
        report=json.loads((dest/'returns'/(slot+'.json')).read_text())
        if not isinstance(report,dict) or report.get('slot')!=slot or report.get('code')!=key[slot]['code']:
            raise ValueError(f"{slot} packet does not match this run")
        for field,names in [('scores',AXES),('evidence',AXES),('observations',FAMILIES)]:
            data=report.get(field)
            if not isinstance(data,dict) or set(data)!=set(names):
                raise ValueError(f"{slot} incorrect {field} keys")
            for k,v in data.items():
                if field=='scores':
                    if type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=10:
                        raise ValueError(f"{slot} invalid score for {k}")
                elif not require_text(v):
                    raise ValueError(f"{slot} missing {field} for {k}")
        for k in ['own_trial','limitation','keep','priority','verdict']:
            if not require_text(report.get(k)):
                raise ValueError(f"{slot} missing {k}")
        reports.append(report)
    return reports, key

def consolidate(dest):
    reports,key=read_reports(dest)
    rows={axis:[r['scores'][axis] for r in reports] for axis in AXES}
    rows['overall']=[mean(r['scores'].values()) for r in reports]
    result={k:dict(zip(SLOTS,v),mean=mean(v),spread=max(v)-min(v)) for k,v in rows.items()}
    text=['# Four readings','', '| Axis | A | B | C | D | Mean | Range width |',
          '|---|---:|---:|---:|---:|---:|---:|']
    for k,row in result.items():
        text.append('| '+k.replace('_',' ')+' | '+' | '.join(f'{v:.2f}' for v in row.values())+' |')
    text+=['','## Largest disagreement','',max(AXES,key=lambda k:result[k]['spread']).replace('_',' ')]
    for r in reports:
        slot=r['slot']
        text+=['','## Critic '+slot,'',r['verdict'],'','### First look','']
        for k,v in r['observations'].items():
            text += [f"* {k} ({key[slot]['order'][k+'-L']} left, {key[slot]['order'][k+'-R']} right) — {v}"]
        text+=['','### Evidence','']
        text += ['* '+k.replace('_',' ')+' — '+r['evidence'][k] for k in AXES]
        for k in ['own_trial','limitation','keep','priority']:
            text+=['','### '+k.replace('_',' ').capitalize(),'',r[k]]
    (dest/'results.md').write_text('\n'.join(text)+'\n')
    (dest/'results.json').write_text(dump(dict(summary=result,reports=reports,decode=key)))
    print('All four reports validated. Read results.md before writing the synthesis.')
    return result

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['prepare','consolidate'])
    parser.add_argument('directory',type=Path)
    args=parser.parse_args()
    try:
        (prepare if args.action=='prepare' else consolidate)(args.directory)
    except (OSError,ValueError,KeyError,TypeError) as e:
        parser.error(str(e))
