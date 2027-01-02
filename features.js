// Search, shelves, settings, devices, updates, welcome, sound, weather, wallpapers, tile editing. Loaded after index.html's own script.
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
 bell:S('<path d="M5 9.500v5h3.500L13 18.500v-13L8.500 9.500zM16.500 9a4.500 4.500 0 0 1 0 6"/>'),
 mute:S('<path d="M5 9.500v5h3.500L13 18.500v-13L8.500 9.500zM16.500 9.500l5 5M21.500 9.500l-5 5"/>'),
 pad:S('<path d="M7.500 7h9a5 5 0 0 1 4.900 4l1 4.500a2.300 2.300 0 0 1-4 2L16.500 15h-9l-1.900 2.500a2.300 2.300 0 0 1-4-2l1-4.500a5 5 0 0 1 4.900-4z"/><path d="M8.500 9.500v3M7 11h3M15.500 11h.01"/>'),
 headphones:S('<path d="M4 14v-2a8 8 0 0 1 16 0v2"/><rect x="3" y="13.500" width="4.500" height="7" rx="2" fill="currentColor"/><rect x="16.500" y="13.500" width="4.500" height="7" rx="2" fill="currentColor"/>'),
 keyboard:S('<rect x="2" y="6" width="20" height="12" rx="2.500"/><path d="M6 10h.01M10 10h.01M14 10h.01M18 10h.01M8 14h8"/>'),
 mouse:S('<rect x="6.500" y="2.500" width="11" height="19" rx="5.500"/><path d="M12 6.500v3"/>'),
 bluetooth:S('<path d="m7 7.500 10 9-5 4.500V3l5 4.500-10 9"/>'),
 picture:S('<rect x="3" y="4.500" width="18" height="15" rx="2.500"/><path d="m3.500 17 5-5.500 4 4 2.500-2.500 5.500 5"/><circle cx="16" cy="9" r="1.300" fill="currentColor"/>'),
 close:S('<path d="m6 6 12 12M18 6 6 18"/>'),
 hide:S('<path d="M4 4.500 20 20M9.500 6a9 9 0 0 1 2.500-.4c6 0 9.500 6.400 9.500 6.400a16 16 0 0 1-3 3.700M6.300 8A16 16 0 0 0 2.500 12S6 18.400 12 18.400a9 9 0 0 0 3.500-.7"/>'),
 move:S('<path d="M12 3v18M3 12h18M9.500 5.500 12 3l2.500 2.500M9.500 18.500 12 21l2.500-2.500M5.500 9.500 3 12l2.500 2.500M18.500 9.500 21 12l-2.500 2.500"/>'),
 tick:S('<path d="m5 12.500 4.500 4.500L19 7.500"/>'),star:S('<path d="m12 3.500 2.600 5.500 6 .8-4.400 4.200 1.100 6-5.300-2.900L6.700 20l1.100-6L3.400 9.800l6-.8z"/>'),book:S('<path d="M5 4.500h10.500a3 3 0 0 1 3 3v12H8a3 3 0 0 1-3-3z M5 16.500a3 3 0 0 1 3-3h10.500"/>'),
 shield:S('<path d="M12 3 5 5.500v6c0 4.500 3 7.800 7 9.500 4-1.700 7-5 7-9.500v-6z"/><path d="m9 12 2.200 2.200L15.200 10"/>'),
 update:S('<path d="M12 3.500v11M7.500 10.500 12 15l4.500-4.500M4.500 20h15"/>')
});
const el=(tag,cls,html)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(html!=null)e.innerHTML=html;return e};
// A second press is ignored while the first is still working
const button=(cls,html,f)=>{const b=el('button',cls,html);let busy;b.querySelector('.pic')?.setAttribute('aria-hidden',true);b.onclick=async()=>{if(busy)return;busy=true;try{await f()}finally{busy=false}};return b};
const row=(...b)=>{const r=el('div','acts');r.append(...b);return r};
const say=(text,cls='')=>el('p','say '+cls,esc(text));

// ---------- sounds ----------
let audio;
function snd(kind){
  if(store('sounds')=='off')return;
  try{
    audio??=new AudioContext();const t=audio.currentTime,o=audio.createOscillator(),g=audio.createGain(),[f,to,len,vol]={move:[520,480,.045,.025],open:[420,640,.11,.04],back:[520,360,.1,.035]}[kind];
    o.type='sine';o.frequency.setValueAtTime(f,t);o.frequency.exponentialRampToValueAtTime(to,t+len);
    g.gain.setValueAtTime(vol,t);g.gain.exponentialRampToValueAtTime(.0001,t+len);o.connect(g).connect(audio.destination);o.start(t);o.stop(t+len);
    clearTimeout(snd.rest);snd.rest=setTimeout(()=>audio.suspend(),5000);if(audio.state=='suspended')audio.resume();
  }catch{}
}

// ---------- full-screen pages: search, settings, tile menu ----------
let viewClose=null,viewFrom=null,viewUp=null,typing=null;
const inView=()=>on('view');
// up: where Back goes. Without it, Back closes the page.
function view(title,body,{onclose,first,up}={}){
  if(!inView())viewFrom=sel;
  const was=viewClose;viewClose=null;was?.();
  turn++;viewClose=onclose||null;viewUp=up||closeView;typing=null;
  B.classList.remove('panel');B.classList.add('view');
  // A new dialog each time, because a screen reader only reads out a page it hasn't met before
  const v=$('#view'),d=el('div');d.setAttribute('role','dialog');d.setAttribute('aria-modal',true);d.setAttribute('aria-label',title);d.append(el('h2','',esc(title)),...body);v.replaceChildren(d);v.scrollTop=0;describe(d);
  pick(first||v.querySelector('button'));loud();
}
function closeView(){
  const was=viewClose;viewClose=null;was?.();turn++;typing=null;B.classList.remove('view');
  pick(scope().includes(viewFrom)?viewFrom:rest());
}
const setting=(icon,name,value,f)=>{const b=button('item',`${ICONS[icon]||''}<span>${esc(name)}</span><em>${esc(value)}</em>`,f);b.value_=t=>{const e=b.lastChild;if(e.textContent!=t&&document.activeElement==b)announce(t);put(e,esc(t))};return b};

// ---------- typing with a controller, a keyboard or the phone ----------
// enter: what a real keyboard's Enter key does after typing
// more: characters that get a key on the screen, in place of Space and Clear
function typer(placeholder,onchange,enter,more=''){
  const box=el('div','typed'),keys=el('div','keys');box.setAttribute('role','status');let text='',timer,byKeys=false;
  const draw=()=>{box.innerHTML=`<span>${esc(text||placeholder)}</span>`;box.classList.toggle('empty',!text)};
  const send=()=>{clearTimeout(timer);timer=null;onchange(text.trim())};
  const add=t=>{text=t.slice(0,60);draw();clearTimeout(timer);timer=setTimeout(send,260)};
  const del=()=>add(text.slice(0,-1)),space=()=>add(text+' ');
  for(const c of 'abcdefghijklmnopqrstuvwxyz0123456789'+more)keys.append(button('key',c,()=>add(text+c)));
  keys.append(...(more?[]:[button('key w','Space',space)]),button('key w','Delete',del),...(more?[]:[button('key w','Clear',()=>add(''))]));
  draw();const wrap=el('div','typer');wrap.append(box,keys);
  return {wrap,del,space,text:()=>text.trim(),value:()=>text.trim(),first:keys.firstChild,type:e=>{
    if(e.key=='Enter'&&byKeys&&sel?.classList.contains('key')){if(timer)send();enter();return true}
    if(e.key.length==1){byKeys=true;add(text+e.key);return true}
    if(e.key=='Backspace'){byKeys=true;del();return true}
    byKeys=false;
  }};
}

