// Uses the home screen like a person with a keyboard would, in a real but invisible Chrome, and checks what it shows.
//   node checks/ui.mjs [seed]     needs Node 22, Python 3 and Google Chrome. CHROME=/path/to/chrome picks another one.
// It starts its own demo server and its own empty Chrome profile on free ports, and stops only those.
import {spawn} from 'node:child_process';
import {existsSync, mkdtempSync, readFileSync, rmSync} from 'node:fs';
import {createServer} from 'node:net';
import {tmpdir} from 'node:os';
import {dirname, join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {crc32, deflateSync} from 'node:zlib';

// Bugs that are known and not fixed yet: the start of the problem's text -> what is wrong.
// They are still printed on every run, but don't fail it. Take a line out once its bug is fixed.
const KNOWN = {};

const SEED = +process.argv[2] || 7, PRESSES = 300, SIZES = [[1280, 720], [1920, 1080], [3840, 2160]];
const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..'), TEMP = mkdtempSync(join(tmpdir(), 'duskbox-ui-'));
const CHROME = process.env.CHROME || ['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/usr/bin/google-chrome-stable'].find(existsSync);
const pause = ms => new Promise(r => setTimeout(r, ms));

// ---------- what went right and wrong ----------
const problems = new Map(), used = new Set();
let checks = 0, part = '', size = '', failed = 0;
const known = text => Object.keys(KNOWN).find(k => text.startsWith(k));
function check(good, text, on = '') {
  checks++;
  if (good) return true;
  const where = [part, on, size].filter((w, i, a) => w && a.indexOf(w) == i).join(', ');if (!known(text)) failed++;
  if (!problems.has(text)) problems.set(text, new Set());
  problems.get(text).add(where);
  return false;
}

// ---------- starting and stopping ----------
const started = [];
function start(cmd, args, env) {
  const p = spawn(cmd, args, {cwd: ROOT, env: {...process.env, ...env}, stdio: ['ignore', 'ignore', 'pipe'], detached: true});
  p.said = '';p.stderr.on('data', d => p.said = (p.said + d).slice(-3000));p.on('error', e => p.said += e.message);
  p.gone = new Promise(r => {p.on('exit', r);p.on('error', r)});
  started.push(p);return p;
}
async function stop() {
  for (const p of started.reverse()) if (p.pid) {
    if (p.exitCode == null && p.signalCode == null) {p.kill();await Promise.race([p.gone, pause(3000)])}
    try {process.kill(-p.pid, 'SIGKILL')} catch {} // and anything it started itself, which a Chrome that hangs can leave behind
  }
  rmSync(TEMP, {recursive: true, force: true, maxRetries: 10, retryDelay: 100});
}
const freePort = () => new Promise(r => {const s = createServer().listen(0, '127.0.0.1', () => {const {port} = s.address();s.close(() => r(port))})});
async function wait(f, what, ms = 15000) {
  for (const end = Date.now() + ms; Date.now() < end; await pause(50)) {const got = await f().catch(() => null);if (got) return got}
  throw Error(`${what}\n${started.map(p => p.said).join('\n')}`);
}
// The real server, except that its phone remote gets a free port and stays on this computer instead of joining the network
const SERVER = `import sys; sys.path.insert(0, "."); sys.argv = ["server.py", "--demo"]
import remote, server; remote.Remote.__init__.__defaults__ = (0, "127.0.0.1"); server.main()`;

// ---------- talking to Chrome ----------
let socket, calls = 0, url, covers = 0;
const COVER = (() => { // one plain picture, as large as Steam's
  const part = (name, data) => {const b = Buffer.concat([Buffer.from(name), data]), n = Buffer.alloc(4), c = Buffer.alloc(4);n.writeUInt32BE(data.length);c.writeUInt32BE(crc32(b));return Buffer.concat([n, b, c])};
  const head = Buffer.alloc(13), rows = Buffer.alloc(901 * 1801, 90);head.writeUInt32BE(600);head.writeUInt32BE(900, 4);head.set([8, 2], 8);
  for (let y = 0; y < 900; y++) rows[y * 1801] = 0;
  return Buffer.concat([Buffer.from('89504e470d0a1a0a', 'hex'), part('IHDR', head), part('IDAT', deflateSync(rows.subarray(0, 900 * 1801))), part('IEND', Buffer.alloc(0))]).toString('base64');
})();
const answers = new Map();
const send = (method, params = {}) => new Promise((ok, no) => {
  const id = ++calls, late = setTimeout(() => {answers.delete(id);no(Error(`Chrome didn't answer ${method}`))}, 15000);
  answers.set(id, m => {clearTimeout(late);m.error ? no(Error(`${method}: ${m.error.message}`)) : ok(m.result)});
  socket.send(JSON.stringify({id, method, params}));
});
function heard({data}) {
  const m = JSON.parse(data), p = m.params;
  if (m.id) {answers.get(m.id)?.(m);answers.delete(m.id)}
  else if (m.method == 'Fetch.requestPaused') { // a cover, which the demo has none of
    covers++;send('Fetch.fulfillRequest', {requestId: p.requestId, responseCode: 200, responseHeaders: [{name: 'Content-Type', value: 'image/png'}], body: COVER}).catch(() => {});
  } else if (m.method == 'Runtime.exceptionThrown') check(false, `Uncaught: ${p.exceptionDetails.exception?.description || p.exceptionDetails.text}`);
  else if (m.method == 'Runtime.consoleAPICalled' && /error|assert/.test(p.type)) check(false, `Console: ${p.args.map(a => a.value ?? a.description).join(' ')}`);
  else if (m.method == 'Log.entryAdded' && p.entry.level == 'error') check(false, `Console: ${p.entry.text} ${(p.entry.url || '').replace(url, '')}`);
}
async function ask(f, ...args) { // runs a function inside the page
  const r = await send('Runtime.evaluate', {expression: `(${f})(...${JSON.stringify(args)})`, awaitPromise: true, returnByValue: true});
  if (r.exceptionDetails) throw Error(`In the page: ${r.exceptionDetails.exception?.description || r.exceptionDetails.text}`);
  return r.result.value;
}
const CODES = {Enter: 13, Escape: 27, Tab: 9, Backspace: 8, Delete: 46, ArrowLeft: 37, ArrowUp: 38, ArrowRight: 39, ArrowDown: 40, '/': 191, '-': 189, '+': 187, ' ': 32};
async function press(...keys) {
  for (const key of keys) {
    const letter = /^[a-z0-9]$/i.test(key), text = key.length == 1 ? key : key == 'Enter' ? '\r' : undefined;
    const e = {key, code: letter ? (/\d/.test(key) ? 'Digit' : 'Key') + key.toUpperCase() : key == ' ' ? 'Space' : key, windowsVirtualKeyCode: CODES[key] || key.toUpperCase().charCodeAt()};
    await send('Input.dispatchKeyEvent', {type: text ? 'keyDown' : 'rawKeyDown', text, ...e});
    await send('Input.dispatchKeyEvent', {type: 'keyUp', ...e});
  }
}

// ---------- helpers that live in the page ----------
function inPage() {
  const T = globalThis.T = {}, $ = s => document.querySelector(s), has = c => document.body.classList.contains(c);
  // Every piece of text in there, also while it is still fading in
  const words = e => {if (!e) return '';const out = [];for (const w = document.createTreeWalker(e, NodeFilter.SHOW_TEXT); w.nextNode();) out.push(w.currentNode.data.trim());return out.filter(Boolean).join(' ') || e.getAttribute('aria-label') || ''};
  // Counts what is still loading, and can put another name in the server's answers
  let busy = 0;const real = fetch;T.rename = null;
  globalThis.fetch = (...a) => {busy++;return real(...a).then(async r => T.rename ? new Response((await r.text()).replaceAll(...T.rename)) : r).finally(() => setTimeout(() => busy--))};
  // The layer in front, and the title it shows
  T.layer = () => $('#app').classList.contains('full') ? 'app' : ['idle', 'panel', 'view', 'all'].find(has) || 'home';
  const front = () => $({app: '#app', panel: '#panel', view: '#view', all: '#all'}[T.layer()] || '#home');
  T.title = () => ({app: words($('#appIn h2')), view: words($('#view h2')), panel: 'Control panel', all: 'More apps', idle: 'Screensaver'})[T.layer()] || 'Home';
  const seen = e => e.checkVisibility({visibilityProperty: true, opacityProperty: false}) && e.offsetWidth > 0;
  T.buttons = () => [...(/home|all/.test(T.layer()) ? document.querySelectorAll('header button') : []), ...front().querySelectorAll('button')].filter(seen);
  const chosen = () => [...document.querySelectorAll('.sel')];
  T.now = () => {const s = chosen()[0];return {layer: T.layer(), title: T.title(), sel: words(s), id: s?.dataset.id || '', at: T.buttons().indexOf(s), count: T.buttons().length, text: words(front())}};
  // Why the selection can't be seen or used right now, or nothing if it is fine
  T.lost = () => {
    const s = chosen(), e = s[0], layer = T.layer();
    if (layer == 'idle') return '';
    if (s.length != 1) return `${s.length} things are selected`;
    if (!front().contains(e) && !(/home|all/.test(layer) && e.closest('header'))) return `the selection "${words(e)}" is behind the page in front`;
    const r = e.getBoundingClientRect(), x = r.x + r.width / 2, y = r.y + r.height / 2;
    if (!r.width || !e.checkVisibility({visibilityProperty: true, opacityProperty: true})) return `the selection "${words(e)}" is invisible`;
    if (r.left < -1 || r.top < -1 || r.right > innerWidth + 1 || r.bottom > innerHeight + 1) return `the selection "${words(e)}" is partly off the screen`;
    if (!e.contains(document.elementFromPoint(x, y))) return `the selection "${words(e)}" is covered`;
    return '';
  };
  // A screen reader follows the browser's own focus, so that has to move along with the selection
  T.focused = async () => {for (let i = 0; i < 5; i++) {if (T.layer() == 'idle' || document.activeElement == chosen()[0]) return true;await new Promise(r => setTimeout(r, 20))}return false};
  // Which button to walk to. The page may gain, lose or redraw buttons on the way
  let goal, name;
  T.aim = n => {goal = T.buttons()[n];name = words(goal);return name};
  // The arrow key to press next: the other direction after a press that did nothing, and none once we are there
  T.next = stuck => {
    if (!goal.isConnected) goal = T.buttons().find(b => words(b) == name) || goal;
    if (chosen()[0] == goal) return 'there';
    const a = chosen()[0]?.getBoundingClientRect(), b = goal.getBoundingClientRect();if (!a || !goal.isConnected) return;
    const x = b.x + b.width / 2 - a.x - a.width / 2, y = b.y + b.height / 2 - a.y - a.height / 2;
    const across = x > 0 ? 'ArrowRight' : 'ArrowLeft', down = y > 0 ? 'ArrowDown' : 'ArrowUp', apart = Math.abs(y) > Math.min(a.height, b.height) / 2;
    return apart != stuck ? down : across;
  };
  T.find = (text, exact) => T.buttons().findIndex(b => exact ? words(b) == text || b.getAttribute('aria-label') == text : words(b).toLowerCase().includes(text.toLowerCase()));
  // Text that is cut off, off the screen or on top of other text
  T.layout = () => {
    const out = [], found = [], layer = T.layer(), short = e => words(e).slice(0, 60);
    const roots = {app: ['#app'], panel: ['#panel'], view: ['#view', 'header', '#hints'], all: ['#all', 'header', '#hints']}[layer] || ['#home', 'header', '#hints'];
    if (layer == 'idle') return out;
    const slides = '#home,#all,#view,.results,#panel'; // these scroll up and down, so what is above or below is only waiting its turn
    for (const root of roots.map($)) for (const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT); walk.nextNode();) {
      const e = walk.currentNode.parentElement;
      if (!walk.currentNode.data.trim() || e.closest('.typed') || !e.checkVisibility({visibilityProperty: true, opacityProperty: true})) continue;
      const range = document.createRange(), slack = parseFloat(getComputedStyle(e).fontSize) * .3;range.selectNodeContents(walk.currentNode);
      for (const r of range.getClientRects()) { // one for each line
        let waiting = false, cut = false;
        for (let p = e; p && p != document.body; p = p.parentElement) {
          const c = p.getBoundingClientRect(), slider = p.matches(slides);
          if (slider && (r.bottom > c.bottom + 1 || r.top < c.top - 1) && !e.closest('.sel')) waiting = true;
          if (getComputedStyle(p).overflowX == 'visible') continue;
          if (getComputedStyle(p).textOverflow == 'ellipsis' && p.scrollWidth > p.clientWidth + 1) cut = true;
          if (r.right > c.right + 1.5 || r.left < c.left - 1.5 || (!slider && (r.bottom > c.bottom + slack || r.top < c.top - slack))) cut = true;
        }
        if (cut) out.push(`Text is cut off: "${short(e)}"`);
        if (waiting) continue;
        if (r.left < -1 || r.right > innerWidth + 1 || r.top < -1 || r.bottom > innerHeight + 1) out.push(`Text is off the screen: "${short(e)}"`);
        for (const o of found) if (o.e != e && Math.min(r.right, o.r.right) - Math.max(r.left, o.r.left) > 3 && Math.min(r.bottom, o.r.bottom) - Math.max(r.top, o.r.top) > slack) out.push(`Text overlaps: "${short(o.e)}" and "${short(e)}"`);
        found.push({e, r});
      }
    }
    return out;
  };
  // Resolves when everything has loaded and stopped moving
  T.still = async () => {
    for (const end = Date.now() + 2500; Date.now() < end;) {
      const at = [...document.querySelectorAll('#all,#view,#panel,.results')].map(e => e.scrollTop) + '';
      await new Promise(r => setTimeout(r, 20));
      if (!busy && at == [...document.querySelectorAll('#all,#view,#panel,.results')].map(e => e.scrollTop) + '' && !document.getAnimations().some(a => a.playState == 'running' && a.effect.getComputedTiming().endTime != Infinity)) return;
    }
  };
}

