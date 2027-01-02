// The home page for phones and computers: its page in the settings, where it is turned on and off. Loaded after features.js.
const homePageState=r=>({on:'On',off:'Off',stuck:'Not working'})[r.state]||'Not set up';
async function homePage(told=''){
  const ok=still(),r=await api('homepage'),done=()=>prefs('homepage'),title='Home page';if(!ok())return;
  if(r.error)return tellView(title,r.error,done);
  const status=say(told);status.setAttribute('role','status');
  const change=(action,doing)=>async()=>{const mine=still();status.textContent=doing;const x=await api('homepage',{action},60);if(!mine())return;x.error?tellView(title,x.error,()=>homePage()):action=='on'?homePage():done()};
  const everyone='Everyone on your home network can open it, without a password. It only shows what there is and how to open it: no passwords, file names or people. Nothing can be changed there.';
  if(r.state!='on')return view(title,r.state=='stuck'?[say('It’s turned on, but it isn’t working. Another program may have taken its place. Turning it on again usually helps.'),status,row(button('pill','Turn on again',change('on','Turning it on…')),button('pill','Turn off',change('off','Turning it off…')),button('pill','Done',done))]:
    [say('One page for the phones and computers at home, with everything this PC has for them: Jellyfin, your server apps, the shared folders and the phone remote.'),say(everyone,'small'),
      say('Did you just add a server app? Open it once first, because some let their first visitor choose the password.','small'),status,row(button('pill','Turn on',change('on','Turning it on…')),button('pill','Not now',done))],{up:done});
  const box=el('div','pair');box.style.marginBottom='1.8rem';
  box.innerHTML=`${r.qr?`<img alt="" src="data:image/svg+xml,${encodeURIComponent(r.qr)}">`:''}<div><p class="say">${r.qr?'Scan with a phone’s camera, or open this on any device at home:':'Open this on any device at home:'}</p><p class="url">${esc(r.name)}</p>${r.address?`<p class="say small">If that doesn’t open, use ${esc(r.address)}</p>`:''}</div>`;
  view(title,[box,...(r.port==80?[]:[say(`Another program on this PC already uses the usual place for web pages, port 80. That’s why the address ends in :${r.port}, which has to be typed too.`,'small')]),say(everyone,'small'),status,
    row(button('pill','Done',done),button('pill','Turn off',change('off','Turning it off…')))],{up:done});
}

// Reaching this PC from anywhere, through Tailscale: turning it on, signing in with a phone, and the address to use
const awayState=r=>({on:'On',off:'Off',starting:'Starting…',signin:'Sign in',approve:'Waiting for approval'})[r.state]||'Not set up';
async function awayFromHome(told=''){
  const ok=still(),r=await api('away'),title='Away from home',done=()=>prefs('away');if(!ok())return;
  if(r.error)return tellView(title,r.error,done);
  const status=say(told);status.setAttribute('role','status');
  const change=(action,doing)=>async()=>{const mine=still();status.textContent=doing;const x=await api('away',{action},60);if(!mine())return;x.error?tellView(title,x.error,()=>awayFromHome()):action=='on'?awayFromHome():done()};
  if(r.state=='off')return view(title,[say('Use this PC’s films, files and server apps when you’re not at home, as if you were. Tailscale makes a private, encrypted link between your own devices. Nothing on your router is opened.'),
    say('You sign in once with a Google, Apple, Microsoft or GitHub account. For use at home it’s free. Tailscale, the company, sees which devices you have, but not what you send.','small'),status,
    row(button('pill','Turn on',change('on','Turning it on…')),button('pill','Not now',done))],{up:done});
  const off=button('pill','Turn off',change('off','Turning it off…'));
  if(r.state!='on'){
    const box=el('div','pair');box.style.marginBottom='1.8rem';
    if(r.url)box.innerHTML=`${r.qr?`<img alt="" src="data:image/svg+xml,${encodeURIComponent(r.qr)}">`:''}<div><p class="say">${r.qr?'Scan with your phone’s camera and sign in, or open:':'Open this on a phone or computer and sign in:'}</p><p class="url">${esc(r.url)}</p></div>`;
    const timer=setInterval(async()=>{const now=await api('away');if(!box.isConnected||now.error)return;if(now.state!=r.state||now.url!=r.url){clearInterval(timer);awayFromHome()}},3000);
    return view(title,[...(r.url?[box]:[say(r.state=='approve'?'This PC is waiting for approval. Open login.tailscale.com on your phone and approve it.':'Getting a sign-in page. This can take a minute.')]),status,row(button('pill','Done',done),off)],{up:done,onclose:()=>clearInterval(timer)});
  }
  const date=new Date((r.expires||0)*1e3).toLocaleDateString([],{day:'numeric',month:'long',year:'numeric'});
  view(title,[say('It’s on. Away from home, this PC has this address:'),el('p','url',esc(r.address)),...(r.name?[say(`Or by name: ${r.name}`,'small')]:[]),
    say('On your phone or computer: install the Tailscale app and sign in with the same account. Then open the same things as at home, with this address in front, such as Jellyfin at port 8096.'),
    ...(r.expires?[say(`Tailscale asks you to sign in again on ${date}. To stop that, open login.tailscale.com, choose this PC and turn off key expiry.`,'small')]:[]),status,
    row(button('pill','Done',done),off)],{up:done});
}

