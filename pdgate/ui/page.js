const $=i=>document.getElementById(i),all=s=>[...document.querySelectorAll(s)];
// LIVE: страницу отдаёт окно программы на этом компьютере, ответы применяются сразу. Иначе файл открыт с диска и ответы копируются.
const LIVE=location.protocol==='http:';
function copy(t){const a=document.createElement('textarea');a.value=t;a.style.position='fixed';a.style.top='0';a.style.opacity='0';document.body.append(a);a.select();const ok=document.execCommand('copy');a.remove();return ok;}
let near0=null,cur='',whole='',last='',sent=false,foc='',grp=null,first=null,spotAt=null;const picks=new Map(),d=$('d');

// колонки таблиц
const boxes=all('.col input'),colText=()=>TAG+'колонки\n'+HEAD+all('[data-t]').map(s=>'\n['+s.dataset.t+']\n'+[...s.querySelectorAll('input')].map(i=>(i.checked?'+ ':'- ')+i.dataset.c+'\n').join('')).join('');
const cols0=boxes.map(b=>b.checked).join(),colsNew=()=>boxes.map(b=>b.checked).join()!==cols0;
if(boxes.length){const pick=f=>{boxes.forEach(b=>b.checked=f(b));draw();};
 $('safe').onclick=()=>pick(b=>b.dataset.safe==='1');$('every').onclick=()=>pick(()=>true);$('none').onclick=()=>pick(()=>false);
 boxes.forEach(b=>b.onchange=()=>draw());$('cc').onclick=()=>send(false);}

const guess=v=>/^[А-Яа-яЁё-]{3,}$/.test(v)||/^[A-ZÀ-Ž][a-zà-ž'-]{2,}$/.test(v)?v+';ФИО':v;
// откуда отметка, сколько мест задела и какой тип: по этим числам видно, что программа пропускает
const from=(el,n,t)=>'\t'+(el?.closest?.('.file')?.dataset.f||'')+'\t'+n+'\t'+t,inDocs=q=>Math.max(1,q.filter(x=>x.closest('.file')).length),kindOf=g=>((g?.title||g?.textContent||'').match(/\[([А-ЯA-Z_]+)_\d+[^\]]*\]$/)||[])[1]||'',typeOf=l=>l.split(';')[1]||'СЛОВАРЬ';
// слова одного куска текста по порядку: из них складываются группа и якорь «только здесь»
const sq=s=>(s.match(/[A-Za-zА-Яа-яЁё0-9]/g)||[]).join('').toLowerCase().replace(/ё/g,'е'),wordOf=x=>x.tagName==='U'?x.dataset.p:x.dataset.p||x.dataset.w||x.textContent,cache=new Map();
function chunks(f){if(cache.has(f))return cache.get(f);const pg=[...f.querySelectorAll('.pg')],out=[];
 if(pg.length)pg.forEach(p=>{const by=new Map();p.querySelectorAll('[data-k]').forEach(x=>{if(!by.has(x.dataset.k))by.set(x.dataset.k,new Map());const q=by.get(x.dataset.k),i=+x.dataset.x;if(!q.has(i))q.set(i,[]);q.get(i).push(x);});
  [...by.keys()].sort((a,b)=>a-b).forEach(k=>out.push([...by.get(k)].sort((a,b)=>a[0]-b[0]).map(([,els])=>({els,w:wordOf(els[0])}))));});
 else f.querySelectorAll('.step pre').forEach(p=>out.push([...p.querySelectorAll('a,u,mark')].filter(x=>!(x.tagName==='MARK'&&x.querySelector('u'))).map(x=>({els:[x],w:wordOf(x)}))));
 cache.set(f,out);return out;}
function spot(el){const f=el?.closest?.('.file');if(!f)return null;for(const c of chunks(f)){const i=c.findIndex(x=>x.els.includes(el));if(i>=0)return{f,c,i};}return null;}
function anchor(p,i,j){const all=chunks(p.f).map(c=>c.map(x=>sq(x.w))),ci=chunks(p.f).indexOf(p.c),flat=all.map(c=>c.join('')),at=all[ci].slice(0,i).join('').length,w=all[ci].slice(i,j+1).join(''),S=flat[ci],l=S.slice(Math.max(0,at-40),at),r=S.slice(at+w.length,at+w.length+40),pat=l+w+r;
 let total=0,n=0;flat.forEach((s,k)=>{for(let q=s.indexOf(pat);q>=0;q=s.indexOf(pat,q+1)){total++;if(k===ci&&q===at-l.length)n=total;}});return n?n+'/'+total+';'+l+';'+r:null;}
