// Drives, mirrors, people and turning file sharing on. Opened from the File sharing page in features.js, whose helpers it uses.
Object.assign(ICONS,{
 drive:S('<rect x="3" y="6" width="18" height="12" rx="2.500"/><path d="M7 14.500h5M17 14.500h.01"/>'),
 people:S('<circle cx="9" cy="8.500" r="3.500"/><path d="M2.500 19.500a6.500 6.500 0 0 1 13 0M15.500 5.300a3.500 3.500 0 0 1 0 6.400M18 14.200a6.500 6.500 0 0 1 3.500 5.300"/>')
});
const STORAGE='Drives and people';
const room=n=>n>=1e12?(n/1e12).toFixed(1).replace('.0','')+' TB':Math.round(n/1e9)+' GB';
const driveName=d=>d.model||'Drive without a name';
const driveFacts=d=>[room(d.size),d.link].filter(Boolean).join(', ');
const driveFull=d=>`${driveName(d)} (${driveFacts(d)})`;

// Asks for the newest state. A sleeping drive can take a while to answer, so after a moment the page says so
async function storageNow(title,up){
  let ok=still();const slow=setTimeout(()=>{if(ok()){view(title,[say('Looking at the drives…'),row(button('pill','Back',up))],{up});ok=still()}},400);
  const s=await api('storage',0,95);clearTimeout(slow);if(!ok())return;
  if(s.error)return void tellView(title,s.error,up);
  return s;
}
const almostFull=d=>d.open&&d.size>=32e9&&(d.free<.1*d.size||d.free<20e9); // the same limits as the warning on the home screen
const driveState=(d,s)=>s.copy?.state=='working'&&s.copy.name==d.name?`Copying, ${Math.round(s.copy.percent)}%`:!d.open?(d.mirror?'A drive is missing':'Not connected'):d.missing?'A drive is missing':
  d.errors||d.failing?'Reporting errors':d.readonly?'Can only be read':almostFull(d)?`Almost full, ${room(d.free)} free`:`${room(d.free)} free${d.mirror?' · Mirrored':''}`;

async function storage(up,at){
  const s=await storageNow(STORAGE,up);if(!s)return;
  const list=el('div','list'),here=id=>()=>storage(up,id),add=(id,...a)=>{const b=setting(...a);b.dataset.id=id;list.append(b)};
  if(!s.on)add('share','files','Turn on file sharing','',()=>choosePassword('Turn on file sharing','for the shared folders',here('share'),password=>
    storageDo('Turn on file sharing',{action:'share',password},'Turning it on. This can take a few minutes, and you can leave this page.','It’s on. On other devices, sign in as “family” with the password you just chose.',up,here('share'))));
  for(const d of s.mine)add('d-'+d.name,'drive',d.name,driveState(d,s),()=>drivePage(d.name,here('d-'+d.name)));
  add('new','drive','Add a drive',s.found.length?`${s.found.length} found`:'',()=>addDrive(here('new')));
  add('backup','update','Backups',backupState(s.backup),()=>backups(here('backup')));
  if(s.pool)add('pool','drive','The drive pool',!s.pool.ok?'Needs a look':s.pool.last?`Safe up to ${ago(s.pool.last)}`:'Not ready yet',()=>poolPage(s.pool,here('pool')));
  add('recover','files','Get a file back','Deleted or changed files',()=>recover(here('recover')));
  if(s.on)add('people','people','People',s.people.length?`family and ${s.people.length} more`:'family',()=>logins(here('people')));
  view(STORAGE,[list,row(button('pill','Done',up))],{up,first:[...list.children].find(b=>b.dataset.id==at)});
}

