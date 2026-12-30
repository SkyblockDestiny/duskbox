// Search, Continue watching, settings, sound, weather, wallpapers, tile editing. Loaded after index.html's own script.
const store=(k,v)=>{try{if(v===undefined)return localStorage[k];localStorage[k]=v}catch{}};
Object.assign(ICONS,{
 search:S('<circle cx="10.500" cy="10.500" r="6.500"/><path d="m15.500 15.500 5 5"/>'),
 prev:S('<path d="M19 5v14L9 12zM6 5v14" fill="currentColor"/>'),next:S('<path d="M5 5v14l10-7zM18 5v14" fill="currentColor"/>'),
 pause:S('<path d="M8 5v14M16 5v14" stroke-width="4"/>'),
 sun:S('<circle cx="12" cy="12" r="4.500" fill="currentColor"/><path d="M12 2v2.500M12 19.500V22M2 12h2.500M19.500 12H22M5 5l1.700 1.700M17.300 17.300 19 19M19 5l-1.700 1.700M6.700 17.300 5 19"/>'),
 moon:S('<path d="M20 14.500A8.500 8.500 0 0 1 9.500 4a8.500 8.500 0 1 0 10.500 10.500z" fill="currentColor"/>'),
 cloud:S('<path d="M7 18.500a4.500 4.500 0 0 1 0-9 5.500 5.500 0 0 1 10.500 1.200 4 4 0 0 1-.5 7.800z" fill="currentColor"/>'),
 fog:S('<path d="M4 8h16M6 12h12M4 16h16"/>'),
 rain:S('<path d="M7 14a4 4 0 0 1 0-8 5 5 0 0 1 9.500 1A3.500 3.500 0 0 1 17 14z" fill="currentColor"/><path d="m8 17-1 3M12.500 17l-1 3M17 17l-1 3"/>'),
 snow:S('<path d="M12 3v18M4.200 7.500l15.600 9M19.800 7.500l-15.600 9"/>'),
 storm:S('<path d="M7 13a4 4 0 0 1 0-8 5 5 0 0 1 9.500 1A3.500 3.500 0 0 1 17 13z" fill="currentColor"/><path d="m12.500 13-2.500 4.500h3.500L11.500 22"/>'),
 phone:S('<rect x="7" y="2.500" width="10" height="19" rx="2.500"/><path d="M11 18.500h2"/>'),
 eye:S('<path d="M2.500 12S6 5.500 12 5.500 21.500 12 21.500 12 18 18.500 12 18.500 2.500 12 2.500 12z"/><circle cx="12" cy="12" r="2.800"/>'),
 bell:S('<path d="M5 9.500v5h3.500L13 18.500v-13L8.500 9.500zM16.500 9a4.500 4.500 0 0 1 0 6"/>')
});
const el=(tag,cls,html)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(html!=null)e.innerHTML=html;return e};
const button=(cls,html,f)=>{const b=el('button',cls,html);b.onclick=f;return b};

// ---------- sounds ----------
let audio;
function snd(kind){
  if(store('sounds')=='off')return;
  try{
    audio??=new AudioContext();const t=audio.currentTime,o=audio.createOscillator(),g=audio.createGain(),[f,to,len,vol]={move:[520,480,.045,.025],open:[420,640,.11,.04],back:[520,360,.1,.035]}[kind];
    o.type='sine';o.frequency.setValueAtTime(f,t);o.frequency.exponentialRampToValueAtTime(to,t+len);
    g.gain.setValueAtTime(vol,t);g.gain.exponentialRampToValueAtTime(.0001,t+len);o.connect(g).connect(audio.destination);o.start(t);o.stop(t+len);
  }catch{}
}