// ---------- search ----------
let appList=[];
const plain=t=>t.toLowerCase().normalize('NFD').replace(/[^\p{L}\p{N} ]/gu,'').trim();
// The fewest typos between what was typed and the start of a name. Two swapped letters count as one
function typos(a,b){
  let old=[],row=[...Array(b.length+1).keys()];
  for(let i=1;i<=a.length;i++){const now=[i];
    for(let j=1;j<=b.length;j++){now[j]=Math.min(now[j-1]+1,row[j]+1,row[j-1]+(a[i-1]!=b[j-1]));if(i>1&&j>1&&a[i-1]==b[j-2]&&a[i-2]==b[j-1])now[j]=Math.min(now[j],old[j-2]+1)}
    old=row;row=now}
  return Math.min(...row);
}
// 0: the name starts with it, 1: it is somewhere in there, 2: almost, 9: no
function fits(name,typed){
  const n=plain(name),q=plain(typed),n1=n.replaceAll(' ',''),q1=q.replaceAll(' ','');if(!q1)return 9;
  if(n.startsWith(q)||n1.startsWith(q1))return 0;if(n.includes(q)||n1.includes(q1))return 1;
  const like=[n1,...n.split(' ')].filter(w=>w[0]==q1[0]); // the first letter is hardly ever the wrong one
  return q1.length>3&&Math.min(9,...like.map(w=>typos(q1,w)))<=(q1.length>7?2:1)?2:9;
}
// The best ones first. Those that are only almost right show up when nothing is
function matching(list,typed,...names){
  const got=list.map(x=>[x,Math.min(...names.map((f,i)=>{const s=fits(f(x)||'',typed);return i&&s<2?1:s}))]),best=got.some(([,s])=>s<2)?1:2;
  return got.filter(([,s])=>s<=best).sort((a,b)=>a[1]-b[1]).map(([x])=>x);
}
const tileOf=id=>id?document.querySelector(`.tile[data-id="${CSS.escape(id)}"]`):null;
function openSearch(){
  if(me.locked)return void(inView()||picker()); // first someone has to say who is watching. Drawing that page again would lose a choice just made on it
  const out=el('div','results'),split=el('div','split');let asked=0;
  const hit=(pic,title,sub,f)=>button('hit',`${pic}<span><b>${esc(title)}</b><small>${esc(sub)}</small></span>`,f);
  const t=typer('Search apps, movies, shows and settings',async q=>{
    const mine=++asked;out.scrollTop=0;if(!q){out.replaceChildren();return}
    const apps=matching(appList,q,a=>a.name,a=>q.length>3&&a.sub).slice(0,4),games=findGames(q.toLowerCase());
    const set=on('kid')||q.length<2?[]:matching(SETTINGS.flatMap(([,...l])=>l),q,s=>LANGUAGE.tr(s[2]),s=>s[2],s=>q.length>3&&LANGUAGE.tr(s[3]),s=>q.length>3&&s[3]).slice(0,3);
    const was=sel?.closest('.results');
    out.replaceChildren(...apps.map(a=>hit(`<span class="pic" style="background:${esc(a.bg)};color:${esc(a.fg||'#fff')}">${a.icon||esc(a.name[0])}</span>`,a.name,'App',()=>{const b=tileOf(a.id);closeView();if(b)launch(a,b)})),
      ...games.map(g=>hit(`<span class="pic"${g.image?` style="background-image:url(${gamePic(g)})"`:''}>${g.image?'':gameIcon(g)}</span>`,g.title,gameFrom(g)+' game',()=>startGame(g))),
      ...set.map(([id,icon,name])=>{const b=hit(`<span class="pic app">${ICONS[icon]}</span>`,name,'Settings',()=>prefs(id));b.classList.add('own');return b}));
    if(was)pick(out.querySelector('button')||t.first);
    const found=await api('search?q='+encodeURIComponent(q));if(mine!=asked||!out.isConnected)return;
    if(Array.isArray(found))out.append(...found.map(i=>hit(`<span class="pic"${i.image?` style="background-image:url(/api/image/${esc(i.id)}/card)"`:''}></span>`,i.title,[i.sub,i.kind=='Series'?'Series':''].filter(Boolean).join(' · '),()=>SHELF.jellyfin.open(i))));
    if(!out.children.length)out.append(el('p','none',found.error?esc(found.error):'Nothing found'));
  },()=>out.querySelector('.hit')?.click());
  split.append(t.wrap,out);view('Search',[split],{first:t.first});typing=t;hints();loadGames();
}

// ---------- the app library ----------
const GROUPS=[['installed','tick','Installed'],['popular','star','Popular'],['games','pad','Games'],['video','play','Video & music'],['internet','browser','Internet'],
  ['work','files','Work'],['art','picture','Art & design'],['learning','book','Learning'],['server','server','For the server']];