// Starts a change, waits for it and says how it went. again: where to go when it was refused
async function storageDo(title,body,doing,good,done,again=done){
  const ok=still(),r=await api('storage',body);if(!ok())return;
  if(r.error)return tellView(title,r.error,again);
  const text=say(doing),timer=setInterval(async()=>{const j=await api('storage-status');if(!text.isConnected||j.error||j.state=='working')return;clearInterval(timer);
    j.state=='failed'?tellView(title,j.message,again):j.state!='done'?tellView(title,'Duskbox restarted in the meantime, so it’s not clear whether this worked. Look at the list before you try again.',done):typeof good=='string'?tellView(title,good,done):good()},1000);
  view(title,[text,el('div','wait','<i></i>'),row(button('pill','Back',done))],{up:done,onclose:()=>clearInterval(timer)});
}
// A page to type one thing on. fit: turns what was typed into what gets used, or nothing if it isn't right yet
function typePage(title,{text,placeholder,wrong,yes='Next'},fit,up,next){
  const split=el('div','split'),side=el('div'),told=say('','bad'),go=()=>{const v=fit(t.value());v?next(v):told.textContent=wrong};told.setAttribute('role','status');
  const t=typer(placeholder,()=>{told.textContent=''},go);
  side.append(say(text),told,row(button('pill',yes,go),button('pill','Cancel',up)));split.append(t.wrap,side);view(title,[split],{first:t.first,up});typing=t;hints();
}
const chooseName=(title,up,next)=>typePage(title,{text:'Give it a short name, such as Films. It shows up under that name in Drives.',placeholder:'Name',wrong:'Use 1 to 16 letters and numbers.'},
  v=>{v=v.replace(/\s+/g,'-');return/^[a-z0-9_][a-z0-9_-]{0,15}$/i.test(v)&&v[0].toUpperCase()+v.slice(1)},up,next);
const choosePassword=(title,what,up,next)=>typePage(title,{text:`Choose a password ${what}. It shows while you type, so you can check it. Remember it: it can’t be looked up later, only changed.`,placeholder:'8 letters or numbers, or more',
  wrong:'That’s too short. Use at least 8 letters or numbers.',yes:'Use this password'},v=>v.length>=8&&v,up,next);

// ---------- one drive ----------
async function drivePage(name,up){
  const s=await storageNow(name,up);if(!s)return;
  const d=s.mine.find(d=>d.name==name);if(!d)return tellView(name,'It isn’t there any more.',up);
  const again=()=>drivePage(name,up),busy=s.copy?.state=='working'&&s.copy.name==name,broken=d.mirror&&(d.missing||!d.open);
  const text=busy?'Everything is being copied to its new drive.':broken?`One of its two drives is missing or broken. Your files are still on the other one${d.open?'':', but can’t be opened until you replace it'}. Put a new, empty drive in the PC, then replace the broken one here.`:
    !d.open?'It isn’t connected, or can’t be opened. Check its cable and power, then restart the PC.':
    d.errors||d.failing?'It’s reporting errors, so it may break soon. Copy anything important to another drive.':
    d.readonly?'Its files open, but nothing new can be saved on it. Copy anything important to another drive, then restart the PC. If it stays like this, the drive may be breaking.':
    d.mirror?'Everything is on both of its drives, so your files survive if one breaks.':'It’s one drive. If it breaks, its files are gone, unless you have a backup.';
  view(name,[say(text),...(d.open?[usedBar(d),say(`${room(d.free)} free of ${room(d.size)}`,'small')]:[]),
    ...(almostFull(d)?[say('It’s almost full. Delete or move what you don’t need.'+(d.fs=='btrfs'?' The room comes back slowly, because its snapshots keep deleted files for up to two months.':''),'small')]:[]),...(d.models.length?[say(`Connected: ${d.models.join(' and ')}`,'small')]:[]),
    row(...(busy?[button('pill','See how far it is',()=>copying(name,again))]:s.unfinished==name?[button('pill','Continue copying',()=>storageDo(name,{action:'continue'},'Continuing…',()=>copying(name,again),again))]:
      broken?[button('pill','Replace the broken drive',()=>newMirrorDrive(name,again))]:[]),button('pill','Back',up))],{up});
}
function usedBar(d){
  const n=d.size?Math.round(100-d.free/d.size*100):0,bar=el('div','stat',`<span>Used</span><i style="--v:${n}%"></i><em>${n}%</em>`);
  bar.setAttribute('role','meter');bar.setAttribute('aria-label','Used');bar.setAttribute('aria-valuenow',n);bar.style.cssText='width:48rem;max-width:100%;font-size:1.6rem;margin-top:2rem';return bar;
}
async function newMirrorDrive(name,up){
  const title=`New drive for ${name}`,s=await storageNow(title,up);if(!s)return;
  const free=s.found.filter(d=>d.use=='empty'),again=()=>newMirrorDrive(name,up);
  if(!free.length)return tellView(title,'No empty drive found. Put one in the PC that is completely empty, and at least as big as the old one.',up);
  pickDrive(title,'Choose the new one. It has to be at least as big as the old one.',free,up,d=>confirmView(`Use it for ${name}?`,`${driveFull(d)} becomes part of ${name}. Duskbox found nothing on it. It is prepared first, and that can’t be undone.`,'Replace',
    ()=>storageDo(title,{action:'replace',name,drive:d.id},'Getting ready…',()=>copying(name,up),up),again));
}
function copying(name,up){
  const text=say('Copying everything to the new drive.'),bar=el('div','stat');bar.setAttribute('role','progressbar');bar.setAttribute('aria-label','Copied');bar.style.cssText='width:48rem;font-size:1.6rem;margin-top:2rem';
  const look=async()=>{
    const {copy:c}=await api('storage-status');if(!text.isConnected||!c)return;
    if(c.state=='done')return tellView(name,'Done. Everything is on two drives again.',up);
    if(c.state=='failed')return tellView(name,c.message,up);
    const n=Math.round(c.percent);bar.setAttribute('aria-valuenow',n);put(bar,`<span>${n<100?'Copied':'Checking'}</span><i style="--v:${n}%"></i><em>${n}%</em>`);
  },timer=setInterval(look,2000);
  view(name,[text,bar,say('This can take hours. You can leave this page and keep using your files, but keep the PC on.','small'),row(button('pill','Back',up))],{up,onclose:()=>clearInterval(timer)});look();
}