// ---------- full-screen pages: search, settings, tile menu ----------
let viewClose=null,viewFrom=null,typing=null;
const inView=()=>B.classList.contains('view');
function view(title,body,{onclose,first}={}){
  if(!inView())viewFrom=sel;
  viewClose?.();viewClose=onclose||null;typing=null;
  B.classList.remove('panel');B.classList.add('view');
  const v=$('#view');v.replaceChildren(el('h2','',esc(title)),...body);v.scrollTop=0;
  pick(first||v.querySelector('button'));
}
function closeView(){
  viewClose?.();viewClose=null;typing=null;B.classList.remove('view');
  pick(viewFrom?.isConnected&&!viewFrom.closest('#panel,#view')?viewFrom:lastTile?.isConnected?lastTile:$('.tile'));
}
const setting=(icon,name,value,f)=>button('item',`${ICONS[icon]||''}<span>${esc(name)}</span><em>${esc(value)}</em>`,f);

// ---------- typing with a controller, a keyboard or the phone ----------
function typer(placeholder,onchange){
  const box=el('div','typed'),keys=el('div','keys');let text='',timer;
  const draw=()=>{box.textContent=text||placeholder;box.classList.toggle('empty',!text)};
  const put=t=>{text=t.slice(0,60);draw();clearTimeout(timer);timer=setTimeout(()=>onchange(text.trim()),260)};
  for(const c of 'abcdefghijklmnopqrstuvwxyz0123456789')keys.append(button('key',c,()=>put(text+c)));
  keys.append(button('key w','Space',()=>put(text+' ')),button('key w','Delete',()=>put(text.slice(0,-1))),button('key w','Clear',()=>put('')));
  draw();const wrap=el('div','typer');wrap.append(box,keys);
  return {wrap,first:keys.firstChild,type:e=>{if(e.key.length==1){put(text+e.key);return true}if(e.key=='Backspace'){put(text.slice(0,-1));return true}}};
}

// ---------- search ----------
let appList=[];
const tileOf=id=>document.querySelector(`.tile[data-id="${CSS.escape(id)}"]`);
function openSearch(){
  const out=el('div','results'),split=el('div','split');let asked=0;
  const t=typer('Search apps, movies and shows',async q=>{
    const mine=++asked;if(!q){out.replaceChildren();return}
    const s=q.toLowerCase(),apps=appList.filter(a=>a.name.toLowerCase().includes(s)||s.length>3&&a.sub.toLowerCase().includes(s)).sort((a,b)=>b.name.toLowerCase().startsWith(s)-a.name.toLowerCase().startsWith(s)).slice(0,4);
    const rows=apps.map(a=>button('hit',`<span class="pic" style="background:${esc(a.bg)};color:${esc(a.fg||'#fff')}">${a.icon||esc(a.name[0])}</span><span><b>${esc(a.name)}</b><small>App</small></span>`,()=>{const b=tileOf(a.id);closeView();if(b)launch(a,b)}));
    out.replaceChildren(...rows);
    const found=await api('search?q='+encodeURIComponent(q));if(mine!=asked||!Array.isArray(found))return;
    out.append(...found.map(i=>button('hit',`<span class="pic wide"${i.image?` style="background-image:url(/api/image/${esc(i.id)}/card)"`:''}></span><span><b>${esc(i.title)}</b><small>${esc([i.sub,i.kind=='Series'?'Series':''].filter(Boolean).join(' · '))}</small></span>`,()=>playItem(i))));
    if(!out.children.length)out.append(el('p','none','Nothing found'));
  });
  split.append(t.wrap,out);view('Search',[split],{first:t.first});typing=t;
}

