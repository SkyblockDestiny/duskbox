// Comfort: bigger text, high contrast, less motion, a softer picture in the evening, and what a screen reader is told. Loaded after the other files.
Object.assign(ICONS,{
 sofa:S('<path d="M5 11V8.500a3 3 0 0 1 3-3h8a3 3 0 0 1 3 3V11"/><path d="M2.500 12.500a2 2 0 0 1 4 0V15h11v-2.500a2 2 0 0 1 4 0v6h-19zM5 18.500V20M19 18.500V20"/>')
});
document.head.append(el('style','',`
#told{position:fixed;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}
#evening{position:fixed;inset:0;z-index:30;pointer-events:none;mix-blend-mode:multiply;visibility:hidden;background:#fff;transition:background 2s,visibility 0s 2s}
#evening.on{visibility:visible;transition-delay:0s}
.calm *,.calm *::before,.calm *::after{transition:none!important}.calm .wait i{animation:none;width:100%;opacity:.5}
.calm .mood u,.calm .mood b,.calm .mood .stars,.calm .mood img{animation:none}
.comfy .acts{margin-top:0}.comfy .pill[aria-pressed=true]::before{content:"✓";margin-right:.7rem}
.comfy .say{margin-bottom:1.2rem}
.big.view.low header{opacity:0;visibility:hidden}.big .label{white-space:normal}
.big .tile .art{flex-direction:column;gap:.3vw;padding:0 .6rem;text-align:center;line-height:1.15}.big .tile .art svg,.big .tile .art img{width:2.3vw;height:2.3vw}.big .tile .art span{line-height:1.12}
.big .lib .results{grid-template-columns:repeat(2,minmax(0,1fr))}.big .lib .covers{grid-template-columns:repeat(4,minmax(0,1fr));height:min(43.2rem,100vh - 22rem)}.big .card .art{font-size:1.4rem;line-height:1.15;padding:.6rem .7rem 1rem}.big .game .cover{height:min(39rem,100vh - 25rem)}.big .lib .list{gap:.3rem}.big .lib .item{padding:.35rem 1.4rem}

@media (prefers-reduced-transparency:reduce){#dock,#panel,#hud{background:#1b2130;backdrop-filter:none}}
.strong{background:#000}
.strong #shade{background:#000000b8}.strong.deep #shade,.strong.view #shade,.strong.panel #shade{background:#000000d9}
.strong #hero p,.strong #nowPill,.strong #view h3,.strong #panel h3,.strong .item em,.strong .hit small,.strong .none,.strong .say.small,.strong .typed.empty,.strong .guide small,.strong .faces small,.strong .opt.line em,
.strong #nowBox small,.strong .walls .label,.strong .ways.two span,.strong #appIn button{opacity:1}
.strong .item,.strong .hit,.strong .key,.strong .pill,.strong .opt,.strong .round,.strong .typed,.strong #hints b,.strong .guide b,.strong #dock,.strong .days>div,.strong #notices p{background:#0a0d14;box-shadow:inset 0 0 0 .12rem #ffffff80}
.strong #panel,.strong #hud{background:#000;backdrop-filter:none;box-shadow:0 0 0 .15rem #fff}.strong #dock{backdrop-filter:none}
.strong .lib .item.on:not(.sel){background:#39415a}
.strong #hero::before{display:none}
.strong .art{background:linear-gradient(#000000bf,#000000bf),var(--bg);color:#fff}
.strong .pic{box-shadow:inset 0 0 0 9rem #000000bf;color:#fff!important}.strong .pic.app{box-shadow:none}
.strong .item.sel,.strong .hit.sel,.strong .key.sel,.strong .pill.sel,.strong .opt.sel,.strong .round.sel,.strong #appIn button.sel{background:#fff;color:#000;box-shadow:0 0 0 .2rem #000,0 0 0 .55rem #ffd23f}
.strong .sel>.art,.strong .faces .sel .face{box-shadow:0 0 0 .25rem #000,0 0 0 .7rem #ffd23f}
.strong #app{background:#000}.strong .say.bad,.strong #notices b{color:#ffd9b8}.strong .notes li::marker{color:#fff}
`));