// ---------- adding drives ----------
function pickDrive(title,text,drives,up,next,extra=[]){
  const list=el('div','list');
  for(const d of drives)list.append(setting('drive',driveName(d),`${driveFacts(d)} · ${d.use=='empty'?'Empty':d.use=='files'?'Has files':'Can’t be used'}`,()=>next(d)));
  list.append(...extra);view(title,[say(text),list,row(button('pill','Back',up))],{up});
}
async function addDrive(up){
  const title='Add a drive',s=await storageNow(title,up);if(!s)return;
  const again=()=>addDrive(up),empty=s.found.filter(d=>d.use=='empty');
  if(!s.found.length)return tellView(title,'No new drive found. Plug one in, wait a few seconds and look again.',up);
  pickDrive(title,'These are connected, but not in use yet.',s.found,up,d=>d.use=='files'?withFiles(d,again,up):d.use=='empty'?prepareDrives([d],again,up):
    tellView(driveName(d),`${driveFull(d)} can’t be used. ${d.why} Nothing here ever erases a drive that isn’t empty. If you don’t need what is on it, clear it on a computer first.`,again),
    empty.length>1?[setting('drive','Make a mirror','Two empty drives',()=>mirrorOf(empty,again,up))]:[]);
}
const withFiles=(d,up,done)=>chooseName('Name this drive',up,name=>confirmView(`Add it as ${name}?`,`${driveFull(d)}${d.label?`, called “${d.label}”,`:''} opens as ${name} in Drives. The files on it stay as they are.`,'Add it',
  ()=>storageDo(name,{action:'add',name,drive:d.id},'Opening it…',`Done. It’s in Drives, as ${name}.`,done,up),up));
function mirrorOf(empty,up,done){
  const again=()=>mirrorOf(empty,up,done);
  pickDrive('Make a mirror','Both drives hold the same files, so nothing is lost if one breaks. Choose the first one.',empty,up,a=>
    pickDrive('Make a mirror',`With ${driveFull(a)}. Choose the second one. If they differ in size, the smaller one counts.`,empty.filter(d=>d.id!=a.id),again,b=>prepareDrives([a,b],again,done)));
}
const prepareDrives=(drives,up,done)=>chooseName(drives[1]?'Name the mirror':'Name this drive',up,name=>confirmView(`Prepare ${drives[1]?'two drives':'this drive'} as ${name}?`,
  `${drives.map(driveFull).join(' and ')} will be prepared for Duskbox${drives[1]?', as one mirror':''}. Duskbox found nothing on ${drives[1]?'them':'it'}. This can’t be undone. Check that ${drives[1]?'these are the drives':'this is the drive'} you mean.`,'Prepare',
  ()=>storageDo(name,drives[1]?{action:'mirror',name,drive:drives[0].id,second:drives[1].id}:{action:'prepare',name,drive:drives[0].id},'Preparing. This can take a minute.',`Done. It’s in Drives, as ${name}.`,done,up),up));