// слова файла подряд от одного места до другого: фраза может перейти в следующий абзац
const MANY=30,line=f=>chunks(f).flatMap(c=>c.map((x,i)=>({x,c,i})));
function phrase(f,a,b){const q=line(f),n=x=>q.findIndex(w=>w.x.els.includes(x)),[i,j]=[n(a),n(b)].sort((x,y)=>x-y);if(i<0)return null;const w=q.slice(i,j+1);
 return{els:w.flatMap(y=>y.x.els),el:w[0].x.els[0],i:w[0].i,j:w.at(-1).i,one:w[0].c===w.at(-1).c,n:w.length,text:w.map(y=>y.x.w).filter(Boolean).join(' ')};}
const file=f=>f.dataset.f.replaceAll(';','%3B');
// где действует отметка: везде, в этом документе, только здесь
function scope(k,mode){const p=picks.get(k);if(!p?.at)return;const{at}=p,open=p.kind==='НЕТ',inF=x=>at.f.contains(x),on=mode==='all'?p.all:mode==='doc'?p.all.filter(inF):at.c.slice(at.i,at.j+1).flatMap(x=>x.els);
 p.mode=mode;p[open?'back':'els']=on;
 p.lines=mode==='all'?p.base:mode==='doc'?['~ДОКУМЕНТ;'+file(at.f)+';'+p.kind+';;;;'+p.full]:['~ЗДЕСЬ;'+file(at.f)+';'+p.kind+';'+p.where+';'+at.c.slice(at.i,at.j+1).map(x=>x.w).join(' ')];
 p.tail=from(at.f,mode==='here'?1:inDocs(on),p.t);}
function focus(k,el,full,kind,i,j,t,one=true){const p=picks.get(k),s=spot(el);foc='';if(!p||!s)return;p.at={...s,i:i??s.i,j:j??s.i};p.where=one?anchor(s,p.at.i,p.at.j):null;p.kind=kind;p.full=full;p.t=t;p.base=p.lines;p.all=[...(kind==='НЕТ'?p.back:p.els)];p.mode='all';foc=k;}
const bare=k=>k.replaceAll('\u200b',''),suffix=p=>p.mode==='doc'?' (в документе)':p.mode==='here'?' (только здесь)':'',freeKey=k=>{while(picks.has(k))k+='\u200b';return k;},holder=el=>[...picks].reverse().find(([,p])=>p.els.includes(el)||p.mode&&p.mode!=='all'&&p.back?.includes(el))?.[0];
const TYPES=[['tp','ФИО'],['tk','КОМПАНИЯ'],['tm','СУММА'],['to','СЛОВАРЬ']],SCOPES=[['s1','all'],['s2b','doc'],['s3','here']];
SCOPES.forEach(([i,m])=>$(i).onclick=()=>{scope(foc,m);draw();if(picks.has(foc))say(foc,picks.get(foc));});
TYPES.forEach(([i,t])=>$(i).onclick=()=>{const p=picks.get(foc);if(!p)return;p.kind=p.t=t;p.base=[p.full+(t==='СЛОВАРЬ'?'':';'+t)];scope(foc,p.mode);draw();});
$('po').onclick=()=>{if(foc)off(foc);foc='';first=null;draw();};
const clearGrp=()=>{grp?.els.forEach(x=>x.classList.remove('grp'));grp=null;},unselect=()=>{cur='';getSelection().removeAllRanges();};
let down=null;d.addEventListener('mousedown',e=>{const pg=e.target.closest('.pg');down=pg&&!e.shiftKey?{pg,x:e.clientX,y:e.clientY}:null;if(e.shiftKey||pg)e.preventDefault()});
function off(k){picks.delete(k);}
// слова под выделением мышью: берём их целиком, даже если мышь захватила половину слова или подпись метки
function under(r){const n=r.commonAncestorContainer,f=(n.nodeType===3?n.parentElement:n).closest('.file');if(!f)return null;
 const over=el=>{const e=document.createRange();e.selectNodeContents(el);if(r.compareBoundaryPoints(Range.START_TO_END,e)<=0||r.compareBoundaryPoints(Range.END_TO_START,e)>=0)return false;
  if(r.compareBoundaryPoints(Range.START_TO_START,e)>0)e.setStart(r.startContainer,r.startOffset);if(r.compareBoundaryPoints(Range.END_TO_END,e)<0)e.setEnd(r.endContainer,r.endOffset);return!!String(e).trim();};
 const q=line(f).flatMap(w=>w.x.els).filter(over);if(q.length)return phrase(f,q[0],q.at(-1));
 const s=String(r).trim(),els=[...f.querySelectorAll('.v a,.fname a,.grid td')].filter(x=>over(x)&&(x.tagName!=='TD'||x.textContent.trim()===s));return els.length?{els}:null;}
