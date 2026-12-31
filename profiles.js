// Profiles for the people in a home, and kids mode. Loaded after features.js.
// This page only shows things: what a kids profile may do is decided and refused in profiles.py.
Object.assign(ICONS,{
 people:S('<circle cx="9" cy="8" r="3.500"/><path d="M2.500 19.500a6.500 6.500 0 0 1 13 0M16 5a3.300 3.300 0 0 1 0 6.200M18 14.200a6 6 0 0 1 3.500 5.300"/>'),
 lock:S('<rect x="5" y="10.500" width="14" height="10" rx="2.500"/><path d="M8 10.500V7.500a4 4 0 0 1 8 0v3"/>'),
 clock:S('<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.500 2"/>'),
 name:S('<path d="m4 20 1-4.500L16 4.500l3.500 3.500L8.500 19z"/>')
});
const TINTS=[['Blue','#3f74c9'],['Purple','#8d4fb0'],['Green','#2c8f6b'],['Orange','#cc6b35'],['Red','#b83e55'],['Teal','#1f8c9c'],['Gold','#b98a1f'],['Grey','#5d6b80']];
const EYES='<path d="M9.500 12h.01M14.500 12h.01" stroke-width="2.400"/>';
const FACE={
 smile:['Smile',S('<path d="M8 9.500h.01M16 9.500h.01" stroke-width="2.600"/><path d="M7 14a5.500 5.500 0 0 0 10 0"/>')],
 cat:['Cat',S(`<path d="M5 5.500 8 8a9 9 0 0 1 8 0l3-2.500v8a7 6.500 0 0 1-14 0z"/>${EYES}<path d="m11 15 1 1 1-1"/>`)],
 bear:['Bear',S(`<circle cx="6.500" cy="6.500" r="2.500"/><circle cx="17.500" cy="6.500" r="2.500"/><circle cx="12" cy="13" r="7"/>${EYES}<path d="M11 15.500h2"/>`)],
 rabbit:['Rabbit',S(`<path d="M9 9C6 4 7 2 8.500 2S11 5 11 8.500M15 9c3-5 2-7 .500-7S13 5 13 8.500"/><circle cx="12" cy="14.500" r="6"/><path d="M10 13.500h.01M14 13.500h.01" stroke-width="2.400"/><path d="M11 17h2"/>`)],
 robot:['Robot',S(`<rect x="5" y="8" width="14" height="11" rx="2.500"/><path d="M12 8V4.500M2.500 12v3M21.500 12v3M9.500 16h5"/>${EYES}`)],
 ghost:['Ghost',S(`<path d="M5.500 20v-9a6.500 6.500 0 0 1 13 0v9l-2.200-2-2.100 2-2.200-2-2.200 2-2.100-2z"/><path d="M9.500 11h.01M14.500 11h.01" stroke-width="2.400"/>`)],
 flower:['Flower',S('<circle cx="12" cy="12" r="2.600" fill="currentColor"/><circle cx="12" cy="6" r="3"/><circle cx="17.700" cy="10.200" r="3"/><circle cx="15.500" cy="17" r="3"/><circle cx="8.500" cy="17" r="3"/><circle cx="6.300" cy="10.200" r="3"/>')],
 rocket:['Rocket',S('<path d="M12 2.500c4 3 5 7 4 13H8c-1-6 0-10 4-13z"/><circle cx="12" cy="9" r="1.700"/><path d="m8 12-3 4v2.500l3-1.500M16 12l3 4v2.500L16 17M12 18.500v3"/>')]
};
document.head.append(el('style','',`
.faces{display:flex;flex-wrap:wrap;gap:3rem 3.6rem;margin-top:1.6rem}
.faces button{width:15rem;text-align:center;font-size:1.7rem;font-weight:600}
.faces span{display:block;margin-top:1.4rem;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;line-height:1.35}.faces small{display:block;font-size:1.4rem;font-weight:500;opacity:.8;min-height:2rem}.faces span,.faces small{position:relative;z-index:1}
.face{display:grid;place-items:center;width:13rem;height:13rem;margin:0 auto;border-radius:50%;background:var(--c);box-shadow:0 .5rem 1.4rem #0004;transition:transform .25s,box-shadow .25s}
.face svg{width:7.6rem;height:7.6rem}.faces .sel .face{transform:scale(1.1);box-shadow:0 0 0 .4rem #fff,0 1.6rem 3rem #0008}
.faces.small{gap:2rem 2.4rem}.faces.small button{width:10rem;font-size:1.4rem}.faces.small .face{width:7.6rem;height:7.6rem}.faces.small svg{width:4.4rem;height:4.4rem}
.pins{grid-template-columns:repeat(3,7rem);margin-top:1.8rem}.pins .key:last-child{grid-column:span 2;font-size:1.5rem}
.dots{display:flex;gap:1.4rem;margin:2rem 0 0;height:1.8rem}.dots i{width:1.8rem;height:1.8rem;border-radius:50%;background:#ffffff33}.dots .on{background:#fff}
.kid #prefs,.kid #details,.kid [data-act="restart"],.kid [data-act="shutdown"]{display:none!important}
`));
const face=p=>`<div class="face" style="--c:${TINTS[p.color]?.[1]||TINTS[0][1]}">${(FACE[p.face]||FACE.smile)[1]}</div>`;
const profile=(action,more)=>api('profiles',{action,...more});
const minutes=n=>!n?'No limit':n<60?`${n} min`:`${n/60} ${n==60?'hour':'hours'}`;
const pinned={title:'Kids PIN',text:'A grown-up can type the PIN here.'};