// ---------- several drives as one ----------
const poolPage=(p,up)=>view('The drive pool',[say('Several drives show up as one folder, Pool, in Drives. One more drive holds recovery data, so the files of any one drive can come back if it breaks.'),
  ...(p.ok?[]:[say(p.message)]),say(p.last?`The recovery data is from ${when(p.last)}. Files you added or changed after that aren’t safe yet.`:'The recovery data is being made for the first time. Until that’s done, no file is safe yet.','small'),
  say('To update it now, add a drive or replace a broken one, open a terminal and run: bash ~/duskbox/pool.sh','small'),row(button('pill','Back',up))],{up});

// ---------- backups ----------
const backupLate=b=>Date.now()/1e3-Math.max(b.last,b.since)>3*86400;
const backupState=b=>!b?'Off':b.running?'Running now':b.damaged||!b.ok||backupLate(b)?'Needs a look':b.last?`Last one ${ago(b.last)}`:'None finished yet';
async function backups(up){
  const s=await storageNow('Backups',up);if(!s)return;
  const b=s.backup,late=b&&backupLate(b),small=t=>say(t,'small');
  const two=s.offsite,also=two?[small(`A second copy goes to: ${two.to}`),small(!two.ok?two.message:two.last?`Last one that worked: ${when(two.last)}`:'None has worked yet.')]:[small('For a second copy, such as one away from home, open a terminal and run: bash ~/duskbox/backup.sh offsite setup')];
  if(!b)return view('Backups',[say('They’re off. A backup keeps an encrypted copy of your files on another drive or computer, new every night, so a broken drive doesn’t cost you your photos.'),
    small('It needs a drive of its own in this PC. To use another computer instead, open a terminal and run: bash ~/duskbox/backup.sh setup'),
    row(button('pill','Set up backups',()=>backupWhere(()=>backups(up))),button('pill','Back',up))],{up});
  view('Backups',[
    ...(b.running?[say('A backup is being made right now. The first one can take hours. You can use the PC meanwhile, but keep it on.')]:
      b.damaged?[say('The monthly check found a problem, so this backup may be damaged. Keep your files where they are, and don’t rely on it.'),small('To see what is wrong, open a terminal on this PC and run: bash ~/duskbox/backup.sh status')]:
      !b.ok?[say('The last backup didn’t work. This is why:'),say(b.message)]:
      late?[say('There was no new backup for more than 3 days. Check that the place they go to is connected and turned on.')]:
      [say(b.last?'All good. What you chose during setup is copied every night.':'They’re on, but the first one isn’t finished yet.')]),
    small(`They go to: ${b.to}`),small(b.last?`Last one that worked: ${when(b.last)}`:'None has worked yet.'),
    ...(!b.running&&(late||!b.ok)?[small('It tries again tonight, or right away with “Back up now”.')]:[]),
    ...also,
    row(...(b.running||b.damaged?[]:[button('pill','Back up now',()=>storageDo('Backups',{action:'backup'},'Starting the backup…',()=>backups(up),()=>backups(up)))]),...(b.last&&!b.running?[button('pill','Get files back',()=>backupDays(()=>backups(up)))]:[]),button('pill','Back',up),button('pill','Look again',()=>backups(up)))],{up});
}