// ---------- Continue watching ----------
let shelf=[];
async function loadShelf(){
  const s=await api('shelf');if(!Array.isArray(s)||JSON.stringify(s)==JSON.stringify(shelf))return;
  shelf=s;const box=$('#shelf'),at=sel?.classList.contains('card')?[...box.children].indexOf(sel):-1;
  box.replaceChildren(...s.map((i,n)=>{
    const b=button('card',`<div class="art" style="--bg:linear-gradient(135deg,hsl(${200+n*37} 34% 30%),hsl(${230+n*37} 40% 15%))"><img alt="" ${i.image?`src="/api/image/${esc(i.id)}/card"`:'hidden'}>${i.image?'':`<span>${esc(i.title)}</span>`}${i.progress?`<i style="--v:${i.progress}%"></i>`:''}</div>`,()=>playItem(i,b));
    b.setAttribute('aria-label',i.title);
    b.onpick=()=>{lastTile=b;B.classList.remove('deep','far');showShelf(true);$('#hero h1').textContent=i.title;$('#hero p').textContent=i.sub;backdrop(i.image?`/api/image/${i.id}/back`:null);hints()};
    return b}));
  if(at>=0)pick(box.children[Math.min(at,s.length-1)]||$('.tile'));
  else if(sel?.dataset.id=='jellyfin')sel.onpick();
}
const showShelf=on=>B.classList.toggle('shelf',on&&shelf.length>0);
async function playItem(i,from){
  if(inView())closeView();
  const art=(from||tileOf('jellyfin')||$('.tile')).querySelector('.art');
  show({name:i.title,bg:'#0b0d12'},art,'<p>Starting in Jellyfin…</p>');live='jellyfin';left=false;openedAt=Date.now();
  const r=await api('play',{id:i.id,at:i.at});
  if(r.error||r.demo){live=null;note(r.error||'This is a demo. On the TV PC, this starts playing in Jellyfin.')}
}

// ---------- pictures behind everything ----------
let backUrl='',photo=0,photos=0;
function backdrop(url){
  url=url||(wall=='Photos'&&photos?`/api/photo/${photo}`:'');if(url==backUrl)return;backUrl=url;
  const [a,b]=document.querySelectorAll('#pics img'),next=a.classList.contains('on')?b:a,was=next==a?b:a;
  if(!url){a.classList.remove('on');b.classList.remove('on');return}
  next.onload=()=>{if(backUrl==url){next.classList.add('on');was.classList.remove('on')}};next.src=url;
}
async function photoMode(){photos=wall=='Photos'?+await api('photos')||0:0;$('#wallNote').textContent=wall=='Photos'&&!photos?'Put pictures in the Pictures/Duskbox folder':'';if(!sel?.classList.contains('card'))backdrop(null)}
setInterval(()=>{if(photos>1&&!sel?.classList.contains('card')){photo=(photo+1)%photos;backdrop(null)}},45000);

// ---------- around the edges: weather, now playing, volume, sleep timer ----------
let seen={};
async function glance(full=B.classList.contains('panel')){
  const g=await api('glance'+(full?'?full=1':''));if(g.error)return;seen={...seen,...g};
  const w=g.weather;$('#weather').innerHTML=w?`${ICONS[w.sky]||''}${w.temp}°`:'';
  const p=g.playing;$('#nowPill').innerHTML=p?.on?`${ICONS.note}<span>${esc(p.title)}</span>`:'';$('#nowPill').hidden=!p?.on;
  $('#nowBox').hidden=!p;
  if(p){$('#nowTitle').textContent=p.title;$('#nowArtist').textContent=p.artist;$('[data-media="play-pause"]').innerHTML=p.on?ICONS.pause:ICONS.play}
  drawVolume();$('#sleepBtn').innerHTML=`Sleep timer<em>${g.sleep?g.sleep+' min':'Off'}</em>`;
  const o=$('#outBtn');o.hidden=!seen.output;if(seen.output)o.innerHTML=`Sound from<em>${esc(seen.output)}</em>`;
}
function drawVolume(){const v=seen.volume;$('#volBox').hidden=!v;if(v){$('#volBar').style.setProperty('--v',(v.muted?0:v.level)+'%');$('[data-vol="mute"]').textContent=v.muted?'Unmute':'Mute'}}
let hudAt;
async function volume(a){
  const v=await api('volume',{action:a});if(v.error)return;seen.volume=v;drawVolume();
  if(B.classList.contains('panel'))return;
  $('#hud').innerHTML=`${ICONS.bell}<i style="--v:${v.muted?0:v.level}%"></i>`;$('#hud').classList.add('on');clearTimeout(hudAt);hudAt=setTimeout(()=>$('#hud').classList.remove('on'),1500);
}
document.querySelectorAll('[data-vol]').forEach(b=>b.onclick=()=>volume(b.dataset.vol));
document.querySelectorAll('[data-media]').forEach(b=>b.onclick=()=>api('media',{action:b.dataset.media}).then(()=>setTimeout(glance,250)));
$('#outBtn').onclick=()=>api('output',{action:'next'}).then(()=>glance());
$('#sleepBtn').onclick=()=>{const steps=[0,15,30,60,90,120],now=seen.sleep||0,next=steps.find(s=>s>now)??0;api('sleep',{minutes:next}).then(()=>glance())};
$('#searchBtn').onclick=openSearch;