const appPic=a=>!a.pic?`<span class="pic app">${esc(a.name[0])}</span>`:`<span class="pic app"><img alt="" loading="lazy" src="/api/store-icon/${esc(a.id)}" onerror="this.replaceWith('${esc(a.name[0]).replace(/[^\w&;#]/g,'')}')"></span>`;
const appHit=(a,up)=>{const b=button('hit',`${a.port?`<span class="pic app">${ICONS.server}</span>`:appPic(a)}<span><b>${esc(a.name)}</b><small>${a.installed&&up.group!='installed'?'Installed':esc(a.sub)}</small></span>`,()=>storeItem(a,a.port?'server':'app',up));b.dataset.id=a.id;return b};
// group: the category to show. at: the app to go back to
function library(group='popular',at){
  const menu=el('div','list'),out=el('div','results'),split=el('div','split lib');let asked=0,timer;
  const fill=async g=>{
    clearTimeout(timer);const mine=++asked,into=out.contains(sel);for(const b of menu.children){b.classList.toggle('on',b.dataset.id==g);b.setAttribute('aria-current',b.dataset.id==g)}
    const own=menu.querySelector('.on');if(into)pick(own); // what was selected goes away now. Someone who was quick gets the first of the new ones below
    out.scrollTop=0;out.replaceChildren(el('p','none','Loading…'));
    const found=await api(g=='server'?'store-server':'store?group='+g);if(mine!=asked||!out.isConnected)return;
    if(!Array.isArray(found)||!found.length)return out.replaceChildren(el('p','none',esc(found.error||(g=='installed'?'Nothing yet. Apps you add show up here.':'Nothing found'))));
    const up=Object.assign(id=>library(g,id),{group:g});
    const draw={adguard:ICONS.shield,immich:ICONS.picture,kavita:ICONS.book,navidrome:ICONS.note,audiobookshelf:ICONS.headphones,homeassistant:S('<path d="M4 11 12 4l8 7v9H4zM12 20v-6M12 14l3-2.500M12 16.500 9 14"/>'),
      mealie:S('<path d="M7 3v18M4 3v4.500a3 3 0 0 0 6 0V3M17 21v-7M17 14c-2 0-3-2-3-5s1.200-6 3-6 3 3 3 6-1 5-3 5z"/>'),paperless:S('<path d="M6 3h8l5 5v13H6zM14 3v5h5M9.500 13h6M9.500 17h6"/>'),
      stirlingpdf:S('<path d="M5 21h14M6.500 17l1-4L16 4.500l3 3L10.500 16z"/>'),freshrss:S('<path d="M5 11a8 8 0 0 1 8 8M5 5a14 14 0 0 1 14 14M6 18.500h.01"/>'),linkding:S('<path d="M6.500 3.500h11v17L12 16l-5.500 4.500z"/>'),
      syncthing:S('<path d="M4.500 11a7.500 7.500 0 0 1 13-4l2 2M19.500 13a7.500 7.500 0 0 1-13 4l-2-2M19.500 4.500V9H15M4.500 19.500V15H9"/>'),uptimekuma:S('<path d="M2.500 12.500H7l3-7.500 4 14 3-6.500h4.500"/>'),plex:ICONS.play,seerr:S('<path d="M12 20.500s-8-4.700-8-10.500A4.500 4.500 0 0 1 12 7.300 4.500 4.500 0 0 1 20 10c0 5.800-8 10.500-8 10.500z"/>'),radarr:S('<path d="M4 4.500h16v15H4zM8 4.500v15M16 4.500v15M4 9.500h4M4 14.500h4M16 9.500h4M16 14.500h4"/>'),sonarr:S('<path d="M3.500 7.500h17v12h-17zM8 3.500l4 4 4-4"/>'),prowlarr:S('<path d="M10.500 4a6.500 6.500 0 1 1 0 13 6.500 6.500 0 0 1 0-13zM15.500 15.500 20.500 20.500"/>'),ombi:S('<path d="M9 17V5l10-2v8M19 15v6M16 18h6"/><circle cx="6.500" cy="17" r="2.500"/>'),lidarr:S('<circle cx="12" cy="12" r="8.500"/><circle cx="12" cy="12" r="2.500"/>'),qbittorrent:S('<path d="M12 4v11M7.500 10.500 12 15l4.500-4.500M5 19.500h14"/>'),newfoundland:S('<path d="M9 17.500V6l9-2v5"/><circle cx="6.500" cy="17.500" r="2.500"/><path d="M17.500 13v7M14 16.500h7"/>'),
      cockpit:S('<path d="M4 18a8.500 8.500 0 1 1 16 0M12 15l4-5M4 18h16"/>')};
    out.replaceChildren(...found.map(a=>{const b=appHit(a,up),i=/^web-/.test(a.id)?ICONS[/^Music/.test(a.sub)?'note':/TV/.test(a.sub)?'antenna':'play']:a.port&&draw[a.id];if(i)b.querySelector('.pic').innerHTML=i;return b}));
    if(g=='installed')out.append(button('hit',`<span class="pic app">${ICONS.update}</span><span><b>Update all</b><small>Get the newest versions</small></span>`,async()=>{const r=await api('store',{action:'update'});
      r.error?tellView('Update apps',r.error,()=>library(g)):storeWait({id:'update',name:'Update apps'},'app','update',()=>library(g))}));
    if(at){const b=[...out.children].find(b=>b.dataset.id==at);at=null;if(b&&sel==own)pick(b)}
    else if(into&&sel==own)pick(out.querySelector('button'));
  };
  menu.append(setting('search','Search','',()=>storeSearch()));
  for(const [id,icon,name] of [...GROUPS.slice(0,2),['tv','antenna','TV & streaming'],...GROUPS.slice(2)]){
    const b=setting(icon,name,'',()=>{const f=out.querySelector('button');if(f)pick(f)});b.dataset.id=id;
    b.onpick=()=>{if(b.classList.contains('on'))return;clearTimeout(timer);timer=setTimeout(()=>fill(id),180)};menu.append(b); // moving past a category doesn't load it
  }
  const first=[...menu.children].find(b=>b.dataset.id==group);first.classList.add('on');
  menu.style.gap='.35rem';for(const b of menu.children)b.style.cssText=`height:calc((100vh - 21.5rem)/${menu.children.length} - .35rem);padding-top:0;padding-bottom:0`; // they all fit, because this list doesn't scroll
  split.append(menu,out);view('Apps',[split],{first,onclose:()=>clearTimeout(timer)});fill(group);
}
function storeSearch(){
  const out=el('div','results'),split=el('div','split');let asked=0;
  const t=typer('Search for an app',async q=>{
    const mine=++asked;if(!q)return out.replaceChildren();
    const found=await api('store?q='+encodeURIComponent(q));if(mine!=asked||!out.isConnected)return;
    const was=sel?.closest('.results');out.scrollTop=0;
    if(!Array.isArray(found)||!found.length)out.replaceChildren(el('p','none',esc(found.error||'Nothing found')));
    else out.replaceChildren(...found.map(a=>appHit(a,storeSearch)));
    if(was)pick(out.querySelector('button')||t.first);
  },()=>out.querySelector('.hit')?.click());
  split.append(t.wrap,out);view('Search apps',[split],{first:t.first,up:()=>library()});typing=t;hints();
}
function storeItem(a,kind,up){
  const back=()=>up(a.id),again=()=>storeItem(a,kind,up),site=/^web-/.test(a.id),its=a.tile||'flat-'+a.id,tile=a.installed&&tileOf(kind=='app'?its:a.id);
  const start=action=>async()=>{const r=await api('store',{action,kind,id:a.id});if(r.error)return tellView(a.name,r.error,again);storeWait(a,kind,action,up)};
  const remove=()=>confirmView(`Remove ${a.name}?`,a.id=='adguard'?'First set your router’s DNS back to automatic, or your devices lose the internet.':kind=='server'?'It stops running. Its data stays on this PC.':'Its tile goes away too.','Remove',start('remove'),again);
  const facts=el('p','say small'),text=el('div'),about=el('div','about plain');
  text.append(say(a.sub),facts,row(...(tile?[button('pill','Open',()=>{closeView();launch(appList.find(x=>x.id==tile.dataset.id),tile)})]:[]),
    ...(kind=='server'&&a.installed&&a.running&&!tile?[button('pill','Open here',()=>play('browser',{title:a.name},null,'Opening…','store',{action:'show',kind,id:a.id},`This is a demo. On the TV PC, ${a.name} opens here.`))]:[]),
    a.installed?button('pill','Remove',remove):button('pill',site?'Add':'Install',start('install')),button('pill','Back',back)));
  about.append(text);view(a.name,[about],{up:back,first:a.installed&&!tile&&!a.running&&text.querySelector('.pill:last-child')}); // never starts on Remove
  // Someone may come back while it's still being installed, or after that went wrong
  api('store-status').then(j=>{if(!about.isConnected||j.id!=a.id)return;if(j.state=='working')storeWait(a,kind,j.action,up);else if(j.state=='failed'&&(j.action=='install')!=!!a.installed)facts.before(say(j.message,'small'))});
  if(site){facts.textContent=a.installed?'':'It gets its own tile under More apps. Some sites only play in their own country, or ask you to sign in.';return}
  if(kind=='server'){
    if(a.installed&&a.address&&!a.local&&a.id!='adguard')facts.before(el('p','url',esc(a.address+':'+a.port)));
    if(a.installed&&'running'in a)facts.before(say(a.running?'Running':'Not answering. If you just installed it, give it a few minutes. Otherwise restart the PC.','small'));
    if(a.id=='adguard'){facts.innerHTML=a.installed?`In your router’s settings, set the DNS server to <b>${esc(a.address)}</b>, and have the router always give this PC that address.<br><br>To see what it blocks, open port ${a.port} on a computer or phone. Sign in as <b>duskbox</b> with <b>${esc(a.password)}</b>.<br><br>`:'';
      facts.append('While this PC is off, devices that use it have no internet. Setting the router’s DNS back to automatic undoes it. Ads inside YouTube and streaming apps mostly get through.');return}
    if(a.user){facts.innerHTML=a.installed?`Open it on a computer or phone, at port ${a.port} of this PC’s address. Sign in as <b>${esc(a.user)}</b> with <b>${esc(a.password)}</b>, unless you changed it there.<br><br>`:'';
      facts.append(a.tip||'');return}
    if(a.installed&&a.local)facts.textContent=`Only this PC can open its settings: go to 127.0.0.1:${a.port} in the Browser app.`;
    else if(a.id=='seerr')facts.textContent=(a.installed?`Open it soon on a computer or phone, at port ${a.port} of this PC’s address. `:'')+'Choose Jellyfin, with the address jellyfin and port 8096, and sign in with your Jellyfin name and password. Whoever does this first is in charge. After that, everyone with a Jellyfin account can ask for films.';
    else if(a.id=='cockpit')facts.textContent=(a.installed?`Open it on a computer, at port ${a.port} of this PC’s address. `:'')+'You sign in with your Linux name and password. The browser warns once, because this PC made its own certificate.';
    else if(a.id=='newfoundland')facts.textContent='Everyone signs in with their Navidrome name and password.';
    else if(a.installed)facts.textContent=`Open it on a computer or phone, at port ${a.port} of this PC’s address. Whoever opens it first chooses its password.`;
    return}
  const by=a.installed||a.official?'':'packaged by volunteers, not by its makers';facts.textContent=by?by[0].toUpperCase()+by.slice(1)+'.':'';
  api('store-details?q='+encodeURIComponent(a.id)).then(d=>{
    if(!about.isConnected||d.error)return;
    if(d.text)text.firstChild.textContent=d.text;
    facts.textContent=[d.by&&'By '+d.by,d.size&&(d.size>=1e9?(d.size/1e9).toFixed(1)+' GB':Math.ceil(d.size/1e6)+' MB'),by].filter(Boolean).join('  ·  ');
    if(d.shot){const i=new Image;i.className='shot';i.alt='';i.onload=()=>{if(about.isConnected){about.classList.remove('plain');about.append(i)}};i.src='/api/store-shot/'+a.id}
  });
}
function storeWait(a,kind,action,up){
  const site=/^web-/.test(a.id),text=say(action=='remove'?'Removing…':action=='update'?'Updating. You can leave this page.':site?'Adding…':'Installing. Big apps can take a few minutes, and you can leave this page.');
  const done=()=>(a.id=='adguard'||a.id=='seerr'||a.user)&&action=='install'?api('store-server').then(l=>{const now=Array.isArray(l)&&l.find(x=>x.id==a.id);now?.installed?storeItem(now,kind,up):up(a.id)}):up(a.id);
  const timer=setInterval(async()=>{const j=await api('store-status');if(!text.isConnected||j.error||j.id==a.id&&j.state=='working')return;
    clearInterval(timer);if(j.id!=a.id)return done(); // Duskbox started again in the meantime, so nobody knows how it went
    await rebuild(); // a server app can have a tile too
    const good=action=='remove'?'Removed.':action=='update'?'Everything is up to date.':site?'Added. You’ll find it under More apps.':kind=='app'?'Installed. You’ll find it under More apps.':a.id=='adguard'?'Installed. One step is left, in your router. Choose OK to see it.':a.user||a.id=='seerr'?'Installed. Choose OK to see how to sign in.':`Installed. Give it a minute, then open port ${a.port} of this PC’s address on a computer or phone.`;
    if(a.local&&action=='install'&&j.state=='done')return tellView(a.name,`Installed. To set it up, go to 127.0.0.1:${a.port} in the Browser app.`,done);
    const t=j.state=='done'&&action=='install'&&kind=='app'&&tileOf(a.tile||'flat-'+a.id);
    if(t)view(a.name,[say(good),row(button('pill','Open',()=>{closeView();launch(appList.find(x=>x.id==t.dataset.id),t)}),button('pill','Done',done))],{up:done});
    else tellView(a.name,j.state=='done'?good:j.message,done)},1500);
  view(a.name,[text,el('div','wait','<i></i>'),row(button('pill','Back',done))],{up:done,onclose:()=>clearInterval(timer)});
}

