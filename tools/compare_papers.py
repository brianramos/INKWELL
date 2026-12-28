#!/usr/bin/env python3
"""Compare supplied 62 x 92 mm paper studies with local scans. See docs/STUDIO.md."""
from __future__ import annotations

import argparse
import base64
import csv
from html import escape
from pathlib import Path
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
PAPERS = [("bristol-smooth", "Smooth Bristol"), ("watercolor-cold", "Cold-pressed watercolour")]
STYLE = """
*{box-sizing:border-box}body{max-width:1070px;margin:2em auto;padding:0 20px;
color:#251f18;background:#f8f6ef;font:16px/1.5 system-ui}
h1,h2{font-family:Georgia,serif;line-height:1.08;margin:.6em 0}h1{font-size:clamp(34px,6vw,65px)}
h2{border-top:1px solid;padding-top:.45em;font-size:30px}
b,small,h3{color:#982d21}small{font:13px monospace;letter-spacing:1px}
figure{margin:0;break-inside:avoid}figcaption{font-size:13px;overflow-wrap:anywhere;max-width:62mm}
.row{display:flex;flex-wrap:wrap;gap:6mm}
.card{width:62mm;height:92mm;max-width:100%;display:block}
.cut{width:62mm;overflow:hidden;position:relative;margin:4px 0}
.cut img{width:248mm;height:368mm;position:absolute;max-width:none}
table{width:100%;border-collapse:collapse;font:13px monospace}
td,th{border-bottom:1px solid #ccc;padding:5px;text-align:right}td:first-child,th:first-child{text-align:left}
.scroll{overflow:auto}p{max-width:82ch}.empty{padding:1em;border-left:3px solid #982d21}
@media print{body{padding:0;margin:0;font-size:9pt;background:white} section{page-break-before:always}
table{font-size:8pt} .scroll{overflow:visible}.row{gap:4mm}.card{width:62mm;height:92mm}
figure{break-inside:avoid}h2{font-size:20pt}}
"""
def analyse(path):
    with Image.open(path) as im:
        if im.format not in ("PNG","JPEG"):
            raise ValueError(f"{path.name} must be a PNG or JPEG")
        if im.getexif().get(274,1) != 1:
            raise ValueError(f"Orient {path.name} upright before importing")
        if im.width < 600 or abs(im.width/im.height - 62/92) > .012:
            raise ValueError(f"{path.name} needs a portrait 62 x 92 mm crop at 600 or more pixels wide")
        mime = Image.MIME[im.format]
        a = np.asarray(im.convert("RGB")).mean(axis=-1, dtype=np.float32)
    sy, sx = a.shape[0]/92., a.shape[1]/62.
    def sample(x0,y0,x1,y1):
        return a[round(y0*sy):round(y1*sy),round(x0*sx):round(x1*sx)]
    white = float(np.median(sample(10,88,52,91)))
    if white < 85:
        raise ValueError(f"Check orientation and the paper-white margin on {path.name}")
    result = {"paper_RGB":white}
    for i,y in enumerate((9,23,37),1):
        # Exclude the vertical line positions from the background sample.
        tone = float(np.median(sample(26,y-3,32,y+3)))
        result[f"coat_{i}_RGB"] = tone
        for label,x in (("fast",23),("soluble",46)):
            # Use a local baseline on both sides. Work row by row to allow
            # for nonvertical lines and registration differences up to 1 mm.
            l = sample(x-1.3,y-3,x+1.3,y+3)
            r = np.hstack([sample(x-3,y-3,x-1.6,y+3), sample(x+1.6,y-3,x+3,y+3)])
            core = np.min(l,axis=1)
            result[f"{label}_{i}_core_RGB"] = np.median(core)
            result[f"{label}_{i}_contrast"] = np.median(np.median(r,axis=1)-core)
    for j,y in enumerate((50,55,60,65,70,75),1):
        result[f"brush_{j}_coverage_pct"] = 100.*np.mean(sample(9,y-1.35,45,y+1.35)<.55*white)
    for name,x in (("start",8),("middle",31),("end",54)):
        band = sample(x-1,81,x+1,89)
        result[f"taper_{name}_mm"] = np.median(np.sum(band < .55*white,axis=0))/sy
    # Transition width of the leading edge, sampled from the loaded sable pull.
    a1 = sample(10,46,43,50)
    def first(level):
        mask = a1 < level*white
        return np.where(mask.any(axis=0),mask.argmax(axis=0),np.nan)
    transition = (first(.20)-first(.80))/sy
    result["edge_80_20_mm"] = np.nanmedian(transition) if np.isfinite(transition).any() else np.nan
    return {k: round(float(v),3) for k,v in result.items()}, mime