// на картинке страницы текста нет: фразу задают слова, где мышь нажали и где отпустили
const nearest=(pg,x,y)=>{let best=null,far=1e9;pg.querySelectorAll('[data-k]').forEach(e=>{const r=e.getBoundingClientRect(),q=Math.hypot(Math.max(r.left-x,0,x-r.right),3*Math.max(r.top-y,0,y-r.bottom));if(q<far){far=q;best=e;}});return best;};
// куски с этим значением: отдельные слова, если они есть, иначе весь кусок
const parts=w=>[...d.querySelectorAll('mark[data-w]')].filter(x=>x.dataset.w===w).flatMap(x=>{const u=[...x.querySelectorAll('u')];return u.length?u:[x];});
$('all').onclick=()=>{const w=last;last='';foc='';[...picks].forEach(([k,p])=>{if(p.w===w)off(k);});const back=parts(w);picks.set('открыть: '+w,{els:[],back,lines:['-'+w],w,tail:from(back[0],inDocs(back),kindOf(back[0]?.closest('mark')))});draw();};
d.addEventListener('click',ev=>{
 if(ev.target.closest('button,label,summary'))return;
 const hit=ev.target.closest('a,u,mark'),s0=hit&&spot(hit);if(hit)spotAt=hit;
 if(ev.shiftKey&&s0&&first&&first.f===s0.f){   // группа: от первого нажатого слова до этого
  const g=phrase(s0.f,first.c[first.i].els[0],hit);
  if(g.n>1){if(g.n>MANY){tell(LONG);return;}if(first.k&&picks.has(first.k))off(first.k);clearGrp();cur=g.text;whole='';near0=hit;grp=g;grp.els.forEach(x=>x.classList.add('grp'));foc='';draw();return;}}
 const was=hit&&holder(hit);if(was){off(was);foc='';first=null;draw();return;}
 const before=new Set(picks.keys());setTimeout(()=>{const k=[...picks.keys()].find(x=>!before.has(x))||'';if(s0)first={...s0,k};});
 const g=ev.target.closest('mark[data-w]');if(g&&String(getSelection()).trim())return;
 if(g){const pe=ev.target.closest('[data-p]'),p=pe?.dataset.p;if(!p&&g.querySelector('u'))return;let k='открыть: '+(p?p+' (из «'+g.dataset.w+'»)':g.dataset.w),same=parts(g.dataset.w).filter(x=>!p||x.dataset.p===p);last=p?g.dataset.w:'';
  const full='открыть: '+g.dataset.w;
  if(p&&picks.has(full)){   // открыт весь кусок, нажали на слово: прячем его обратно, остальные слова остаются открытыми
   off(full);foc='';const w=g.dataset.w,all=parts(w);
   [...new Set(all.map(x=>x.dataset.p))].filter(q=>q!==p).forEach(q=>{const back=all.filter(x=>x.dataset.p===q);picks.set('открыть: '+q+' (из «'+w+'»)',{els:[],back,lines:['-'+q+';ИЗ;'+w],w,tail:from(g,inDocs(back),kindOf(g))});});
   draw();return;}
  if(picks.has(k)&&(picks.get(k).mode||'all')==='all'){off(k);foc='';}else{k=freeKey(k);picks.set(k,{els:[],back:same,lines:['-'+(p?p+';ИЗ;':'')+g.dataset.w],w:g.dataset.w,tail:from(g,inDocs(same),kindOf(g))});focus(k,ev.target.closest('u,mark'),(p?p+';ИЗ;':'')+g.dataset.w,'НЕТ',null,null,kindOf(g));}
  draw();return;}
 const a=ev.target.closest('a,mark.no'),v=ev.target.closest('.v[data-v]');if(!a&&!v){if(foc){foc='';draw();}return;}if(String(getSelection()).trim())return;
 const el=v||a;let k=v?[...v.childNodes].map(x=>x.tagName==='S'?'…':x.tagName==='I'?'':x.textContent).join('').trim():a.textContent;
 if(picks.has(k)&&(picks.get(k).mode||'all')==='all'){off(k);foc='';}else{const word=k;k=freeKey(k);const els=v?[v]:[...d.querySelectorAll('a,mark.no')].filter(x=>x.textContent===word),lines=v?JSON.parse(v.dataset.v):[guess(word)];foc='';picks.set(k,{els,lines,tail:from(el,v?1:inDocs(els),typeOf(lines[0]))});if(!v)focus(k,a,word,typeOf(lines[0]),null,null,typeOf(lines[0]));}
 draw();
});
document.addEventListener('mouseup',ev=>{const from0=down;down=null;
 if(from0&&Math.hypot(ev.clientX-from0.x,ev.clientY-from0.y)>6){const a=nearest(from0.pg,from0.x,from0.y),b=nearest(from0.pg,ev.clientX,ev.clientY),g=a&&phrase(from0.pg.closest('.file'),a,b);
  if(g&&g.n>1){if(g.n>MANY){tell(LONG);return;}clearGrp();cur=g.text;whole='';near0=b;spotAt=b;grp=g;g.els.forEach(x=>x.classList.add('grp'));foc='';first=null;draw();return;}}
 if(ev.target.closest('#pop,button,aside,nav,header')||ev.shiftKey)return;const s=ev.target.closest('.file')?String(getSelection()).trim().replace(/\s+/g,' '):'';const had=cur;cur=s;
 const near=n=>(n?.nodeType===3?n.parentElement:n)?.closest?.('mark[data-w]'),sel=getSelection(),a=cur&&near(sel.anchorNode);near0=ev.target;const b=cur&&near(sel.focusNode);whole=a&&a===b?a.dataset.w:'';if(whole){cur=cur.replace(/\s*\[[^\]]*\]?/g,'').trim();if(!whole.includes(cur))cur='';}
 if(cur){foc='';clearGrp();spotAt=sel.getRangeAt(0);if(!whole){grp=under(spotAt);if(grp?.text)cur=grp.text;if(grp?.n>MANY||cur.length>300){grp=null;cur='';tell(LONG);}else if(!grp&&cur.includes('спрятано'))cur='';}}if(cur||had)draw();});