// Setting them up: which drive, what goes in, and the key. The key is made here and leaves this page only once, to the tool that locks the backup with it
// A page that waits for an answer. Going back counts at once, so that an answer that comes later can't open over the page before
function waiting(title,text,up){const leave=()=>{turn++;up()};view(title,[say(text),row(button('pill','Back',leave))],{up:leave});return still()}
async function backupWhere(up){
  const title='Where should the copies go?';const ok=waiting(title,'Looking at the drives…',up);
  const r=await api('backup-choices',0,95);if(!ok())return;
  if(r.error)return tellView(title,r.error,up);
  const again=()=>backupWhere(up),usable=r.drives.filter(d=>d.kind=='new'||d.kind=='old'),list=el('div','list'),
    not=r.drives.filter(d=>!usable.includes(d)).map(d=>say(d.kind=='same'?`${d.name} can’t be used, because it’s on the same disk as your files.`:`${d.name} can’t be used, because of how it is formatted. An empty drive that you add with “Add a drive” works.`,'small'));
  if(!usable.length)return view(title,[say('There is no drive for it yet. Put an empty one in this PC or plug it in, choose “Add a drive” under Drives and people, and come back here.'),...not,row(button('pill','Back',up))],{up});
  for(const d of usable)list.append(setting('drive',d.name,d.kind=='old'?'Has backups already':`${room(d.free)} free`,()=>backupWhat(d,r.drives.filter(o=>o!=d),again,up)));
  view(title,[say('Choose a drive that you can do without for other things. It needs more room than your files take now.'),list,...not,row(button('pill','Back',up))],{up});
}
function backupWhat(d,others,up,done){
  const list=el('div','list'),yes={},pickOne=(id,icon,name,on)=>{yes[id]=on;const text=()=>yes[id]?'Yes':'No',b=setting(icon,name,text(),()=>{yes[id]=!yes[id];b.value_(text())});list.append(b)};
  pickOne(' media','picture','All of the Media folder, with movies',false);pickOne(' games','pad','Game saves',true);
  for(const o of others)pickOne(o.name,'drive',`The drive ${o.name} (${room(o.used)})`,true);
  const next=()=>{
    const again=()=>backupWhat(d,others,up,done),body={action:'backup-setup',drive:d.name,media:yes[' media']?'yes':'no',games:yes[' games']?'yes':'no',others:others.filter(o=>yes[o.name]).map(o=>o.name).join(',')||'-'};
    d.kind=='old'?backupOldKey(d,body,again,done):backupKey(body,newKey(),again,done);
  };
  view('What goes in?',[say('Always in it: the Shared and People folders, photos from your phones, and the settings of Duskbox and your server apps.'),list,row(button('pill','Next',next),button('pill','Back',up))],{up});
}
const KEY='abcdefghjkmnpqrstuvwxyz23456789',bare=t=>t.toLowerCase().replace(/[^a-z0-9]/g,'');
function newKey(){ // the same kind as in backup.sh. Numbers past the last whole round are skipped, so every letter is as likely
  let out='';while(out.length<25)for(const n of crypto.getRandomValues(new Uint8Array(32)))if(n<248&&out.length<25)out+=KEY[n%31];
  return out.match(/.{5}/g).join('-');
}
const backupStart=(body,key,again,done)=>storageDo('Backups',{...body,password:key},'Setting it up. This can take a few minutes. Stay on this page until it’s done.','Backups are on. The first one has started and can take hours. After that there is a new one every night.',done,again);
function backupKey(body,key,up,done){
  const shown=el('p','say',esc(key)),again=()=>backupKey(body,key,up,done);shown.style.cssText='font:600 2.6rem/1.6 ui-monospace,monospace;letter-spacing:.06em;margin:1.6rem 0';shown.dataset.key='';shown.translate=false;
  view('Write this key down',[say('Your backups are locked with this key. Write it on paper, or take a photo of the screen.'),shown,
    say('If this PC breaks, it’s the only way to open them. Nobody can look it up for you, and it isn’t shown again.'),
    row(button('pill','I have it',()=>typePage('Check your note',{text:'Type the last 5 letters and numbers of the key from your note, to be sure it’s right.',placeholder:'Last 5',wrong:'That isn’t the same. Look at your note, or go back to see the key again.',yes:'Turn on backups'},
      v=>bare(v).slice(-5)==key.slice(-5)&&key,again,key=>backupStart(body,key,again,done))),button('pill','Back',up))],{up});
}
const backupOldKey=(d,body,up,done)=>typePage('Type your key',{text:`${d.name} already has Duskbox backups, so it needs the key you wrote down then. You can leave out the dashes.`,placeholder:'25 letters and numbers',wrong:'A key has 25 letters and numbers. Look at your note again.',yes:'Turn on backups'},
  v=>bare(v).length==25&&bare(v).match(/.{5}/g).join('-'),up,key=>backupStart(body,key,()=>backupOldKey(d,body,up,done),done));

