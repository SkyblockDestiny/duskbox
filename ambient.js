// The screensaver: slow drifting hills under a changing sky, or your own photos.
// Everything is drawn once and then only moved by the graphics card, so it costs next to nothing while it runs.
const ambient=(()=>{
  const MOODS=['Dusk','Night','Aurora','Lagoon','Desert','Forest','Plum'],STAY=110e3,box=()=>$('#ambient');
  let timer,at=0,now=null,shown=0;
  // One layer of hills whose right edge continues at its left edge, so it can scroll forever
  function hills(col,seed,rough,W,H){
    const c=document.createElement('canvas');c.width=W;c.height=H;const g=c.getContext('2d'),waves=[];
    let s=seed;const rnd=()=>(s=s*16807%2147483647)/2147483647;
    for(let k=0;k<6;k++)waves.push([Math.round((1+rnd())*2**k),rnd()*Math.PI,.5**k]);
    g.beginPath();g.moveTo(0,H);
    for(let x=0;x<=W;x+=2){let y=0;for(const[n,p,m]of waves)y+=(1-2*Math.abs(Math.sin(x/W*Math.PI*n+p)))*m;g.lineTo(x,H*(.38-y*rough))}
    g.lineTo(W,H);const f=g.createLinearGradient(0,0,0,H);f.addColorStop(0,`rgb(${col})`);f.addColorStop(1,`rgb(${col.map(v=>Math.round(v*.72))})`);g.fillStyle=f;g.fill();
    return c.toDataURL();
  }
  function landscape(name){
    const w=WALLS[name],el=document.createElement('div'),[sx,sy,sc]=w.sun;el.className='mood';
    el.style.background=`linear-gradient(${w.sky.join(',')} 78%)`;
    if(/Night|Aurora/.test(name))for(let i=0;i<3;i++){ // three sets of stars that breathe at their own pace
      const stars=document.createElement('i');stars.className='stars';stars.style.animationDuration=7+i*4+'s';
      stars.style.boxShadow=Array.from({length:45},()=>`${(Math.random()*100).toFixed(1)}vw ${(Math.random()*52).toFixed(1)}vh 0 ${(Math.random()*.09).toFixed(2)}rem #fff`).join(',');el.append(stars)}
    const sun=document.createElement('b');sun.style.cssText=`left:${sx*100}vw;top:${sy*100}vh;background:${sc};box-shadow:0 0 6rem 2rem ${sc}66,0 0 20rem 8rem ${sc}33`;el.append(sun);
    for(let l=0;l<5;l++){
      const t=l/4,col=w.hill[0].map((v,i)=>Math.round(v+(w.hill[1][i]-v)*t)),h=document.createElement('u');
      h.style.cssText=`top:${40+t*32}vh;background-image:url(${hills(col,11+l*7,.17-t*.03,1920,420)});animation-duration:${900-t*690}s`;el.append(h);
    }
    return el;
  }
  function picture(){
    const el=document.createElement('div'),img=new Image();el.className='mood';img.src=`/api/photo/${at}`;
    img.style.animationName=['pan-a','pan-b','pan-c'][at%3];el.append(img);return el;
  }
  function next(){
    const pics=wall=='Photos'&&photos>0,el=pics?picture():landscape(MOODS[at%MOODS.length]);at++;
    const show=()=>{if(!timer&&shown)return;box().append(el);el.offsetWidth;el.classList.add('on');const old=now;now=el;shown++;setTimeout(()=>old?.remove(),5000)};
    const img=el.querySelector('img');if(img)img.decode().then(show,()=>{});else show();
  }
  return {
    start(){if(timer)return;shown=0;at=wall=='Photos'?Math.floor(Math.random()*Math.max(1,photos)):Math.max(0,MOODS.indexOf(scene()));next();timer=setInterval(next,wall=='Photos'?20e3:STAY)},
    stop(){clearInterval(timer);timer=null;now=null;box().replaceChildren()}
  };
})();