// ---------- Duskbox settings ----------
$('#prefs').onclick=()=>prefs();
async function prefs(at){
  const o=await api('options');if(o.error)return;
  const list=el('div','list'),on=store('sounds')!='off';
  list.append(
    setting('jellyfin','Jellyfin account',o.jellyfin||'Not connected',()=>o.jellyfin?confirmView('Disconnect Jellyfin?','Continue watching and library search will stop until you connect again.','Disconnect',()=>api('jellyfin',{action:'disconnect'}).then(()=>loadShelf())):connectJellyfin()),
    setting('phone','Phone remote',o.remote?'On':'Off',phoneRemote),
    setting('sun','Weather',o.weather||'Off',()=>o.weather?api('weather',{town:null}).then(()=>{glance();prefs(2)}):pickTown()),
    setting('bell','Menu sounds',on?'On':'Off',()=>{store('sounds',on?'off':'on');prefs(3)}),
    setting('eye','Home screen layout',o.hidden?`${o.hidden} hidden`:o.layout?'Changed':'Standard',()=>o.layout?confirmView('Reset the home screen?','Every app goes back to its usual place, and hidden apps return.','Reset',()=>api('layout',{layout:null}).then(rebuild)):tellView('Home screen layout',`Select any tile and press ${last=='pad'?'Y':'E'} to move or hide it.`)));
  view('Duskbox settings',[list],{first:list.children[at||0]});
}
const tellView=(title,text)=>view(title,[el('p','say',esc(text)),button('pill','OK',()=>prefs())]);
const confirmView=(title,text,yes,f)=>{const row=el('div','acts');row.append(button('pill','Cancel',()=>prefs()),button('pill',yes,()=>f().then(()=>prefs())));view(title,[el('p','say',esc(text)),row])};
async function connectJellyfin(){
  const r=await api('jellyfin',{action:'connect'});if(r.error)return tellView('Jellyfin',r.error);
  const timer=setInterval(async()=>{const s=await api('jellyfin',{action:'check'});
    if(s.name){clearInterval(timer);await loadShelf();tellView('Connected',`Signed in as ${s.name}. What you're watching now appears above the Jellyfin tile.`)}
    else if(s.error){clearInterval(timer);tellView('Jellyfin',s.error)}},2500);
  view('Connect Jellyfin',[el('p','say','On a phone or computer signed in to Jellyfin, open your profile, choose <b>Quick Connect</b> and enter:'),el('div','code',esc(r.code)),button('pill','Cancel',()=>prefs())],{onclose:()=>clearInterval(timer)});
}
function pickTown(){
  const out=el('div','results'),split=el('div','split');let asked=0;
  const t=typer('Type your town',async q=>{const mine=++asked,found=q?await api('towns?q='+encodeURIComponent(q)):[];if(mine!=asked||!Array.isArray(found))return;
    out.replaceChildren(...found.map(c=>button('hit',`<span><b>${esc(c.name)}</b><small>${esc(c.area)}</small></span>`,()=>api('weather',{town:c}).then(()=>{glance();prefs(2)}))))});
  split.append(t.wrap,out);view('Weather',[split],{first:t.first});typing=t;
}
async function phoneRemote(){
  const box=el('div','pair'),acts=el('div','acts');let phones=null;
  const draw=async()=>{const r=await api('remote',{action:'pair'});if(!box.isConnected&&phones!=null)return;
    if(r.error){box.innerHTML=`<p class="say">${esc(r.error)}</p>`;return}
    const joined=phones!=null&&r.phones>phones;phones=r.phones;
    box.innerHTML=`${r.qr?`<img alt="" src="data:image/svg+xml,${encodeURIComponent(r.qr)}">`:''}<div><p class="say">${joined?'<b>Phone connected.</b> Add another:':r.qr?'Scan with your phone’s camera, or open:':'On your phone, open:'}</p><p class="url">${esc(r.url)}</p><div class="code">${esc(r.code)}</div><p class="say small">Your phone must be on the same network. ${phones} connected.</p></div>`};
  acts.append(button('pill','Done',()=>prefs(1)),button('pill','Forget phones',()=>api('remote',{action:'forget'}).then(()=>phoneRemote())),button('pill','Turn off',()=>api('remote',{action:'off'}).then(()=>prefs(1))));
  await draw();const timer=setInterval(draw,3000);
  view('Phone remote',[box,acts],{onclose:()=>{clearInterval(timer);api('remote',{action:'close'})}});
}

