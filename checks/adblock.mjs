// Checks in a real Chrome that the ad blocker arrives by itself and blocks ads, and leaves streaming sites alone.  node checks/adblock.mjs PORT
const port=process.argv[2],wait=ms=>new Promise(r=>setTimeout(r,ms)),AD='https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js';
const page=(await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find(t=>t.type=='page');
const ws=new WebSocket(page.webSocketDebuggerUrl);await new Promise(r=>ws.onopen=r);
let id=0;const waiting={};ws.onmessage=m=>{const d=JSON.parse(m.data);waiting[d.id]?.(d.result)};
const send=(method,params={})=>new Promise(r=>{waiting[++id]=r;ws.send(JSON.stringify({id,method,params}))});
const loads=async(site,url)=>{
  await send('Page.navigate',{url:site});await wait(3000);
  const r=await send('Runtime.evaluate',{awaitPromise:true,expression:`new Promise(r=>{const s=document.createElement('script');s.onload=()=>r('loaded');s.onerror=()=>r('blocked');s.src='${url}?'+Math.random();document.head.append(s);setTimeout(()=>r('slow'),8000)})`});
  return r.result.value;
};
let ad;for(let i=0;i<12&&ad!='blocked';i++)ad=await loads('https://example.com/',AD); // it needs a moment to install
console.log('an ad on an ordinary site:',ad);
const good=await loads('https://example.com/','https://cdn.jsdelivr.net/npm/jquery@3/dist/jquery.min.js');
console.log('an ordinary script:',good);
const stream=await loads('https://pluto.tv/robots.txt',AD);
console.log('the same ad on a streaming site:',stream);
process.exit(ad=='blocked'&&good=='loaded'&&stream!='blocked'?0:1);