// The owner's own programs: how they are doing, what they print, and stopping and starting them
const PROGRAM={running:'Running',failing:'Keeps stopping',stopped:'Stopped'};
async function ownPrograms(at){
  const ok=still(),r=await api('programs',0,45),title='Your programs',done=()=>prefs('programs');if(!ok())return;
  if(r.error)return tellView(title,r.error,done);
  const list=el('div','list');
  for(const p of r.programs){const b=setting('server',p.id,PROGRAM[p.state]||'',()=>ownProgram(p,()=>ownPrograms(p.id)));b.dataset.id=p.id;list.append(b)}
  view(title,[...(r.programs.length?[list]:[say('A bot, a scanner or anything else you made can run here day and night, each in its own box, so one can’t break another.')]),
    say('To add one, open a terminal on this PC and run: bash ~/duskbox/own.sh add mybot ~/mybot','small'),row(button('pill','Done',done))],{up:done,first:[...list.children].find(b=>b.dataset.id==at)});
}
async function ownProgram(p,up){
  const status=say(''),log=el('pre','say small');status.setAttribute('role','status');log.style.cssText='font:1.35rem/1.5 ui-monospace,monospace;white-space:pre-wrap;overflow-wrap:anywhere;max-width:110rem;max-height:24rem;overflow:hidden;display:flex;flex-direction:column;justify-content:flex-end;margin:1.4rem 0';log.translate=false;
  const act=(action,doing)=>button('pill',{start:'Start',stop:'Stop',restart:'Start again'}[action],async()=>{const mine=still();status.textContent=doing;const r=await api('programs',{action,id:p.id},95);if(!mine())return;r.error?tellView(p.id,r.error,up):up()});
  view(p.id,[say({running:'It’s running.',failing:'It starts, but stops again each time. Its last words below usually say why.',stopped:'It’s stopped, and stays that way until you start it.'}[p.state]||''),...(p.port?[say(`Other devices at home can open it at port ${p.port} of this PC’s address.`,'small')]:[]),
    status,say('What it printed last:','small'),log,row(...(p.state=='stopped'?[act('start','Starting…')]:[act('restart','Starting again…'),act('stop','Stopping…')]),button('pill','Look again',()=>ownProgram(p,up)),button('pill','Back',up))],{up});
  const r=await api('programs',{action:'log',id:p.id},45);if(log.isConnected)log.append(el('span','',esc((r.error||r.text||'').trim()||'Nothing yet.')));
}