const put=x=>{if(cur){const g=grp,els=g?[...g.els]:[];if(g)[...picks].forEach(([q,p])=>{if(p.els.length===els.length&&p.els.every((e,i)=>e===els[i]))off(q);});const k=freeKey(cur);picks.set(k,{els,lines:[cur+x],tail:from(near0,1,typeOf(cur+x))});if(g?.el)focus(k,g.el,cur,typeOf(cur+x),g.i,g.j,typeOf(cur+x),g.one);}unselect();first=null;draw();};
$('v').onclick=()=>{if(cur)picks.set('открыть: '+cur+(cur===whole?'':' (из «'+whole+'»)'),{els:[],lines:['-'+cur+(cur===whole?'':';ИЗ;'+whole)],tail:from(near0,1,'')});unselect();draw();};
$('p').onclick=()=>put(';ФИО');$('k').onclick=()=>put(';КОМПАНИЯ');$('m').onclick=()=>put(';СУММА');$('o').onclick=()=>put('');

// одно лицо, прежние связки и отметки целого файла
const ties=()=>all('.who input').filter(x=>x.checked);
const tie=(kind,word)=>{const q=ties();if(!q.length)return;const k=word+': '+q.map(x=>x.dataset.s).join(' = ');picks.set(k,{els:[],lines:['='+kind+';'+q.map(x=>x.dataset.m).join(';')]});q.forEach(x=>x.checked=false);wn();draw();};
const wn=()=>{const n=ties().length;$('wn').textContent=n?'Отмечено: '+n:'';$('w1').disabled=$('w2').disabled=!n;$('w1').textContent=n>1?'Это один человек':'Это человек';$('w2').textContent=n>1?'Это одна компания':'Это компания';};
if($('w1')){$('w1').onclick=()=>tie('ФИО','человек');$('w2').onclick=()=>tie('КОМПАНИЯ','компания');all('.who input').forEach(x=>x.onchange=wn);wn();
 $('wf').oninput=()=>{const q=$('wf').value.toLowerCase();all('.who label').forEach(l=>l.hidden=!!q&&!l.querySelector('input').checked&&!l.textContent.toLowerCase().includes(q));};}