def figure(path, label, mime):
    src = 'data:'+mime+';base64,'+base64.b64encode(path.read_bytes()).decode('ascii')
    return (f'<figure><figcaption><b>{escape(label)}</b><br>{escape(path.name)}</figcaption>'
            f'<img class="card" src="{src}" alt="{escape(label)} full card">'
            '<figcaption>Soluble line at 4×</figcaption>'
            f'<div class="cut" style="height:32mm"><img alt="One wash" src="{src}" '
            'style="left:-153mm;top:-20mm"></div>'
            '<figcaption>Fourth brush pull at 4×</figcaption>'
            f'<div class="cut" style="height:24mm"><img alt="Fourth pull" src="{src}" '
            'style="left:-72mm;top:-248mm"></div></figure>')

def main(argv=None):
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--bristol",nargs="+",type=Path,default=[])
    cli.add_argument("--cold",nargs="+",type=Path,default=[])
    cli.add_argument("--sim",type=Path,default=ROOT/"out/release-two",help="folder of simulated cards")
    cli.add_argument("-o","--output",type=Path,default=Path("paper-study"))
    args=cli.parse_args(argv)
    html=['<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">',
          '<title>INKWELL · Paper study</title><style>'+STYLE+'</style><body>',
          '<small>INKWELL &nbsp; / &nbsp; RELEASE TWO</small><h1>One brush, two papers</h1>',
          '<p>Four lines cross one, two and three coats of a single wash. The left pair is waterproof. '
          'The right pair is soluble. Below, one load feeds six sable pulls. A pressure taper closes the card.</p>',
          '<p>Print at 100% for 62 × 92 mm cards. Compare paper texture, breakup, edge spread and tonal steps at size and under magnification. '
          'Use repeated physical samples to judge the range. Brightness and contrast use 8-bit RGB means. '
          'Coverage is the dark fraction of the middle of the stroke. Taper and edge widths are measured in mm. '
          'Read the CSV for all measurements. These readings describe the cards. Physical calibration requires matched reference marks.</p>']
    rows=[]
    seen = set()
    for stock, _ in PAPERS:
        image = args.sim/(stock+'.png')
        if not image.is_file():
            cli.error(f"Missing simulation at {image}")
        seen.add(image.read_bytes())
    for (stock,title),scans in zip(PAPERS,(args.bristol,args.cold)):
        sim=args.sim/(stock+'.png')
        html+=['<section><h2>'+title+'</h2>','<div class="row">']
        group=[]
        for i,path in enumerate([sim,*scans]):
            if i:
                if not path.is_file():
                    cli.error(f"Missing scan at {path}")
                raw = path.read_bytes()
                if raw in seen:
                    cli.error("Each scan must differ from the simulations and other reference files.")
                seen.add(raw)
            label=f"Physical scan {i}" if i else "Simulation"
            try:
                readings,mime=analyse(path)
            except (OSError,ValueError) as err:
                cli.error(str(err))
            row={"paper":stock,"source":label,"file":path.name,**readings}
            rows.append(row)
            group.append(row)
            html.append(figure(path,label,mime))
        html.append('</div>')
        if not scans:
            html.append('<p class="empty">Simulation only. No physical scans supplied for this stock.</p>')
        elif len(scans)<3:
            html.append('<p class="empty">Fewer than three physical repeats. Treat the observed range as preliminary.</p>')
        html.append('<div class="scroll"><table><tr><th>Measurement</th><th>Simulation</th><th>Scan median</th><th>Scan range</th></tr>')
        for key in readings:
            vals=[r[key] for r in group[1:] if np.isfinite(r[key])]
            m=f'{np.median(vals):.2f}' if vals else '—'
            span=f'{min(vals):.2f} – {max(vals):.2f}' if vals else '—'
            v=group[0][key]
            val=f'{v:.2f}' if np.isfinite(v) else '—'
            html.append(f'<tr><td>{key.replace("_"," ")}</td><td>{val}</td><td>{m}</td><td>{span}</td></tr>')
        html.append('</table></div></section>')
    args.output.mkdir(parents=True,exist_ok=True)
    (args.output/"comparison.html").write_text(''.join(html)+'</body></html>',encoding='utf-8')
    with (args.output/"measurements.csv").open("w",newline="",encoding="utf-8") as f:
        writer=csv.DictWriter(f,fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    print(f"Saved {len(rows)} samples to {args.output}")

if __name__=="__main__":
    main()