// ---------- shelves: what an app was last doing, above its tile in the dock ----------
const play=(id,i,from,...how)=>{if(inView())closeView();opening(id,{name:i.title,bg:'#0b0d12'},(from||tileOf(id)||$('.tile')||$('#menuBtn')).querySelector('.art,svg'),...how)};
const SHELF={
  jellyfin:{from:'shelf',card:i=>`/api/image/${esc(i.id)}/card`,behind:async i=>`/api/image/${i.id}/back`,
    open:(i,b)=>play('jellyfin',i,b,'Starting in Jellyfin…','play',{id:i.id,at:i.at},'This is a demo. On the TV PC, this starts playing in Jellyfin.')},
  steam:{from:'games',card:i=>`/api/game-image/${esc(i.id)}`,behind:i=>wash(`/api/game-image/${i.id}`), // too small to fill a TV, so it's blurred
    open:(i,b)=>play('steam',i,b,'Starting in Steam…','game',{id:i.id},'This is a demo. On the TV PC, this game starts in Steam.')}
};
const shelves={};let shelfOf='';
const loadShelves=()=>Promise.all(Object.keys(SHELF).map(async id=>{
  if(tileOf(id)?.parentNode.id!='dock')return;
  const s=await api(SHELF[id].from);if(!Array.isArray(s)||JSON.stringify(s)==JSON.stringify(shelves[id]))return;
  shelves[id]=s;if(shelfOf==id)fillShelf(id);
  if(sel==tileOf(id)&&grid())sel.onpick();
}));
function fillShelf(id){
  const box=$('#shelf'),cards=[...box.children],at=cards.indexOf(sel),was=sel?.dataset.id;shelfOf=id;
  box.replaceChildren(...(SHELF[id].end&&shelves[id].length?[...shelves[id].slice(0,4),SHELF[id].end]:shelves[id].slice(0,5)).map((i,n)=>{
    const b=button('card',`<div class="art" style="--bg:linear-gradient(135deg,hsl(${200+n*37} 34% 30%),hsl(${230+n*37} 40% 15%))"><span>${esc(i.title)}</span>${i.image?`<img alt="" src="${SHELF[id].card(i)}">`:''}${i.progress?`<i style="--v:${+i.progress}%"></i>`:''}</div>`,()=>SHELF[id].open(i,b));
    const img=b.querySelector('img');if(img){img.onerror=()=>img.remove();img.onload=()=>{if(Math.abs(img.naturalWidth/img.naturalHeight-16/9)>.3)img.className='whole'}}
    b.dataset.id=i.id;b.setAttribute('aria-label',i.sub?`${i.title}. ${i.sub}`:i.title);
    b.onpick=()=>{lastTile=b;B.classList.remove('deep','far');B.classList.add('shelf');hero(i.title,i.sub||'');
      if(i.image)SHELF[id].behind(i).then(url=>{if(sel==b)backdrop(url)});else backdrop(null)};
    return b}));
  if(at>=0)pick([...box.children].find(b=>b.dataset.id==was)||box.children[Math.min(at,box.children.length-1)]||tileOf(id)||rest());
}
function showShelf(id){
  const open=!!shelves[id]?.length;if(open&&shelfOf!=id)fillShelf(id);
  B.classList.toggle('shelf',open);
}

// ---------- pictures behind everything ----------
let backUrl='',photo=0,photos=0;
function backdrop(url){
  url=url||(wall=='Photos'&&photos?`/api/photo/${photo}`:'');if(url==backUrl)return;backUrl=url;
  const [a,b]=all('#pics img'),next=a.className?b:a,was=next==a?b:a;
  if(!url){a.className=b.className='';soften();return}
  next.onload=()=>{if(backUrl==url){next.className='on';was.className='';soften()}};next.src=url;
}
function blurred(src,c,light){
  const W=c.width=320,H=c.height=180,w=src.naturalWidth||src.width,h=src.naturalHeight||src.height,k=Math.max(W/w,H/h)*1.08,g=c.getContext('2d',{alpha:false});
  g.imageSmoothingQuality='medium';g.filter=`blur(5px) brightness(${light})`;g.drawImage(src,(W-w*k)/2,(H-h*k)/2,w*k,h*k);return c;
}
const soften=()=>{const c=$('#soft');blurred($('#pics .on')||$('#wall'),c,.42);if(!calm&&(on('view')||on('deep')))c.animate([{opacity:.4},{opacity:1}],400)};
const washed={};const wash=url=>washed[url]??=new Promise(ok=>{const i=new Image();i.onload=()=>ok(blurred(i,el('canvas'),.75).toDataURL('image/jpeg',.85));i.onerror=()=>ok('');i.src=url});
async function photoMode(){photos=wall=='Photos'?+await api('photos')||0:0;if(!sel?.classList.contains('card'))backdrop(null)}
setInterval(()=>{if(photos>1&&awake()&&grid()&&!on('deep')&&!sel?.classList.contains('card')){photo=(photo+1)%photos;backdrop(null)}},45000);

// ---------- around the edges: weather, now playing, notices, volume, sleep timer ----------
let seen={},toldOf=0;
const SKY={sun:'Sunny',moon:'Clear sky',cloud:'Cloudy',fog:'Fog',rain:'Rain',snow:'Snow',storm:'Thunderstorm'};
async function glance(more=on('panel')){
  const g=await api('glance'+(more?'?full=1':''));if(g.error)return;seen={...seen,...g};
  const w=g.weather,p=g.playing;$('#weather').hidden=!w;$('#weather').setAttribute('aria-label',w?`${SKY[w.sky]||'Weather'}, ${w.temp}°`:'');put($('#weather'),w?`${ICONS[w.sky]||''}${esc(w.temp)}°`:'');
  put($('#nowPill'),p?.on?`${ICONS.note}<span aria-label="Playing: ${esc(p.title)}" role="img">${esc(p.title)}</span>`:'');$('#nowPill').hidden=!p?.on;
  $('#nowBox').hidden=!p;
  if(p){put($('#nowTitle'),esc(p.title));put($('#nowArtist'),esc(p.artist));put($('[data-media="play-pause"]'),p.on?ICONS.pause:ICONS.play)}
  drawVolume();put($('#sleepBtn'),`Sleep timer<em>${g.sleep?g.sleep+' min':'Off'}</em>`);
  const o=$('#outBtn');o.hidden=!seen.output;if(seen.output)put(o,`Sound from<em>${esc(seen.output)}</em>`);
  notices();if(on('panel')&&!scope().includes(sel))pick(rest()); // what was selected has just gone
}
function notices(){
  const list=(seen.notices||[]).slice(0,4),told=JSON.stringify(list);
  for(const p of seen.pads||[])if(p.battery!=null&&p.battery<15&&!p.charging&&!told.includes(p.name))list.unshift({title:'Controller battery is low',text:`${p.name} has ${p.battery}% left.`});
  if(misses>2)list.unshift({title:'Duskbox isn’t responding',text:'It keeps trying by itself. If this stays, restart the PC.'});
  put($('#notices'),list.map(n=>`<p><b>${esc(n.title)}</b>${esc(n.text)}</p>`).join(''));
  if(list.length>toldOf)announce(list[0].title+'. '+list[0].text);toldOf=list.length;
  const b=$('#menuBtn');b.classList.toggle('dot',list.length>0);b.setAttribute('aria-label',list.length?`Control panel, ${list.length} notice${list.length>1?'s':''}`:'Control panel');
}
function drawVolume(){const v=seen.volume;$('#volBox').hidden=!v;if(v){$('#volBar').style.setProperty('--v',(v.muted?0:v.level)+'%');put($('[data-vol="mute"]'),v.muted?'Unmute':'Mute')}}
let hudAt,turning=false,queued='';
async function volume(a){
  if(turning){queued=a;return}turning=true;const v=await api('volume',{action:a});turning=false;
  if(!v.error){seen.volume=v;drawVolume()}
  announce(v.error||(v.muted?'Muted':`Volume ${v.level}%`));
  if(!on('panel')){
    put($('#hud'),v.error?esc(v.error):`${ICONS[v.muted?'mute':'bell']}<i style="--v:${v.muted?0:v.level}%"></i>`);
    $('#hud').classList.add('on');clearTimeout(hudAt);hudAt=setTimeout(()=>$('#hud').classList.remove('on'),1500);
  }
  if(queued){const q=queued;queued='';volume(q)}
}
all('[data-vol]').forEach(b=>b.onclick=()=>volume(b.dataset.vol));
all('[data-media]').forEach(b=>b.onclick=()=>api('media',{action:b.dataset.media}).then(()=>setTimeout(glance,250)));
$('#outBtn').onclick=()=>api('output',{action:'next'}).then(()=>glance()).then(()=>announce(seen.output));
$('#sleepBtn').onclick=()=>{const steps=[0,15,30,60,90,120],now=seen.sleep||0,next=steps.find(s=>s>now)??0;api('sleep',{minutes:next}).then(()=>glance()).then(()=>announce(next?next+' minutes':'Off'))};
$('#searchBtn').onclick=openSearch;