all('.old button').forEach(b=>b.onclick=()=>{const k=b.dataset.k;if(picks.has(k))off(k);else picks.set(k,{els:[],lines:[b.dataset.l]});draw();});

// прочитанное и ответы: помним только отпечатки, без текста. Изменился кусок, его надо смотреть заново
const steps=all('.step:not(.doubts)'),files=all('.file'),quest=all('.q2'),KEY='pdgate:'+NAME,H=new Set(SEEN);
if(!LIVE)try{JSON.parse(localStorage.getItem(KEY)||'[]').forEach(h=>H.add(h))}catch(e){}
const read=s=>H.has(s.dataset.h),word=q=>q.querySelector('.t').firstElementChild,picked=q=>word(q).matches('.hid,.back'),solved=q=>picked(q)||H.has(q.dataset.i);
// страницу проверяли прежней версией, где вопросов справа не было: прочитано всё, значит, и они просмотрены
if(!H.has('v2')){if(steps.length&&steps.every(read)||all('.doubts').some(read))quest.forEach(q=>H.add(q.dataset.i));H.add('v2');}
let wait=0;const keep=()=>{const h=[...H];if(LIVE){clearTimeout(wait);wait=setTimeout(()=>post('/seen',{seen:h}).catch(()=>{}),300);}else try{localStorage.setItem(KEY,JSON.stringify(h))}catch(e){}};
const post=async(url,body)=>{const r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});if(!r.ok)throw Error(r.status);return r.json();};
quest.forEach(q=>q.onclick=e=>{const a=e.target.closest('button')?.dataset.a,w=word(q);if(!a)return;if(a==='see')return find(q);
 const red=w.tagName==='A',want=red?a==='hide':a==='open';getSelection().removeAllRanges();hold=true;if(want!==picked(q)){silent=!want;w.click();foc='';}
 if(want)H.add(red?q.dataset.i:q.dataset.o);else H.add(q.dataset.i);if(want&&red)H.delete(q.dataset.i);if(!red&&want)H.delete(q.dataset.i);hold=false;draw();
 const n=quest.find(x=>!x.hidden&&!solved(x));if(n)n.scrollIntoView({block:'nearest'});});
$('rest').onclick=()=>{quest.filter(q=>!q.hidden&&!solved(q)).forEach(q=>H.add(q.dataset.i));draw();};
function find(q){const w=sq(word(q).dataset.w||word(q).textContent),here=files.filter(f=>q.dataset.f.split(',').includes(String(files.indexOf(f))));here.sort((a,b)=>b.classList.contains('on')-a.classList.contains('on'));
 for(const f of here){const m=[...f.querySelectorAll('.step mark.no,.step mark[data-w],.pg a.no')],x=m.find(x=>sq(x.dataset.w||x.textContent)===w)||m.find(x=>x.tagName==='A'&&w.startsWith(sq(x.textContent)));if(x){show(f.id,false);flash(x);return;}}}
const flash=x=>{x.scrollIntoView({block:'center'});x.classList.remove('flash');void x.offsetWidth;x.classList.add('flash');};