// ---------- who it is now. The server says so together with its state ----------
let me={who:'first',name:'',many:false,kid:false,locked:false,left:null,bed:false},met=false,warned=false,told=false;
const wallOf=()=>me.who=='first'?'wall':'wall-'+me.who;
const whoBtn=button('opt line','',()=>picker()),wallBtn=button('opt line','Wallpaper',()=>wallpapers(closeView)),comfortBtn=button('opt line','Comfort',()=>comfort('',closeView));
$('#sleepBtn').after(whoBtn,wallBtn,comfortBtn);
function people(p){
  if(!p)return;
  const was=me;me=p;const less=p.kid||p.locked;
  B.classList.toggle('kid',less);whoBtn.hidden=!p.many;wallBtn.hidden=comfortBtn.hidden=!less;
  put(whoBtn,`Profile<em>${esc(p.name)}${p.left==null?'':` · ${Math.ceil(p.left/60)} min left`}</em>`);
  if(!met||was.who!=p.who)comfortable();
  if(was.who!=p.who||was.locked!=p.locked){
    if(was.who!=p.who){const w=store(wallOf());wall=CHOICES.includes(w)?w:'Auto';paint();photoMode()}
    for(const k in shelves)delete shelves[k];shelfOf='';$('#shelf').replaceChildren();B.classList.remove('shelf');warned=told=false;
    rebuild().then(()=>{loadShelves();glance()});
  }
  if(!met){met=true;if(p.many&&!p.locked&&Date.now()-used>LONG)return void askAgain()} // the PC was off for a while
  if(p.locked)return grid()&&!moving?picker():0;
  if(p.left==null||p.left>300)warned=told=false;
  else if(p.left&&!warned){warned=true;const n=Math.ceil(p.left/60);put($('#hud'),`${ICONS.clock}<span>${n==1?(p.bed?'One minute until bedtime':'One minute left for today'):p.bed?`${n} minutes until bedtime`:`${n} minutes left for today`}</span>`);announce($('#hud').textContent);$('#hud').classList.add('on');clearTimeout(hudAt);hudAt=setTimeout(()=>$('#hud').classList.remove('on'),6000)}
  else if(!p.left&&!told&&grid()){told=true;timesUp()}
}

