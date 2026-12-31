// Phone alerts and the performance overlay for games: two pages in the settings. Loaded after features.js.

// ---------- phone alerts ----------
async function phoneAlerts(told='',done=()=>prefs('alerts')){
  const ok=still(),r=await api('alerts');if(!ok())return;
  if(r.error)return tellView('Phone alerts',r.error,done);
  const act=(action,server)=>api('alerts',{action,server}),again=t=>phoneAlerts(t,done);
  const change=(action,t)=>async()=>{const x=await act(action);x.error?tellView('Phone alerts',x.error,()=>again()):again(t)};
  const server=button('pill',r.own?'Change server':'Use my own server',()=>alertServer(r,()=>again()));
  const through=r.own?`Messages go through your own server, ${r.host}.`:'Messages pass through ntfy’s public server, ntfy.sh, which others run.';
  const plain=' They only say what kind of problem it is, never file names, addresses or people’s names.';
  if(!r.on)return view('Phone alerts',[say('Get a message on your phone when a drive fails, a backup stops, storage is almost full, the PC gets too hot, Jellyfin stops or an update fails. It uses the free ntfy app, for Android and iPhone.'),
    say(through+plain,'small'),row(button('pill','Turn on',change('on')),server,button('pill','Not now',done))],{up:done});
  const box=el('div','pair'),status=say(told||(r.problem?`The last message is still waiting. ${r.problem}`:r.waiting?'A message is waiting to be sent. At night, only drive problems are.':''),'small');status.setAttribute('role','status');
  box.innerHTML=`${r.qr?`<img alt="QR code" src="data:image/svg+xml,${encodeURIComponent(r.qr)}">`:''}<div><p class="say">Install the <b>ntfy</b> app on your phone. ${r.qr?'On Android, scan this with the camera. On iPhone, or if that doesn’t work,':'Then'} tap + in the app${r.own?`, choose another server, <b>${esc(r.host)}</b>,`:''} and type this name:</p><p class="url">${esc(r.topic)}</p></div>`;
  box.style.marginBottom='1.8rem';
  const test=async()=>{status.textContent='Sending…';const x=await act('test');
    status.textContent=x.demo?'This is a demo. On the TV PC, this sends a message to your phone.':x.error||'Sent. Nothing on your phone after a minute? Check the name in the app.'};
  const fresh=()=>confirmView('Make a new name?','Phones that use the old name get no more messages, until you add the new one there.','Make a new name',change('new'),()=>again());
  view('Phone alerts',[box,say(`Anyone who knows this name can read the messages, so keep it to yourself. ${through}${plain}`,'small'),say('Each problem is sent once, and again if it lasts a week. One that comes and goes is sent once a day at most, unless it’s a drive. From 22:00 to 8:00, only drive problems are sent.','small'),status,
    row(button('pill','Send a test',test),button('pill','New name',fresh),server,button('pill','Turn off',async()=>{const x=await act('off');x.error?tellView('Phone alerts',x.error,()=>again()):done()}),button('pill','Done',done))],{up:done});
}
function alertServer(r,done){
  const out=el('div','results'),split=el('div','split');let tried='';
  const use=async server=>{tried=t.text();const x=await api('alerts',{action:'server',server});if(!out.isConnected)return;if(x.error)told.textContent=x.error;else done()};
  const told=say('','bad'),go=button('hit','<span><b>Use this server</b><small>Phones then need its new name</small></span>',()=>{const s=t.text().replace(/ /g,'');if(s)return use(s);tried='';told.textContent='Type its address first.'});
  const t=typer('ntfy.example.com',q=>{if(q!=tried)told.textContent=''},()=>go.click(),'.-:');told.setAttribute('role','status');
  out.append(say('Type the address of your own ntfy server, as your phone would use it.','small'),go,...(r.own?[button('hit','<span><b>Use ntfy.sh again</b><small>The public server</small></span>',()=>use(''))]:[]),button('hit','<span><b>Cancel</b></span>',done),told);
  split.append(t.wrap,out);view('Your own server',[split],{first:t.first,up:done});typing=t;hints();
}

// ---------- the performance overlay ----------
const OVERLAY={off:'Off',fps:'Frame rate',details:'Details'};
async function overlay(told='',at){
  const ok=still(),r=await api('overlay'),done=()=>prefs('overlay');if(!ok())return;
  if(r.error)return tellView('Performance overlay',r.error,done);
  const late=r.late.map(a=>a.name).join(' and '),status=say(told||(late?`${late} ${r.late.length>1?'are':'is'} still open, so this only starts once you close and reopen ${r.late.length>1?'them':'it'}. Save your game first.`:''));status.setAttribute('role','status');
  const choices=Object.entries(OVERLAY).map(([id,name])=>{const b=button('pill',name,async()=>{const x=await api('overlay',{action:id});x.error?tellView('Performance overlay',x.error,()=>overlay()):overlay('',id)});b.setAttribute('aria-pressed',id==r.now);b.dataset.id=id;return b});
  const close=r.late.map(a=>button('pill','Close '+esc(a.name),async()=>{const x=await api('close',{id:a.id});overlay(x.error||`${a.name} is closing. Open it again from the home screen.`)}));
  view('Performance overlay',[el('p','say',`Shows how well a game runs, in a corner of the picture. Now: <b>${OVERLAY[r.now]}</b>`),
    say('Frame rate shows one number. Details adds how busy and how warm the processor and graphics card are, and the memory in use.','small'),
    say('It works for Steam games opened from Duskbox, including Windows games. Epic’s launcher is still a preview, so it may not show in every Epic game. It doesn’t work in RetroArch, other apps from Get apps, or older Linux games that use OpenGL.','small'),
    status,row(...choices,...close,button('pill','Done',done))],{up:done,first:choices.find(b=>b.dataset.id==(at||r.now))});
}