// какой лист открыт
let pane='';const navs=all('nav button');
function show(id,top=true){if(id!==pane)$('toast').hidden=true;pane=id;all('.file,.pane').forEach(x=>x.classList.toggle('on',x.id===id));navs.forEach(b=>b.setAttribute('aria-current',b.dataset.go===id));try{sessionStorage.setItem(KEY+':at',id)}catch(e){}foc='';draw();if(top)scrollTo(0,0);}
all('[data-go]').forEach(b=>b.onclick=()=>show(b.dataset.go));
function next(s){H.add(s.dataset.h);draw();const n=steps.slice(steps.indexOf(s)+1).find(x=>!read(x))||steps.find(x=>!read(x));if(!n)return;const f=n.closest('.file').id;if(f!==pane)show(f);if(n!==n.closest('.file').querySelector('.step')||f===s.closest('.file').id)n.scrollIntoView({block:'start'});}
steps.forEach(s=>s.querySelector('.next').onclick=()=>next(s));
document.addEventListener('keydown',ev=>{if(ev.key==='Escape'){if(!$('veil').hidden)return;foc='';unselect();draw();return;}if(ev.target.matches('input:not([type=checkbox]),textarea')||!$('veil').hidden)return;
 if((ev.ctrlKey||ev.metaKey)&&ev.code==='KeyZ'){ev.preventDefault();undo();return;}
 if(ev.key==='ArrowRight'&&!ev.ctrlKey&&!ev.altKey){const s=steps.find(x=>{const r=x.getBoundingClientRect();return r.height&&r.top<innerHeight/2&&r.bottom>=innerHeight/2;})||steps.find(x=>x.closest('.file').id===pane&&!read(x));if(s){ev.preventDefault();next(s);}}});
const shift=on=>$('pop').classList.toggle('through',on);document.addEventListener('keydown',e=>{if(e.key==='Shift')shift(true)});document.addEventListener('keyup',e=>{if(e.key==='Shift')shift(false)});addEventListener('blur',()=>shift(false));
const view=ai=>{document.body.classList.toggle('ai',ai);$('va').setAttribute('aria-pressed',!ai);$('vb').setAttribute('aria-pressed',ai);};$('va').onclick=()=>view(false);$('vb').onclick=()=>view(true);

// отмена: снимок делается сам, когда меняются отметки или прочитанное
const hist=[];let snap=null,undoing=false,silent=false,hold=false;
const shot=()=>({sig:JSON.stringify([[...picks].map(([k,p])=>[k,p.lines]),[...H],boxes.map(b=>b.checked)]),p:[...picks].map(([k,p])=>[k,{...p}]),h:[...H],c:boxes.map(b=>b.checked)});
function undo(){const s=hist.pop();if(!s)return;undoing=true;picks.clear();s.p.forEach(([k,p])=>picks.set(k,p));H.clear();s.h.forEach(h=>H.add(h));boxes.forEach((b,i)=>b.checked=s.c[i]);foc='';first=null;unselect();$('toast').hidden=true;draw();undoing=false;}
$('undo').onclick=$('tu').onclick=undo;let tt=0;
const LONG='Это слишком длинный кусок. Отметьте его частями, до '+MANY+' слов.';
function tell(text,undoable=false){$('tt').textContent=text;$('tu').hidden=!undoable;$('toast').hidden=false;clearTimeout(tt);tt=setTimeout(()=>$('toast').hidden=true,5000);}
const named=k=>bare(k).startsWith('открыть: ')?bare(k).slice(9).replace(/^(.*) \(из «(.*)»\)$/,'$1» из «$2'):bare(k);
function say(k,p){const tied=k.match(/^(человек|компания): (.*)$/);tell(k.startsWith('открыть: ')?'«'+named(k)+'» останется видимым'+suffix(p):tied?(tied[2].includes(' = ')?'Соединено: ':'Теперь это '+tied[1]+': ')+tied[2]:p.els.length||!/^[а-я ]+: /.test(k)?'«'+bare(k)+'» спрятано'+(suffix(p)||' везде'):bare(k),true);}
const left=()=>({q:quest.filter(q=>!solved(q)),s:steps.filter(s=>!read(s))}),dirty=()=>!!picks.size||colsNew();