// ---------- small steps ----------
const now = () => ask(() => T.now()), still = () => ask(() => T.still());
// Waits until the page in front is the one with this title
async function shows(title, ms = 4000) {
  for (const end = Date.now() + ms; Date.now() < end; await pause(20)) {const n = await now();if (n.title == title && (n.at >= 0 || n.layer == 'idle')) return true}
  return check(false, `"${title}" should be open, but "${(await now()).title}" is`);
}
const must = async (title, ms) => {if (!await shows(title, ms)) throw Error(`can't go on without "${title}"`)};
// The selection may be on its way for a moment, but has to be somewhere sensible soon
async function selected(after) {
  let why;
  for (const end = Date.now() + 1500; Date.now() < end; await pause(30)) if (!(why = await ask(() => T.lost()))) return check(true);
  return check(false, `Selection lost ${after}: ${why}`);
}
async function look(what) {
  await selected(`on ${what}`);await still();
  check(await ask(() => T.focused()), 'The browser\'s own focus stays on the page behind', what);
  for (const p of new Set(await ask(() => T.layout()))) check(false, p, what);
  checks++;
}
// Walks to a button with the arrow keys: a number, or some of its text
async function go(to, exact = false) {
  const n = typeof to == 'number' ? to : await ask((t, x) => T.find(t, x), to, exact), {title} = await now();
  if (n < 0) throw Error(`there is no "${to}" on "${title}"`);
  const name = await ask(n => T.aim(n), n);let was, stuck = false;
  for (let i = 0; i < 60; i++) {
    const at = JSON.stringify(await ask(() => {const s = T.now();return [s.sel, s.id, s.at]}));
    if (at == was) {if (stuck) break;stuck = true} else stuck = false;
    was = at;const key = await ask(s => T.next(s), stuck);if (key == 'there') return true;if (!key) break;
    await press(key);
  }
  return check(false, `The arrow keys can't reach "${name}" on "${title}"`);
}
const open = async (text, title = text, exact) => {await go(text, exact);await press('Enter');await must(title)};
const goHome = async () => {for (let i = 0; i < 12 && (await now()).layer != 'home'; i++) {await press('Escape');await pause(30)}await must('Home')};
async function settings() {await goHome();await press('m');await must('Control panel');await open('Settings', 'Duskbox settings', true)}
async function load(query = '', calm = true) {
  await send('Emulation.setEmulatedMedia', {features: [{name: 'prefers-reduced-motion', value: calm ? 'reduce' : 'no-preference'}]});
  await send('Page.navigate', {url: url + query});
  await wait(() => ask(() => !!document.querySelector('.tile.sel') || T.layer() == 'view'), 'The home screen did not load');
}