// ---------- Duskbox settings ----------
// Each group: its title, then [id, icon, name, other words the search finds it by, which can be translated too]
const SETTINGS=[
  ['Home screen',['weather','sun','Weather','forecast temperature celsius fahrenheit town'],['clock','clock','Clock','time 24-hour 12-hour'],['wall','picture','Wallpaper','background photos picture'],['saver','moon','Screensaver','screen off idle minutes oled burn-in'],['comfort','sofa','Comfort','text font size contrast motion dimming evening accessibility'],
    ['sounds','bell','Menu sounds','click beep audio'],['layout','eye','Home screen layout','hidden tiles reset']],
  ['People and accounts',['people','people','Profiles','kids children pin'],['jellyfin','jellyfin','Jellyfin account','movies shows sign in'],['language','language','Language','translate english']],
  ['Controllers and phones',['devices','bluetooth','Controllers and headphones','bluetooth pair xbox keyboard mouse speaker gamepad'],['controls','pad','What the buttons do','controls help keys shortcuts'],['phone','phone','Phone remote','type pair'],
    ['alerts','phone','Phone alerts','notifications messages'],['cast','cast','Cast to this TV','airplay chromecast mirror']],
  ['This PC',['update','update','Updates','new version'],['files','files','File sharing','network drives nas backup storage folders'],['homepage','browser','Home page','address links'],['away','antenna','Away from home','tailscale vpn remote access anywhere internet'],['ads','shield','Ad blocker','adblock'],
    ['programs','server','Your programs','bot script docker container own'],['machines','server','Virtual machines','vm proxmox'],['overlay','pad','Performance overlay','fps frame rate']]
];
$('#prefs').onclick=()=>prefs();
async function prefs(at){
  const ok=still(),o=await api('options');if(!ok())return;
  if(o.error)return view('Duskbox settings',[say(o.error),row(button('pill','OK',closeView))]);
  const list=el('div','list'),sounds=store('sounds')!='off',rows={};
  // The rows below fill in what the table above names, so the table alone decides the order
  const add=(id,value,f)=>{const [,icon,name]=SETTINGS.flat().find(s=>s[0]==id),b=setting(icon,name,value,f);b.dataset.id=id;return rows[id]=b};
  add('language',LANGUAGE.name,()=>chooseLanguage());
  add('jellyfin',o.jellyfin||'Not connected',()=>o.jellyfin?confirmView('Disconnect Jellyfin?','Continue watching and library search will stop until you connect again.','Disconnect',()=>api('jellyfin',{action:'disconnect'}).then(loadShelves).then(()=>prefs('jellyfin')),()=>prefs('jellyfin')):connectJellyfin());
  const devices=add('devices','',()=>bluetooth());
  add('people',me.many?me.name:'',()=>profiles());
  add('phone',o.remote?'On':'Off',()=>phoneRemote());
  add('alerts',o.alerts?'On':'Off',()=>phoneAlerts());
  const files=add('files','',()=>sharing());
  const page=add('homepage','',()=>homePage());api('homepage').then(r=>page.value_(homePageState(r)));
  const far=add('away','',()=>awayFromHome());api('away').then(r=>far.value_(awayState(r)));
  add('controls','',()=>controls());
  add('cast','',()=>casting());
  const mine=add('programs','',()=>ownPrograms());api('programs').then(r=>{const n=(r.programs||[]).filter(p=>p.state=='failing').length,up=(r.programs||[]).filter(p=>p.state=='running').length;mine.value_(r.error?'Not available':!r.programs.length?'None':n?'Needs a look':`${up} running`)});
  const boxes=add('machines','',()=>machines());
  const ads=add('ads','',async()=>{const r=await api('adblock',{action:ads.lastChild.was=='On'?'off':'on'});
    if(r.error)return tellView('Ad blocker',r.error,()=>prefs('ads'));ads.value_(r.state=='on'?'On':'Off')});
  api('adblock').then(r=>ads.value_(r.state=='on'?'On':r.state=='off'?'Off':'Not set up'));
  add('overlay',OVERLAY[o.overlay]||'Off',()=>overlay());
  add('weather',o.weather||seen.weather?.town||'Off',()=>weather());
  const clock=add('clock',CLOCKS[store('clock')]||CLOCKS.auto,()=>{const all=Object.keys(CLOCKS),now=all[(Math.max(0,all.indexOf(store('clock')))+1)%all.length];store('clock',now);clock.value_(CLOCKS[now]);tick()});
  add('wall',wall,()=>wallpapers());
  const wait=(n=saverAfter())=>n?n+' minutes':'Off (screen off after 30 minutes)',saver=add('saver',wait(),()=>{store('saver',SAVER[(SAVER.indexOf(saverAfter())+1)%SAVER.length]);saver.value_(wait());wake()});
  add('comfort',comfortNow(),()=>comfort());
  const mute=add('sounds',sounds?'On':'Off',()=>{const now=store('sounds')=='off';store('sounds',now?'on':'off');mute.value_(now?'On':'Off');snd('open')});
  add('layout',o.hidden?`${o.hidden} hidden`:o.layout?'Changed':'Standard',()=>o.layout?confirmView('Reset the home screen?','Every app goes back to its usual place, and hidden apps return.','Reset',()=>api('layout',{layout:null}).then(rebuild).then(()=>prefs('layout')),()=>prefs('layout')):tellView('Home screen layout',`Select any tile and press ${last=='pad'?'Y':'E'} to move or hide it.`,()=>prefs('layout')));
  const update=add('update','',()=>updates());
  for(const [title,...own] of SETTINGS)list.append(el('h3','',esc(title)),...own.map(([id])=>rows[id]));
  view('Duskbox settings',[list],{first:rows[at]});
  // These two can take a moment, so the page doesn't wait for them
  api('bluetooth').then(r=>{const d=(r.devices||[]).filter(d=>d.connected);devices.value_(d.length>1?`${d.length} connected`:d[0]?.name||'')});
  api('machines').then(m=>{const n=(m.machines||[]).filter(x=>x.state=='on').length;boxes.value_(!m.installed?'Not set up':n?`${n} running`:'None running')});
  api('sharing').then(s=>files.value_(s.on?'On':'Off'));
  api('update').then(u=>update.value_(u.state=='working'?'Installing…':u.state=='done'?'Restart to finish':u.available?'New version':u.current?'Up to date':''));
}
const tellView=(title,text,done)=>view(title,[say(text),row(button('pill','OK',done))],{up:done});
const confirmView=(title,text,yes,f,done,other)=>view(title,[say(text),row(button('pill','Cancel',done),...(other?[button('pill',...other)]:[]),button('pill',yes,f))],{up:done});

