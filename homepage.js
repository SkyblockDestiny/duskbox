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