// ---------- the parts of the test ----------
async function welcome() {
  await must('Welcome to Duskbox');
  await look('the welcome page');
  await open('Pair a controller', 'Controllers and headphones');await still();await go('Done', true);await press('Enter');await must('Welcome to Duskbox');
  for (const [press_, title] of [['Next', 'Your movies and shows'], ['Not now', 'Weather'], ['Not now', 'Phone remote'], ['Not now', 'All set']]) {await open(press_, title, true);await look(`the welcome page "${title}"`)}
  await press('Escape');await must('Phone remote');await open('Not now', 'All set', true);
  await press('Enter');await must('Home');await selected('after the welcome');
}
async function noWelcome() {
  await load();await still();check((await now()).title == 'Home', 'The welcome comes back after it was finished');
}
async function everyTile(where) {
  const ids = await ask(() => T.buttons().filter(b => b.classList.contains('tile')).map(b => b.dataset.id));
  for (const id of ids) {await go(await ask(id => T.buttons().findIndex(b => b.dataset.id == id), id));await look(where)}
  return ids.length;
}
async function home() {
  await go('Jellyfin');
  for (const [key, want] of [['ArrowRight', 'youtube'], ['ArrowRight', 'netflix'], ['ArrowLeft', 'youtube'], ['ArrowDown', 'browser'], ['ArrowUp', 'youtube'], ['ArrowUp', ''], ['ArrowDown', 'youtube']]) {
    await press(key);const {id, sel} = await now();check(id == want, `${key} on the home screen went to "${sel}" instead of "${want || 'the round buttons'}"`)}
  await press('ArrowLeft', 'ArrowUp');check(/Living Dead/.test((await now()).text) && (await now()).id.startsWith('demo'), 'Up from Jellyfin should go to what was being watched');
  await press('Enter');await must('Night of the Living Dead');await look('a film being opened');await press('Escape');await must('Home');
  await press('Escape');check((await now()).id == 'jellyfin', 'Back from the shelf should go to its app');
  check(await everyTile('the home screen') > 9, 'Tiles are missing from the home screen');
}
async function moreApps() {
  await go('More apps');await press('Enter');await must('More apps');
  check(await everyTile('More apps') > 15, 'Tiles are missing from More apps');
  await press('Escape');await must('Home');check((await now()).id == 'more', 'Back from More apps should return to its tile');
}
async function opening() {
  await go('YouTube');await press('Enter', 'Enter');await must('YouTube');await look('an app being opened');
  check((await now()).title == 'YouTube', 'A double press closes the app it just opened');
  check(/This is a demo/.test((await now()).text), 'Opening an app does not say what happened');
  await pause(500);await press('Enter');await must('Home');check((await now()).id == 'youtube', 'Coming home does not return to the app that was open');await still();
}
async function search() {
  await press('/');await must('Search');await look('an empty search');
  await press(...'net');await wait(async () => /Netflix/.test((await now()).text), 'Typing in the search finds nothing').catch(e => check(false, e.message.split('\n')[0]));
  await look('search results');await press('Enter');await must('Netflix');await look('an app opened from the search');await press('Escape');await must('Home');
  await press('/');await must('Search');for (const k of 'hbo') {await go(k, true);await press('Enter')} // now with the keys on the screen
  await wait(async () => /HBO Max/.test((await now()).text), 'x').catch(() => check(false, 'The keys on the screen find nothing'));
  await go('HBO Max');await press('Enter');await must('HBO Max');await press('Escape');await must('Home');await selected('after searching');
}
async function panel() {
  await press('m');await must('Control panel');await still();
  for (let i = 0; i < (await now()).count; i++) {await go(i);await look('the control panel')}
  await go('Sleep timer');const timer = (await now()).sel;await press('Enter');await wait(async () => (await now()).sel != timer, 'x', 3000).catch(() => check(false, 'The sleep timer does not change'));
  for (const name of ['Server', 'Restart', 'Shut down']) {
    if ((await now()).title != 'Control panel') {await press('m');await must('Control panel')}
    await go(name, true);await press('Enter');await must(name == 'Server' ? name : name + '?');await look(`"${name}"`);
    check(!/Restart|Shut/.test((await now()).sel), `"${name}" should start on Cancel`);await press('Escape');await must('Home');await selected(`after leaving "${name}"`);
  }
  await press('m');await must('Control panel');await press('m');await must('Home');
}
// Opens everything in a list, and what those lists open in turn, checking that Back returns to the same place each time
async function explore(name, deep) {
  await look(`"${name}"`);
  const {count, title} = await now(), items = await ask(() => T.buttons().map(b => b.classList.contains('item') ? b.querySelector('span')?.textContent : ''));
  if (count <= 16) for (let i = 0; i < count && (await now()).title == title; i++) {await go(i);await look(`"${name}"`)}
  if (deep) for (const item of items.filter(Boolean)) {
    if (item == 'DualSense Wireless Controller') continue; // selecting this one pairs it straight away
    await go(item);const before = (await now()).text;await press('Enter');
    let after;for (const end = Date.now() + 1500; Date.now() < end; await pause(20)) {after = await now();if (after.title != title || after.text != before) break}
    if (after.title == title) {check(after.text != before, `Nothing happens on "${item}" in "${name}"`);await press('Enter');continue} // a switch: put it back
    await explore(after.title, deep - 1);await press('Escape');await must(title);
    await still();await selected(`after going back to "${name}"`);
    const back = (await now()).sel;check(back.startsWith(item), `Back from "${item}" in "${name}" lands on another entry, "${back}"`);
  }
  return items.length;
}
async function allSettings() {
  await goHome();await go('Netflix');await settings();const n = await explore('Duskbox settings', 2);check(n > 9, `Only ${n} settings are left`);
  await press('Escape');await must('Home');await selected('after the settings');check((await now()).id == 'netflix', 'Leaving the settings does not return to where you were');
}
async function alertsAndOverlay() {
  const says = async (re, what) => {await wait(async () => re.test((await now()).text), 'x', 4000).catch(() => check(false, `${what} never says ${re}`))};
  await settings();await open('Phone alerts');await look('phone alerts, off');
  // A code in the picture's place, because not every computer that runs this can make one
  await ask(() => {T.rename = ['"qr": ""', '"qr": "<svg xmlns=\\"http://www.w3.org/2000/svg\\" viewBox=\\"0 0 9 9\\"><path d=\\"M1 1h7v7z\\"/></svg>"']});
  await go('Turn on', true);await press('Enter');await says(/Anyone who knows this name/, 'Phone alerts');await look('phone alerts, on');
  const topic = async () => (await now()).text.match(/[a-z2-9]{5}(-[a-z2-9]{5}){3}/)?.[0], first = await topic();check(!!first, 'Phone alerts show no name to type');
  await go('Send a test');await press('Enter');await says(/This is a demo/, 'The test message');await look('phone alerts, after a test');
  await open('New name', 'Make a new name?');await look('a new name');await open('Make a new name', 'Phone alerts');await still();check(await topic() != first, 'The new name is the old one');
  await open('Use my own server', 'Your own server');await look('typing a server');await go('Use this server');await press('Enter');await says(/address first/, 'An empty server');
  for (const k of ['n', '.', '.']) {await go(k, true);await press('Enter')}
  await go('Use this server');await press('Enter');await says(/isn't an address/, 'A wrong server');await look('a wrong server');
  await go('Delete', true);await press('Enter', 'Enter', 'Enter');await press(...'ntfy.a-rather-long-name.example.com');await go('Use this server');await press('Enter');
  await must('Phone alerts');await says(/ntfy\.a-rather-long-name\.example\.com/, 'Phone alerts');await look('phone alerts with an own server');
  await open('Change server', 'Your own server');await go('Use ntfy.sh again');await press('Enter');await must('Phone alerts');
  await go('Turn off', true);await press('Enter');await must('Duskbox settings');check(/^Phone alerts/.test((await now()).sel), 'Turning phone alerts off lands somewhere else');
  await ask(() => {T.rename = ['"late": []', '"late": [{"id": "steam", "name": "Steam"}, {"id": "epic", "name": "Epic Games"}]']});
  await open('Performance overlay');
  for (const name of ['Frame rate', 'Details', 'Off']) {await go(name, true);await press('Enter');await says(new RegExp('Now: ' + name), 'The overlay');await still();check((await now()).sel == name, `Choosing "${name}" moves the selection`);await look(`the overlay on ${name}`)}
  await says(/Steam and Epic Games are still open/, 'The overlay');await go('Close Steam');await press('Enter');await says(/Steam is closing/, 'The overlay');await look('the overlay while Steam closes');
  await ask(() => {T.rename = null});await goHome();
}
// The setting on the TV, and then the page itself as phones and computers see it, from its own little server
async function homePages(site) {
  const says = (re, what) => wait(async () => re.test((await now()).text), 'x', 4000).catch(() => check(false, `The home page setting never says ${re}, ${what}`));
  await settings();await open('Home page');await says(/Everyone on your home network/, 'before it is on');await look('the home page, off');
  await go('Turn on', true);await press('Enter');await says(/duskbox\.local/, 'when it is on');await says(/Everyone on your home network/, 'when it is on');await look('the home page, on');
  await go('Done', true);await press('Enter');await must('Duskbox settings');check(/^Home page/.test((await now()).sel), 'Done on the home page lands somewhere else');await wait(async () => /^Home page On/.test((await now()).sel), 'x', 3000).catch(() => check(false, 'The settings do not say that the home page is on'));
  await open('Home page');await go('Turn off', true);await press('Enter');await must('Duskbox settings');
  const mobile = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1';
  for (const [width, height, scheme, agent] of [[320, 568, 'light', mobile], [390, 844, 'dark', mobile], [1280, 800, 'light', ''], [1280, 800, 'dark', '']]) {
    const on = `${width} wide, ${scheme}`;
    await send('Emulation.setDeviceMetricsOverride', {width, height, deviceScaleFactor: 1, mobile: false});await send('Emulation.setUserAgentOverride', {userAgent: agent || 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/140 Safari/537.36'});
    await send('Emulation.setEmulatedMedia', {features: [{name: 'prefers-color-scheme', value: scheme}]});await send('Page.navigate', {url: site});
    await wait(() => ask(() => document.readyState == 'complete' && !!document.querySelector('main li')), 'The home page did not load');
    const got = await ask(() => {
      document.querySelectorAll('details').forEach(d => {d.dataset.was = d.open;d.open = true});
      // How well text stands out from what is behind it. 4.5 is what the accessibility guidelines ask for
      const light = c => c.map(v => (v /= 255) <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4).reduce((s, v, i) => s + v * [.2126, .7152, .0722][i], 0), nums = c => c.match(/[\d.]+/g).map(Number);
      const behind = e => {for (; e; e = e.parentElement) {const c = nums(getComputedStyle(e).backgroundColor);if (c.length < 4 || c[3] == 1) return c.slice(0, 3)}return [255, 255, 255]};
      const faint = [...document.querySelectorAll('main *')].filter(e => [...e.childNodes].some(n => n.nodeType == 3 && n.data.trim())).filter(e => {const a = light(nums(getComputedStyle(e).color).slice(0, 3)), b = light(behind(e));return (Math.max(a, b) + .05) / (Math.min(a, b) + .05) < 4.5});
      return {wide: document.documentElement.scrollWidth - innerWidth, faint: faint.map(e => e.textContent.trim().slice(0, 40)), open: [...document.querySelectorAll('details')].filter(d => d.dataset.was == 'true').map(d => d.dataset.for) + '',
        out: [...document.querySelectorAll('main *')].filter(e => {const r = e.getBoundingClientRect();return r.width && (r.left < 0 || r.right > innerWidth + 1)}).length, lines: [...document.querySelectorAll('ul li')].map(l => l.innerText.replace(/\s+/g, ' ')),
        small: [...document.querySelectorAll('a,summary')].filter(e => e.offsetHeight < 44).length, stops: document.querySelectorAll('a,summary').length, icons: [...document.querySelectorAll('use')].filter(u => !document.querySelector(u.getAttribute('href'))).length,
        outside: performance.getEntriesByType('resource').length, cookies: document.cookie, styled: getComputedStyle(document.querySelector('ul')).listStyleType == 'none'};
    });
    check(got.styled, 'The home page has no style', on);check(got.wide <= 0 && !got.out, 'The home page is wider than the screen', on);check(!got.faint.length, `Hard to read on the home page: ${got.faint}`, on);check(!got.small, 'Something on the home page is too small to tap', on);
    check(!got.icons, 'An icon is missing on the home page', on);check(!got.outside && !got.cookies, 'The home page loads something else, or keeps a cookie', on);check(got.open == (agent ? 'iphone' : 'windows'), `The home page opens the steps for "${got.open}"`, on);
    check(/^Jellyfin.*Running/.test(got.lines[0]) && got.lines.some(l => /Mealie.*Not answering/.test(l)) && got.lines.some(l => /Syncthing.*Only opens on the TV/.test(l)) && got.lines.some(l => /Phone remote/.test(l)), 'The home page does not say what is running', on);
    const seen = new Set();
    for (let i = 0; i < got.stops; i++) {await press('Tab');const [name, shown] = await ask(() => {const e = document.activeElement;return [e.textContent.trim(), getComputedStyle(e).outlineStyle != 'none']});seen.add(name);check(shown, `Nobody can see that "${name}" is selected`, on)}
    check(seen.size == got.stops, `Tab reaches ${seen.size} of ${got.stops} things on the home page`, on);
  }
  await send('Emulation.setUserAgentOverride', {userAgent: ''});
}
async function longNames() {
  const name = 'Headphones with a remarkably long name that somebody typed in on their phone';
  await settings();await ask(n => {T.rename = ['Living room headphones', n]}, name);
  await open('Controllers and headphones');await still();
  const [item, list] = await ask(n => {const b = T.buttons()[T.find(n)];return [b.offsetWidth, parseFloat(getComputedStyle(document.documentElement).fontSize) * 64]}, name);
  check(item <= list + 1, 'A long device name makes its list wider than the page allows');
  await ask(() => {T.rename = null});await goHome();
}
async function editing() {
  const ids = () => ask(() => [...document.querySelectorAll('#home .tile')].map(t => t.dataset.id));
  await go('Netflix');await press('e');await must('Netflix');await look('the menu of a tile');await open('Move', 'Home', true);
  await press('ArrowRight', 'ArrowDown', 'Enter');await still();const moved = await ids();
  check(moved.indexOf('netflix') == 8, `Netflix moved to place ${moved.indexOf('netflix') + 1} instead of 9`);
  check((await now()).id == 'netflix', 'The moved tile should stay selected');await selected('after moving a tile');
  await press('e');await must('Netflix');await open('Hide', 'Home', true);await still();
  check(!(await ids()).includes('netflix'), 'The hidden tile is still there');await selected('after hiding a tile');
  await load();await still();check(!(await ids()).includes('netflix'), 'The hidden tile comes back by itself');
  await settings();await open('Home screen layout', 'Reset the home screen?');await look('resetting the layout');
  await open('Reset', 'Duskbox settings', true);await goHome();await still();
  check((await ids()).indexOf('netflix') == 2, 'Resetting the layout does not bring the tile back to its place');
}
// Everything that knows what the Get apps pages look like is in here
async function getApps(all) {
  const app = 'VLC', finished = async word => {await wait(async () => new RegExp(word).test((await now()).text), 'x', 8000).catch(() => check(false, `Get apps never says "${word}"`))};
  const reach = async () => {await goHome();await open('More apps');await open('Get apps', 'Apps');await wait(async () => (await now()).text.includes(app), `${app} isn't offered`);await look('the app library');await open(app)};
  await reach();await look('an app that can be installed');
  await press('Escape');await must('Apps');await wait(async () => (await now()).sel.includes(app), 'x', 4000).catch(() => {});check((await now()).sel.includes(app), 'Back from an app in Get apps lands somewhere else');
  if (!all) return goHome();
  await open(app);
  await open('Install', app, true);await look('installing');await finished('Installed\\.');await look('an installed app');
  await goHome();await open('More apps');check(await ask(t => T.find(t), app) >= 0, 'The installed app has no tile under More apps');
  await go(app);await look('the new tile');await press('Enter');await must(app);await press('Escape');await must('More apps');check((await now()).sel == app, 'Coming home should return to the new tile');
  await reach();await open('Remove', `Remove ${app}?`, true);await look('removing');await open('Remove', app, true);await finished('Removed\\.');
  await goHome();await open('More apps');check(await ask(t => T.find(t), app) < 0, 'The removed app still has a tile');
  await open('Get apps', 'Apps');await go('For the server');await wait(async () => (await now()).text.includes('Home Assistant'), 'The server apps are missing');await look('server apps');await open('Home Assistant');await look('a server app');await goHome();
}
// Two people and a child. The demo is left with one profile again, as it started
async function people(first) {
  const tiles = () => ask(() => [...document.querySelectorAll('.tile')].map(t => t.dataset.id)), has = async text => (await now()).text.includes(text);
  const pin = async (title = 'Kids PIN') => {await must(title);await look('the PIN page');await press('2', '5', '8', '0')};
  const mine = async () => {await settings();await open('Profiles')};
  await press('m');await must('Control panel');check(await ask(() => T.find('Profile')) < 0, 'With one profile the control panel should not mention profiles');
  await mine();await open('Add someone', 'What’s the name?');await look('typing a name');await press(...'robin');
  await wait(async () => has('Use this name'), 'A name can not be chosen');await press('ArrowRight');for (let i = 0; i < 9 && !(await now()).sel.includes('Use this'); i++) await press('ArrowRight');
  await press('Enter');await must('Robin');await look('a new profile');
  await open('Picture');await look('choosing a picture');await go('Rocket');await press('Enter');await must('Robin');
  await go('Kids profile');await press('Enter');
  if (first) {
    await pin('Choose a kids PIN');await must('Type it once more');await press('1', '1', '1', '1');await must('Kids PIN');check(await has('weren’t the same'), 'Two different PINs are accepted');
    await press('Enter');await pin('Choose a kids PIN');await pin('Type it once more');
  }
  await wait(async () => /On/.test((await now()).sel), 'The kids profile does not turn on');await look('a kids profile');
  await open('Allowed apps');await look('the allowed apps');
  for (const name of ['Netflix', 'Jellyfin']) {await go(name);await press('Enter');await wait(async () => (await now()).sel.includes('Allowed'), `${name} can not be allowed`)}
  await press('Escape');await must('Robin');await open('Time each day');await look('the time limit');await go('1 hour');await press('Enter');await must('Robin');check(await has('1 hour'), 'The time limit is not shown');
  await press('Escape');await must('Profiles');await look('the list of profiles');await goHome();
  // Into the kids profile
  await press('m');await must('Control panel');await open('Profile', 'Who’s watching?');await look('Who’s watching?');await go('Robin');await press('Enter');await must('Home');
  await wait(async () => (await tiles()).length == 2, 'A kids profile shows other apps');await look('a kids home screen');
  check(`${await tiles()}` == 'jellyfin,netflix', `A kids profile shows ${await tiles()}`);
  await press('m');await must('Control panel');await still();await look('a kids control panel');
  for (const name of ['Settings', 'Server', 'Restart', 'Shut down']) check(await ask(t => T.find(t, true), name) < 0, `"${name}" is in a kids control panel`);
  await open('Wallpaper');await go('Night');await press('Enter');await press('Escape');await must('Home');
  await press('ArrowDown', 'e');await pause(100);check((await now()).layer == 'home', 'A kid can edit tiles');
  await press('/');await must('Search');await press(...'desktop');await pause(500);check(await has('Nothing found'), 'A kid can find the desktop');await goHome();
  await load();await wait(async () => (await tiles()).length == 2, 'Reloading the page leaves the kids profile');
  await ask(() => timesUp());await look('the end of the time');await open('30 more minutes', 'Kids PIN');await press('Escape');await must('That’s all for today');await goHome();
  // And out again
  await press('m');await must('Control panel');await open('Profile', 'Who’s watching?');await look('leaving a kids profile');await go('Me');await press('Enter');await must('Kids PIN');
  for (const k of '1234') {await go(k, true);await press('Enter')} // with the keys on the screen
  await wait(async () => has('isn\'t right'), 'A wrong PIN is not refused');await look('a wrong PIN');await press('Escape');await must('Who’s watching?');
  await go('Me');await press('Enter');await pin();await must('Home');await wait(async () => (await tiles()).length > 20, 'The apps do not come back');
  check(await ask(() => wall) == 'Auto', 'The wallpaper of the kid stays');
  // A long time later
  await ask(() => {sleep();used = 0;return rested()});await press('ArrowRight');await must('Who’s watching?');await look('after a longer time');
  await press('Escape');await press('Escape');await must('Who’s watching?');check((await tiles()).length == 0, 'Apps show before someone is chosen');
  await go('Me');await press('Enter');await pin();await must('Home');await wait(async () => (await tiles()).length > 20, 'The apps do not come back');
  await ask(() => {used = 1;localStorage.used = 1});await load();await must('Who’s watching?');check(await has('PIN needed'), 'After a night off the TV does not ask who is watching');
  await go('Me');await press('Enter');await pin();await must('Home');await wait(async () => (await tiles()).length > 20, 'The apps do not come back');
  await mine();await open('Robin');await open('Remove', 'Remove Robin?', true);await look('removing a profile');await open('Remove', 'Profiles', true);await goHome();
  await press('m');await must('Control panel');await still();check(await ask(() => T.find('Profile')) < 0, 'Profiles stay in the control panel after the last one was removed');await goHome();
}
// Drives, mirrors and people, with the demo's pretend drives. all: also make the changes
async function drives(all) {
  const top = 'Drives and people', type = async word => {for (const k of word) {await go(k, true);await press('Enter')}};
  const cancel = async (title, back) => {await must(title);await still();check((await now()).sel == 'Cancel', `"${title}" should start on Cancel`);await look(title);await press('Escape');await must(back)};
  const says = (word, ms = 8000) => wait(async () => new RegExp(word).test((await now()).text), 'x', ms).catch(() => check(false, `Drives and people never says "${word}"`));
  const reach = async () => {await settings();await open('File sharing');await look('File sharing');await open(top);await look(top)};
  await reach();
  await open('Films');await look('a mirror');await press('Escape');await must(top);check((await now()).id == 'd-Films', 'Back from a drive lands somewhere else');
  await open('Add a drive');await look('the new drives');
  await open('SanDisk Ultra', 'SanDisk Ultra');check(/partitions/.test((await now()).text), 'It does not say why a drive can\'t be used');check(!/Prepare/.test((await now()).text), 'A drive that is not empty can be prepared');await look('a drive that can\'t be used');await press('Escape');await must('Add a drive');
  await open('Samsung T7', 'Name this drive');await look('naming a drive');await go('Next', true);await press('Enter');check(/Use 1 to 16/.test((await now()).text), 'A drive can be added without a name');
  await type('trips');await go('Next', true);await press('Enter');await cancel('Add it as Trips?', 'Add a drive');
  if (all) {
    await open('Toshiba N300', 'Name this drive');await type('games');await go('Next', true);await press('Enter');await must('Prepare this drive as Games?');
    check(/Toshiba N300 \(4 TB, SATA\)/.test((await now()).text) && /can’t be undone/.test((await now()).text), 'Preparing does not say which drive, or that it is for good');await cancel('Prepare this drive as Games?', 'Add a drive');
    await open('Make a mirror');await look('making a mirror');await open('Seagate IronWolf', 'Make a mirror');await still();check(await ask(() => T.find('IronWolf')) < 0, 'A mirror can be made from one drive twice');
    await open('Toshiba N300', 'Name the mirror');await type('games');await go('Next', true);await press('Enter');await must('Prepare two drives as Games?');check(/IronWolf.*Toshiba/.test((await now()).text), 'The question names only one drive');
    await cancel('Prepare two drives as Games?', 'Make a mirror');await press('Escape');await must('Add a drive');
    await press('Escape');await must(top);await open('Photos');check(/missing or broken/.test((await now()).text), 'A broken mirror looks fine');await look('a broken mirror');
    await open('Replace the broken drive', 'New drive for Photos');check(await ask(() => T.find('Samsung')) < 0, 'A drive with files is offered for a mirror');await look('choosing a new drive');
    await open('Seagate IronWolf', 'Use it for Photos?');await still();check((await now()).sel == 'Cancel', 'Replacing should start on Cancel');await look('replacing a drive');
    await open('Replace', 'New drive for Photos', true);await must('Photos', 8000);await says('Copied');await look('copying a mirror');await says('on two drives again', 20000);
    await reach();await open('Add a drive');await open('Toshiba N300', 'Name this drive');await type('games');await go('Next', true);await press('Enter');await must('Prepare this drive as Games?');
    await open('Prepare', 'Games', true);await look('preparing');await says('in Drives, as Games');await press('Enter');await must(top);check(await ask(() => T.find('Games')) >= 0, 'The new drive is not in the list');
  } else {await press('Escape');await must(top)}
  await open('People');await look('people');await open('sam');await look('a person');await open('Remove', 'Remove sam?', true);await cancel('Remove sam?', 'sam');await press('Escape');await must('People');
  await open('family', 'New password for family');await look('choosing a password');await type('short');await go('Use this password');await press('Enter');check(/too short/.test((await now()).text), 'A short password is accepted');
  await press('Escape');await must('People');
  if (all) {
    await open('Add someone');await type('anna');await go('Next', true);await press('Enter');await must('Password for anna');await type('secret123');await go('Use this password');await press('Enter');await must('anna');
    await says('can sign in now');await press('Enter');await must('People');check((await now()).id == 'anna', 'After adding someone, they should be selected');
    await open('anna');await open('Remove', 'Remove anna?', true);await open('Remove', 'anna', true);await says('was removed');await press('Enter');await must('People');check(await ask(() => T.find('anna')) < 0, 'Someone who was removed is still there');
  }
  await goHome();
}
// All games: sorting, letters, where they come from, details, and starting one
const inGrid = () => wait(async () => (await now()).id.includes('/'), 'No game gets selected');
const toMenu = async () => {for (let i = 0; i < 6 && (await now()).id.includes('/'); i++) await press('ArrowLeft')};
async function games(all) {
  const names = () => ask(() => [...document.querySelectorAll('.covers .cover')].map(b => b.textContent.trim()));
  await goHome();await open('More apps');await open('All games');await inGrid();await look('all games');
  const list = await names();check(list.length == 30 && list[0] == 'Lanterns of Marrow Bay', `All games starts with ${list.length} games and ${list[0]}`);
  await go(12);await look('all games, further down');
  const {sel} = await now();await press('e');await must(sel);await look('the details of a game');await press('Escape');await must('All games');check((await now()).id.includes('/'), 'Back from the details should return to the game');
  await toMenu();await go('Epic Games');await wait(async () => (await names()).length == 6, 'x').catch(() => check(false, 'Choosing Epic Games shows other games'));await look('the games from Epic');
  await press('Enter');await inGrid();const epic = (await now()).sel;await press('Enter');await must(epic);await look('a game being started');check(/This is a demo/.test((await now()).text), 'A press on a game does not start it');await press('Escape');await must('More apps');
  if (!all) return;
  await open('All games');await inGrid();await toMenu();await go('Sort');await press('Enter');await wait(async () => (await names())[0] == 'A Quiet Avalanche', 'x').catch(() => check(false, 'Sorting by name does nothing'));
  await open('Letters', 'Jump to a letter');await look('the letters');await go('S', true);await press('Enter');await must('All games');await inGrid();check((await now()).sel == 'Saltwind', `The letter S goes to ${(await now()).sel}`);await look('all games, at a letter');
  await press('e');await must('Saltwind');await go('Open in Steam');await press('Enter');await wait(async () => /Steam shows this/.test((await now()).text), 'x').catch(() => check(false, 'Open in Steam does nothing'));await goHome();
  await press('/');await must('Search');await press(...'copper');await wait(async () => /Copper Sky Epic Games game/.test((await now()).text), 'x').catch(() => check(false, 'The search does not find Epic games'));await press('Escape');await must('Home');
  await go('Steam');await press('ArrowUp');check((await now()).id != 'steam', 'Steam has no shelf');await go('All games', true);await look('the Steam shelf');await press('Enter');await must('All games');await inGrid();await toMenu();
  await go('Sort');await press('Enter');await goHome();
  // RetroArch is open already
  await ask(() => {T.rename = ['"running": []', '"running": ["retroarch"]']});await open('More apps');await open('All games');await inGrid();await go('Snake in the Garden');await press('Enter');await must('Snake in the Garden');
  await wait(async () => /one game at a time/.test((await now()).text), 'x').catch(() => check(false, 'A second RetroArch game closes the first without asking'));check((await now()).sel == 'Cancel', 'Closing a game should start on Cancel');await look('a second RetroArch game');
  await ask(() => {T.rename = null});await goHome();
}
async function manyGames() {
  await load();await still();await send('Fetch.enable', {patterns: [{urlPattern: '*/api/game-image/*'}]});covers = 0;
  await ask(() => {T.rename = ['"games": [', '"games": [' + Array.from({length: 500}, (_, n) => JSON.stringify({from: 'steam', id: String(1000 + n), title: 'Pretend game ' + (n + 1), at: 2e9 - n, sub: 'Played today', minutes: 90, size: 5e9, image: true})).join(', ') + ', ']});
  await open('More apps');await open('All games');await inGrid();await look('500 games');
  const count = () => ask(() => [document.querySelectorAll('.covers .cover').length, document.querySelectorAll('.covers img').length, document.querySelectorAll('.covers .done').length]);
  let [games, pics, done] = await count();check(games == 530, `${games} games instead of 530`);check(done > 11 && pics < 90 && covers < 90, `${pics} pictures are loaded at once, and ${covers} were asked for`);
  const slow = await ask(async () => { // the time that one press takes, with everything it draws
    const took = [];for (let i = 0; i < 40; i++) {const t = performance.now();move(0, 1);document.body.offsetHeight;took.push(performance.now() - t);await new Promise(r => setTimeout(r, 30))}
    return took.sort((a, b) => a - b)[36];
  });
  check(slow < 40, `A press takes ${Math.round(slow)} ms with 500 games`);
  await still();await look('500 games, far down');[games, pics, done] = await count();check(pics < 90 && done > 11, `${pics} pictures stay in memory, and ${done} show`);
  const {sel} = await now();await toMenu();check(!(await now()).id, `Left from ${sel} doesn't lead back to the menu`);await press('ArrowRight');check((await now()).id.includes('/'), 'Right from the menu doesn\'t lead to the games');
  check(await ask(() => document.querySelector('.covers').scrollTop > 1000), 'Going to the menu and back loses the place');
  await goHome();await ask(() => {T.rename = null});await send('Fetch.disable');await load();
}
async function screensaver() {
  const idle = async () => (await now()).layer == 'idle', was = (await now()).sel;
  await press('m');await must('Control panel');await go('Screen off', true);await press('Enter');await must('Screensaver');
  await press('ArrowRight');check(!await idle(), 'A key does not end the screensaver');check((await now()).sel == 'Screen off', 'The key that ends the screensaver should do nothing else');
  await goHome();await selected('after the screensaver');check((await now()).sel == was, 'After the screensaver, Back should return to where you were');
}
async function random() {
  let seed = SEED;const next = n => {seed = seed * 48271 % 2147483647;return seed % n}; // the same presses every time
  const keys = [...Array(5).fill(['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'Enter']).flat(), 'Escape', 'Escape', 'Escape', 'Tab', 'm', 'm', 'e', 'e', '/', 'Delete', 'Backspace', '+', '-'], done = [];
  for (let i = 0; i < PRESSES; i++) {
    const key = keys[next(keys.length)];done.push(key);await press(key);await pause(next(4) ? next(15) : next(120));
    if (i % 5 == 4 && !await selected(`after random presses (seed ${SEED}, press ${i + 1} on "${(await now()).title}", last ones ${done.slice(-8).join(' ')})`)) {await goHome();await press('ArrowDown')}
  }
  await press('Escape');if ((await now()).layer == 'idle') await press('Escape');await goHome();await selected('after the random presses');
  const {sel} = await now();await press('ArrowRight');if ((await now()).sel == sel) await press('ArrowLeft');check((await now()).sel != sel, 'The arrow keys stop working after random presses');
}

// ---------- the run ----------
const began = Date.now(), run = async (name, f) => {
  const t = Date.now(), before = failed;part = name;
  try {await f()} catch (e) {check(false, `Stopped: ${e.message.split('\n')[0]}`);await load().catch(() => {});await goHome().catch(() => {})}
  console.log(`${failed > before ? '-' : '✓'} ${name}${size && ' ' + size} (${((Date.now() - t) / 1000).toFixed(1)} s)`);
};
let code = 1;
setTimeout(async () => {console.log('\nPROBLEM  It took more than 4 minutes, so something hangs');await stop().catch(() => {});process.exit(1)}, 240000).unref();
for (const s of ['SIGINT', 'SIGTERM']) process.on(s, () => stop().then(() => process.exit(1)));
try {
  if (!CHROME) throw Error('Google Chrome not found');
  const port = await freePort(), away = 'http://127.0.0.1:9';url = `http://127.0.0.1:${port}/`;
  // Its own empty home folder, and no way out to the internet, so every run sees the same things
  start('python3', ['-B', '-c', SERVER], {DUSKBOX_PORT: port, HOME: TEMP, XDG_CONFIG_HOME: join(TEMP, 'config'), XDG_DATA_HOME: join(TEMP, 'data'), http_proxy: away, https_proxy: away, no_proxy: '127.0.0.1'});
  await wait(() => fetch(url + 'api/state').then(r => r.ok), 'The demo server did not start');
  let debug;
  for (let n = 1; !debug; n++) { // Chrome now and then hangs while starting, so it gets a second chance
    const profile = join(TEMP, 'chrome' + n);
    start(CHROME, ['--headless=new', '--remote-debugging-port=0', `--user-data-dir=${profile}`, '--no-first-run', '--no-default-browser-check', '--disable-background-networking', '--disable-component-update', '--disable-sync', '--use-mock-keychain',
      '--mute-audio', '--autoplay-policy=no-user-gesture-required', ...(process.platform == 'linux' ? ['--no-sandbox', '--disable-dev-shm-usage'] : []), 'about:blank']);
    debug = await wait(async () => readFileSync(join(profile, 'DevToolsActivePort'), 'utf8').split('\n')[0], 'Chrome did not start', 15000).catch(e => {if (n > 1) throw e});
  }
  const page = await wait(async () => (await (await fetch(`http://127.0.0.1:${debug}/json/list`)).json()).find(t => t.type == 'page'), 'Chrome has no page');
  socket = new WebSocket(page.webSocketDebuggerUrl);socket.onmessage = heard;await new Promise((ok, no) => {socket.onopen = ok;socket.onerror = no});
  for (const d of ['Page', 'Runtime', 'Log']) await send(d + '.enable');
  await send('Emulation.setFocusEmulationEnabled', {enabled: true});
  await send('Page.addScriptToEvaluateOnNewDocument', {source: `(${inPage})()`});
  const resize = ([width, height]) => {size = `${width}x${height}`;return send('Emulation.setDeviceMetricsOverride', {width, height, deviceScaleFactor: 1, mobile: false})};

  for (const s of SIZES) {
    await resize(s);await load('?welcome');await run('first start', welcome);
    if (s == SIZES[0]) await run('second start', noWelcome);
    await run('home screen', home);await run('More apps', moreApps);await run('control panel', panel);await run('settings', allSettings);await run('phone alerts and overlay', alertsAndOverlay);await run('Get apps', () => getApps(s == SIZES[1]));await run('profiles', () => people(s == SIZES[0]));
    await run('drives and people', () => drives(s == SIZES[1]));await run('all games', () => games(s == SIZES[1]));
    if (s == SIZES[2]) await run('500 games', manyGames);
  }
  const visits = await freePort(), site = `http://127.0.0.1:${visits}/`;start('python3', ['-B', 'homepage.py', 'demo', visits]);await wait(() => fetch(site).then(r => r.ok), 'The home page did not start');
  await run('home page', () => homePages(site));
  await resize(SIZES[1]);await load('', false); // from here on with every animation, as on the TV
  await run('opening an app', opening);await run('search', search);await run('long names', longNames);await run('moving and hiding', editing);await run('screensaver', screensaver);await run('random presses', random);

  const bad = [];
  for (const [text, where] of problems) {
    const id = known(text), all = [...where], line = `${text}\n    seen in: ${all.slice(0, 4).join('; ')}${all.length > 4 ? `; and ${all.length - 4} more` : ''}`;
    if (id) {used.add(id);console.log(`\nKNOWN BUG  ${KNOWN[id]}\n    ${line}`)} else bad.push(line);
  }
  for (const k in KNOWN) if (!used.has(k)) console.log(`\nLooks fixed, so take it out of KNOWN: ${KNOWN[k]}`);
  for (const b of bad) console.log(`\nPROBLEM  ${b}`);
  console.log(`\n${checks} checks in ${Math.round((Date.now() - began) / 1000)} s: ${bad.length} new problems, ${used.size} known bugs`);
  code = bad.length ? 1 : 0;
} catch (e) {console.error(`The test could not run: ${e.stack}`)}
await stop();process.exit(code);