// ---------- what each person has chosen, kept in this browser like the wallpaper ----------
const SIZES={normal:['Normal',1],large:['Large',1.15],extra:['Extra large',1.3]},SOFT={little:['A little','#e0cab0'],medium:['Medium','#c7a380'],lot:['A lot','#b68c66']};
const comfortOf=()=>me.who=='first'?'comfort':'comfort-'+me.who,slow=matchMedia('(prefers-reduced-motion:reduce)');
let liking={},shownSoft=0;
const oclock=h=>new Date(2026,0,1,h).toLocaleTimeString([],{hour:'numeric',minute:'2-digit'});
// From the chosen hour until 6 in the morning
const isEvening=(from,h=new Date().getHours())=>from>0&&(h>=from||h<6);
const comfortNow=()=>[on('big')&&SIZES[liking.text][0]+' text',liking.strong&&'High contrast',liking.calm&&'Less motion',liking.from&&'Evening dimming'].filter(Boolean).join(' · ')||'Standard';
function comfortable(key=comfortOf()){
  try{liking=JSON.parse(store(key)||'{}')||{}}catch{liking={}}
  store('comfort-last',JSON.stringify(liking)); // so the next start looks right before the server has said who it is
  document.documentElement.style.setProperty('--text',(SIZES[liking.text]||SIZES.normal)[1]);
  B.classList.toggle('big',!!SIZES[liking.text]&&liking.text!='normal');
  calm=slow.matches||!!liking.calm;B.classList.toggle('calm',calm);B.classList.toggle('strong',!!liking.strong);evening();
}
function evening(){
  const e=$('#evening'),yes=isEvening(liking.from)||liking.from&&shownSoft>Date.now();
  e.classList.toggle('on',!!yes);e.style.background=yes?(SOFT[liking.soft]||SOFT.medium)[1]:'';
}
slow.addEventListener('change',()=>comfortable());setInterval(evening,2e4);comfortable('comfort-last');

function comfort(at='',done=()=>prefs('comfort')){
  const body=el('div','comfy'),now={text:'normal',strong:false,calm:false,from:0,soft:'medium',...liking};
  const part=(key,title,choices,text)=>{
    const h=el('h3','',title),r=row(...choices.map(([value,name])=>{const b=button('pill',esc(name),()=>like(key,value));b.dataset.id=key+value;if(key=='from'&&value)b.translate=false;b.setAttribute('aria-pressed',now[key]===value);return b}));
    r.setAttribute('role','group');r.setAttribute('aria-label',title);body.append(h,...(text?[say(text,'small')]:[]),r);
  };
  const like=(key,value)=>{
    store(comfortOf(),JSON.stringify({...liking,[key]:value}));comfortable();
    if(liking.from&&/from|soft/.test(key)){shownSoft=Date.now()+5000;evening();setTimeout(evening,5100)} // show it for a moment, also during the day
    for(const b of body.querySelectorAll(`[data-id^="${key}"]`))b.setAttribute('aria-pressed',b.dataset.id==key+value);
    pick(sel);
  };
  part('text','Text size',Object.entries(SIZES).map(([id,[name]])=>[id,name]));
  part('strong','High contrast',[[false,'Off'],[true,'On']]);
  part('calm','Motion',[[false,'Follow the system'],[true,'Always reduced']]);
  part('from','Evening dimming',[[0,'Off'],...[18,19,20,21,22,23].map(h=>[h,oclock(h)])],'Softer and warmer from this time until 6 in the morning. Only Duskbox’s own pages change, not videos, games or other apps.');
  part('soft','How much',Object.entries(SOFT).map(([id,[name]])=>[id,name]));
  const end=row(button('pill','Done',done));end.style.marginTop='2.4rem';body.append(end);
  view('Comfort',[body],{up:done,first:[...body.querySelectorAll('button')].find(b=>b.dataset.id==at)});
}

// A page that has been scrolled needs the room where the clock is
$('#view').addEventListener('scroll',e=>B.classList.toggle('low',e.target.scrollTop>8));

// ---------- for a screen reader ----------
// Says something that happens away from the selection. Emptied first, so the same words twice are read twice
let tellAt;function announce(text){const t=$('#told');t.textContent='';clearTimeout(tellAt);if(text)tellAt=setTimeout(()=>t.textContent=text,120)}
// Focus goes to a button when a page opens, so the text beside it is tied to the page and read out first
function describe(dialog,root=dialog,live){
  const ids=[];
  const add=e=>{e.id||='text'+describe.n++;ids.push(e.id)};
  for(const e of root.children)if(!e.matches('h2,svg,.acts,[hidden]')){if(!e.querySelector('button')&&!e.matches('button'))add(e);else e.querySelectorAll('.say').forEach(add)}
  for(const w of root.querySelectorAll('.wait')){w.setAttribute('role','progressbar');w.setAttribute('aria-label','Working')}
  if(live)root.querySelector('p')?.setAttribute('role','status');
  ids.length?dialog.setAttribute('aria-describedby',ids.join(' ')):dialog.removeAttribute('aria-describedby');
}
describe.n=1;
// Search results arrive while the selection stays on the keys
let heard='';new MutationObserver(()=>{
  if(sel?.closest('#view'))reveal(sel); // new text can push the selection out of sight
  clearTimeout(announce.wait);announce.wait=setTimeout(()=>{
  const r=$('#view .results');if(!r||!r.offsetParent)return heard='';
  const n=r.querySelectorAll('.hit').length,t=n?`${n} result${n>1?'s':''}`:r.querySelector('.none')?.textContent||'';if(t!=heard)announce(heard=t);
},500)}).observe($('#view'),{childList:true,subtree:true});