async function connectJellyfin(done=()=>prefs('jellyfin'),who){
  const ok=still(),r=await api('jellyfin',{action:'connect',who});if(!ok())return;
  if(r.error)return tellView('Connect Jellyfin',r.error,done);
  const timer=setInterval(async()=>{
    const s=await api('jellyfin',{action:'check',who});if(!code.isConnected||s.down)return;
    if(s.name){clearInterval(timer);await loadShelves();if(code.isConnected)tellView('Connected',`Signed in as ${s.name}. What you’re watching now appears above the Jellyfin tile.`,done)}
    else if(s.error)tellView('Connect Jellyfin',s.error,done);
  },2500),code=el('div','code',esc(r.code));
  view('Connect Jellyfin',[el('p','say','On a phone or computer signed in to Jellyfin, open your profile, choose <b>Quick Connect</b> and enter:'),code,row(button('pill','Cancel',done))],{up:done,onclose:()=>clearInterval(timer)});
}
const CLOCKS={auto:'Automatic',12:'12 hours',24:'24 hours'};
// ---------- the weather for the next days ----------
async function weather(at){
  const ok=still(),w=await api('forecast'),done=()=>prefs('weather');if(!ok())return;
  if(w.error)return tellView('Weather',w.error,done);if(!w.town)return pickTown();
  const change=body=>()=>{const ok=still();return api('weather',body).then(r=>{glance();if(!ok())return;return r.error?tellView('Weather',r.error,()=>weather()):body.town===null?done():weather('unit')})},now=w.now,unit=button('pill',w.f?'Show in Celsius':'Show in Fahrenheit',change({f:!w.f}));unit.dataset.id='unit';
  const day=d=>new Date(d.date+'T12:00'),box=el('div','days',(w.days||[]).map((d,n)=>`<div><b translate="no">${esc(day(d).toLocaleDateString([],{weekday:'short'}))}</b><span role="img" aria-label="${SKY[d.sky]||'Weather'}">${ICONS[d.sky]||''}</span><b translate="no">${+d.high}°</b><em translate="no">${+d.low}°</em><small translate="no">${d.rain>=20?+d.rain+' %':''}</small></div>`).join(''));
  const body=now?[el('p','say',`<b translate="no">${esc(w.town)}</b> · ${SKY[now.sky]||'Weather'} · ${+now.temp}°`),...(box.children.length?[box,say('The percentage is the chance of rain or snow.','small')]:[])]
    :[say(`The weather for ${w.town} can’t be reached right now. It comes back by itself once the internet does.`)];
  view('Weather',[...body,row(button('pill','Done',done),button('pill','Change town',()=>pickTown(()=>weather())),unit,button('pill','Turn off',change({town:null})))],{up:done,first:at&&unit});
}
function pickTown(done=()=>prefs('weather')){
  const out=el('div','results'),split=el('div','split');let asked=0;
  const t=typer('Type your town',async q=>{const mine=++asked,found=q?await api('towns?q='+encodeURIComponent(q)):[];if(mine!=asked||!out.isConnected)return;
    const was=sel?.closest('.results');
    if(!Array.isArray(found)||!found.length)out.replaceChildren(...(q.length>1?[el('p','none',esc(found.error||'No town found'))]:[]));
    else out.replaceChildren(...found.map(c=>button('hit',`<span><b>${esc(c.name)}</b><small>${esc(c.area)}</small></span>`,()=>api('weather',{town:c}).then(()=>{glance();done()}))));
    if(was)pick(out.querySelector('button')||t.first);
  },()=>out.querySelector('.hit')?.click());
  split.append(t.wrap,out);view('Weather',[split],{first:t.first,up:done});typing=t;hints();
}
// ---------- what each button does ----------
const BUTTONS=[['Open','A','Enter'],['Back','B','Esc'],['Control panel','☰ Menu','M'],['Volume','LB  RB','−  +'],['Go home from any app','Hold View + Menu','Windows key + H']];
const guide=list=>el('div','guide',`<span></span><small>Controller</small><small>Keyboard</small>`+list.map(([t,a,b])=>`<span>${t}</span><b>${a}</b><b>${b}</b>`).join(''));
function controls(){
  const done=()=>prefs('controls'),part=(title,list)=>[el('h3','',title),el('div','ways two tight',list.map(([a,b])=>`<b>${a}</b><span>${b}</span>`).join(''))];
  view('What the buttons do',[guide([...BUTTONS,['Close the app you’re in','Keep holding View + Menu','–'],['Close a running app from here','X','Delete'],['Move or hide a tile','Y','E'],['Search','The magnifier, top right','/']]),row(button('pill','In apps and games',()=>
    view('In apps and games',[...part('Streaming apps',[['A','Play and pause'],['Left, right','Skip back and forward'],['Up, down','Show the player’s buttons'],['Y','Type with the keyboard on the screen, or show hidden buttons'],['LB  RB','Page up and down'],['Right stick','Move a pointer, and press the stick to click']]),
      ...part('Browser and desktop',[['Left stick','Move the pointer'],['A','Click'],['X','Right-click'],['Right stick','Scroll']]),say('Games get every button themselves. Only View + Menu always brings you back here.','small'),row(button('pill','Done',controls))],{up:controls})),button('pill','Done',done))],{up:done});
}
// ---------- casting ----------
function casting(done=()=>prefs('cast')){
  const ways=[['iPhone, iPad, Mac','Open <b>AirPlay</b> here, then use Screen Mirroring'],['YouTube','Open <b>YouTube</b> here, then tap the cast button in the phone’s YouTube app'],['Spotify','Open <b>Spotify</b> here, then choose it under Devices in the phone’s Spotify app'],
    ['Jellyfin','Open <b>Jellyfin</b> here, then use the cast button in the phone’s Jellyfin app'],['Android','Open <b>FCast</b> here, then send videos from the FCast or Grayjay app']];
  view('Cast to this TV',[el('div','ways two',ways.map(([a,b])=>`<b>${a}</b><span>${b}</span>`).join('')),
    el('p','say small','Netflix, Disney+ and the like only cast to devices Google has approved, so open those here instead.'),row(button('pill','Done',done))],{up:done});
}
// ---------- virtual machines ----------
const STATE={on:'Running',off:'Off',paused:'Paused',stopping:'Shutting down…',crashed:'Crashed',asleep:'Asleep'};
async function machines(at,done=()=>prefs('machines')){
  const ok=still(),r=await api('machines');if(!ok())return;
  if(r.error)return tellView('Virtual machines',r.error,done);
  if(!r.installed)return tellView('Virtual machines','Not set up yet. Open a terminal in the duskbox folder and run: bash vm.sh setup',done);
  const list=el('div','list');
  list.append(...r.machines.map(m=>{const b=setting('server',m.name,STATE[m.state]||'',()=>machine(m.name));b.dataset.id=m.name;return b}));
  const timer=setInterval(async()=>{const n=await api('machines');if(!list.isConnected||!n.machines)return;
    for(const b of list.children)b.value_(STATE[n.machines.find(m=>m.name==b.dataset.id)?.state]||'')},3000);
  view('Virtual machines',[...(r.machines.length?[list]:[say('There are none yet.')]),
    el('p','say small',`To make one, add containers or take snapshots, open <b>${esc(r.panel)}</b> on a computer.`),row(button('pill','Done',done))],
    {up:done,first:[...list.children].find(b=>b.dataset.id==at),onclose:()=>clearInterval(timer)});
}
async function machine(name){
  const ok=still(),up=()=>machines(name),r=await api('machines'),m=(r.machines||[]).find(m=>m.name==name);if(!ok())return;
  if(!m)return tellView(name,r.error||'That machine isn’t there any more.',up);
  const go=action=>async()=>{const x=await api('machines',{action,id:name});if(x.error)return tellView(name,x.error,()=>machine(name));up()};
  const force=()=>confirmView(`Force ${name} off?`,'Like pulling the plug: anything unsaved in it is lost.','Force off',go('force'),()=>machine(name));
  const screen=async()=>{const x=await api('machines',{action:'open',id:name});if(x.error||x.demo)tellView(name,x.error||'This is a demo. On the TV PC, its screen opens here.',()=>machine(name))};
  const acts=m.state=='on'?[button('pill','Open its screen',screen),button('pill','Shut down',go('stop')),button('pill','Restart',go('restart')),button('pill','Force off',force)]
    :m.state=='paused'?[button('pill','Continue',go('resume')),button('pill','Force off',force)]
    :m.state=='stopping'?[button('pill','Back',up),button('pill','Force off',force)]:[button('pill','Start',go('start')),button('pill','Back',up)];
  view(name,[say(`${STATE[m.state]||''} · ${m.memory} GB memory · ${m.cores} ${m.cores==1?'core':'cores'}`),row(...acts)],{up});
}

async function sharing(done=()=>prefs('files')){
  const ok=still(),s=await api('sharing');if(!ok())return;
  if(s.error)return tellView('File sharing',s.error,done);
  if(!s.on)return view('File sharing',[say('It’s off. Turn it on to open this PC’s folders on your phones and computers.'),row(button('pill','Drives and people',()=>storage(()=>sharing(done))),button('pill','Done',done))],{up:done});
  const ways=[['Windows','File Explorer, in the address bar','\\\\'+s.host],['Mac','Finder > Go > Connect to Server',`smb://${s.host}.local`],['iPhone or iPad','Files > … > Connect to Server',`smb://${s.host}.local`]];
  view('File sharing',[el('p','say',`Sign in as <b>${esc(s.login)}</b> with the password you chose during setup.`),
    el('div','ways',ways.map(([a,b,c])=>`<b>${a}</b><span>${b}</span><span>${esc(c)}</span>`).join('')),
    el('p','say small',s.folders.map(f=>`${esc(f.name)}: ${f.free>=1000?(f.free/1000).toFixed(1)+' TB':f.free+' GB'} free`).join(' &nbsp;·&nbsp; ')),
    ...(s.drives||[]).map(d=>el('p','say small',`<b>${esc(d.name)}</b>: `+[d.closed?'can’t be opened. A drive is missing or broken':d.missing?'one of its two drives is missing':d.errors?'reporting errors':d.mirror?'mirrored on two drives':'',
      d.snapshots?`${d.snapshots} snapshots, newest ${ago(d.newest)}`:''].filter(Boolean).join(' &nbsp;·&nbsp; '))),
    el('p','say small','<b>Backups</b>: '+(!s.backup?'off. Turn them on under Drives and people.':(s.backup.ok?'every night to ':'the last one failed, to ')+esc(s.backup.to)+(s.backup.last?`, last one ${ago(s.backup.last)}`:', none finished yet'))),
    row(button('pill','Done',done),button('pill','Drives and people',()=>storage(()=>sharing(done))),button('pill','Get a file back',()=>recover(()=>sharing(done))))],{up:done});
}