// ---------- Who's watching? ----------
async function picker(){
  const ok=still(),r=await api('profiles');if(!ok())return;
  if(r.error)return tellView('Profiles',r.error,closeView);
  const box=el('div','faces');
  for(const p of r.list){
    const pin=r.pin&&(r.locked?!p.kid:me.kid&&p.id!=r.now);
    const b=button('',`${face(p)}<span>${esc(p.name)}</span><small>${pin?'PIN needed':p.id==r.now&&!r.locked?'Now':''}</small>`,()=>choose(p));b.dataset.id=p.id;box.append(b);
  }
  const extra=[];
  if(me.kid&&me.left!=null)extra.push(button('pill','More time',()=>moreTime(picker)));
  if(!r.locked&&!me.kid&&r.pin&&r.list.some(p=>p.kid))extra.push(button('pill','Lock for the kids',async()=>{await profile('leave');await state();picker()}));
  view('Who’s watching?',[box,...(extra.length?[row(...extra)]:[])],{first:[...box.children].find(b=>b.dataset.id==r.now),up:r.locked?()=>{}:closeView});
}
async function choose(p,how={}){
  const ok=still(),r=await profile('switch',{id:p.id,...how});if(!ok())return;
  if(r.needs=='pin')return pinPad(pinned.title,r.error||(r.wait?'Too many wrong tries. Wait a moment.':pinned.text),pin=>choose(p,{...how,pin}),picker,!!r.error);
  if(r.open)return confirmView(`Switch to ${p.name}?`,`This closes ${r.open.join(', ')}. Save your game or work first.`,'Switch',()=>choose(p,{...how,sure:true}),picker);
  if(r.error)return tellView('Profiles',r.error,picker);
  lastTile=viewFrom=null;closeView();await state();
}
function timesUp(){
  view(me.bed?'Time for bed':'That’s all for today',[say(me.bed?'Apps open again in the morning. Good night!':'Your time is used up. See you tomorrow!'),row(button('pill','Screen off',()=>{closeView();setTimeout(()=>{sleep();screenOff()},50)}),button('pill','More time',()=>moreTime(timesUp)),button('pill','Switch profile',()=>picker()))]);
}
function moreTime(up){
  view('How much more?',[say('A grown-up has to type the PIN next.'),row(...[15,30,60].map(m=>button('pill',minutes(m),()=>addTime(m,up))))],{up});
}
async function addTime(minutes,up,pin){
  const ok=still(),r=await profile('more',{minutes,pin});if(!ok())return;
  if(r.needs)return pinPad(pinned.title,r.error||(r.wait?'Too many wrong tries. Wait a moment.':pinned.text),pin=>addTime(minutes,up,pin),()=>moreTime(up),!!r.error);
  if(r.error)return tellView('More time',r.error,closeView);
  closeView();state();
}
// Four digits, with a controller, a keyboard or the phone
function pinPad(title,text,done,up,bad){
  let pin='',sent=false;const dots=el('div','dots','<i></i>'.repeat(4)),keys=el('div','keys pins'),told=say(text,bad?'bad':'');told.setAttribute('role','status');
  const draw=()=>[...dots.children].forEach((d,i)=>d.className=i<pin.length?'on':'');
  const add=n=>{if(sent)return;pin+=n;draw();announce(`${pin.length} of 4`);if(pin.length==4){sent=true;return done(pin)}},del=()=>{if(!sent){pin=pin.slice(0,-1);draw();announce(`${pin.length} of 4`)}};
  for(const n of '1234567890')keys.append(button('key',n,()=>add(n)));
  keys.append(button('key','Delete',del));
  view(title,[told,dots,keys],{up});
  typing={del,type:e=>{if(/^\d$/.test(e.key)){add(e.key);return true}if(e.key=='Backspace'){del();return true}}};hints();
}
function newPin(done,up=done){
  pinPad('Choose a kids PIN','Four digits that the kids don’t know. It’s needed to leave a kids profile.',first=>pinPad('Type it once more','To be sure there was no slip.',async pin=>{
    if(pin!=first)return tellView('Kids PIN','Those two weren’t the same. Try again.',()=>newPin(done,up));
    const r=await profile('pin',{pin});r.error?tellView('Kids PIN',r.error,up):done()},up),up);
}

// ---------- after a longer time, ask again ----------
const LONG=36e5;let used=+store('used')||Date.now();
// A film counts as using the TV: the screensaver also runs unseen behind an open app
async function rested(){
  if(!idle()||!(demo||document.hasFocus())){used=Date.now();store('used',used);return}
  if(me.many&&!me.locked&&Date.now()-used>LONG)await askAgain();
}
async function askAgain(){
  used=Date.now();store('used',used);await profile('leave');await state();
  if(full())collapse();if(on('panel'))togglePanel();if(on('all'))closeAll();if(!me.locked)await picker();
}
setInterval(rested,6e4);

