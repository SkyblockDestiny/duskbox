// The online demo: answers the page's questions from recorded.js, where the real Duskbox would ask server.py. Nothing leaves the browser.
(()=>{
  const R=RECORDED,L=R.library,have=new Set(),real={error:'This part works on a real Duskbox. This is the online demo.'},ok={ok:true};
  let sound={on:true,level:45,muted:false,out:0},layout=null,job={state:'idle'},scanning=false,ads='on',change={state:'idle'},update='idle',auto=false,weather=structuredClone(RECORDED.forecast),sleepEnds=0,back={state:'idle'},show='off',homepage='off';
  const alerts={on:false,host:'ntfy.sh',own:false,topic:'this7-is2an-examp-le234',qr:'',problem:'',waiting:0};
  window.demoIcon=id=>L.apps[id]?.icon||'';window.demoShot=id=>L.apps[id]?.shot||'';
  const colors=['#355c9c,#6f9bd8','#7a3b8f,#b06fc4','#1f7a63,#52b896','#a34a2a,#dd8a5c','#37424f,#66788c','#8a2f4c,#cc6484'];
  const tile=id=>({id:'flat-'+id,name:L.apps[id].name,sub:L.apps[id].sub,more:true,icon:'',...(demoIcon(id)&&{img:demoIcon(id)}),bg:`linear-gradient(135deg,${colors[id.length%colors.length]})`});
  const listed=id=>{const{icon,shot,more,...a}=L.apps[id];return{...a,installed:have.has(id)}};
  // Profiles and kids mode, as profiles.py does it, without the waiting after a wrong PIN
  const P=R.profiles,limited=()=>P.locked||cur().kid,cur=()=>P.list.find(p=>p.id==P.now),fit=a=>!/^(browser|files|settings|desktop|store)$/.test(a.id);let pin='';
  const refused={error:'That isn\'t part of this profile.'},whoNow=()=>{const p=cur();return{who:p.id,name:p.name,many:P.list.length>1,kid:p.kid,locked:P.locked,left:p.kid&&p.minutes?p.minutes*60:null,bed:false,language:p.language||''}};
  function people(b){
    const p=P.list.find(p=>p.id==b.id),none={error:'That profile isn\'t there any more.'};
    if(b.action=='switch'){if(!p)return none;if((cur().kid&&p.id!=P.now||P.locked&&!p.kid)&&b.pin!=pin)return{needs:'pin',wait:0,...(b.pin&&{error:'That PIN isn\'t right.'})};P.now=p.id;P.locked=false;return ok}
    if(b.action=='leave'){P.locked=!!pin&&!cur().kid&&P.list.some(p=>p.kid);return ok}
    if(b.action=='more')return b.pin==pin?ok:{needs:'pin',wait:0,...(b.pin&&{error:'That PIN isn\'t right.'})};
    if(limited())return refused;
    if(b.action=='apps')return R.apps.filter(fit).map(({id,name})=>({id,name}));
    if(b.action=='pin'){pin=b.pin;P.pin=true;return ok}
    if(b.action=='add'){const id='p'+Date.now();P.list.push({id,name:b.name,color:b.color||0,face:b.face||'smile',kid:false,apps:[],minutes:0,weekend:null,bed:null,used:0,jellyfin:null,language:cur().language});return{ok:true,id}}
    if(!p)return none;
    if(b.action=='remove'){P.list=P.list.filter(x=>x!=p);return ok}
    if(b.kid&&!pin)return{needs:'new-pin'};if('kid'in b&&p.id==P.now)return{error:'Switch to another profile first.'};
    for(const k of['name','color','face','kid','minutes','weekend','bed'])if(k in b)p[k]=b[k];
    if(b.app)p.apps=[...p.apps.filter(i=>i!=b.app),...(b.on?[b.app]:[])];return ok;
  }
  function apps(){
    if(limited())return P.locked?[]:[...R.apps,...[...have].map(tile)].filter(a=>cur().apps.includes(a.id)).map(({more,...a})=>a);
    const all=[...R.apps,...[...have].map(tile)],by=Object.fromEntries(all.map(a=>[a.id,a])),out=[],seen=new Set(layout?.hidden||[]);
    for(const page of['home','more'])for(const id of layout?.[page]||[])if(by[id]&&!seen.has(id)){seen.add(id);const{more,...a}=by[id];out.push(page=='more'?{...a,more:true}:a)}
    return[...out,...all.filter(a=>!seen.has(a.id))];
  }
  function get(path,q){
    switch(path){
      case'apps':return apps();
      case'state':return{...R.state,profile:whoNow()};
      case'profiles':return limited()?{...P,list:P.list.map(({id,name,color,face,kid})=>({id,name,color,face,kid}))}:structuredClone(P);
      case'glance':{const g=structuredClone(R[q.has('full')?'glance?full=1':'glance']);if(limited())g.notices=[];g.weather=weather.now||null;if(g.playing)g.playing.on=sound.on;if(g.volume)g.volume={...g.volume,level:sound.level,muted:sound.muted};g.sleep=sleepEnds>Date.now()?Math.ceil((sleepEnds-Date.now())/6e4):0;return g}
      case'options':return{...R.options,alerts:alerts.on,overlay:show,weather:weather.town||null,layout:!!layout,hidden:layout?.hidden?.length||0};
      case'hidden':return(layout?.hidden||[]).map(id=>[...R.apps,...[...have].map(tile)].find(a=>a.id==id)).filter(Boolean);
      case'all-games':return limited()?{...R[path],games:R[path].games.filter(g=>!P.locked&&cur().apps.includes(g.from))}:R[path];
      case'photos':return 0;
      case'recover':if(q.has('place'))return{more:false,items:q.get('path')?[{name:'Beach.jpg',dir:false,size:34e5,gone:true}]:[{name:'Holiday 2026',dir:true,size:0,gone:true},{name:'Wedding.mp4',dir:false,size:42e8,gone:true},{name:'Home videos',dir:true,size:0,gone:false}]};
        {const n=Math.floor(Date.now()/1e3);return[{id:'drive:Films',name:'Films',times:[1,2,3,26,50,170].map(h=>n-h*3600)},{id:'bin:Shared',name:'Shared',times:[]}]}
      case'recover-status':return back;
      case'storage':R.storage.backup.last=backedUp||Date.now()/1e3-18e3;return R.storage;
      case'storage-status':return{...change,copy:R.storage.copy,restore:bringing};
      case'backup-days':{const was=R[path].days[0].time,now=Math.floor(Date.now()/1e3)-18e3;return{days:R[path].days.map(d=>({...d,time:d.time-was+now}))}}
      case'adblock':return{state:ads};
      case'alerts':return alerts;
      case'overlay':return{now:show,late:[]};
      case'programs':return{programs:Object.entries(programs).map(([id,state])=>({id,state,port:0}))};
      case'away':return away=='on'?{state:'on',address:'100.101.102.103',name:'duskbox.example.ts.net',expires:0}:{state:'off'};
      case'homepage':return homepage=='on'?{state:'on',port:80,name:'http://duskbox.local',address:'http://192.168.1.20',qr:''}:{state:'off'};
      case'bluetooth':return{...R.bluetooth,scanning};
      case'update':return{...R.update,state:update,auto};
      case'search':{const s=(q.get('q')||'').toLowerCase();return R.shelf.filter(m=>m.title.toLowerCase().includes(s))}
      case'towns':return real;
      case'forecast':{const day=n=>{const d=new Date;d.setDate(d.getDate()+n);return[d.getFullYear(),d.getMonth()+1,d.getDate()].map(n=>String(n).padStart(2,'0')).join('-')};return{...weather,days:weather.days?.map((d,n)=>({...d,date:day(n)}))}}
      case'store-status':return job;
      case'store-details':return L.apps[q.get('q')]?.more||{by:'',text:'',size:0,shot:false};
      case'store':{
        const s=(q.get('q')||'').trim().toLowerCase(),g=q.get('group')||'popular';
        if(s)return Object.values(L.apps).filter(a=>(a.name+' '+a.sub).toLowerCase().includes(s)).sort((a,b)=>b.name.toLowerCase().startsWith(s)-a.name.toLowerCase().startsWith(s)).slice(0,12).map(a=>listed(a.id));
        return(g=='installed'?[...have]:L.groups[g]||[]).map(listed);
      }
    }
    return R[path]??real;
  }
  function post(path,b){
    const act=b.action;if(path=='profiles')return people(b);
    switch(path){
      case'open':{const a=R.apps.find(a=>a.id==b.id);return{airplay:1,fcast:1}[a?.id]?{tip:a.sub,pin:a.id=='airplay'?'4827':''}:{demo:true}}
      case'game':if(/favourite$/.test(act)){for(const g of R['all-games'].games)if(g.from==b.from&&g.id==b.id)g.fav=act=='favourite';return ok}return{demo:true};
      case'play':case'power':return{demo:true};
      case'media':if(act=='play-pause')sound.on=!sound.on;return ok;
      case'volume':sound.muted=act=='mute'&&!sound.muted;sound.level=Math.max(0,Math.min(100,sound.level+({up:5,down:-5}[act]||0)));return{level:sound.level,muted:sound.muted};
      case'layout':layout=b.layout;return ok;
      case'sleep':sleepEnds=b.minutes?Date.now()+b.minutes*6e4:0;return ok;
      case'recover':back={state:'done',name:b.path.split('/').pop(),where:'Drives/Films',message:''};return ok;
      case'alerts':if(act=='test')return{demo:true};if(act=='server'){alerts.own=!!b.server;alerts.host=b.server?'https://'+b.server:'ntfy.sh'}alerts.on=act!='off';return alerts;
      case'overlay':show=act;return{now:show,late:[]};
      case'storage':change={state:'working',message:''};setTimeout(()=>change=storage(act,b),1200);return ok;
      case'homepage':homepage=act;return get(path);
      case'away':away=act;return get(path);
      case'programs':if(act=='log')return{text:programs[b.id]=='running'?'Connected\n12 new stories':'Traceback (most recent call last):\n  File "scan.py", line 8\nKeyError: "TOKEN"'};programs[b.id]=act=='stop'?'stopped':'running';return ok;
      case'adblock':ads=act;return{state:ads};
      case'weather':if('f'in b){const t=n=>b.f==R.forecast.f?n:Math.round((n-32)/1.8);weather=structuredClone(R.forecast);weather.f=b.f;weather.now.temp=t(weather.now.temp);for(const d of weather.days){d.high=t(d.high);d.low=t(d.low)}}else weather={};return ok;
      case'update':if(act.startsWith('auto'))auto=act=='auto-on';else update=act=='install'?'done':'idle';return ok;
      case'machines':{const m=R.machines.machines.find(m=>m.name==b.id);if(m&&act!='open')m.state={start:'on',resume:'on',stop:'off',force:'off'}[act]||m.state;return act=='open'?{demo:true}:ok}
      case'bluetooth':{scanning=act=='scan';const d=R.bluetooth.devices.find(d=>d.id==b.id),to={pair:[true,true],connect:[true,true],disconnect:[true,false],forget:[false,false]}[act];if(d&&to)[d.paired,d.connected]=to;return ok}
      case'store':
        if(job.state=='working')return{error:`Wait until ${job.name} is finished.`};
        job={id:act=='update'?'update':b.id,name:L.apps[b.id]?.name||'it',action:act,state:'working',message:''};
        setTimeout(()=>{
          if(b.kind=='server'){const s=R['store-server'].find(s=>s.id==b.id);if(s){s.installed=act=='install';if(s.user)s.password='demo1234'}}
          else if(act=='install'&&L.apps[b.id])have.add(b.id);else if(act=='remove')have.delete(b.id);
          job={...job,state:'done'};
        },2200);return ok;
      case'language':(P.list.find(p=>p.id==b.who)||cur()).language=b.language;return ok;
      case'jellyfin':case'remote':return act=='close'||act=='off'?ok:real;
    }
    return ok;
  }
  // The same steps as in storage.py, with its pretend drives
  let backedUp=0,bringing=null,away='off';const programs={newsbot:'running',scanner:'failing'};
  function storage(act,b){
    const s=R.storage,used=s.found.filter(d=>d.id==b.drive||d.id==b.second),no=message=>({state:'failed',message});
    if(['add','prepare','mirror'].includes(act)){
      if(s.mine.some(m=>m.name.toLowerCase()==b.name.toLowerCase()))return no(`There already is something called ${b.name}. Choose another name.`);
      s.mine.push({name:b.name,fs:used[0].fs||'btrfs',open:true,size:used[0].size,free:used[0].size*(act=='add'?.4:.9),mirror:act=='mirror',missing:false,errors:0,failing:false,models:used.map(d=>d.model)});
    }else if(act=='replace'){
      const m=s.mine.find(m=>m.name==b.name);let n=0;m.models.push(used[0].model);s.copy={name:m.name,state:'working',percent:0,message:''};
      const t=setInterval(()=>{n+=7;if(n<100)return s.copy={...s.copy,percent:n};clearInterval(t);m.missing=false;s.copy={...s.copy,state:'done',percent:100}},600);
    }else if(act=='add-person'){
      if(s.people.includes(b.name))return no(`There already is a ${b.name} on this PC.`);
      s.people.push(b.name);
    }else if(act=='remove-person')s.people=s.people.filter(p=>p!=b.name);
    else if(act=='backup-restore'){
      let n=0;const folder=['Restored',new Date().toLocaleDateString('sv')].join(' ');bringing={state:'working',message:'',percent:0};const t=setInterval(()=>{n+=9;if(n<100)return bringing={...bringing,percent:n};clearInterval(t);bringing={state:'done',message:folder,percent:100}},500);
    }else if(act=='backup'){s.backup.running=true;setTimeout(()=>{s.backup.running=false;backedUp=Date.now()/1e3},5e3)}
    s.found=s.found.filter(d=>!used.includes(d));return{state:'done',message:''};
  }
  const outside=window.fetch.bind(window);
  window.fetch=async(url,o={})=>{
    if(typeof url!='string'||!url.startsWith('/api/'))return outside(url,o);
    const u=new URL(url,'http://demo'),path=u.pathname.slice(5);
    return new Response(JSON.stringify(o.body?post(path,JSON.parse(o.body)):get(path,u.searchParams)),{headers:{'Content-Type':'application/json'}});
  };
  addEventListener('DOMContentLoaded',()=>{
    const a=document.createElement('a');a.href='https://github.com/SkyblockDestiny/duskbox';a.target='_blank';a.rel='noopener';a.tabIndex=-1;a.textContent='Online demo · Get Duskbox';
    a.style.cssText='position:fixed;right:1.6rem;bottom:1.4rem;z-index:20;padding:.7rem 1.4rem;border-radius:3rem;background:#0008;color:#fff;font:600 1.25rem Inter,system-ui,sans-serif;text-decoration:none;backdrop-filter:blur(8px)';
    document.body.append(a);
  });
})();
