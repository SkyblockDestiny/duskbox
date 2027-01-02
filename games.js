// All games: everything installed from Steam, Epic Games and RetroArch on one page. Loaded after features.js, whose helpers it uses.
const GAMES={steam:'Steam',epic:'Epic Games',retroarch:'RetroArch',windows:'Windows games'};
document.head.append(el('style','',`
.lib .covers{grid-template-columns:repeat(6,minmax(0,1fr));grid-auto-rows:16rem;gap:1.6rem;height:43.2rem;padding:1.2rem 1.4rem;margin-top:-1.2rem}
.cover{position:relative;display:block;width:100%;height:100%;border-radius:1rem;overflow:hidden;background:linear-gradient(160deg,hsl(var(--h) 42% 38%),hsl(calc(var(--h) + 40) 46% 17%));content-visibility:auto;transition:transform .18s}
.cover.sel{z-index:1;transform:scale(1.07);outline:.35rem solid #fff}
.cover svg{position:absolute;left:1rem;top:1rem;width:2rem;height:2rem;opacity:.7}
.cover span{position:absolute;left:.9rem;right:.7rem;bottom:1rem;font-size:1.3rem;font-weight:700;line-height:1.2;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:5;overflow:hidden;overflow-wrap:anywhere}
.cover img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;opacity:0}.cover.done img{opacity:1}.cover.done span,.cover.done svg{visibility:hidden}.cover.whole img{object-fit:contain}
.cover.fav::after{content:'★';position:absolute;right:.6rem;top:.6rem;width:2.6rem;height:2.6rem;border-radius:50%;background:#000a;color:#ffd35c;font-size:1.6rem;line-height:2.6rem;text-align:center}
.nogames{grid-column:1/-1;grid-row:span 2}
.told{padding:0 1.4rem;margin-top:1rem;font-size:1.6rem;font-weight:600;line-height:1.5;height:2.4rem;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.told small{font-size:1.45rem;font-weight:500;opacity:.8}.told span{margin-right:.6rem}
.letters{grid-template-columns:repeat(9,6rem);margin-bottom:2rem}
.game{display:grid;grid-template-columns:26rem minmax(0,1fr);gap:5rem;align-items:start}.game .cover{height:39rem;content-visibility:visible}.game .cover svg{width:3.4rem;height:3.4rem}.game .cover span{font-size:2.4rem}
.game .acts{flex-wrap:wrap}.game dl{display:grid;grid-template-columns:12rem 1fr;gap:1rem 2rem;font-size:1.7rem}.game dt{opacity:.75}.game dd{font-weight:600}
`));

// ---------- what is installed ----------
let gameList=null,gamesFor='',gamesBusy=false,gamesAway=0; // the list belongs to one profile, so the next one never sees it
const gamesNow=()=>gamesFor==me.who&&gameList||[];
async function loadGames(){
  const who=me.who,r=await api('all-games');if(who!=me.who)return;
  if(Array.isArray(r.games)){gameList=r.games;gamesFor=who;gamesBusy=r.busy;gamesAway=r.away||0}
  return r;
}
const gameKey=g=>g.from+'/'+g.id,gameFrom=g=>GAMES[g.from]||'Steam',gameIcon=g=>ICONS[{epic:'bag',retroarch:'arcade',windows:'window'}[g.from]||'steam'];
const gamePic=g=>`/api/game-image/${g.from||'steam'}/${esc(g.id)}`;
const byName=new Intl.Collator([],{numeric:true,sensitivity:'base'});
// Like Steam's own shelf, until the whole list has been read once
function findGames(s){
  const all=gamesFor==me.who&&gameList||(shelves.steam||[]).map(g=>({...g,from:'steam',image:false})),starts=g=>g.title.toLowerCase().startsWith(s);
  return all.filter(g=>g.title.toLowerCase().includes(s)).sort((a,b)=>starts(b)-starts(a)||(b.at||0)-(a.at||0)).slice(0,8);
}
// Favourites stay on top, whatever the order. Every order falls back to the name
const ORDERS={played:'Recent',name:'Name',most:'Most played'};
const inOrder=(list,sort)=>[...list].sort((a,b)=>!!b.fav-!!a.fav||(sort=='name'?0:sort=='most'?(b.minutes||0)-(a.minutes||0):b.at-a.at)||byName.compare(a.title,b.title));
async function favourite(g,on,up=()=>gameView(g,closeView)){
  const ok=still(),r=await api('game',{id:g.id,from:g.from,action:on?'favourite':'unfavourite'});if(r.error)return ok()?tellView(g.title,r.error,up):0;
  for(const x of [g,...gamesNow()])if(gameKey(x)==gameKey(g))x.fav=on;
}
// Something to play tonight: rather one that hasn't been played in the last two weeks, and never the same one twice in a row
function surprise(list,up,not){
  const can=list.filter(g=>g.ready!==false&&(list.length<2||g!=not)),rested=can.filter(g=>Date.now()/1000-g.at>12e5),from=rested.length?rested:can,g=from[Math.floor(Math.random()*from.length)];
  if(g)gameView(g,up,()=>surprise(list,up,g));else tellView('Surprise me','There is no game to choose from yet.',up);
}
const firstLetter=g=>{const c=g.title.normalize('NFD')[0].toUpperCase();return /[A-Z]/.test(c)?c:/\p{L}/u.test(c)?c:'#'};
const played=n=>n<60?`${n} minutes`:`${n<600?(n/60).toFixed(1).replace('.0',''):Math.round(n/60).toLocaleString()} hours`;