function draw(){
 if(hold)return;
 all('.hid').forEach(x=>x.classList.remove('hid'));all('mark.back,u.back').forEach(x=>x.classList.remove('back'));   // подсветка всегда по списку отметок
 picks.forEach(p=>{p.els.forEach(x=>x.classList.add('hid'));(p.back||[]).forEach(x=>x.classList.add('back'));});
 const now=shot();if(snap&&now.sig!==snap.sig){if(!undoing){hist.push(snap);const old=new Set(snap.p.map(x=>x[0])),add=[...picks].filter(([k])=>!old.has(k)).pop();const gone=snap.p.filter(([k])=>!picks.has(k)).pop();if(silent)$('toast').hidden=true;else if(add)say(...add);else if(gone)tell('Отметка снята: «'+named(gone[0])+'»',true);}keep();}snap=now;silent=false;$('undo').disabled=!hist.length;
 if(!cur)clearGrp();
 // ответы и вопросы справа
 const at=String(files.findIndex(f=>f.id===pane)),{q,s}=left();let mine=0;
 quest.forEach(x=>{const ok=solved(x),pk=picked(x),hide=word(x).tagName==='A'?pk:!pk;x.hidden=!x.dataset.f.split(',').includes(at);x.classList.toggle('done',ok);mine+=!x.hidden&&!ok;x.querySelector('[data-a=hide]').setAttribute('aria-pressed',ok&&hide);x.querySelector('[data-a=open]').setAttribute('aria-pressed',ok&&!hide);});
 const inFile=at!=='-1';$('tip').hidden=!inFile;$('qh').textContent=!inFile?q.length?'Вопросы программы: '+q.length:'На вопросы вы ответили':mine?'Программа сомневается: '+mine:quest.some(x=>!x.hidden)?'На вопросы вы ответили':'Вопросов к этому файлу нет';$('rest').hidden=mine<2;$('qo').textContent=!inFile?q.length?'Они справа от текста: откройте файл слева.':'':q.length>mine?'В других файлах ещё вопросов: '+(q.length-mine):'';
 $('got').hidden=!dirty();$('gn').textContent=picks.size+(colsNew()?1:0);$('list').replaceChildren(...[...picks].slice(-12).reverse().map(([k,p])=>{const b=document.createElement('button');b.className='pick';b.textContent=bare(k).replace(/^открыть: /,'видно: ')+suffix(p)+'\u00a0✕';b.title='Убрать отметку';b.onclick=()=>{off(k);foc='';draw();};return b;}));
 if(colsNew()){const b=document.createElement('button');b.className='pick';b.textContent='колонки: открыто '+boxes.filter(x=>x.checked).length+' из '+boxes.length+'\u00a0✕';b.title='Вернуть как было';b.onclick=()=>{const was=cols0.split(',');boxes.forEach((x,i)=>x.checked=was[i]==='true');draw();};$('list').prepend(b);}
 all('.old button').forEach(x=>x.classList.toggle('on',picks.has(x.dataset.k)));
 if(boxes.length)$('n').textContent='Открыто колонок: '+boxes.filter(b=>b.checked).length+' из '+boxes.length;
 // ход проверки
 const total=quest.length+steps.length,done=total-q.length-s.length;$('pb').style.width=(total?100*done/total:100)+'%';$('pt').textContent=total?done+' из '+total:'проверять нечего';
 steps.forEach(x=>x.classList.toggle('seen',read(x)));
 files.forEach((f,i)=>{const a=[...f.querySelectorAll('.step')],k=a.filter(read).length,o=quest.filter(x=>x.dataset.f.split(',').includes(String(i))&&!solved(x)).length,t=k===a.length&&!o?'✓':a.length>1?k+' из '+a.length:'';all('[data-go="'+f.id+'"] .st').forEach(x=>x.textContent=t);});
 const ready=!q.length&&!s.length;$('go').classList.toggle('main',ready);$('go').textContent=ready?LIVE?'Готово: отдать ИИ':'Готово':'Дальше: осталось '+(q.length+s.length);
 // выбор рядом со словом
 const p=picks.get(foc);$('pop').hidden=!p&&!cur;$('toast').classList.toggle('wait',!$('pop').hidden);if(!p&&!cur)return;
 $('sel').hidden=!cur;$('so').hidden=!whole;$('sh').hidden=!!whole;$('ed').hidden=!!cur;$('sw').textContent=cur||bare(foc).replace(/^открыть: /,'');$('ps').textContent=cur?whole?'Оставить видимым?':'Что это? Спрячем одной меткой.':p.kind==='НЕТ'?'Останется видимым':'Будет спрятано';
 if(p&&!cur){$('ty').hidden=p.kind==='НЕТ';TYPES.forEach(([i,t])=>$(i).classList.toggle('on',p.kind===t));SCOPES.forEach(([i,m])=>$(i).classList.toggle('on',p.mode===m));$('s3').disabled=!p.where;
  if(![...picks.values()].some(x=>x.w===last&&x.lines[0].includes(';ИЗ;')))last='';$('all').hidden=!last;$('all').textContent='Открыть всё «'+last+'»';
  const more=p.kind==='НЕТ'||p.mode==='all'?0:[...d.querySelectorAll('pre a,pre mark.no,.pg a')].filter(x=>sq(x.textContent)===sq(p.full)&&!p.els.includes(x)).length;$('sn').textContent=more?'В других местах останется видно: '+more+'. По ним спрятанное легко угадать.':'';}
 const rs=spotAt instanceof Range?[...spotAt.getClientRects()].filter(x=>x.width):spotAt?.isConnected?[spotAt.getBoundingClientRect()]:[],r=rs.at(-1);
 if(r){const e=$('pop'),h=e.offsetHeight,w=e.offsetWidth,W=document.documentElement.clientWidth,low=innerHeight-8,top0=rs[0].top,below=r.bottom+8+h<=low,above=top0-8-h>=70;
  const right=Math.max(...rs.map(x=>x.right))+12,left0=Math.min(...rs.map(x=>x.left))-w-12,side=right+w<=W-8?right:left0>=8?left0:null;
  const x=below||above||side===null?Math.max(8,Math.min(r.left,W-w-8)):side,y=below?r.bottom+8:above?top0-h-8:Math.max(70,Math.min(r.top,low-h));
  e.style.left=x+scrollX+'px';e.style.top=y+scrollY+'px';}
}