// ---------- getting deleted files back ----------
const size=n=>n>=1e9?(n/1e9).toFixed(1)+' GB':n>=1e6?Math.round(n/1e6)+' MB':Math.max(1,Math.round(n/1e3))+' KB';
const when=t=>new Date(t*1e3).toLocaleString([],{weekday:'long',day:'numeric',month:'long',hour:'numeric',minute:'2-digit'});
async function recover(done){
  const ok=still(),places=await api('recover');if(!ok())return;
  if(!Array.isArray(places)||!places.length)return tellView('Get a file back',places.error||'There is nothing to get back yet. Files deleted from Shared and Media over the network wait here for 30 days, and drives that Duskbox prepared keep hourly snapshots.',done);
  const list=el('div','list'),again=()=>recover(done);
  for(const p of places)list.append(p.times.length?setting('files',`From the drive ${p.name}`,`${p.times.length} snapshots`,()=>snapshotsOf(p,again)):setting('files',`Deleted from ${p.name}`,'',()=>oldFolder(p,0,'',again)));
  view('Get a file back',[list],{up:done});
}
function snapshotsOf(p,up,at){
  const list=el('div','list');
  for(const t of p.times){const b=setting('update',when(t),ago(t),()=>oldFolder(p,t,'',()=>snapshotsOf(p,up,t)));b.dataset.id=t;list.append(b)}
  view(`${p.name}: from when?`,[list],{up,first:[...list.children].find(b=>b.dataset.id==at)});
}
async function oldFolder(p,at,path,up,last){
  const ok=still(),r=await api(`recover?place=${encodeURIComponent(p.id)}&at=${at}&path=${encodeURIComponent(path)}`);if(!ok())return;
  const name=path.split('/').pop()||p.name;
  if(r.error||!r.items.length)return tellView(name,r.error||'This folder is empty.',up);
  const list=el('div','list'),here=n=>()=>oldFolder(p,at,path,up,n);
  for(const i of r.items){
    const full=path?path+'/'+i.name:i.name,b=setting(i.dir?'files':'book',i.name,[i.gone&&'Deleted',!i.dir&&size(i.size)].filter(Boolean).join(' · '),()=>oldItem(p,at,full,i,here(i.name)));
    b.dataset.id=i.name;list.append(b);
  }
  view(name,[list,...(r.more?[say('There is more in this folder than fits here.','small')]:[])],{up,first:[...list.children].find(b=>b.dataset.id==last)});
}
function oldItem(p,at,path,i,up){
  const put=async()=>{const r=await api('recover',{place:p.id,at,path});if(r.error)return tellView(i.name,r.error,up);
    const text=say('Putting it back. Big files can take a while, and you can leave this page.');
    const timer=setInterval(async()=>{const j=await api('recover-status');if(!text.isConnected||j.state=='working'||j.error)return;clearInterval(timer);
      tellView(i.name,j.state=='done'?`It’s back, as “${j.name}” in ${j.where}.`:j.message,up)},1000);
    view(i.name,[text,el('div','wait','<i></i>'),row(button('pill','Back',up))],{up,onclose:()=>clearInterval(timer)})};
  view(i.name,[say(at?`From ${when(at)}.`:'Deleted over the network.'),say(i.gone?'It goes back to where it was.':'There is one with this name now. That one stays, and this older one is put next to it.','small'),
    row(button('pill','Put it back',put),...(i.dir?[button('pill','Look inside',()=>oldFolder(p,at,path,up))]:[]),button('pill','Back',up))],{up});
}
const ago=t=>{const m=Math.max(0,Math.round(Date.now()/6e4-t/60));return m<60?`${m} min ago`:m<2880?`${Math.round(m/60)} h ago`:`${Math.round(m/1440)} days ago`};
async function phoneRemote(done=()=>prefs('phone')){
  const box=el('div','pair'),ok=still();let phones=null,gone=false,timer;
  const draw=async()=>{const r=await api('remote',{action:'pair'});if(gone)return;
    if(r.error)return put(box,`<p class="say">${esc(r.error)}</p>`);
    const joined=phones!=null&&r.phones>phones;phones=r.phones;
    put(box,`${r.qr?`<img alt="QR code" src="data:image/svg+xml,${encodeURIComponent(r.qr)}">`:''}<div><p class="say">${joined?'<b>Phone connected.</b> Add another:':r.qr?'Scan with your phone’s camera, or open:':'On your phone, open:'}</p><p class="url">${esc(r.url)}</p><div class="code">${esc(r.code)}</div><p class="say small">Your phone must be on the same network. ${phones} paired.</p></div>`)};
  await draw();if(!ok())return void api('remote',{action:'close'});
  timer=setInterval(draw,3000);
  view('Phone remote',[box,row(button('pill','Done',done),button('pill','Forget phones',()=>api('remote',{action:'forget'}).then(draw)),button('pill','Turn off',()=>api('remote',{action:'off'}).then(done)))],
    {up:done,onclose:()=>{gone=true;clearInterval(timer);api('remote',{action:'close'})}});
}
async function wallpapers(done=()=>prefs('wall')){
  const ok=still(),n=+await api('photos')||0;if(!ok())return;
  const box=el('div','walls'),tip=say('','small');tip.setAttribute('role','status');
  for(const name of CHOICES){
    const b=button('thumb','<div class="art" style="--bg:#0b0d12"></div>',()=>{
      if(name=='Photos'&&!n)return tip.textContent='Put pictures in the Pictures/Duskbox folder first.';
      wall=name;store(wallOf(),name);paint();photoMode();tip.textContent='';mark()}),art=b.firstChild;
    if(name=='Photos'){if(n){const i=new Image();i.alt='';i.src='/api/photo/0';art.append(i)}else art.innerHTML=ICONS.picture}
    else{const c=el('canvas');draw(c,480,270,scene(name));art.append(c)}
    b.append(el('span','label',{Auto:'Auto, by time of day',Photos:'Your photos'}[name]||name));b.dataset.id=name;box.append(b);
  }
  const mark=()=>[...box.children].forEach(b=>b.setAttribute('aria-pressed',b.dataset.id==wall));mark();
  view('Wallpaper',[box,tip],{up:done,first:[...box.children].find(b=>b.dataset.id==wall)});
}

// ---------- controllers and headphones ----------
const KIND={gamepad:'pad',audio:'headphones',keyboard:'keyboard',mouse:'mouse'};
const DOING={pair:'Pairing…',connect:'Connecting…',disconnect:'Disconnecting…',forget:'Forgetting…'};
const linked=d=>d.connected?'Connected'+(d.battery!=null?` · ${d.battery}%`:''):d.paired?'Not connected':'Pair';
// job: [action, device id] to carry out once the page is open
function bluetooth(done=()=>prefs('devices'),job){
  const told=say('','bad'),mine=el('div','list'),near=el('div','list'),h1=el('h3','','Your devices'),h2=el('h3','','Nearby');
  const tip=say('To add something, put it in pairing mode. On an Xbox controller, hold the small button beside the USB port until the logo blinks quickly.','small'),rows=new Map();
  let gone=false,busy=null,timer,scanAt=0,fresh=true,lost=false;told.setAttribute('role','status');h1.hidden=true;
  const end=button('pill','Done',done);
  const typed=say('Type this on the keyboard, then press Enter'),digits=el('div'),code=el('div');
  code.append(typed,digits);code.hidden=true;code.setAttribute('role','status');digits.style.cssText='font-size:4em;font-weight:700;letter-spacing:.15em;line-height:1.3';
  view('Controllers and headphones',[told,code,h1,mine,h2,tip,near,row(end)],{up:done,first:end,onclose:()=>{gone=true;clearTimeout(timer);api('bluetooth',{action:'stop'})}});
  const text=d=>busy?.[1]==d.id?DOING[busy[0]]:linked(d);
  const look=async()=>{
    clearTimeout(timer);if(idle()){timer=setTimeout(look,2000);return}
    const r=await api('bluetooth');if(gone)return;
    if(r.error||!r.on){
      if(!r.error&&!scanAt){scanAt=Date.now();await api('bluetooth',{action:'scan'});if(!gone)timer=setTimeout(look,1000);return} // scanning may turn it on
      told.textContent=r.error||'Bluetooth isn’t available on this PC.';lost=h2.hidden=tip.hidden=true;
    }else{
      if(lost)told.textContent='';lost=h2.hidden=tip.hidden=false;h2.textContent=r.scanning?'Looking nearby…':'Nearby';
      if(!r.scanning&&!busy&&Date.now()-scanAt>8000){scanAt=Date.now();api('bluetooth',{action:'scan'})}
    }
    const now=busy?.[0]=='pair'&&r.code||'';
    if(now!=digits.textContent){digits.textContent=now;code.hidden=!now;if(now)code.scrollIntoView({block:'center'})}
    if(busy?.[2]){ // accepted, but it can take a while: the device itself shows when it worked
      const d=(r.devices||[]).find(d=>d.id==busy[1]);
      if(busy[0]=='pair'?d?.paired:d?.connected)busy=null;
      else if(!now&&Date.now()>busy[2]){busy=null;told.textContent='That didn’t work. Check that it’s on and close by, then try again.'}
    }
    const found=(r.devices||[]).filter(d=>d.name),was=sel,at=scope().indexOf(sel);
    for(const[id,b]of rows)if(!found.some(d=>d.id==id)&&busy?.[1]!=id&&!r.error){b.remove();rows.delete(id)}
    for(const d of found){
      let b=rows.get(d.id);
      if(!b){b=setting(KIND[d.kind]||'bluetooth',d.name,'',()=>{if(!busy)b.device.paired?deviceView(b.device,done):act('pair',b.device)});rows.set(d.id,b)}
      b.device=d;b.value_(text(d));const list=d.paired?mine:near;if(b.parentNode!=list)list.append(b);
    }
    h1.hidden=!mine.children.length;
    if(fresh&&was==end&&(job||mine.children.length||near.children.length))pick(rows.get(job?.[1])||mine.querySelector('button')||near.querySelector('button')); // unless they have already moved
    else if(!was.isConnected)pick(scope()[Math.min(at,scope().length-1)]);
    else if(was==sel&&document.activeElement!=sel)pick(sel);
    fresh=false;
    if(job){const[a,id]=job;job=null;if(a&&rows.has(id))return act(a,rows.get(id).device)}
    timer=setTimeout(look,2000);
  };
  const act=async(action,d)=>{
    busy=[action,d.id];told.textContent='';rows.get(d.id)?.value_(DOING[action]);timer=setTimeout(look,2000);
    const r=await api('bluetooth',{action,id:d.id},60);if(gone)return;
    busy=!demo&&!r.error&&/pair|^connect/.test(action)?[action,d.id,Date.now()+40000]:null;if(r.error)told.textContent=r.error;look();
  };
  look();
}
function deviceView(d,done){
  const list=el('div','list'),then=a=>()=>bluetooth(done,[a,d.id]),here=()=>deviceView(d,done);
  list.append(d.connected?setting('bluetooth','Disconnect','',then('disconnect')):setting('bluetooth','Connect','',then('connect')),
    setting('hide','Forget','',()=>confirmView(`Forget ${d.name}?`,'You’ll need to pair it again to use it here.','Forget',then('forget'),here)),
    setting('close','Cancel','',()=>bluetooth(done,['',d.id])));
  view(d.name,[say((d.connected?'Connected'+(d.battery!=null?`, battery at ${d.battery}%`:''):'Not connected')+'.'+(d.connected&&d.kind=='gamepad'?' If this is the one in your hands, turn it back on afterwards to keep using it.':'')),list],{up:()=>bluetooth(done,['',d.id])});
}
// ---------- updates ----------
async function updates(done=()=>prefs('update')){
  const body=el('div'),acts=row();let gone=false,timer,was;body.setAttribute('role','status');
  view('Updates',[body,acts],{up:done,onclose:()=>{gone=true;clearTimeout(timer)}});
  const show=(state,html,...b)=>{put(body,html);if(state==was)return;was=state;acts.replaceChildren(...b);pick(acts.firstChild)};
  const p=(t,c='')=>`<p class="say ${c}">${esc(t)}</p>`,ok=t=>button('pill',t,done),post=action=>api('update',{action},60);
  const install=async()=>{show('sent',p('Starting…'),ok('Close'));const r=await post('install');if(!gone)r.error?failed(r.error):look()};
  const failed=t=>show('failed',p('The update didn’t finish.')+p(t||'Nothing was changed.','small'),button('pill','Try again',install),ok('Not now'));
  const restart=async()=>{
    show('restart',p('Restarting Duskbox…')+'<div class="wait" role="progressbar" aria-label="Working"><i></i></div>');const r=await post('restart');if(r.error&&!r.down)return failed(r.error);
    await new Promise(r=>setTimeout(r,4000));while(!(await api('state',0,5)).running)await new Promise(r=>setTimeout(r,1500));location.reload();
  };
  const byItself=u=>button('pill',u.auto?'Turn off automatic updates':'Turn on automatic updates',async()=>{await post(u.auto?'auto-off':'auto-on');was='';look()});
  const look=async()=>{
    const u=await api('update',0,45);if(gone||was=='restart')return;
    if(u.state=='working'){show('working',p('Installing…')+p(u.message||'You can keep using Duskbox while this runs.','small')+'<div class="wait" role="progressbar" aria-label="Working"><i></i></div>',ok('Close'));timer=setTimeout(look,2000)}
    else if(u.state=='done')show('done',p('The new version is ready.')+p(u.message||'Restart Duskbox to start using it. Open apps will close.','small'),button('pill','Restart now',restart),ok('Later'));
    else if(u.state=='failed')failed(u.message);
    else if(u.error)show('error',p(u.error),button('pill','Try again',()=>{was='';return look()}),ok('OK'));
    else if(u.available)show('new',p(`A new version is ready${u.latest?', from '+u.latest:''}.`)+(u.notes?.length?`<ul class="notes">${u.notes.slice(0,8).map(n=>`<li>${esc(n)}</li>`).join('')}</ul>`:'')+(u.current?p(`You have the one from ${u.current}.`,'small'):''),button('pill','Install',install),ok('Not now'),byItself(u));
    else show('none',p(u.message||'Duskbox is up to date.')+(u.current?p(`This version is from ${u.current}.`,'small'):'')+(u.last?.length?p('What the last update changed:','small')+`<ul class="notes">${u.last.slice(0,6).map(n=>`<li>${esc(n)}</li>`).join('')}</ul>`:'')+p(u.auto?'New versions install by themselves while nobody uses the TV.':'You decide when to install updates. The TV tells you when there is one.','small'),ok('OK'),byItself(u));
  };
  show('',p('Checking…'),ok('Close'));acts.append(ok('Close'));pick(acts.firstChild);look();
}

