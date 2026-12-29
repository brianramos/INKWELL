'use strict';
// This script also runs from file://. The plate data is a static local asset.
const {plates, pulls} = window.INKWELL;
const $ = selector => document.querySelector(selector);
const fmt = value => value.toLocaleString('en-US');
const pad = n => String(n).padStart(2, '0');
const icon = id => `<svg aria-hidden="true"><use href="#${id}"/></svg>`;
const kind = {page:'Graphic novel page',wall:'Wall installation',wild:'Open work'};
const remix='four-by-four';
const assets='examples/'+remix;
const downloads='https://github.com/brianramos/INKWELL/releases/download/begets-four-by-four/';
$('#wallBook').href=downloads+'Begets-Wall-Prints.pdf';
$('#studio').href=downloads+'Begets-Studio.zip';
const remixes=window.FOUR_BY_FOUR.map(p=>{
  const source=plates.find(s=>s.edition==='begets' && s.kind==='wall' && s.artist.toLowerCase()===p.source);
  const base=assets+'/'+p.code+'/'+p.source;
  const view=assets+'/views/'+p.code+'-'+p.source+'.webp';
  return {...p,edition:remix,kind:'wall',artist:p.author,theme:p.prop,originalWork:source,
    strokes:p.marks,mm:p.wall,size:p.receipt.size,ppi:p.receipt.size[0]*25.4/p.wall[0],
    label:p.note,process:p.recipe,alt:p.note,view,thumb:view,
    png:base+'.png',nib:base+'.nib.gz',py:assets+'/'+p.code+'/artist.py'};
});
const editions = {
  begets: {
    title:'Begets', total:12, proofs:'walls/Proofs-A4.pdf',
    note:'Four artists. Twelve works in black ink. 1,368,262 strokes.'
  },
  catchlight:{
    title:'Catchlight', total:9, proofs:'print/A4-scale-proofs.pdf',
    note:'The uncurated 3 × 3 benchmark. Three artists, three commissions each.'
  },
  [remix]:{
    title:'Four by Four', total:16,
    note:'Four AI artists each took one proposition through all four Begets wall scores. Open a print to compare it with the original.'
  }
};
const gallery = $('#plates');
const viewer = $('#viewer');
const stage = $('#stage');
const full = $('#full');
const actual = $('#actual');
let collection, visible, viewing, pos, isNative = false;
let priorFocus;
function navOpen(yes){
  $('#menu').setAttribute('aria-expanded',yes);
  $('#menu').textContent=yes?'Close':'Menu';
  $('#nav').classList.toggle('visible',yes);
}
$('#menu').onclick=()=>navOpen(!$('#nav').classList.contains('visible'));
$('#nav').onclick=()=>navOpen(false);