// Getting files back: from which day, and which part of it
const PARTS={Shared:'The Shared folder',People:'The People folder',Media:'The Media folder',Photos:'Photos from your phones'};
async function backupDays(up){
  const title='Get files back',here=still(),s=await api('storage-status');if(!here())return;if(s.restore?.state=='working')return bringing(up);
  const ok=waiting(title,'Opening your backups. This can take a minute.',up);
  const r=await api('backup-days',0,305);if(!ok())return;
  if(r.error||!r.days.length)return tellView(title,r.error||'There are no backups yet.',up);
  const show=at=>{
    const list=el('div','list');
    for(const d of r.days){const b=setting('update',when(d.time),ago(d.time),()=>backupPart(d,()=>show(d.id),up));b.dataset.id=d.id;list.append(b)}
    view('From which day?',[list,row(button('pill','Back',up))],{up,first:[...list.children].find(b=>b.dataset.id==at)});
  };show();
}
function backupPart(d,up,done){
  const list=el('div','list'),add=(part,name)=>list.append(setting(part.startsWith('Drives/')?'drive':'files',name,'',()=>confirmView('Get this back?',`${name}, as it was on ${when(d.time)}. It goes into a new folder on this PC, so nothing you have now is changed.`,'Get it back',
    ()=>storageDo('Get files back',{action:'backup-restore',day:d.id,part},'Getting ready…',()=>bringing(done),done,()=>backupPart(d,up,done)),()=>backupPart(d,up,done))));
  add('all','All my files');
  for(const p of d.parts){const part=p=='Media/Phone photos'?'Photos':p,name=p.slice(7);add(part,PARTS[part]||`The drive ${name}`);if(p=='Media')add('Photos',PARTS.Photos)}
  view('What do you want back?',[list,row(button('pill','Back',up))],{up});
}
function bringing(up){
  const title='Get files back',text=say('Your files are being copied from the backup.'),bar=el('div','stat');bar.setAttribute('role','progressbar');bar.setAttribute('aria-label','Copied');bar.style.cssText='width:48rem;max-width:100%;font-size:1.6rem;margin-top:2rem';
  const look=async()=>{
    const {restore:r,error}=await api('storage-status');if(!text.isConnected||error)return;
    if(r?.state=='done')return tellView(title,`Done. Your files are in your home folder, in “${r.message}”. Copy what you need to its old place, then delete that folder.`,up);
    if(r?.state!='working')return tellView(title,r?.message||'It’s not clear whether this worked. Look in your home folder for a folder that starts with “Restored”.',up);
    const n=Math.round(r.percent);bar.setAttribute('aria-valuenow',n);put(bar,`<span>Copied</span><i style="--v:${n}%"></i><em>${n}%</em>`);
  },timer=setInterval(look,2000);
  view(title,[text,bar,say('This can take hours. You can leave this page, but keep the PC on. Come back here to see how far it is.','small'),row(button('pill','Back',up))],{up,onclose:()=>clearInterval(timer)});look();
}

// ---------- people ----------
async function logins(up,at){
  const s=await storageNow('People',up);if(!s)return;
  const list=el('div','list'),here=id=>()=>logins(up,id),add=(id,...a)=>{const b=setting(...a);b.dataset.id=id;list.append(b)};
  add('family','people','family','The shared folders',()=>newPassword('family',here('family')));
  for(const p of s.people)add(p,'people',p,'Has a private folder',()=>person(p,here(p)));
  add('+','people','Add someone','',()=>typePage('Add someone',{text:'Type the name they will sign in with. They get their own password and a private folder, next to the shared ones.',placeholder:'Name',wrong:'Use 2 to 16 letters and numbers, starting with a letter.'},
    v=>/^[a-z][a-z0-9]{1,15}$/i.test(v)&&v.toLowerCase(),here('+'),name=>choosePassword(`Password for ${name}`,`for ${name}`,here('+'),password=>
      storageDo(name,{action:'add-person',name,password},'Adding them…',`Done. ${name} can sign in now, and has a private folder called ${name}.`,here(name),here('+')))));
  view('People',[list,row(button('pill','Done',up))],{up,first:[...list.children].find(b=>b.dataset.id==at)});
}
const newPassword=(name,up)=>choosePassword(`New password for ${name}`,name=='family'?'for the shared folders':`for ${name}`,up,password=>
  storageDo(name,{action:'password',...(name!='family'&&{name}),password},'Changing it…','The password was changed. Devices that remember the old one ask for the new one.',up));
function person(name,up){
  const again=()=>person(name,up);
  view(name,[say(`${name} signs in with their own password. They see the shared folders, and a private folder called ${name}.`),row(button('pill','Change the password',()=>newPassword(name,again)),
    button('pill','Remove',()=>confirmView(`Remove ${name}?`,'They can’t sign in any more. Their files stay on this PC.','Remove',()=>storageDo(name,{action:'remove-person',name},'Removing…',`${name} was removed. Their files are still in the People folder.`,up),again)),button('pill','Back',up))],{up});
}