// ---------- Settings > Profiles ----------
async function profiles(at,done=()=>prefs('people')){
  const ok=still(),r=await api('profiles');if(!ok())return;
  if(r.error)return tellView('Profiles',r.error,done);
  const list=el('div','list'),add=(id,...a)=>{const b=setting(...a);b.dataset.id=id;list.append(b)};
  for(const p of r.list)add(p.id,'people',p.name,[p.kid?'Kids':'',p.id==r.now&&r.list.length>1?'Now':''].filter(Boolean).join(' · '),()=>editProfile(p.id));
  add('add','plus','Add someone','',()=>nameFor('',async name=>{const x=await profile('add',{name,color:r.list.length%TINTS.length,face:Object.keys(FACE)[r.list.length%8]});
    if(x.error)return tellView('Profiles',x.error,()=>profiles('add'));state();editProfile(x.id)},()=>profiles('add')));
  if(r.pin||r.list.some(p=>p.kid))add('pin','lock','Kids PIN',r.pin?'Set':'Not set',()=>newPin(()=>profiles('pin')));
  view('Profiles',[list,say('Everyone gets their own home screen, wallpaper, weather, Jellyfin account and sign-ins for streaming sites.','small'),
    ...(r.list.some(p=>p.kid)?[say('Kids mode is a fence, not a safe: this PC signs in by itself, and someone with a keyboard who knows computers can get around it.','small')]:[])],{up:done,first:[...list.children].find(b=>b.dataset.id==at)});
}
function nameFor(now,save,up){
  const out=el('div','results'),split=el('div','split');
  const t=typer(now||'Type a name',text=>{const name=text.slice(0,20).replace(/(^|\s)\S/g,c=>c.toUpperCase());
    out.replaceChildren(...(name?[button('hit',`<span><b>${esc(name)}</b><small>Use this name</small></span>`,()=>save(name))]:[]))},()=>out.querySelector('.hit')?.click());
  split.append(t.wrap,out);view('What’s the name?',[split],{first:t.first,up});typing=t;hints();
}
async function editProfile(id,at){
  const ok=still(),r=await api('profiles'),p=r.list?.find(p=>p.id==id),up=()=>profiles(id),again=a=>editProfile(id,a);if(!ok())return;
  if(!p)return tellView('Profiles',r.error||'That profile isn’t there any more.',up);
  const list=el('div','list'),add=(key,...a)=>{const b=setting(...a);b.dataset.id=key;list.append(b)};
  const change=async(what,then)=>{const x=await profile('edit',{id,...what});if(x.needs)return newPin(()=>change(what,then),()=>again(then));if(x.error)return tellView(p.name,x.error,()=>again(then));state();again(then)};
  add('name','name','Name',p.name,()=>nameFor(p.name,name=>change({name},'name'),()=>again('name')));
  add('face','picture','Picture',FACE[p.face]?.[0]||'',()=>pickFace(p,()=>again('face')));
  if(id!='first'){
    add('kid','people','Kids profile',p.kid?'On':'Off',()=>change({kid:!p.kid},'kid'));
    if(p.kid){
      add('apps','more','Allowed apps',p.apps.length?`${p.apps.length}`:'None yet',()=>kidsApps(p,()=>again('apps')));
      add('minutes','clock','Time each day',minutes(p.minutes),()=>kidsTime(p,'minutes',m=>change({minutes:m},'minutes'),()=>again('minutes')));
      add('weekend','clock','Saturday and Sunday',p.weekend==null?'The same':minutes(p.weekend),()=>kidsTime(p,'weekend',m=>change({weekend:m},'weekend'),()=>again('weekend')));
      add('bed','moon','Bedtime',p.bed?p.bed.map(clockTime).join(' – '):'Off',()=>kidsBed(p,bed=>change({bed},'bed'),()=>again('bed')));
    }
  }
  if(id!=r.now)add('jellyfin','jellyfin','Jellyfin account',p.jellyfin||'Not connected',()=>p.jellyfin?confirmView('Disconnect Jellyfin?',`Continue watching and library search stop for ${p.name}.`,'Disconnect',()=>api('jellyfin',{action:'disconnect',who:id}).then(()=>again('jellyfin')),()=>again('jellyfin')):connectJellyfin(()=>again('jellyfin'),id));
  if(id!=r.now)add('language','language','Language',LANGUAGE.list[p.language]||'',()=>chooseLanguage(()=>again('language'),id,p.language));
  if(id!='first'&&id!=r.now)add('remove','close','Remove','',()=>confirmView(`Remove ${p.name}?`,'Their home screen and their sign-ins for streaming sites are deleted from this PC. This can’t be undone.','Remove',async()=>{
    const x=await profile('remove',{id});if(x.error)return tellView(p.name,x.error,()=>again('remove'));try{delete localStorage['wall-'+id];delete localStorage['comfort-'+id]}catch{}state();profiles()},()=>again('remove')));
  view(p.name,[list,...(p.kid?[say(`Time used today: ${Math.round(p.used||0)} min`,'small'),say('Settings, the desktop, the browser and other profiles need the PIN. Inside an app, the app’s own rules apply: YouTube shows all of YouTube, so use the kids accounts of the apps too.','small')]:[])],{up,first:[...list.children].find(b=>b.dataset.id==at)});
}
function pickFace(p,done){
  const faces=el('div','faces small'),tints=el('div','faces small'),draw=()=>{for(const b of faces.children)put(b.firstChild,face({...p,face:b.dataset.id}))};
  const save=async what=>{const x=await profile('edit',{id:p.id,...what});if(x.error)return tellView(p.name,x.error,done);Object.assign(p,what);what.face?done():draw()};
  TINTS.forEach(([name,c],i)=>tints.append(button('',`<div class="face" style="--c:${c}"></div><span>${name}</span>`,()=>save({color:i}))));
  for(const id in FACE){const b=button('',`<div></div><span>${FACE[id][0]}</span>`,()=>save({face:id}));b.dataset.id=id;faces.append(b)}
  draw();view('Picture',[el('h3','','Colour'),tints,el('h3','','Drawing'),faces],{up:done,first:faces.children[Object.keys(FACE).indexOf(p.face)]});
}
async function kidsApps(p,done){
  const ok=still(),apps=await profile('apps');if(!ok())return;
  if(!Array.isArray(apps))return tellView(p.name,apps.error,done);
  const list=el('div','list'),yes=new Set(p.apps);
  for(const a of apps){const b=setting('',a.name,yes.has(a.id)?'Allowed':'No',async()=>{const x=await profile('edit',{id:p.id,app:a.id,on:!yes.has(a.id)});
    if(x.error)return tellView(p.name,x.error,done);yes.has(a.id)?yes.delete(a.id):yes.add(a.id);b.value_(yes.has(a.id)?'Allowed':'No')});b.dataset.id=a.id;list.append(b)}
  view('Allowed apps',[list],{up:done});
}
function kidsTime(p,key,save,up){
  const list=el('div','list'),now=p[key]??null,weekend=key=='weekend';
  for(const m of [...(weekend?[null]:[]),0,30,60,90,120,180,240]){const b=setting('clock',m==null?'The same as other days':minutes(m),m===now?'Now':'',()=>save(m));b.dataset.id=m;list.append(b)}
  view(weekend?'Saturday and Sunday':'Time each day',[list,say('Time counts while an app is open on the TV. Five minutes before the end there is a message, and at the end apps close. It starts again at midnight.','small')],{up,first:[...list.children].find(b=>b.dataset.id==String(now))});
}
const clockTime=m=>new Date(2026,0,1,0,m).toLocaleTimeString([],{hour:'numeric',minute:'2-digit'});
function kidsBed(p,save,up){
  const pick=(title,text,from,to,now,off,done,up)=>{
    const list=el('div','list');if(off)list.append(setting('moon','No bedtime',now==null?'Now':'',()=>save(null)));
    for(let m=from;m<=to;m+=30){const b=setting('clock',clockTime(m),m===now?'Now':'',()=>done(m));b.dataset.id=m;list.append(b)}
    view(title,[list,say(text,'small')],{up,first:[...list.children].find(b=>b.dataset.id==now)});
  };
  const start=()=>pick('Bedtime from','Apps close then, on every day of the week. Five minutes before there is a message. The PIN can add more time.',1020,1410,p.bed?.[0],true,
    from=>pick('Bedtime until','From then on, apps open again.',300,600,p.bed?.[1]??420,false,to=>save([from,to]),start),up);
  start();
}
