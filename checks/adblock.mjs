// Checks in a real Chrome that the ad blocker arrives by itself and blocks ads, and leaves streaming sites alone.  node checks/adblock.mjs PORT
const port=process.argv[2],wait=ms=>new Promise(r=>setTimeout(r,ms));
// Not Google's best-known ad scripts: the blocker swaps those for harmless fakes, which count as loaded
const ADS=['https://static.ads-twitter.com/uwt.js','https://cdn.taboola.com/libtrc/unip/1/tfa.js','https://widgets.outbrain.com/outbrain.js'];
const page=(await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find(t=>t.type=='page');
const ws=new WebSocket(page.webSocketDebuggerUrl);await new Promise(r=>ws.onopen=r);
let id=0;const waiting={};ws.onmessage=m=>{const d=JSON.parse(m.data);waiting[d.id]?.(d.result)};
const send=(method,params={})=>new Promise(r=>{waiting[++id]=r;ws.send(JSON.stringify({id,method,params}))});
const loads=async(site,url)=>{
  await send('Page.navigate',{url:site});await wait(3000);
  const r=await send('Runtime.evaluate',{awaitPromise:true,expression:`new Promise(r=>{const s=document.createElement('script');s.onload=()=>r('loaded');s.onerror=()=>r('blocked');s.src='${url}?'+Math.random();document.head.append(s);setTimeout(()=>r('slow'),8000)})`});
  return r.result.value;
};
const ads=async site=>{const r=[];for(const a of ADS)r.push(await loads(site,a));return r};
let ad;for(let i=0;i<6&&!ad?.includes('blocked');i++)ad=await ads('https://example.com/'); // it needs a moment to install
console.log('ads on an ordinary site:',...ad);
console.log('extensions:',(await (await fetch(`http://127.0.0.1:${port}/json`)).json()).filter(t=>t.url.startsWith('chrome-ext')).map(t=>t.url));
const good=await loads('https://example.com/','https://cdn.jsdelivr.net/npm/jquery@3/dist/jquery.min.js');
console.log('an ordinary script:',good);
const stream=await ads('https://www.crunchyroll.com/robots.txt');
console.log('the same ads on a streaming site:',...stream);
process.exit(ad.includes('blocked')&&good=='loaded'&&!stream.includes('blocked')?0:1);