// ---------- moving and hiding tiles ----------
let moving=null;
async function rebuild(id){
  appList=await api('apps');build(appList);
  if(!inView())pick(typeof id=='string'&&tileOf(id)||$('.tile'));state();
}
const saveLayout=()=>{const hidden=(saveLayout.hidden||[]);return api('layout',{layout:{home:appList.filter(a=>!a.more).map(a=>a.id),more:appList.filter(a=>a.more).map(a=>a.id),hidden}})};
async function editTile(){
  const id=lastTile?.dataset.id,a=appList.find(a=>a.id==id);if(!a||sel!=lastTile||moving||inView())return;
  const all=(await (await fetch('/api/hidden')).json().catch(()=>[]));saveLayout.hidden=Array.isArray(all)?all:[];
  const page=async f=>{f();await saveLayout();B.classList.remove('view');viewClose=null;rebuildAt(id)};
  const list=el('div','list');
  list.append(setting('more','Move','',()=>{closeView();moving=id;B.classList.add('moving');hints();loud()}),
    a.more?setting('screen','Put on the home screen','',()=>page(()=>{a.more=false})):setting('more','Move to More apps','',()=>page(()=>{a.more=true})),
    setting('eye','Hide','',()=>page(()=>{saveLayout.hidden.push(id);appList=appList.filter(x=>x!=a)})),
    setting('','Cancel','',closeView));
  view(a.name,[list]);
}
async function rebuildAt(id){
  const more=B.classList.contains('all');await rebuild(id);const t=tileOf(id);
  if(more){ // stay on More apps, unless the app just moved to the home screen
    if(t?.closest('#home')){B.classList.remove('all')}else{B.classList.remove('far','shelf');B.classList.add('deep');return pick(t||$('#all .tile')||$('.tile'))}
  }else if(t?.closest('#all')){pick($('.tile'));return}
  pick(t||$('.tile'));
}
function moveTile(dx,dy){
  const a=appList.find(a=>a.id==moving),page=appList.filter(x=>!!x.more==!!a.more),i=page.indexOf(a),j=i+dx+dy*5;
  if(j<0||j>=page.length||(dx&&Math.floor(i/5)!=Math.floor(j/5)))return;
  page.splice(i,1);page.splice(j,0,a);appList=[...page,...appList.filter(x=>!!x.more!=!!a.more)];build(appList);pick(tileOf(moving));
}
function moveDone(){const id=moving;moving=null;B.classList.remove('moving');saveLayout().then(()=>rebuildAt(id))}
