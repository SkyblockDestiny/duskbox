// Shows the page in other languages. Loaded after the other scripts, which only know English.
// It watches the page and swaps each text for the one in languages/xx.json, before it is painted. What isn't in there stays English.
// Text from outside is left alone: names the server sends, titles, addresses, codes. For anything else, put translate="no" on its element.
Object.assign(ICONS,{language:S('<circle cx="12" cy="12" r="9.500"/><path d="M8 9.500h8M12 7.500v2M14.500 9.500c-.8 3-3 5.200-6 6.500M9.700 12c1.200 2 3 3.300 5.300 4"/>')});
document.head.append(el('style','',`
#date::first-letter{text-transform:uppercase} /* some languages write days in small letters */
[dir=rtl] header{right:auto;left:5rem}[dir=rtl] #hints{left:auto;right:5rem}[dir=rtl] .all #hints,[dir=rtl] .view #hints{left:auto;right:9rem}[dir=rtl] #hints b{margin:0 0 0 .6rem}
[dir=rtl] #panel{right:auto;left:2rem;transform:translateX(-110%)}[dir=rtl] .panel #panel{transform:none}
[dir=rtl] .item em{margin:0 auto 0 0}[dir=rtl] .url,[dir=rtl] .code,[dir=rtl] .ways:not(.two) span:nth-child(3n){direction:ltr;text-align:right}
`));
// Rows of tiles go by number, so from right to left the arrows swap there. Everywhere else they go by place already
const sideways=dx=>document.documentElement.dir=='rtl'?-dx:dx;
{const go=toward,shift=moveTile;toward=(dx,dy)=>go(grid()?sideways(dx):dx,dy);moveTile=(dx,dy)=>shift(sideways(dx),dy)}
const LANGUAGE=(()=>{
  let code='en',list={en:'English'},listed,exact=new Map,patterns=[],known=new Map,given='',both;
  const names=new Map,was=new WeakMap,labels=new WeakMap,missing=new Set;
  const BOLD='\uE000',PLAIN='\uE001',LINE='\uE002',BOTH='{name} and {name2}',same=t=>t.replace(/’/g,"'");

  // ---------- from English to the other language ----------
  function learn(texts){
    exact=new Map;patterns=[];known=new Map;missing.clear();both=texts[BOTH]||BOTH;
    for(const [k,to] of Object.entries(texts)){
      if(k[0]=='_'||k==BOTH||!to)continue;
      const key=marks(same(k)),holes=[];
      if(!/\{\w+\}/.test(key)){exact.set(key,to);continue}
      const re=hole=>RegExp('^'+key.split(/\{(\w+)\}/).map((t,i)=>i%2?/^n\d*$/.test(t)?'(\\d[\\d.,]*)':t=='why'?'(.+?)':`((?:${hole})+?)`:t.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')).join('')+'$');
      key.replace(/\{(\w+)\}/g,(_,h)=>holes.push(h));
      patterns.push({re:re('(?![.!?…] | · )[^\uE000-\uE002]'),loose:re('[^\\uE000-\\uE002]'),holes,to,size:key.replace(/\{\w+\}/g,'').length});
    }
    patterns.sort((a,b)=>b.size-a.size); // the most exact one first
  }
  const marks=t=>t.replace(/\*([^*]+)\*/g,BOLD+'$1'+PLAIN);
  // {n: 3} picks the right one from {"one": …, "other": …}
  const fill=(to,put)=>marks(typeof to=='string'?to:to[new Intl.PluralRules(code).select(+put.n||0)]??to.other).replace(/\{(\w+)\}/g,(all,h)=>h in put?put[h]:all);
  // Most of what gets filled in is a name and stays as it is. These are texts, dates and numbers of our own
  function hole(name,v){
    switch(name.replace(/\d+$/,'')){
      case'n':return/^\d+\.\d+$/.test(v)?(+v).toLocaleString(locale(),{minimumFractionDigits:v.split('.')[1].length}):v;
      case'ago':case'size':case'time':case'why':case'choice':return tr(v);
      case'date':case'month':{const d=new Date(name=='date'?v:/\d/.test(v)?'1 '+v:`1 ${v} 2000`);return isNaN(d)?v:d.toLocaleDateString([],{month:name=='date'?'short':'long',...(name=='date'&&{day:'numeric'}),...(/\d{4}/.test(v)&&{year:'numeric'})})}
      case'names':return v.split(' and ').reduce((name,name2)=>fill(both,{name,name2}));
    }
    return v;
  }
  const own=t=>[...names.values()].some(s=>s.has(t));
  // loose: a name may also have a dot or a separator in it. Only when nothing else fits, or it would swallow the sentence before
  function find(t,loose){
    const key=same(t.replace(/\s+/g,' '));if(exact.has(key))return fill(exact.get(key),{});
    for(const p of patterns){const m=(loose?p.loose:p.re).exec(key);if(m)return fill(p.to,Object.fromEntries(p.holes.map((h,i)=>[h,hole(h,m[i+1])])))}
  }
  // The whole text, or else its parts: between dots, sentence by sentence, around bold words
  function tr(text){
    if(code=='en'||!/\p{L}{2}|\d [dh]\b/u.test(text))return text;
    const t=text.trim();if(t!=text)return text.replace(t,()=>tr(t));
    if(own(t))return t;
    if(known.has(t))return known.get(t);
    let out=find(t);
    for(const cut of[/(\uE002+)/,/(\s+·\s+)/])if(out==null&&cut.test(t))out=t.split(cut).map((p,i)=>i%2?p:tr(p)).join('');
    if(out==null){
      const s=t.split(/(?<=[.!?…][\uE001”]?)(\s+)(?=\S)/),got=[];let whole=true; // sentences and the spaces between them
      if(s.length>1){
        for(let i=0;i<s.length;){let j=s.length,o;for(;j>i;j-=2)if((o=j-i<s.length?find(s.slice(i,j).join('')):null)!=null)break;
          if(o==null){j=i+1;whole=false;o=find(t,true)!=null?s[i]:parts(s[i])}got.push(o,s[j]||'');i=j+1}
        out=!whole&&find(t,true)||got.join('');
      }else out=find(t,true)??parts(t);
    }
    if(known.size>3000)known.clear();known.set(t,out);return out;
  }
  function parts(t){
    if(own(t))return t;
    const cut=/([\uE000\uE001]+|^[:,;]\s*)/;if(cut.test(t))return t.split(cut).map((p,i)=>i%2?p:p&&tr(p)).join('');
    if(/\p{L}{2}/u.test(t))missing.add(t);return t;
  }

  // ---------- what comes from outside ----------
  // Names in the server's answers, kept per question so that they are forgotten again. The big lists of apps and films are told by their place on the page
  const NAMED=/^(name|label|model|models|people|host|login|weather|jellyfin|town|area|place|where)$/,PLACED=/^(apps|games|shelf|search|hidden|overlay|store.*|update|alerts)$/;
  function names_(o,into,key=''){
    if(typeof o=='string'){if(NAMED.test(key)&&o)into.add(o.trim())}
    else if(Array.isArray(o))o.forEach(x=>names_(x,into,key));
    else if(o)for(const k in o)if(k!='notices')names_(o[k],into,k);
  }
  const STAYS='[translate=no],.url,.code,.typed:not(.empty),.notes,.card:not([data-id="all-games"]) .art,.cover,.pic,#nowPill,#nowTitle,#nowArtist,#weather,#clock,#date,#saver,#outBtn em,script,style,svg';
  const ours=b=>/^(more|store|allgames|all-games)$/.test(b?.dataset.id),nameOn=b=>b?.querySelector(b.matches('.tile,.card')?'.art span':'b,span')?.textContent||'';
  const few=t=>t.split(/(\s·\s)/).map(p=>/^(\d+ min left|Played .+|Installed|Series|App|(Steam|Epic Games|RetroArch) game)$/.test(p)?tr(p):p).join(''); // beside the title of a film or episode
  // How to translate a text in this place, or nothing if it stays
  function way(e,t){
    if(!e||e.closest(STAYS))return;
    const b=e.closest('.tile,.card,.hit'),flat=/^flat-/.test(b?.dataset.id);
    if(b?.matches('.tile'))return e.matches('.label')?flat?null:tr:ours(b)?tr:null;
    if(b?.matches('.hit')){
      const pic=b.querySelector('.pic'),film=pic&&!pic.matches('.app');
      if(e.tagName=='B')return!b.matches('.own')&&(b.dataset.id||film||t.toLowerCase()==typing?.value?.().toLowerCase())?null:tr; // .own: one of our settings, also when typed exactly
      if(film)return few;
      return b.dataset.id&&!pic?.querySelector('svg')&&t!='Installed'?null:tr;
    }
    if(e.matches('#hero h1'))return sel?.matches('.card,.tile')&&!ours(sel)?null:tr;
    if(e.matches('.told')||e.matches('#view h2,#view [role=dialog]')&&$('#view .game'))return; // the title of a game
    if(e.matches('#hero p'))return sel?.matches('.card')&&!ours(sel)?few:/^flat-/.test(sel?.dataset.id)?null:tr;
    if(e.matches('#view h2,#app h2,#view,#app'))return t==given||viewFrom?.matches?.('.tile')&&!ours(viewFrom)&&t==nameOn(viewFrom)?null:tr;
    if(e.matches('.about .say:first-child'))return t=>exact.has(same(t))?tr(t):t; // what an app says about itself
    return tr;
  }
  // The name on the last button that was pressed is often the title of what opens
  addEventListener('click',e=>{const b=e.target.closest?.('button'),game=$('#view .game .cover span');if(!b)return;if(game)return given=game.textContent;const n=nameOn(b),named=b.matches('.tile,.card,.cover')?!ours(b):b.matches('.hit')&&(b.dataset.id||b.querySelector('.pic:not(.app)'));
    if(named)given=n;else if(english(b)==given)given=''},true);

  // ---------- the page ----------
  const plain=n=>n.nodeType==3&&n.data.trim();
  const mixed=e=>e?.firstElementChild&&[...e.children].every(c=>/^(B|BR)$/.test(c.tagName)&&!c.firstElementChild)&&[...e.childNodes].some(plain);
  // A text with bold words in it is translated as one
  function unit(n){const p=n.parentElement;return mixed(p)?p:p?.tagName=='B'&&mixed(p.parentElement)?p.parentElement:n}
  const read=u=>u.nodeType==3?u.data:[...u.childNodes].map(n=>n.nodeType==3?n.data:n.tagName=='BR'?LINE:BOLD+n.textContent+PLAIN).join('');
  function write(u,t){
    if(u.nodeType==3){u.data=t;return}
    u.replaceChildren(...t.split(/(\uE000[^\uE001]*\uE001|\uE002)/).filter(Boolean).map(p=>{if(p==LINE)return document.createElement('br');if(p[0]!=BOLD)return p;const b=document.createElement('b');b.textContent=p.slice(1,-1);return b}));
  }
  function text(u){
    const now=read(u),old=was.get(u),en=old&&old.out==now?old.en:now,f=code!='en'&&way(u.nodeType==3?u.parentElement:u,en.trim()),out=f?f(en):en;
    was.set(u,{en,out});if(out!=now){write(u,out);return true}
  }
  function label(e){
    const now=e.getAttribute('aria-label')??e.getAttribute('placeholder');if(!now)return;
    const at=e.hasAttribute('aria-label')?'aria-label':'placeholder',old=labels.get(e),en=old?.out==now?old.en:now;let out=en;
    if(code!='en'){
      if(e.matches('.tile,.card,.cover')){const n=ours(e)?english(e.querySelector('.art span')):nameOn(e),rest=en.slice(n.length+2),f=e.matches('.card')&&!ours(e)?few:/^flat-/.test(e.dataset.id)?null:tr;if(f&&rest&&en.startsWith(n))out=`${ours(e)?tr(n):n}. ${f(rest)}`}
      else out=way(e,en)?.(en)??en;
    }
    labels.set(e,{en,out});if(out!=now)e.setAttribute(at,out);
  }
  function walk(root){
    let changed=false;const seen=new Set;
    if(root.nodeType==3){const u=unit(root);return root.isConnected&&!!root.data.trim()&&text(u)}
    if(root.nodeType!=1||!root.isConnected)return;
    for(const e of[root,...root.querySelectorAll('[aria-label],[placeholder]')])label(e);
    const nodes=[],w=document.createTreeWalker(root,NodeFilter.SHOW_TEXT);while(w.nextNode())if(w.currentNode.data.trim())nodes.push(w.currentNode);
    for(const n of nodes){if(!n.isConnected)continue;const u=unit(n);if(!seen.has(u)){seen.add(u);changed=text(u)||changed}}
    return changed;
  }
  const watch=new MutationObserver(all=>{
    const roots=new Set;for(const m of all)if(m.type=='childList'){m.addedNodes.forEach(n=>roots.add(n))}else if(m.type=='attributes')label(m.target);else roots.add(m.target);
    let changed=false;for(const r of roots)changed=walk(r)||changed;
    watch.takeRecords(); // our own changes
    if(changed&&sel?.isConnected&&sel.closest('#view,#panel'))reveal(sel); // texts can be longer now
  });

  // ---------- which language ----------
  // The region the browser was set to, if it speaks this language: 24 hours in Britain, 12 in the US
  const locale=()=>navigator.languages.find(l=>l.split('-')[0]==code.split('-')[0])||code;
  for(const f of['toLocaleString','toLocaleTimeString','toLocaleDateString']){const real=Date.prototype[f];Date.prototype[f]=function(l,o){const h=o?.hour&&store('clock');return real.call(this,l?.length?l:locale(),h==12||h==24?{...o,hourCycle:h==24?'h23':'h12'}:o)}}
  const automatic=()=>{for(const l of navigator.languages)for(const c of[l,l.split('-')[0]])if(list[c])return c;return'en'};
  const file=async f=>{try{const r=await real(`languages/${f}.json`);return r.ok?await r.json():null}catch{return null}};
  let changing=Promise.resolve();
  const use=want=>changing=changing.then(async()=>{
    listed??=file('index').then(l=>{if(l)list=l});await listed;
    const next=list[want]?want:automatic();if(next==code)return;
    const texts=next=='en'?{}:await file(next);if(!texts)return;
    learn(texts);code=next;const h=document.documentElement;h.lang=code;h.dir=texts._direction=='rtl'?'rtl':'ltr';
    watch.disconnect();walk(document.body);
    if(code!='en')watch.observe(document.body,{subtree:true,childList:true,characterData:true,attributes:true,attributeFilter:['aria-label','placeholder']});
    tick();
  }).catch(()=>{});
  // The server says which language the profile uses. The answer waits until it is ready, so nothing shows in English first
  const real=window.fetch.bind(window);
  window.fetch=async(url,o)=>{
    const path=typeof url=='string'&&/^\/api\/([\w-]+)/.exec(url)?.[1];
    if(path&&typeof o?.body=='string')try{const{name}=JSON.parse(o.body);if(name)names.set('typed',new Set([String(name)]))}catch{}
    const r=await real(url,o);if(!path||PLACED.test(path))return r;
    const got=await r.text();
    try{const j=JSON.parse(got),into=new Set;names_(j,into);names.set(path+(o?.body?'!':''),into);if(path=='state'&&j.profile)await use(j.profile.language)}catch{}
    return new Response(got,{status:r.status,headers:{'Content-Type':r.headers.get('Content-Type')||''}});
  };
  // What a part of the page said before it was translated
  const english=e=>{const out=[],seen=new Set,w=document.createTreeWalker(e,NodeFilter.SHOW_TEXT);
    while(w.nextNode()){const n=w.currentNode,u=unit(n);if(!n.data.trim()||seen.has(u))continue;seen.add(u);const now=read(u),o=was.get(u);out.push((o?.out==now?o.en:now).replace(/[\uE000-\uE002]/g,'').trim())}return out.join(' ')};
  return {use,english,missing,tr,get code(){return code},get list(){return list},get name(){return list[code]}};
})();

// ---------- choosing one ----------
function languageList(now,choose){
  const box=el('div','list');
  for(const c in LANGUAGE.list){const b=setting('language',LANGUAGE.list[c],c==now?'Now':'',()=>choose(c));b.dataset.id=c;b.children[1].translate=false;box.append(b)}
  return box;
}
// who: another profile than the one in use
function chooseLanguage(done=()=>prefs('language'),who,now=LANGUAGE.code){
  const box=languageList(now,async language=>{const r=await api('language',{language,who});if(r.error)return tellView('Language',r.error,done);if(!who)await LANGUAGE.use(language);done()});
  view('Language',[box,say('What isn’t translated yet is shown in English. Anyone can help translate, on Duskbox’s page on GitHub.','small')],{up:done,first:[...box.children].find(b=>b.dataset.id==now)});
}
// The first question at the first start
async function firstLanguage(){
  if(Object.keys(LANGUAGE.list).length<2)return welcome();
  const box=languageList('',async language=>{await api('language',{language});await LANGUAGE.use(language);welcome()});
  view('Language',[box],{first:[...box.children].find(b=>b.dataset.id==LANGUAGE.code),up:()=>{api('welcome',{});closeView()}});
}