// ---------- the first start ----------
async function welcome(step=0){
  const ok=still(),o=await api('options');if(!ok())return;
  const go=n=>()=>welcome(n),finish=()=>{api('welcome',{});closeView()};
  const pages=[
    ['Welcome to Duskbox',[guide(BUTTONS)],['Next',go(1)],['Pair a controller',()=>bluetooth(go(0))],['Skip setup',finish]],
    ['Your movies and shows',[say(o.jellyfin?`Jellyfin is connected as ${o.jellyfin}.`:'Connect Jellyfin to pick up where you left off, right from the home screen. You need a phone or computer that is signed in to it.')],...(o.jellyfin?[['Next',go(2)]]:[['Connect',()=>connectJellyfin(go(2))],['Not now',go(2)]])],
    ['Weather',[say(o.weather?`Showing the weather for ${o.weather}.`:'Show the temperature beside the clock. Only your town’s location is sent, to Open\u2011Meteo.')],...(o.weather?[['Next',go(3)]]:[['Choose your town',()=>pickTown(go(3))],['Not now',go(3)]])],
    ['Phone remote',[say('Use your phone to type, move the pointer and change the volume. There is no app to install.')],['Set it up',()=>phoneRemote(go(4))],['Not now',go(4)]],
    ['All set',[say('You can change any of this later in the control panel, under Settings.')],['Go to the home screen',finish]]
  ],[title,body,...acts]=pages[step];
  view(title,[...body,row(...acts.map(a=>button('pill',...a))),el('div','steps',pages.map((_,n)=>`<i class="${n==step?'on':''}"></i>`).join(''))],{up:step?go(step-1):firstLanguage});
}

// ---------- moving and hiding tiles ----------
let moving=null;
async function rebuild(id){
  const got=await api('apps');if(Array.isArray(got))appList=got;build(appList);
  if(grid()){const t=tileOf(id);pick(scope().includes(t)?t:rest())}state();
}
const saveLayout=()=>api('layout',{layout:{home:appList.filter(a=>!a.more).map(a=>a.id),more:appList.filter(a=>a.more).map(a=>a.id),hidden:saveLayout.hidden||[]}});
async function editTile(){
  const id=lastTile?.dataset.id,a=appList.find(a=>a.id==id);if(!a||sel!=lastTile||sel.classList.contains('card')||moving||!grid()||on('kid'))return;
  const ok=still(),hidden=await api('hidden');if(!ok())return;saveLayout.hidden=Array.isArray(hidden)?hidden:[];
  const save=f=>async()=>{f();closeView();await saveLayout();return rebuildAt(id)},list=el('div','list');
  list.append(setting('move','Move','',()=>{closeView();moving=id;B.classList.add('moving');pick(tileOf(id));loud()}),
    a.more?setting('screen','Put on the home screen','',save(()=>{a.more=false})):setting('more','Move to More apps','',save(()=>{a.more=true})),
    setting('hide','Hide','',save(()=>{saveLayout.hidden.push(id);appList=appList.filter(x=>x!=a)})),
    setting('close','Cancel','',closeView));
  view(a.name,[list]);
}
async function rebuildAt(id){
  const page=on('all')?'#all .tile':'#home .tile',at=all(page).findIndex(t=>t.dataset.id==id);
  await rebuild(id);if(inView()||full()||on('panel'))return;
  const t=tileOf(id),here=all(page);
  if(page[1]=='a'&&(t?.closest('#home')||!here.length)){B.classList.remove('all','far');pick(t||rest())} // follow it home
  else pick(here.includes(t)?t:here[Math.min(Math.max(at,0),here.length-1)]||rest()); // or stay beside where it was
}
function moveTile(dx,dy){
  const a=appList.find(a=>a.id==moving),page=appList.filter(x=>!!x.more==!!a.more),i=page.indexOf(a),last=page.length-1;let j=i+dx+dy*5;
  if(dy>0&&j>last&&Math.floor(last/5)>Math.floor(i/5))j=last; // into a shorter last row
  if(j<0||j>last)return;
  const at=t=>[t.offsetLeft+(t.offsetParent?.offsetLeft||0),t.offsetTop+(t.offsetParent?.offsetTop||0)],was={};all('.tile').forEach(t=>was[t.dataset.id]=at(t));
  page.splice(i,1);page.splice(j,0,a);appList=[...page,...appList.filter(x=>!!x.more!=!!a.more)];build(appList);pick(tileOf(moving));snd('move');const spot=j+1;announce(`${a.name}, place ${spot} of ${page.length}`);
  if(!calm)all('.tile').forEach(t=>{const o=was[t.dataset.id],n=at(t);if(o&&(o[0]!=n[0]||o[1]!=n[1]))t.animate([{transform:`translate(${o[0]-n[0]}px,${o[1]-n[1]}px)`},{transform:'none'}],{duration:280,easing:'cubic-bezier(.2,.8,.2,1)'})});
}
function moveDone(){const id=moving;moving=null;B.classList.remove('moving');hints();saveLayout().then(()=>rebuildAt(id))}