// отправка ответов
const answers=()=>(colsNew()?colText()+'\n':'')+(picks.size?TAG+'словарь\n'+[...new Set([...picks.values()].flatMap(p=>p.lines.map(l=>l+(p.tail||''))))].join('\n')+'\n':'');
const veil=id=>{$('veil').hidden=!id;['busy','fin','byhand','fail'].forEach(x=>$(x).hidden=x!==id);if(id&&id!=='busy')$(id).querySelector('button')?.focus();};
function byHand(){const t=answers();$('dirty').hidden=!t;$('clean').hidden=!!t;if(t){const ok=copy(t);$('hand').hidden=ok;$('hand').value=ok?'':t;sent=ok;}veil('byhand');if(t&&!$('hand').hidden)$('hand').select();}
async function send(done){foc='';unselect();draw();if(!LIVE)return byHand();veil('busy');clearTimeout(wait);
 try{const r=await post('/done',{text:answers(),seen:[...H],done,stamp:STAMP});sent=true;if(r.state==='ok'){$('fn').textContent=r.files;veil('fin');}else{try{sessionStorage.setItem(KEY+':note',r.note||'')}catch(e){}location.reload();}}
 catch(e){sent=false;$('why').textContent=/^\d+$/.test(e.message)?'Программа не смогла применить ответы. Причина написана в её окне.':'Окно программы закрыто, поэтому ответы не дошли.';veil('fail');}}
$('go').onclick=()=>{const{q,s}=left(),at=String(files.findIndex(f=>f.id===pane));if(!q.length&&!s.length)return send(true);
 const here=q.find(x=>x.dataset.f.split(',').includes(at));if(here){flash(here);return;}
 if(s.length){const n=s.find(x=>x.closest('.file').id===pane)||s[0];show(n.closest('.file').id,false);n.scrollIntoView({block:'start'});return;}
 show(files[+q[0].dataset.f.split(',')[0]].id);flash(q[0]);};
$('now').onclick=()=>send(false);all('.shut').forEach(b=>b.onclick=()=>veil(''));$('again').onclick=byHand;
addEventListener('beforeunload',e=>{if(dirty()&&!sent)e.preventDefault()});
$('now').textContent=LIVE?'Применить и продолжить':'Скопировать ответы';if($('cc'))$('cc').textContent=LIVE?'Применить колонки':'Скопировать колонки';
let at='',note='';try{at=sessionStorage.getItem(KEY+':at')||'';note=sessionStorage.getItem(KEY+':note')||'';sessionStorage.removeItem(KEY+':note')}catch(e){}
if(note){$('note').textContent=note;$('note').hidden=false;}
const start=steps.find(s=>!read(s))?.closest('.file').id||files[0]?.id||navs[0]?.dataset.go;show(!note&&at&&$(at)?at:start);keep();