function chooseEdition(name){
  collection=name;
  const e=editions[name];
  for(const key in editions){
    const tab=$('#'+key);
    if(key===name) tab.setAttribute('aria-current','true');
    else tab.removeAttribute('aria-current');
  }
  $('#form').value='';
  const artists = [...new Set(plates.filter(p=>p.edition===name).map(p=>p.artist))];
  $('#artist').replaceChildren(new Option('All artists',''),...artists.map(a=>new Option(a,a)));
  $('#editionLabel').textContent=e.note;
  $('#originalFilters').hidden=$('#book').hidden=$('#proofs').hidden=name===remix;
  $('#remixFilters').hidden=$('#remixLinks').hidden=name!==remix;
  if(name!==remix){
    $('#book').href=`examples/${name}/INKWELL-${e.title}.pdf`;
    $('#proofs').href=`examples/${name}/${e.proofs}`;
  }
  renderGallery();
}
function renderGallery(){
  const form=$('#form').value, artist=$('#artist').value;
  const matrix=collection===remix;
  const axis=$('#groupBy').value;
  let groups;
  if(matrix){
    groups=[0,1,2,3].map(i=>remixes.filter(p=>p[axis]===i));
  }else{
    const filtered=plates.filter(p=>p.edition===collection && (!artist||p.artist===artist) && (!form||p.kind===form));
    groups=['page','wall','wild'].map(k=>filtered.filter(p=>p.kind===k));
    if(artist) groups=[groups.flat()];
  }
  visible=groups.flat();
  gallery.replaceChildren();
  const columns = collection==='catchlight'?3:4;
  for (const group of groups){
    if (!group.length) continue;
    if(matrix){
      const p=group[0], bySeries=axis==='r';
      const head=document.createElement('header');
      head.className='series';
      head.innerHTML=`<div><div class="eyebrow">${bySeries?p.prop:'After '+p.originalWork.artist}</div>
        <h3>${bySeries?p.series:p.after}</h3></div><p>${bySeries?p.intro:p.originalWork.label}</p>`;
      gallery.append(head);
    }
    const row=document.createElement('div');
    row.className='gallery-row'+(artist?' solo':'');
    row.style.setProperty('--columns',columns);
    for(const p of group){
      const card=document.createElement('button');
      card.className='work '+p.kind;
      card.setAttribute('aria-label',`Open ${p.title} by ${p.artist}`);
      const caption=matrix ? p.no+' &nbsp;·&nbsp; '+(axis==='r'?'After '+p.after:p.prop)
        : p.artist+' &nbsp;·&nbsp; '+kind[p.kind];
      card.innerHTML=`<span class="art"><img loading="lazy" decoding="async" src="${p.thumb}" alt="${p.alt}"></span>
          <strong>${p.title}</strong><small>${caption}</small>`;
      card.onclick=()=>openViewer(visible,p);
      row.append(card);
    }
    gallery.append(row);
  }
  $('#shown').textContent=matrix ? '16 remixes · '+fmt(visible.reduce((n,p)=>n+p.strokes,0))+' strokes'
    : `${visible.length} of ${editions[collection].total} works`;
}
$('#groupBy').onchange=$('#artist').onchange=$('#form').onchange=renderGallery;
function route(){
  const id=location.hash.slice(1);
  if(Object.prototype.hasOwnProperty.call(editions,id)){
    chooseEdition(id);
    $('#gallery').scrollIntoView();
  } else if(!collection || !id) chooseEdition('begets');
}
// Native fragment links also work before the deferred scripts have loaded.
// Re-selecting the current collection does not fire hashchange.
for (const tab of document.querySelectorAll('.switch a, #nav a[href="#four-by-four"]')){
  tab.addEventListener('click',e=>{
    if(tab.hash===location.hash && !e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey){
      e.preventDefault();
      route();
    }
  });
}
window.addEventListener('hashchange',route);
route();

const picks=['begets-03','catchlight-05','begets-08','catchlight-04','begets-12','catchlight-06']
  .map(k=>plates.find(p=>p.key===k));
picks.splice(1,0,remixes[0]);
picks.push(remixes[14]);
let featured=0;
function feature(step){
  featured=(featured+step+picks.length)%picks.length;
  const p=picks[featured];
  const button=$('#feature');
  button.setAttribute('aria-label','Open '+p.title);
  const img=button.querySelector('img');
  img.src=p.view;
  img.alt=p.alt;
  $('#caption').innerHTML=`<span>${pad(featured+1)} / ${pad(picks.length)}</span><i>${p.title}</i> ${p.artist}`;
}
$('#earlier').onclick=()=>feature(-1);
$('#later').onclick=()=>feature(1);
$('#feature').onclick=()=>openViewer(picks,picks[featured]);
feature(0);