// ---------- starting one ----------
const openFrom=k=>{const app=GAMES[k];play(k,{title:app},null,'Opening…','open',{id:k},`This is a demo. On the TV PC, ${app} opens here.`)};
async function startGame(g,up){
  const how={id:g.id,from:g.from},app=gameFrom(g),begin=more=>play(g.from,g,null,`Starting in ${app}…`,'game',{...how,...more},`This is a demo. On the TV PC, this game starts in ${app}.`);
  if(g.from!='retroarch'&&g.from!='windows')return begin();
  const ok=still(),s=await api('state');if(!ok())return;
  if(!s.running?.includes(g.from))return begin();const win=g.from=='windows';
  const back=up||closeView;
  view(g.title,[say(win?'Another Windows game is still open, and only one can run at a time.':'RetroArch is still open, and can only play one game at a time.'),say('Go back to it to save your game first. What isn’t saved is lost when it closes.','small'),
    row(button('pill','Cancel',back),button('pill',win?'Go back to that game':'Go back to RetroArch',()=>play(g.from,{title:app},null,'Opening…','open',{id:g.from},'')),button('pill','Close it and start this',()=>begin({sure:true})))],{up:back});
}

// ---------- the page ----------
function coverOf(g,f){
  let h=0;for(const c of g.title)h=(h*31+c.codePointAt())%360;
  const html=`${gameIcon(g)}<span>${esc(g.title)}</span>`,b=f?button('cover',html,f):el('div','cover',html);b.style.setProperty('--h',h);b.setAttribute('aria-label',`${g.title}. ${g.sub}`);b.classList.toggle('fav',!!g.fav);return b;
}
function showPic(b,g){
  if(!g.image||b.querySelector('img'))return;
  const i=new Image();i.alt='';i.decoding='async';
  i.onload=()=>{if(i.parentNode!=b)return;b.classList.add('done');b.classList.toggle('whole',Math.abs(i.naturalWidth/i.naturalHeight-2/3)>.12)};
  i.onerror=()=>{g.image=false;i.remove()};i.src=gamePic(g);b.append(i);
}
const dropPic=b=>{const i=b.querySelector('img');if(i){i.onerror=null;i.remove();i.src='';b.classList.remove('done','whole')}};
// For someone who has just set up the TV: where games come from, with a way to get there
function noGames(){
  const box=el('div','nogames');box.append(say('No games here yet.'));
  if(me.kid){box.append(say('A grown-up can add some from their own profile.','small'));return box}
  const have=Object.keys(GAMES).filter(k=>appList.some(a=>a.id==k)),tip={steam:'Steam: sign in, open your library and install a game.',epic:'Epic Games: sign in and install a game. A mouse and keyboard make this easier.',retroarch:'RetroArch: copy your own game files to this PC, then choose Import Content there.',windows:'Windows games: from another computer, copy a game’s folder or its installer into Shared > Windows games on this PC.'};
  box.append(...have.map(k=>say(tip[k],'small')),say('Installed games show up here by themselves.','small'),row(...have.filter(k=>k!='windows').map(k=>button('pill',GAMES[k],()=>openFrom(k)))));
  return box;
}
// at: the game to go back to, and what was chosen before
async function allGames(at={}){
  const menu=el('div','list'),out=el('div','results covers'),right=el('div'),told=el('p','told'),split=el('div','split lib'),covers=new Map();
  let from=at.from||'',sort=ORDERS[store('games')]?store('games'):'played',timer,timer2,shown=[],gone=false,was='',wanted=at.game,fresh=!at.from;
  const here=g=>()=>allGames({from,game:g?gameKey(g):''});
  // Only pictures on and near the screen are kept, so hundreds of them don't fill the graphics card
  const near=new IntersectionObserver(l=>{for(const e of l)e.isIntersecting?showPic(e.target,e.target.game):dropPic(e.target)},{root:out,rootMargin:'60% 0px'});
  const tell=g=>put(told,g?`<span>${esc(g.title)}</span> <small>${esc([g.system||gameFrom(g),g.sub].join(' · '))}</small>`:gamesFor==me.who&&gamesAway?'<small>Some games are on a drive that isn’t connected.</small>':'');
  const cover=g=>{
    const k=gameKey(g);let b=covers.get(k);if(b){b.game=g;b.classList.toggle('fav',!!g.fav);return b}
    b=coverOf(g,()=>startGame(b.game,here(b.game)));b.game=g;b.dataset.id=k;b.onpick=()=>tell(b.game);covers.set(k,b);near.observe(b);return b;
  };
  const fill=()=>{
    shown=inOrder(gamesNow().filter(g=>!from||g.from==from),sort);
    const now=sel,k=now?.dataset.id,i=[...out.children].indexOf(now);
    if(shown.length)out.replaceChildren(...shown.map(cover));
    else out.replaceChildren(gameList&&gamesFor==me.who&&!gamesBusy?noGames():el('p','none','Looking for your games…'));
    for(const b of menu.children)if('from'in b.dataset)b.classList.toggle('on',b.dataset.from==from);
    if(!sel?.game&&menu.contains(sel))tell();
    if(i>=0)pick(covers.get(k)?.isConnected?covers.get(k):out.children[Math.min(i,shown.length-1)]?.closest('button')||order);
    else if(wanted&&covers.get(wanted)?.isConnected&&menu.contains(sel)){pick(covers.get(wanted));wanted='';fresh=false}
    else if(fresh&&menu.contains(sel)&&out.querySelector('button')){pick(out.querySelector('button'));fresh=false}
  };
  const order=setting('update','Sort',ORDERS[sort],()=>{const all=Object.keys(ORDERS);sort=all[(all.indexOf(sort)+1)%all.length];store('games',sort);order.value_(ORDERS[sort]);out.scrollTop=0;fill()});
  const jump=setting('book','Letters','',()=>{if(shown.length)letters([...shown],here(),g=>{store('games','name');allGames({from,game:gameKey(g)})})});
  const any=setting('star','Surprise me','',()=>surprise([...shown],here()));
  const sources=()=>{
    for(const b of [...menu.children].slice(3))b.remove();
    const all=gamesNow(),have=Object.keys(GAMES).filter(k=>all.some(g=>g.from==k));if(from&&from!='windows'&&!have.includes(from))from='';if(from&&!have.includes(from))have.push(from);
    for(const k of ['',...(have.length>1?have:[])]){
      const n=k?all.filter(g=>g.from==k).length:all.length,b=setting({epic:'bag',retroarch:'arcade',steam:'steam',windows:'window'}[k]||'more',GAMES[k]||'All games',all.length?String(n):'',()=>{clearTimeout(timer);if(from!=k){from=k;out.scrollTop=0;fill()}const f=out.querySelector('button');if(f)pick(f)});
      b.dataset.from=k;b.onpick=()=>{tell();clearTimeout(timer);if(from!=k)timer=setTimeout(()=>{from=k;out.scrollTop=0;fill()},180)};menu.append(b); // moving past one doesn't show it
    }
  };
  const draw=()=>{const at=menu.contains(sel)&&sel.dataset.from;sources();if(at!=null&&at!==false&&!sel.isConnected)pick([...menu.children].find(b=>b.dataset.from==at)||order);fill()};
  const load=async()=>{
    const r=await loadGames();if(gone)return;
    if(!r||r.error){if(!gamesNow().length)out.replaceChildren(el('p','none',esc(r?.error||'')));return}
    const now=JSON.stringify(r);if(now!=was){was=now;draw()}
    if(r.busy)timer2=setTimeout(load,1500);
  };
  order.onpick=jump.onpick=any.onpick=()=>{clearTimeout(timer);tell()};menu.append(order,jump,any);sources();
  right.append(out,told);split.append(menu,right);
  view('All games',[split],{first:[...menu.children].find(b=>b.dataset.from==from)||order,onclose:()=>{gone=true;near.disconnect();clearTimeout(timer);clearTimeout(timer2)}});
  const about=()=>{const g=sel?.game;if(g)gameView(g,here(g))};
  // It moves to its new place among the favourites, and stays selected
  let busy=false;const star=async()=>{const g=sel?.game;if(!g||busy)return;busy=true;await favourite(g,!g.fav,here(g));busy=false;if(!gone)fill()};
  typing={type:e=>e.key=='Delete'&&!!sel?.game&&(e.repeat||star(),true),del:star,space:about,get also(){return sel?.game?['Favourite','Details']:''}};
  if(gamesNow().length)fill();else out.append(el('p','none','Looking for your games…'));
  hints();load();
}
function letters(list,up,go){
  const box=el('div','keys letters'),found=new Map();
  for(const g of list.sort((a,b)=>byName.compare(a.title,b.title)))if(!found.has(firstLetter(g)))found.set(firstLetter(g),g);
  for(const[c,g]of found)box.append(button('key',esc(c),()=>go(g)));
  view('Jump to a letter',[box,row(button('pill','Back',up))],{up});
}
function gameView(g,up,other){
  const pic=coverOf(g),box=el('div','game'),text=el('div'),facts=el('dl');showPic(pic,g);
  const fact=(k,v,name)=>{if(!v)return;const d=el('dd','',esc(v));d.translate=!name;facts.append(el('dt','',k),d)},again=()=>gameView(g,up,other);
  const fav=button('pill','',async()=>{await favourite(g,!g.fav,again);name()}),name=()=>{put(fav,g.fav?'Remove from favourites':'Add to favourites');pic.classList.toggle('fav',!!g.fav)};name();
  fact('From',gameFrom(g)+(g.system?` · ${g.system}`:''),true);fact('Last played',g.at?new Date(g.at*1000).toLocaleDateString([],{day:'numeric',month:'long',year:'numeric'}):'',true);fact('Time played',g.minutes?played(g.minutes):'');fact('Size',g.size?size(g.size):'');
  const start=button('pill','Play',()=>startGame(g,again));
  text.append(facts,...(g.ready===false?[say('RetroArch doesn’t know yet what to play this with. Start it once in RetroArch and choose a core there.','small')]:[]),
    row(start,...(other?[button('pill','Another one',other)]:[]),fav,...(g.from=='steam'?[button('pill','Open in Steam',()=>play('steam',g,null,'Opening in Steam…','game',{id:g.id,from:'steam',action:'manage'},'This is a demo. On the TV PC, Steam shows this game here.'))]:g.from=='epic'?[button('pill','Open Epic Games',()=>openFrom('epic'))]:[]),button('pill','Back',up)));
  box.append(pic,text);view(g.title,[box],{first:start,up});
  if(!g.size&&g.from=='epic')api(`game-room?from=epic&q=${encodeURIComponent(g.id)}`).then(r=>{if(r.size){g.size=r.size;if(facts.isConnected)fact('Size',size(r.size))}});
}

// The way in from the Steam shelf: its last card
Object.assign(SHELF.steam,{end:{id:'all-games',title:'All games',sub:'Everything from Steam, Epic Games, RetroArch and Windows'},open:(i,b)=>i.id=='all-games'?allGames():play('steam',i,b,'Starting in Steam…','game',{id:i.id},'This is a demo. On the TV PC, this game starts in Steam.')});