function openViewer(list,p){
  viewing=list;
  priorFocus=document.activeElement;
  viewer.showModal();
  showWork(list.indexOf(p));
}
function showWork(i){
  pos=(i+viewing.length)%viewing.length;
  const p=viewing[pos];
  const ed=editions[p.edition].title;
  const source=p.originalWork;
  $('#reveal').value=0;
  $('#original').hidden=true;
  $('#original').removeAttribute('src');
  $('#count').textContent=`${pad(pos+1)} / ${pad(viewing.length)}`;
  $('#prev').disabled=$('#next').disabled=viewing.length===1;
  $('#prev').hidden=$('#next').hidden=viewing.length===1;
  const size=p.mm.map(fmt).join(' × ');
  const link=(url,words)=>`<a href="${url}" download>${words} ${icon('down')}</a>`;
  $('#about').innerHTML=`
    <div class="eyebrow">${ed} &nbsp;/&nbsp; ${source?p.no+' · '+p.series:kind[p.kind]}</div>
    <h2 id="workTitle">${p.title}</h2>
    <p class="by">${p.artist}${p.theme?' &nbsp;·&nbsp; '+p.theme:''}</p>
    ${source?`<p class="credit">After <i>${source.title}</i> by ${source.artist}</p>`:''}
    <p class="quote">${p.label}</p>
    <dl><dt>Strokes</dt><dd>${fmt(p.strokes)}</dd>
        ${source?`<dt>Dips</dt><dd>${p.receipt.dips}</dd>`:''}
        <dt>Scan</dt><dd>${p.size.join(' × ')} px</dd>
        <dt>Print</dt><dd>${size} mm</dd>
        <dt>At print size</dt><dd>${p.ppi.toFixed(1)} ppi</dd></dl>
    <p>${p.process}</p>
    ${p.install?`<details><summary>Hanging instructions</summary><p>${p.install}</p></details>`:''}
    <div class="links">${link(p.png,source?'Remix PNG':'Original PNG')}${link(p.nib,source?'NIB score (.gz)':'NIB score')}${link(p.py,'Python source')}${p.pdf?link(p.pdf,'Wall PDF'):''}${source?link(source.png,'Original PNG')+link(source.nib,'Original NIB'):''}</div>`;
  full.alt=p.alt;
  stage.setAttribute('aria-label',p.title+'. Click to zoom or fit.');
  fit();
  $('.inside').scrollTop=0;
  $('#about').scrollTop=0;
}
function compare(){
  const amount=Number($('#reveal').value);
  const original=$('#original');
  original.hidden=isNative || !amount;
  if(!original.hidden){
    if(!original.hasAttribute('src')) original.src=viewing[pos].originalWork.view;
    original.style.clipPath=`inset(0 ${100-amount}% 0 0)`;
  }
  $('#reveal').setAttribute('aria-valuetext',amount+'% original');
}
$('#reveal').oninput=compare;
function fit(){
  isNative=false;
  $('#comparison').hidden=!viewing[pos].originalWork;
  compare();
  stage.classList.remove('native');
  actual.setAttribute('aria-pressed','false');
  actual.textContent='Actual pixels';
  full.removeAttribute('style');
  full.src=viewing[pos].view;
  stage.scrollTop=stage.scrollLeft=0;
}
function magnify(x=.5,y=.5){
  const p=viewing[pos];
  isNative=true;
  $('#comparison').hidden=$('#original').hidden=true;
  stage.classList.add('native');
  actual.setAttribute('aria-pressed','true');
  actual.textContent='Fit sheet';
  full.style.width=p.size[0]+'px';
  full.style.height=p.size[1]+'px';
  full.src=p.png;
  stage.scrollTo(p.size[0]*x-stage.clientWidth/2,p.size[1]*y-stage.clientHeight/2);
  $('.inside').scrollTop=0;
}
full.onclick=e=>{
  if(isNative) return fit();
  const [w,h]=viewing[pos].size;
  const r=full.getBoundingClientRect();
  const q=Math.min(r.width/w,r.height/h);
  magnify(.5+(e.clientX-r.left-r.width/2)/(w*q),.5+(e.clientY-r.top-r.height/2)/(h*q));
};
actual.onclick=()=>isNative?fit():magnify();
$('#prev').onclick=()=>showWork(pos-1);
$('#next').onclick=()=>showWork(pos+1);
$('#close').onclick=()=>viewer.close();
viewer.onclose=()=>{full.removeAttribute('src');$('#original').removeAttribute('src');priorFocus?.focus({preventScroll:true});};
document.addEventListener('keydown',e=>{
  if(!viewer.open){
    if(e.key==='Escape') navOpen(false);
    return;
  }
  if(e.target===stage && (e.key==='Enter'||e.key===' ')){
    e.preventDefault();actual.click();
  }
  if(e.target!==$('#reveal') && !isNative && ['ArrowLeft','ArrowRight'].includes(e.key) && viewing.length>1){
    e.preventDefault();
    showWork(pos+(e.key==='ArrowRight'?1:-1));
  }
});
const labButtons=[...document.querySelectorAll('.modes button')];
const studies=[
  {options:['0.12 N','0.48 N','0.95 N'],start:1,title:'One curve, three pressures',
   note:'A sable brush follows the same curve in 0.62 seconds. Change the peak force and watch the hairs spread. At low pressure, the paper breaks up the line.'},
  {options:['0.1 s','120 s'],start:0,title:'When does the wash arrive?',
   note:'On smooth Bristol, three waterfast lines sit to the left of three soluble ones. The pause starts after the last line. Watch the last two marks on the right as a goat brush crosses the sheet.'},
  {options:['Clock','Clock + entropy'],start:0,title:'Another bank of reeds',
   note:'The bank follows a fixed curve. Each reed has room to lean. The first impression uses the Unix clock. The second uses a new timestamp plus 16 bytes of system entropy.'},
  {options:['1','2','3','4','5','6'],start:5,title:'Six pulls from one dip',
   note:'Select a pull. The outline marks a 36 × 2.7 mm strip. INKWELL counts pixels darker than 55% of the blank paper’s brightness on the same scan.'}
];
function switchStudy(i){
  labButtons.forEach((b,j)=>b.setAttribute('aria-pressed',j===i));
  const controls=$('#options');
  controls.replaceChildren();
  const s=studies[i];
  s.options.forEach((text,j)=>{
    const b=document.createElement('button');
    b.textContent=text;
    b.setAttribute('aria-label',i===3?'Pull '+text:text);
    b.onclick=()=>readStudy(i,j);
    controls.append(b);
  });
  readStudy(i,s.start);
}
function readStudy(i,j){
  [...$('#options').children].forEach((b,k)=>b.setAttribute('aria-pressed',k===j));
  let src,score,line;
  const s=studies[i];
  const probe=$('#probe');
  probe.hidden=i!==3;
  if(i===0){
    const force=s.options[j].split(' ')[0];
    src='examples/pressure/f'+force;
    line=`duration=0.62s F=[0:0.01 0.34:${force} 0.55:${force} 1:0.01]`;
  } else if(i===1){
    src='examples/studies/'+(j?'cured':'instant');
    line='wait '+s.options[j].replace(' ','');
  } else if(i===2){
    score='examples/providence';
    src=score+(j?'-entropy':'');
    line='let h = rand(5mm, 20mm)   ·   let bend = rand(-4mm, 4mm)';
  } else {
    score='examples/papers/watercolor-cold';
    src='site/pulls';
    probe.style.top=((4+5*j-1.35)/33*100)+'%';
    const p=pulls[j];
    line=`Pull ${j+1}  /  ${p.dark_pct.toFixed(2)}% dark  /  ${fmt(p.dark_px)} of ${fmt(p.pixels)} pixels`;
  }
  $('#trial').src=src+'.png';
  $('#trial').alt=s.title+' — '+s.options[j];
  $('#score').href=(score||src)+'.nib';
  $('#reading').innerHTML=`<h3>${s.title}</h3><p>${s.note}</p><code>${line}</code>`;
}
labButtons.forEach((b,i)=>b.onclick=()=>switchStudy(i));
switchStudy(0);
$('#copy').onclick=async()=>{
  const text=$('#commands');
  let done=false;
  try {await navigator.clipboard.writeText(text.textContent);done=true;}
  catch{
    const sel=getSelection(), range=document.createRange();
    range.selectNodeContents(text);
    sel.removeAllRanges();
    sel.addRange(range);
    try{done=document.execCommand('copy');}catch{}
  }
  $('#copy').textContent=done?'Copied':'Select and copy';
  setTimeout(()=>$('#copy').textContent='Copy commands',2500);
};

// The project address can be inferred on standard GitHub Pages project hosts.
const hostMatch=location.hostname.match(/^([a-z0-9-]+)\.github\.io$/i);
const project=location.pathname.split('/')[1];
if(hostMatch && /^[\w.-]+$/.test(project) && project!=='index.html'){
  $('#repo').href='https://github.com/'+hostMatch[1]+'/'+project;
  $('#repo').hidden=false;
}
