// Uses the home screen like a person with a keyboard would, in a real but invisible Chrome, and checks what it shows.
//   node checks/ui.mjs [seed]     needs Node 22, Python 3 and Google Chrome. CHROME=/path/to/chrome picks another one.
//   ONLY='Comfort|high contrast' runs only the parts with such a name, and CONTRAST=1 prints how much contrast is missing.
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
const AA = 4.5, LARGE = 3; // the least contrast that WCAG level AA asks for, for normal and for large text
const pause = ms => new Promise(r => setTimeout(r, ms));

// ---------- what went right and wrong ----------
const problems = new Map(), used = new Set();
const untranslated = new Set();
let checks = 0, part = '', size = '', failed = 0;
const known = text => Object.keys(KNOWN).find(k => text.startsWith(k));
function check(good, text, on = '') {
  checks++;
  if (good) return true;
  const where = [part, on, size].filter((w, i, a) => w && a.indexOf(w) == i).join(', ');if (!known(text)) failed++;
  if (!problems.has(text)) {problems.set(text, new Set());console.log(`  ? ${text} (${where})`)} // at once, in case the run never reaches its end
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
let cutOff = false; // the phone's Wi-Fi is off on purpose, so its messages about that are no surprise
function heard({data}) {
  const m = JSON.parse(data), p = m.params;
  if (m.id) {answers.get(m.id)?.(m);answers.delete(m.id)}
  else if (m.method == 'Fetch.requestPaused') { // a cover, which the demo has none of
    covers++;send('Fetch.fulfillRequest', {requestId: p.requestId, responseCode: 200, responseHeaders: [{name: 'Content-Type', value: 'image/png'}], body: COVER}).catch(() => {});
  } else if (m.method == 'Runtime.exceptionThrown') check(false, `Uncaught: ${p.exceptionDetails.exception?.description || p.exceptionDetails.text}`);
  else if (m.method == 'Runtime.consoleAPICalled' && /error|assert/.test(p.type)) check(false, `Console: ${p.args.map(a => a.value ?? a.description).join(' ')}`);
  else if (m.method == 'Log.entryAdded' && p.entry.level == 'error' && !cutOff) check(false, `Console: ${p.entry.text} ${(p.entry.url || '').replace(url, '')}`);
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
  // Every piece of text in there, also while it is still fading in. In another language, the English it was translated from, so all checks work there too
  const words = e => {if (!e) return '';if (document.documentElement.lang != 'en') return LANGUAGE.english(e) || e.getAttribute('aria-label') || '';const out = [];for (const w = document.createTreeWalker(e, NodeFilter.SHOW_TEXT); w.nextNode();) out.push(w.currentNode.data.trim());return out.filter(Boolean).join(' ') || e.getAttribute('aria-label') || ''};
  T.words = words;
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
    const across = x > 0 ? 'ArrowRight' : 'ArrowLeft', down = y > 0 ? 'ArrowDown' : 'ArrowUp', apart = Math.abs(y) > Math.max(a.height, b.height) / 2;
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
      if (e.closest('.art')) for (const word of walk.currentNode.data.matchAll(/\S+/g)) {const w = document.createRange();w.setStart(walk.currentNode, word.index);w.setEnd(walk.currentNode, word.index + word[0].length);if (new Set([...w.getClientRects()].map(r => r.top)).size > 1) out.push(`A word is broken in two: "${word[0]}"`)}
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
  // The contrast of each piece of text with what is really behind it, from a picture of the page without its text. The letters
  // themselves are see-through in that picture, so what counts is everything else: wallpaper, panels, shadows and the evening dimming
  T.bare = yes => {document.getElementById('bare')?.remove();if (yes) {const s = document.createElement('style');s.id = 'bare';s.textContent = '*{-webkit-text-fill-color:#0000!important}';document.head.append(s)}};
  T.contrast = async picture => {
    const img = new Image();img.src = 'data:image/png;base64,' + picture;await img.decode();
    const c = document.createElement('canvas'), g = c.getContext('2d', {willReadFrequently: true}), out = [], html = document.documentElement;
    const rem = parseFloat(getComputedStyle(html).fontSize) / (parseFloat(html.style.getPropertyValue('--text')) || 1);
    c.width = img.width;c.height = img.height;g.drawImage(img, 0, 0);
    const parse = t => {const n = t.match(/[\d.]+/g).map(Number);return n.length > 3 ? n : [...n, 1]}, evening = $('#evening'), veil = evening?.classList.contains('on') ? parse(getComputedStyle(evening).backgroundColor) : [255, 255, 255];
    const light = p => {const [r, g, b] = p.map(v => (v /= 255) <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4);return .2126 * r + .7152 * g + .0722 * b};
    const roots = {app: ['#app'], panel: ['#panel'], view: ['#view', 'header', '#hints'], all: ['#all', 'header', '#hints']}[T.layer()] || ['#home', 'header', '#hints'];
    for (const root of roots.map($)) for (const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT); walk.nextNode();) {
      const e = walk.currentNode.parentElement, style = getComputedStyle(e);
      if (!walk.currentNode.data.trim() || !e.checkVisibility({visibilityProperty: true, opacityProperty: true})) continue;
      const color = parse(style.color);let see = color[3], box = [0, 0, innerWidth, innerHeight];
      for (let p = e; p; p = p.parentElement) {
        const s = getComputedStyle(p), r = p.getBoundingClientRect();see *= s.opacity;
        if (s.overflowX != 'visible' && p != document.body) box = [Math.max(box[0], r.left), Math.max(box[1], r.top), Math.min(box[2], r.right), Math.min(box[3], r.bottom - (p.matches('#all,#view') ? innerHeight * .06 : 0))]; // those two fade out at the end
      }
      const range = document.createRange(), ratios = [];range.selectNodeContents(walk.currentNode);
      for (const r of range.getClientRects()) {
        const x = Math.ceil(Math.max(r.left, box[0])), y = Math.ceil(Math.max(r.top, box[1])), w = Math.floor(Math.min(r.right, box[2])) - x, h = Math.floor(Math.min(r.bottom, box[3])) - y;
        if (w < 3 || h < r.height * .7) continue;
        const d = g.getImageData(x, y, w, h).data;
        for (let i = 0; i < d.length; i += 28) { // every seventh dot is plenty
          const back = [d[i], d[i + 1], d[i + 2]], a = light(back.map((v, n) => v + (color[n] * veil[n] / 255 - v) * see)), b = light(back);
          ratios.push((Math.max(a, b) + .05) / (Math.min(a, b) + .05));
        }
      }
      if (!ratios.length) continue;
      const px = parseFloat(style.fontSize) / rem, big = px >= 2.25 || px >= 1.75 && style.fontWeight >= 700; // 24 dots, or 18.7 in bold, on a screen 1280 wide
      out.push({text: words(e).slice(0, 40), big, ratio: ratios.sort((a, b) => a - b)[Math.floor(ratios.length * .05)]}); // the worst part, except for single dots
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
  checks++;if (measuring) await contrast(what);
}
// measuring: the look that is being measured, or nothing. lowest: the worst that was found for each
let measuring = '';const lowest = {};
async function contrast(what) {
  await ask(() => T.bare(true));const {data} = await send('Page.captureScreenshot', {format: 'png', optimizeForSpeed: true});await ask(() => T.bare(false));
  for (const {text, big, ratio} of await ask(p => T.contrast(p), data)) {
    const l = lowest[measuring] ??= {}, kind = big ? 'large' : 'normal';if (!(l[kind]?.ratio < ratio)) l[kind] = {ratio, text, what};
    check(ratio >= (big && !measuring.startsWith('high') ? LARGE : AA), `Too little contrast${process.env.CONTRAST ? ', ' + ratio.toFixed(2) : ''}, with ${measuring}: "${text}"`, what);
  }
}
const measured = (name, f) => async () => {measuring = name;try {await f()} finally {measuring = ''}};
// Walks to a button with the arrow keys: a number, or some of its text
async function go(to, exact = false) {
  // Found and remembered in one step, because the page may gain buttons in between
  const [n, name] = await ask((t, x) => {const n = typeof t == 'number' ? t : T.find(t, x);return [n, n < 0 ? '' : T.aim(n)]}, to, exact), {title} = await now();
  if (n < 0) throw Error(`there is no "${to}" on "${title}"`);
  let was, stuck = false;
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
async function welcome(language = 'English') {
  await must('Language');await look('choosing a language');await go(language, true);await press('Enter');
  await must('Welcome to Duskbox');
  await look('the welcome page');
  await open('Pair a controller', 'Controllers and headphones');await still();await go('Done', true);await press('Enter');await must('Welcome to Duskbox');
  for (const [press_, title] of [['Next', 'Your movies and shows'], ['Not now', 'Weather'], ['Not now', 'Phone remote'], ['Not now', 'All set']]) {await open(press_, title, true);await look(`the welcome page "${title}"`)}
  await press('Escape');await must('Phone remote');await open('Not now', 'All set', true);
  await press('Enter');await must('Home');await selected('after the welcome');
}
// The main pages once more in German, whose words are long. Texts that are missing in its file, or were put together in a way that can't be translated, are listed
async function german() {
  await welcome('Deutsch');await home();await moreApps();await panel();await allSettings();await alertsAndOverlay();
  await goHome();await ask(() => {allGames()});await wait(() => ask(() => document.querySelectorAll('.covers .cover').length > 20), 'The games do not show in German');await still();await look('all games');
  check(await ask(() => [...document.querySelectorAll('.cover')].some(b => b.textContent.trim() == 'Chess')) && await ask(() => document.querySelector('#view h2').textContent) == 'Alle Spiele', 'The games page is not in German, or a title is');
  await inGrid();await press('e');await must('Lanterns of Marrow Bay');check(await ask(() => /^Lanterns of Marrow Bay.*Zuletzt gespielt.*Abspielen/s.test(document.querySelector('#view').textContent)), 'The details of a game are not in German, or its title is');await look('the details of a game');await goHome();
  await ask(() => {comfort()});await still();await look('the Comfort page');await goHome();
  // Settings are found by their German name, also with a typo in it, and still by the English one
  for (const typed of ['wetter', 'weter', 'weather']) {await press('/');await must('Search');await press(...typed);await soon(() => ask(() => [...document.querySelectorAll('.hit b')].some(e => e.textContent == 'Wetter')), `Searching for "${typed}" in German does not find the weather`);await goHome()}
  // Names that are also words of the interface stay as they are
  const shown = (name, where) => ask((t, w) => [...document.querySelectorAll(w)].some(e => e.textContent == t), name, where);
  await ask(() => {T.rename = ['Living room headphones', 'Weather']});await settings();await open('Controllers and headphones');await still();
  check(await shown('Weather', '.item span'), 'The name of a device is translated');await go('Weather', false);await press('Enter');await still();check(await shown('Weather', '#view h2'), 'The name of a device is translated in its title');
  await goHome();await ask(() => {T.rename = ['Night of the Living Dead', 'Search'];return loadShelves()});await go('Jellyfin');await press('ArrowUp');await still();
  check(await shown('Search', '.card span') && await shown('Search', '#hero h1'), 'The title of a film is translated');check(await shown('1968 · noch 38 Min.', '#hero p'), 'What is left of a film is not translated');
  await ask(() => {T.rename = null;return loadShelves()});
  for (const t of await ask(() => [...LANGUAGE.missing])) untranslated.add(t);
  check(await ask(() => document.documentElement.lang + document.querySelector('#prefs').textContent) == 'deEinstellungen', 'The page is not in German');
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
  // A typo, a setting by its name, and a setting by another word for it
  for (const [typed, found, title] of [['netlfix', 'Netflix', 'Netflix'], ['wallp', 'Wallpaper', 'Duskbox settings'], ['celsius', 'Weather', 'Duskbox settings']]) {
    await press('/');await must('Search');await press(...typed);
    await wait(async () => (await now()).text.includes(found), 'x').catch(() => check(false, `Searching for "${typed}" does not find ${found}`));
    await look(`searching for "${typed}"`);await press('Enter');await must(title);await still();if (title != found) check((await now()).sel.startsWith(found), `Choosing the setting ${found} in the search lands on "${(await now()).sel}"`);await goHome();
  }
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
  const {count, title} = await now(), items = await ask(() => T.buttons().map(b => b.classList.contains('item') ? T.words(b.querySelector('span')) : ''));
  if (count <= 16) for (let i = 0; i < count && (await now()).title == title; i++) {await go(i);await look(`"${name}"`)}
  if (deep && title != 'Language') for (const item of items.filter(Boolean)) { // choosing a language is tried on its own
    if (item == 'DualSense Wireless Controller') continue; // selecting this one pairs it straight away
    await go(item);const before = (await now()).text;await press('Enter');
    let after;for (const end = Date.now() + 1500; Date.now() < end; await pause(20)) {after = await now();if (after.title != title || after.text != before) break}
    if (after.title == title) {check(after.text != before, `Nothing happens on "${item}" in "${name}"`);await press('Enter');await wait(async () => (await now()).text == before, 'x', 1500).catch(() => {});continue} // a switch: put it back
    await explore(after.title, deep - 1);await press('Escape');await must(title);
    await still();await selected(`after going back to "${name}"`);
    const back = (await now()).sel;check(back.startsWith(item), `Back from "${item}" in "${name}" lands on another entry, "${back}"`);
  }
  return items.length;
}
async function allSettings() {
  await goHome();await go('Netflix');await settings();const n = await explore('Duskbox settings', 2);check(n > 9, `Only ${n} settings are left`);
  await ask(() => {localStorage.clock = 'auto'});await settings();
  for (const c of ['12 hours', '24 hours', 'Automatic']) {
    await goTo('clock');await press('Enter');await soon(async () => (await now()).sel.includes(c), `The clock setting never says ${c}`);const t = await ask(() => document.querySelector('#clock').textContent);
    if (c != 'Automatic') check(/[ap]m/i.test(t) == (c == '12 hours'), `The clock says ${t} when set to ${c}`);
  }
  await ask(() => {localStorage.removeItem('saver')});await goHome();await settings();check(await ask(() => saverAfter()) == 5, 'The screensaver does not start at 5 minutes');
  for (const [c, min] of [['10 minutes', 10], ['30 minutes', 30], ['Off (screen off', 0], ['2 minutes', 2], ['5 minutes', 5]]) {
    await goTo('saver');await press('Enter');await soon(async () => (await now()).sel.includes(c), `The screensaver setting never says ${c}`);check(await ask(() => saverAfter()) == min, `The screensaver is not set to ${c}`);if (!min) await look('the screensaver switched off');
  }
  await goTo('weather');await press('Enter');await must('Weather');await look('the forecast');const degrees = () => ask(() => document.querySelector('.days b+span+b').textContent), warm = await degrees();
  await go('Show in Celsius');await press('Enter');await soon(async () => await degrees() != warm, 'Celsius does not change the forecast');await still();
  await go('Show in Fahrenheit');await press('Enter');await soon(async () => await degrees() == warm, 'Fahrenheit does not come back');await still();await press('Escape');await must('Duskbox settings');
  await goTo('controls');await press('Enter');await must('What the buttons do');await look('what the buttons do');await open('In apps and games');await look('the buttons in apps');
  await press('Escape');await must('What the buttons do');await press('Escape');await must('Duskbox settings');check((await now()).sel.startsWith('What the buttons do'), 'Back from the buttons lands somewhere else');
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
  await settings();await open('Away from home');await says(/Nothing on your router is opened/, 'before it is on');await look('away from home, off');await go('Turn on', true);await press('Enter');await says(/It’s on/, 'once it is on');await look('away from home, on');
  await go('Turn off', true);await press('Enter');await must('Duskbox settings');
  await settings();await open('Your programs');await look('your programs');check(/scanner\s*Keeps stopping/.test((await now()).text), 'A program that keeps stopping looks fine');
  await open('scanner');await says(/KeyError/, 'what it printed');await look('a program that keeps stopping');await go('Start again', true);await press('Enter');await must('Your programs');await says(/scanner\s*Running/, 'after starting it again');
  await open('newsbot');await go('Stop', true);await press('Enter');await must('Your programs');await says(/newsbot\s*Stopped/, 'after stopping it');await press('Escape');await must('Duskbox settings');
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
// The remote as a phone sees it: pairing, every page of it on small and large phones, and what it says when the Wi-Fi drops
async function phoneRemote() {
  const {url: at, code} = await ask(() => api('remote', {action: 'pair'})), text = s => ask(s => document.querySelector(s).textContent, s);
  const until = (f, what, ...args) => wait(() => ask(f, ...args), 'x', 8000).then(() => check(true), () => check(false, what));
  const tap = s => ask(s => {const b = document.querySelector(s), o = {bubbles: true, pointerId: 1};b.dispatchEvent(new PointerEvent('pointerdown', o));b.dispatchEvent(new PointerEvent('pointerup', o));b.click()}, s);
  const resize = (width, height) => send('Emulation.setDeviceMetricsOverride', {width, height, deviceScaleFactor: 1, mobile: true});
  const fits = async on => {
    const got = await ask(() => {
      const seen = e => e.checkVisibility() && e.offsetWidth, name = e => e.getAttribute('aria-label') || e.textContent.trim() || e.id, front = document.querySelector('dialog[open]') || document, list = document.querySelector('#list').getBoundingClientRect();
      const all = [...front.querySelectorAll('button,input')].filter(e => seen(e) && !e.closest('#tick')), waiting = e => e.closest('#list') && (e.getBoundingClientRect().bottom > list.bottom || e.getBoundingClientRect().top < list.top);
      return {small: all.filter(e => e.offsetHeight < 43 || e.offsetWidth < 40).map(name), out: all.filter(e => {const r = e.getBoundingClientRect();return !waiting(e) && !e.closest('dialog') && (r.left < -1 || r.top < -1 || r.right > innerWidth + 1 || r.bottom > innerHeight + 1)}).map(name),
        covered: all.filter(e => {const r = e.getBoundingClientRect(), hit = document.elementFromPoint(r.x + r.width / 2, r.y + r.height * (e.dataset.key == 'up' && e.closest('#pad') ? .1 : e.dataset.key == 'down' && e.closest('#pad') ? .9 : .5));return !waiting(e) && !e.closest('#pad') && !e.closest('dialog') && document.querySelector('#away').hidden && hit && !e.contains(hit)}).map(name),
        cut: all.filter(e => e.localName == 'button' && e.scrollWidth > e.clientWidth + 1).map(name)};
    });
    for (const [k, what] of [['small', 'hard to hit'], ['out', 'off the screen'], ['covered', 'covered'], ['cut', 'cut off']]) check(!got[k].length, `On the phone remote, this is ${what}: ${got[k].join(', ')}`, on);
  };
  await resize(320, 568);
  for (const [lang, back, connect] of [['de-DE', 'Zurück', 'Mit Duskbox verbinden'], ['es-MX', 'Atrás', 'Conéctate a Duskbox']]) {
    const {identifier} = await send('Page.addScriptToEvaluateOnNewDocument', {source: `Object.defineProperty(navigator,'language',{get:()=>'${lang}'})`});
    await send('Page.navigate', {url: `http://127.0.0.1:${new URL(at).port}/`});
    await until(([l, c]) => document.documentElement.lang == l && document.querySelector('#pair h1')?.textContent == c, `The phone remote is not in ${lang}`, [lang.slice(0, 2), connect]);await fits(`pairing in ${lang}`);
    await ask(() => {show(true);names = new Map([['x', {id: 'x', name: 'Jellyfin', bg: '#000'}]]);tv.running = ['x']});check((await text('#keys')).includes(back), `The buttons of the phone remote are not in ${lang}`);
    for (const t of ['pad', 'touch', 'type', 'apps']) {await ask(t => {open(t)}, t);await fits(`${t} in ${lang}`)}
    for (const b of ['#moon', '#more']) {await ask(b => {document.querySelector(b).onclick()}, b);await fits(`${b} in ${lang}`);await ask(() => {document.querySelector('dialog').close()})}
    await send('Page.removeScriptToEvaluateOnNewDocument', {identifier});
  }
  await send('Page.navigate', {url: `http://127.0.0.1:${new URL(at).port}/`});
  await until(() => !!document.querySelector('#pair input')?.checkVisibility(), 'The phone remote does not ask for a code');await ask(() => localStorage.still = '1');await fits('pairing');
  await ask(c => {const i = document.querySelector('#pair input');i.value = c;i.dispatchEvent(new Event('input'))}, code);
  await until(() => document.querySelector('#about').textContent.includes('Clair de Lune'), 'The phone remote does not connect with the code');
  for (const [w, h] of [[320, 568], [360, 640], [390, 844], [430, 932], [568, 320], [667, 375], [844, 390], [768, 1024]]) {
    await resize(w, h);
    for (const tab of ['pad', 'touch', 'type', 'apps']) {await ask(t => {document.querySelector(`nav [data-tab=${t}]`).click();document.activeElement.blur()}, tab);await pause(60);await fits(`${tab}, ${w}x${h}`)}
    for (const id of ['moon', 'more']) {await ask(i => document.getElementById(i).click(), id);await fits(`${id}, ${w}x${h}`);await ask(() => document.querySelector('dialog').close())}
  }
  await resize(390, 844);await ask(() => document.querySelector('nav [data-tab=apps]').click());
  check(!/Get apps|All games/.test(await text('#list')), 'The phone remote offers pages that only open on the TV');
  await ask(() => [...document.querySelectorAll('.app')].find(b => b.textContent == 'AirPlay').click());
  await until(() => document.querySelector('dialog[open] .code')?.textContent == '4827', 'The phone remote does not show the code of AirPlay');await fits('the code of AirPlay');await ask(() => document.querySelector('dialog').close());
  const was = await text('#level');await tap('[data-value=up]');await until(w => document.querySelector('#level').textContent != w, 'The volume on the phone remote does not move', was);await tap('[data-value=down]');await until(w => document.querySelector('#level').textContent == w, 'The volume on the phone remote does not go back', was);
  // Real fingers: what each gesture on the touchpad and a held arrow ask the TV to do
  await send('Emulation.setTouchEmulationEnabled', {enabled: true, maxTouchPoints: 5});await ask(() => {globalThis.asked = [];queue.push = o => {asked.push([o.do, o.value]);return Array.prototype.push.call(queue, o)}});
  const fingers = (type, ...at) => send('Input.dispatchTouchEvent', {type, touchPoints: at.map(([x, y], id) => ({x, y, id}))}), did = async (what, good) => {await pause(150);const got = await ask(() => asked.splice(0));check(good(got), `${what} on the phone remote does something else: ${JSON.stringify(got).slice(0, 200)}`)};
  const sum = (got, kind, i) => got.filter(g => g[0] == kind).reduce((s, g) => s + g[1][i], 0), only = (got, kind) => got.length && got.every(g => g[0] == kind);
  await ask(() => document.querySelector('nav [data-tab=touch]').click());
  await fingers('touchStart', [150, 300]);await fingers('touchEnd');await did('A tap', g => g + '' == 'key,click');
  await fingers('touchStart', [150, 300], [220, 300]);await fingers('touchEnd');await did('A tap with two fingers', g => g + '' == 'key,right-click');
  await fingers('touchStart', [150, 300]);await pause(700);await fingers('touchEnd');await did('Holding a finger still', g => g + '' == 'key,right-click');
  await fingers('touchStart', [150, 300]);for (let i = 1; i < 9; i++) {await fingers('touchMove', [150 + i * 10, 300]);await pause(20)}await fingers('touchEnd');await did('Sliding right', g => only(g, 'move') && sum(g, 'move', 0) > 80 && !sum(g, 'move', 1));
  await fingers('touchStart', [150, 300], [220, 300]);for (let i = 1; i < 9; i++) {await fingers('touchMove', [150, 300 - i * 10], [220, 300 - i * 10]);await pause(20)}await fingers('touchEnd');await did('Sliding two fingers up', g => only(g, 'glide') && sum(g, 'glide', 1) < -200 && !sum(g, 'glide', 0));
  await fingers('touchStart', [150, 300], [220, 300]);for (let i = 1; i < 9; i++) {await fingers('touchMove', [150 - i * 10, 300], [220 - i * 10, 300]);await pause(20)}await fingers('touchEnd');await did('Sliding two fingers left', g => only(g, 'glide') && sum(g, 'glide', 0) > 200 && !sum(g, 'glide', 1));
  await ask(() => document.querySelector('nav [data-tab=pad]').click());const [x, y] = await ask(() => {const r = document.querySelector('#pad').getBoundingClientRect();return [r.x + r.width / 2, r.y + r.height * .9]});
  await fingers('touchStart', [x, y]);await pause(1000);await fingers('touchEnd');await did('Holding an arrow', g => g.length > 2 && g.length < 9 && g.every(k => k + '' == 'key,down'));await did('Letting go of an arrow', g => !g.length);
  await send('Emulation.setTouchEmulationEnabled', {enabled: false});
  cutOff = true;await send('Network.enable');await send('Network.emulateNetworkConditions', {offline: true, latency: 0, downloadThroughput: -1, uploadThroughput: -1});
  await until(() => /Reconnecting/.test(document.querySelector('#about').textContent), 'The phone remote does not say that it lost the TV');
  await until(() => document.querySelector('#away').checkVisibility() && /offline/.test(document.querySelector('#away').textContent), 'The phone remote does not say what to do without Wi-Fi');await fits('without Wi-Fi');
  await send('Network.emulateNetworkConditions', {offline: false, latency: 0, downloadThroughput: -1, uploadThroughput: -1});
  await until(() => !document.querySelector('#away').checkVisibility() && document.querySelector('#about').textContent.includes('Clair de Lune'), 'The phone remote does not come back with the Wi-Fi');
  await send('Network.disable');cutOff = false;await ask(() => localStorage.clear());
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
  await open('Get apps', 'Apps');await go('For the server');await wait(async () => (await now()).text.includes('Home Assistant'), 'The server apps are missing');await look('server apps');
  check(await ask(() => sel.getBoundingClientRect().bottom < innerHeight * .9), 'The last category of the app library is cut off');await open('Home Assistant');await look('a server app');
  check(/192\.168\.1\.20:8123/.test((await now()).text), 'A server app does not show its address');await press('Escape');await must('Apps');
  // Someone quick: coming back from an app and moving on before its list is there, and going into a list that is about to be replaced
  for (const way of ['back', 'into']) {
    await ask(way => {
      const real = window.fetch;window.fetch = async (...a) => {const r = await real(...a);if (String(a[0]).startsWith('/api/store')) await new Promise(r => setTimeout(r, 120));return r};
      window.undo = () => window.fetch = real;const side = n => [...document.querySelectorAll('.lib .list button')].find(b => b.dataset.id == n);
      if (way == 'back') {library('server', 'homeassistant');pick(side('tv'))} else {pick(side('server'));pick(document.querySelector('.lib .results button') || side('server'))}
    }, way);
    await pause(900);const got = await ask(() => {undo();return [sel.isConnected, document.querySelectorAll('.sel').length, document.querySelector('.lib .list .on').dataset.id, sel.dataset.id]});
    check(got[0] && got[1] == 1 && got[2] == (way == 'back' ? 'tv' : 'server') && (way != 'back' || got[3] == 'tv'), `Being quick in the app library loses the selection (${way}): ${got}`);
  }
  // A TV channel's site: added in a moment, with its own tile, and gone again
  await go('TV & streaming');await wait(async () => (await now()).text.includes('Internet Archive'), 'The TV sites are missing');await look('TV and streaming sites');await open('ARTE');await look('a TV site');
  await open('Add', 'ARTE', true);await finished('Added\\.');await look('an added TV site');await goHome();await open('More apps');check(await ask(t => T.find(t), 'ARTE') >= 0, 'The added site has no tile under More apps');
  await open('Get apps', 'Apps');await go('Installed');await wait(async () => (await now()).text.includes('Update all'), 'The installed apps are missing');await open('ARTE');await open('Remove', 'Remove ARTE?', true);await open('Remove', 'ARTE', true);await finished('Removed\\.');await goHome();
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
  await open('Saturday and Sunday');await look('the weekend limit');await go('2 hours');await press('Enter');await must('Robin');check(await has('2 hours'), 'The weekend limit is not shown');
  await open('Bedtime', 'Bedtime from');await look('when bedtime starts');await press('Escape');await must('Robin');
  await open('Bedtime', 'Bedtime from');await press('ArrowDown', 'ArrowDown', 'Enter');await must('Bedtime until');await look('when bedtime ends');await press('Enter');await must('Robin');
  check(/5:30.*7:00/.test((await now()).text), 'Bedtime is not shown');await look('a kids profile with limits');
  await open('Bedtime', 'Bedtime from');await go('No bedtime');await press('Enter');await must('Robin'); // or the rest depends on when this runs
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
  await ask(() => timesUp());await look('the end of the time');await open('More time', 'How much more?');await look('choosing more time');await open('30 min', 'Kids PIN');await press('Escape');await must('How much more?');await press('Escape');await must('That’s all for today');await goHome();
  await ask(() => {me.bed = true;timesUp()});await must('Time for bed');await look('bedtime');await goHome();
  // And out again
  await press('m');await must('Control panel');await open('Profile', 'Who’s watching?');await look('leaving a kids profile');await go('Me');await press('Enter');await must('Kids PIN');
  for (const k of '1234') {await go(k, true);await press('Enter')} // with the keys on the screen
  await wait(async () => has('isn\'t right'), 'A wrong PIN is not refused');await look('a wrong PIN');await press('Escape');await must('Who’s watching?');
  await go('Me');await press('Enter');await pin();await must('Home');await wait(async () => (await tiles()).length > 20, 'The apps do not come back');
  check(await ask(() => wall) == 'Auto', 'The wallpaper of the kid stays');
  // A long time later
  await ask(() => {sleep();used = 0;return rested()});await press('ArrowRight');await must('Who’s watching?');await look('after a longer time');
  await press('Escape');await press('Escape');await must('Who’s watching?');check((await tiles()).length == 0, 'Apps show before someone is chosen');await press('/');await must('Who’s watching?');
  await go('Me');await press('Enter');await pin();await must('Home');await wait(async () => (await tiles()).length > 20, 'The apps do not come back');
  await ask(() => {used = 1;localStorage.used = 1});await load();await must('Who’s watching?');check(await has('PIN needed'), 'After a night off the TV does not ask who is watching');
  await go('Me');await press('Enter');await pin();await must('Home');await wait(async () => (await tiles()).length > 20, 'The apps do not come back');
  await mine();await open('Robin');await open('Remove', 'Remove Robin?', true);await look('removing a profile');await open('Remove', 'Profiles', true);await goHome();
  await press('m');await must('Control panel');await still();check(await ask(() => T.find('Profile')) < 0, 'Profiles stay in the control panel after the last one was removed');await goHome();
}
// Setting up backups with a controller, up to a key that has to be typed over, and then a drive that has backups already
async function settingUp(again, top) {
  const type = async word => {for (const k of word) {await go(k, true);await press('Enter')}}, page = async () => (await now()).text, first = async () => {await go('Backup');await press('Enter')};
  await again({drive: {}, backup: null});await open('Backups');await open('Set up backups', 'Where should the copies go?', true);await wait(async () => /Has backups already/.test(await page()), 'The drives for backups never show');await look('choosing a drive for backups');
  await first();await must('What goes in?');await look('what goes in a backup');check(/movies\s*No/.test(await page()) && /Game saves\s*Yes/.test(await page()), 'What goes in does not start with the usual choices');
  await go('Game saves');await press('Enter');check(/Game saves\s*No/.test(await page()), 'Game saves can\'t be left out');await press('Enter');
  await open('Next', 'Write this key down', true);await look('the key of a backup');const key = await ask(() => document.querySelector('[data-key]').textContent);check(/^([a-z2-9]{5}-){4}[a-z2-9]{5}$/.test(key), `This is a strange key: ${key}`);
  await open('I have it', 'Check your note', true);await look('typing the end of the key');await type(key[28] == 'a' ? 'b' : 'a');await go('Turn on backups');await press('Enter');check(/isn’t the same/.test(await page()), 'A wrong key is accepted');
  await press('Escape');await must('Write this key down');check(await ask(() => document.querySelector('[data-key]').textContent) == key, 'Going back changes the key');
  await open('I have it', 'Check your note', true);await type(key.slice(-5));await go('Turn on backups');await press('Enter');await wait(async () => /Backups are on/.test(await page()), 'Backups can\'t be turned on from the TV');await look('backups that were just turned on');
  await press('Enter');await wait(async () => /They’re off/.test(await page()), 'The backups page does not come back');await open('Set up backups', 'Where should the copies go?', true);await wait(async () => /Has backups already/.test(await page()), 'The drives for backups never show again');
  await open('Photos', 'What goes in?');await open('Next', 'Type your key', true);await look('typing an old key');await type('abc');await go('Turn on backups');await press('Enter');check(/25 letters/.test(await page()), 'Half a key is accepted');
  await press('Escape');await must('What goes in?');await press('Escape');await must('Where should the copies go?');await press('Escape');await must('Backups');await press('Escape');await must(top);
  await wait(() => ask(async () => !(await (await untouched('/api/storage')).json()).backup.running), 'The pretend backup never ends');
}
// What the drives page and the backups page say when something is wrong. Changes the server's answers on their way to the page
async function troubles() {
  const top = 'Drives and people', day = 86400, ago = d => Math.round(Date.now() / 1e3 - d * day), fine = {to: 'Backup', ok: true, message: '', last: ago(.2), since: ago(90), damaged: false, running: false};
  await ask(() => {window.untouched = window.fetch;window.fetch = async (u, o) => {const r = await untouched(u, o);if (u != '/api/storage' || o?.body) return r;const s = await r.json();Object.assign(s.mine[0], window.wrong.drive);s.backup = window.wrong.backup;return new Response(JSON.stringify(s))}});
  const again = async wrong => {await ask(w => {window.wrong = w}, wrong);await press('Escape');await must('File sharing');await open(top)};
  for (const [name, value, words, backup] of [['off', 'Off', /They’re off.*drive of its own.*Set up backups/s, null], ['running', 'Running now', /right now.*keep it on/s, {...fine, running: true, ok: false, message: 'x'}],
    ['failed', 'Needs a look', /didn’t work.*isn't connected.*tries again tonight.*Back up now/s, {...fine, ok: false, message: "The backup drive Backup isn't connected. Nothing was backed up."}], ['damaged', 'Needs a look', /may be damaged.*backup\.sh status/s, {...fine, damaged: true}],
    ['too old', 'Needs a look', /more than 3 days.*connected and turned on/s, {...fine, last: ago(5)}], ['new', 'None finished yet', /first one isn’t finished.*None has worked yet/s, {...fine, last: 0, since: ago(.1)}]]) {
    await again({drive: {}, backup});check((await now()).text.includes(value), `With backups ${name}, the list does not say "${value}"`);
    await open('Backups');await look(`backups: ${name}`);check(words.test((await now()).text), `With backups ${name}, the page does not say what to do`);await press('Escape');await must(top);
  }
  await settingUp(again, top);
  for (const [value, words, drive] of [['Almost full, 100 GB free', /almost full.*snapshots/s, {free: 1e11}], ['Can only be read', /nothing new can be saved.*restart the PC/s, {readonly: true}], ['Reporting errors', /may break soon/, {errors: 3, readonly: true}], ['Not connected', /cable and power/, {open: false, mirror: false}]]) {
    await again({drive, backup: fine});check((await now()).text.includes(value), `The list does not say "${value}"`);
    await open('Films');await look(`a drive: ${value}`);check(words.test((await now()).text), `"${value}" does not say what to do`);await press('Escape');await must(top);
  }
  await ask(() => {window.fetch = window.untouched});await press('Escape');await must('File sharing');await open(top);
}
// Drives, mirrors and people, with the demo's pretend drives. all: also make the changes
async function drives(all) {
  const top = 'Drives and people', type = async word => {for (const k of word) {await go(k, true);await press('Enter')}};
  const cancel = async (title, back) => {await must(title);await still();check((await now()).sel == 'Cancel', `"${title}" should start on Cancel`);await look(title);await press('Escape');await must(back)};
  const says = (word, ms = 8000) => wait(async () => new RegExp(word).test((await now()).text), 'x', ms).catch(() => check(false, `Drives and people never says "${word}"`));
  const reach = async () => {await settings();await open('File sharing');await look('File sharing');await open(top);await look(top)};
  await reach();
  await open('Films');await look('a mirror');await press('Escape');await must(top);check((await now()).id == 'd-Films', 'Back from a drive lands somewhere else');
  await open('Backups');await look('backups');check(/All good/.test((await now()).text) && /They go to: Backup/.test((await now()).text), 'The backups page does not say how it went and where they go');
  if (all) {await go('Back up now', true);await press('Enter');await says('being made right now');await look('a backup that just started');await new Promise(r => setTimeout(r, 5500));await go('Look again', true);await press('Enter');await says('All good');
    await open('Get files back', 'From which day?', true);await look('the days of a backup');await press('Enter');await must('What do you want back?');await look('what a backup has');await open('The Shared folder', 'Get this back?');await cancel('Get this back?', 'What do you want back?');
    await open('The Shared folder', 'Get this back?');await open('Get it back', 'Get files back', true);await says('being copied');await look('files that are coming back');await says('in “Restored', 15000);await press('Enter');await must('Backups')}
  await press('Escape');await must(top);check((await now()).id == 'backup', 'Back from Backups lands somewhere else');
  if (all) await troubles();
  await open('The drive pool');await look('the drive pool');check(/aren’t safe yet/.test((await now()).text), 'The pool page does not say what is not safe yet');await press('Escape');await must(top);
  await open('Get a file back');await press('Escape');await must(top);check((await now()).id == 'recover', 'Back from getting a file back lands somewhere else');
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
  const list = await names();check(list.length == 33 && list[0] == 'Lanterns of Marrow Bay', `All games starts with ${list.length} games and ${list[0]}`);
  await go(12);await look('all games, further down');
  check(await ask(() => {const [game, name, hints] = [T.sel || document.querySelector('.cover.sel'), document.querySelector('.told'), document.querySelector('#hints')].map(e => e.getBoundingClientRect());return game.bottom <= name.top + 8 && name.bottom <= hints.top + 1}), 'The selected game or its name is hidden by what is below it');
  const {sel} = await now();await press('e');await must(sel);await look('the details of a game');await press('Escape');await must('All games');check((await now()).id.includes('/'), 'Back from the details should return to the game');
  await toMenu();await go('Epic Games');await wait(async () => (await names()).length == 6, 'x').catch(() => check(false, 'Choosing Epic Games shows other games'));await look('the games from Epic');
  await press('Enter');await inGrid();const epic = (await now()).sel;await press('Enter');await must(epic);await look('a game being started');check(/This is a demo/.test((await now()).text), 'A press on a game does not start it');await press('Escape');await must('More apps');
  // X and Delete switch a favourite on and off, and the game stays selected
  await open('All games');await inGrid();await go('Copper Sky');const hint = () => ask(() => document.querySelector('#hints').textContent), starred = () => ask(() => document.querySelector('.cover.sel').classList.contains('fav'));
  check(/DelFavourite/.test(await hint()), `The hints do not offer a favourite: ${await hint()}`);
  await press('Delete');await wait(async () => await starred() && (await names())[0] == 'Copper Sky', 'x').catch(() => check(false, 'Delete does not make a game a favourite'));check((await now()).sel == 'Copper Sky', 'A new favourite does not stay selected');await look('a favourite with one press');
  await ask(async () => {
    const own = navigator.getGamepads, pad = {axes: [0, 0], buttons: Array.from({length: 17}, () => ({pressed: false}))}, nap = () => new Promise(r => setTimeout(r, 150));
    navigator.getGamepads = () => [pad];dispatchEvent(new Event('gamepadconnected'));await nap();pad.buttons[2].pressed = true;await nap();pad.buttons[2].pressed = false;await nap();navigator.getGamepads = own;
  });
  check(/XFavourite.*YDetails/.test(await hint()), `The hints for a controller: ${await hint()}`);await wait(async () => !await starred() && (await names())[0] == 'Lanterns of Marrow Bay', 'x').catch(() => check(false, 'X does not take a favourite away'));check((await now()).sel == 'Copper Sky', 'A game that is no longer a favourite does not stay selected');
  await toMenu();check(!/Favourite/.test(await hint()), 'The menu offers a favourite');await press('Delete');await must('All games');await press('Escape');await must('More apps');
  if (!all) return;
  await open('All games');await inGrid();await toMenu();await go('Sort');await press('Enter');await wait(async () => (await names())[0] == 'A Quiet Avalanche', 'x').catch(() => check(false, 'Sorting by name does nothing'));
  await open('Letters', 'Jump to a letter');await look('the letters');await go('S', true);await press('Enter');await must('All games');await inGrid();check((await now()).sel == 'Saltwind', `The letter S goes to ${(await now()).sel}`);await look('all games, at a letter');
  await press('e');await must('Saltwind');await go('Open in Steam');await press('Enter');await wait(async () => /Steam shows this/.test((await now()).text), 'x').catch(() => check(false, 'Open in Steam does nothing'));await goHome();
  await press('/');await must('Search');await press(...'copper');await wait(async () => /Copper Sky Epic Games game/.test((await now()).text), 'x').catch(() => check(false, 'The search does not find Epic games'));await press('Escape');await must('Home');
  await go('Steam');await press('ArrowUp');check((await now()).id != 'steam', 'Steam has no shelf');await go('All games', true);await look('the Steam shelf');await press('Enter');await must('All games');await inGrid();await toMenu();
  await go('Sort');await press('Enter');await wait(async () => (await names())[0] == 'Tiny Harbor', 'x').catch(() => check(false, 'Sorting by play time does nothing'));await look('all games, the most played first');await press('Enter');
  // A favourite stays on top, and something to play tonight
  await go('Copper Sky');await press('e');await must('Copper Sky');await go('Add to favourites');await press('Enter');await wait(async () => /Remove from favourites/.test((await now()).text), 'x').catch(() => check(false, 'A game can not become a favourite'));await look('the details of a favourite');
  await press('Escape');await must('All games');await wait(async () => (await names())[0] == 'Copper Sky', 'x').catch(() => check(false, 'A favourite is not on top'));check((await now()).sel == 'Copper Sky', 'Back from a new favourite should return to it');await look('all games, with a favourite');
  await press('e');await must('Copper Sky');await go('Remove from favourites');await press('Enter');await wait(async () => /Add to favourites/.test((await now()).text), 'x').catch(() => check(false, 'A favourite stays one for good'));await press('Escape');await must('All games');
  await toMenu();await go('Surprise me');await press('Enter');await wait(async () => /Another one/.test((await now()).text), 'x').catch(() => check(false, 'Surprise me shows no game'));await look('a surprise');
  const first = await ask(() => document.querySelector('#view h2').textContent);await go('Another one');await press('Enter');await wait(async () => await ask(() => document.querySelector('#view h2').textContent) != first, 'x').catch(() => check(false, 'Another one shows the same game again'));await press('Escape');await must('All games');await goHome();
  // Nothing installed yet, and a drive that isn't connected
  await ask(() => {T.rename = [/"games": \[.*"away": 0/gs, '"games": [], "busy": false, "away": 2'];gameList = null});await open('More apps');await open('All games');await wait(async () => /No games here yet/.test((await now()).text), 'x').catch(() => check(false, 'The page is not helpful without games'));await look('no games yet');check(await ask(() => /isn’t connected/.test(document.querySelector('.told').textContent)), 'A drive that is not connected is not mentioned');
  await go('RetroArch', true);await press('Enter');await wait(async () => /This is a demo/.test((await now()).text), 'x').catch(() => check(false, 'The empty page does not open RetroArch'));await ask(() => {T.rename = null});await goHome();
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
  await wait(async () => (await count())[2] > 11, 'x').catch(() => {}); // the pictures only start loading once the page has been drawn
  let [games, pics, done] = await count();check(games == 533, `${games} games instead of 533`);check(done > 11 && pics < 90 && covers < 90, `${pics} pictures are loaded at once, and ${covers} were asked for`);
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
// What someone chose on the Comfort page, without walking there. white: a photo that is as light as can be
async function likes(choice, wallpaper = 'Auto', white) {
  await ask((c, w) => {localStorage.comfort = JSON.stringify(c);localStorage.wall = w}, choice, wallpaper);await load();await still();
  if (white) await ask(() => {const c = document.querySelector('#wall'), g = c.getContext('2d', {alpha: false});g.fillStyle = '#fff';g.fillRect(0, 0, c.width, c.height);soften()});
}
// The main pages, quickly
async function tour() {
  const other = title => wait(async () => (await now()).title != title, `nothing opens from "${title}"`, 4000);
  await goHome();await look('the home screen');await go('Jellyfin');await press('ArrowUp');await look('what was being watched');await press('Escape');
  await go('More apps');await look('a tile of the second row');await press('Enter');await must('More apps');await look('More apps');await press('ArrowDown', 'ArrowDown', 'ArrowDown');await look('the end of More apps');await goHome();
  await press('/');await must('Search');await press(...'net');await wait(async () => /Netflix/.test((await now()).text), 'x').catch(() => {});await look('search results');await goHome();
  for (const name of ['Server', 'Restart']) {await press('m');await must('Control panel');await look('the control panel');await go(name, true);await press('Enter');await other('Control panel');await look(`"${name}"`);await goHome()}
  await settings();await look('the settings');const ids = await ask(() => T.buttons().map(b => b.dataset.id));
  for (const id of ids) {
    if (/^(sounds|clock|saver|ads)$/.test(id)) continue; // switches, with no page of their own
    await goTo(id);await press('Enter');await other('Duskbox settings');await look(`the page of "${id}"`);
    await press('Escape');await must('Duskbox settings');check((await now()).id == id, `Back from "${id}" lands somewhere else`);
  }
  await look('the end of the settings');await goHome();
}
const goTo = async id => go(await ask(id => T.buttons().findIndex(b => b.dataset.id == id), id)), soon = (f, what) => wait(f, 'x', 3000).then(() => check(true), () => check(false, what));
// The Comfort page itself, what it changes, and that it belongs to one person
async function comfortPage() {
  const rem = () => ask(() => parseFloat(getComputedStyle(document.documentElement).fontSize)), was = await rem(), strong = () => ask(() => document.body.classList.contains('strong'));
  const times = async n => Math.abs(await rem() / was - n) < .01, everything = async what => {for (let i = 0; i < (await now()).count; i++) {await go(i);await look(what)}};
  await settings();await open('Comfort');await everything('the Comfort page');
  await goTo('textextra');await press('Enter');await still();check(await times(1.3), 'Extra large text is not larger');
  check(await ask(() => document.querySelector('[data-id=textextra]').getAttribute('aria-pressed') + document.querySelector('[data-id=textnormal]').getAttribute('aria-pressed')) == 'truefalse', 'The chosen size is not marked');
  check((await now()).id == 'textextra', 'Choosing a size moves the selection');await everything('the Comfort page with extra large text');
  await send('Emulation.setEmulatedMedia', {features: [{name: 'prefers-reduced-motion', value: 'no-preference'}]});await soon(() => ask(() => !calm), 'Motion does not follow the system');
  await goTo('calmtrue');await press('Enter');check(await ask(() => calm && getComputedStyle(document.querySelector('#home')).transitionProperty == 'none'), 'Always reduced motion changes nothing');
  await goTo('strongtrue');await press('Enter');check(await strong(), 'High contrast does not turn on');
  await goTo('from22');await press('Enter');check(await ask(() => getComputedStyle(document.querySelector('#evening')).visibility == 'visible'), 'Choosing an hour does not show the dimming');
  check(await ask(() => [[20, 19], [20, 20], [20, 23], [20, 5], [20, 6], [0, 23], [0, 3]].map(a => +isEvening(...a)).join('')) == '0111000', 'The evening is at the wrong hours');
  await press('Escape');await must('Duskbox settings');check(/Extra large text · High contrast/.test((await now()).sel), 'The settings do not say what was chosen');
  // Somebody else, here a child, starts with the normal look and chooses for themselves
  await goHome();await ask(async () => {await profile('pin', {pin: '2580'});const {id} = await profile('add', {name: 'Robin'});await profile('edit', {id, kid: true});await profile('edit', {id, app: 'netflix', on: true});await profile('switch', {id});await state()});
  await soon(() => times(1), 'Another profile gets the same text size');check(!await strong(), 'Another profile gets high contrast too');await still();
  await press('m');await must('Control panel');await still();await open('Comfort');await goTo('textlarge');await press('Enter');await press('Escape');await must('Home');
  await load();await soon(() => times(1.15), 'A kids profile forgets its text size');
  await ask(async () => {await profile('switch', {id: 'first', pin: '2580'});await state()});await soon(async () => await times(1.3) && await strong(), 'The first profile lost what it chose');
  await ask(async () => {for (const p of (await api('profiles')).list) if (p.id != 'first') await profile('remove', {id: p.id});await state()});await likes({});
}
// What Chrome tells a screen reader
async function reader() {
  await send('Accessibility.enable');
  const tree = async () => (await send('Accessibility.getFullAXTree')).nodes.filter(n => !n.ignored).map(n => ({role: n.role?.value, name: n.name?.value || '', about: n.description?.value || '', focused: n.properties?.some(p => p.name == 'focused' && p.value.value)}));
  const page = async (what, title, about) => {
    await still();const all = await tree();
    for (const n of all) {
      if (/^(button|dialog|image|img|progressbar|group|application|textbox)$/.test(n.role)) check(n.name.trim(), `A screen reader finds a ${n.role} without a name`, what);
      if (n.role == 'button') check(!/[a-z](Off|On|Not|None|Running|Connected|\d+ |Auto|App)\b/.test(n.name), `A screen reader reads two words as one: "${n.name}"`, what);
    }
    check(all.some(n => n.role == 'button' && n.focused), 'A screen reader has no button in focus', what);
    if (title) {
      const d = all.filter(n => n.role == 'dialog');check(d.length == 1 && d[0].name == title, `A screen reader meets ${d.length} dialogs, "${d.map(n => n.name)}", instead of "${title}"`, what);
      if (about) check(about.test(d[0]?.about), `A screen reader isn't told what "${title}" says, only "${d[0]?.about}"`, what);
    }
    return all;
  };
  const told = async (re, what) => {const says = () => ask(() => document.querySelector('#told').textContent);await wait(async () => re.test(await says()), 'x', 3000).then(() => check(true), async () => check(false, `A screen reader isn't told about ${what}, only "${await says()}"`))};
  const all = await page('the home screen'), place = name => all.findIndex(n => n.role == 'button' && n.name.startsWith(name));
  check(place('Search') >= 0 && place('Search') < place('Jellyfin') && place('Jellyfin') < place('Browser'), 'A screen reader goes through the home screen in another order than the arrow keys');
  await press('+');await told(/^Volume \d+%/, 'the volume');
  await go('YouTube');await press('Enter');await must('YouTube');await page('an app being opened', 'YouTube', /demo/);await press('Escape');await must('Home');
  await press('m');await must('Control panel');await page('the control panel', 'Control panel');await go('Sleep timer');await press('Enter');await told(/minutes|Off/, 'the sleep timer');
  await go('Shut down', true);await press('Enter');await must('Shut down?');await page('shutting down', 'Shut down?', /Open apps will close/);await press('Escape');await must('Home');
  await press('/');await must('Search');await press(...'net');await told(/^\d+ results?$/, 'the search results');await page('the search', 'Search');await press(...'xqz');await told(/Nothing found/, 'a search without results');await goHome();
  await settings();await page('the settings', 'Duskbox settings');
  for (const [id, about] of [['devices', /pairing mode/], ['people', /Everyone gets/], ['phone', /same network/], ['alerts', /Get a message/], ['files', /Sign in as|It’s off/], ['cast', /AirPlay/], ['weather'], ['wall'], ['comfort', /Only Duskbox’s own/], ['update', /new version/]]) {
    await goTo(id);await press('Enter');await wait(async () => (await now()).title != 'Duskbox settings', `"${id}" does not open`);await still();await page(`the page of "${id}"`, (await now()).title, about);await press('Escape');await must('Duskbox settings');
  }
  await goTo('sounds');await press('Enter');await told(/^Off$/, 'a switch');await press('Enter');await told(/^On$/, 'a switch');await goHome();
  await send('Accessibility.disable');
}
async function screensaver() {
  const idle = async () => (await now()).layer == 'idle', was = (await now()).sel;
  await press('m');await must('Control panel');await go('Screen off', true);await press('Enter');await must('Screensaver');
  await press('ArrowRight');check(!await idle(), 'A key does not end the screensaver');check((await now()).sel == 'Screen off', 'The key that ends the screensaver should do nothing else');
  await goHome();await selected('after the screensaver');check((await now()).sel == was, 'After the screensaver, Back should return to where you were');
  // How long until it starts, and what happens then, for each choice
  const waits = await ask(async () => {
    const real = setTimeout, out = [], net = fetch;document.hasFocus = () => true;
    for (const m of [undefined, '2', '30', '0', 'junk']) {
      let run, ms, off = 0;if (m === undefined) localStorage.removeItem('saver');else localStorage.saver = m;
      window.setTimeout = (f, t) => {if (t >= 6e4) {run ??= f;ms ??= t} return real(f, t)};wake();window.setTimeout = real;
      window.fetch = (u, o) => {if (!/screen-off/.test(o?.body)) return net(u, o);off++;return Promise.resolve(new Response('{}'))};run();window.fetch = net;
      out.push([ms / 6e4, idle(), off].join());wake();
    }
    delete document.hasFocus;localStorage.removeItem('saver');wake();return out.join(' ');
  });
  check(waits == '5,true,0 2,true,0 30,true,0 30,true,1 5,true,0', `The screensaver waits are wrong: ${waits}`);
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
  if (process.env.ONLY && !RegExp(process.env.ONLY).test(name)) return;
  const t = Date.now(), before = failed;part = name;
  try {await f()} catch (e) {check(false, `Stopped: ${e.message.split('\n')[0]}`);await load().catch(() => {});await goHome().catch(() => {})}
  console.log(`${failed > before ? '-' : '✓'} ${name}${size && ' ' + size} (${((Date.now() - t) / 1000).toFixed(1)} s)`);
};
let code = 1;
setTimeout(async () => {console.log('\nPROBLEM  It took more than 6 minutes, so something hangs');await stop().catch(() => {});process.exit(1)}, 360000).unref();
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
  // English to begin with, also on a computer that speaks something else
  await send('Emulation.setUserAgentOverride', {userAgent: await ask(() => navigator.userAgent), acceptLanguage: 'en-US'});
  await send('Page.addScriptToEvaluateOnNewDocument', {source: `(${inPage})()`});
  const resize = ([width, height]) => {size = `${width}x${height}`;return send('Emulation.setDeviceMetricsOverride', {width, height, deviceScaleFactor: 1, mobile: false})};

  if (process.env.ONLY) {await load();await ask(() => api('welcome', {}))}
  for (const s of SIZES) {
    await resize(s);await load('?welcome');await run('first start', welcome);
    if (s == SIZES[0]) await run('second start', noWelcome);
    await run('home screen', home);await run('More apps', moreApps);await run('control panel', panel);await run('settings', allSettings);await run('phone alerts and overlay', alertsAndOverlay);await run('Get apps', () => getApps(s == SIZES[1]));await run('profiles', () => people(s == SIZES[0]));
    await run('drives and people', () => drives(s == SIZES[1]));await run('all games', () => games(s == SIZES[1]));
    if (s == SIZES[2]) await run('500 games', manyGames);
  }
  const visits = await freePort(), site = `http://127.0.0.1:${visits}/`;start('python3', ['-B', 'homepage.py', 'demo', visits]);await wait(() => fetch(site).then(r => r.ok), 'The home page did not start');
  await run('home page', () => homePages(site));
  await resize(SIZES[1]);await load();await run('phone remote', phoneRemote);
  await resize(SIZES[1]);await load();await ask(async () => {await api('remote', {action: 'forget'});await api('remote', {action: 'off'})}); // as it was, for what follows
  await likes({text: 'extra'});
  for (const [name, f] of [['home screen', home], ['More apps', moreApps], ['control panel', panel], ['phone alerts and overlay', alertsAndOverlay], ['Get apps', () => getApps(false)], ['profiles', () => people(false)], ['drives and people', () => drives(false)], ['all games', () => games(false)]]) await run('extra large text: ' + name, f);
  for (const s of [SIZES[0], SIZES[2]]) {await resize(s);await likes({text: 'extra'});await run('extra large text: main pages', tour)}
  await resize(SIZES[0]);await likes({text: 'large', strong: true});await run('large text and high contrast: main pages', tour);
  const few = async () => {await look('the home screen');await go('Jellyfin');await press('ArrowUp');await look('what was being watched');await press('Escape');await go('More apps');await look('a tile of the second row');await settings();await look('the settings')};
  await likes({}, 'Lagoon');await run('contrast on Lagoon', measured('the normal look on Lagoon', tour)); // the lightest of them
  for (const w of ['Dusk', 'Aurora', 'Night', 'Desert', 'Forest', 'Plum']) {await likes({}, w);await run(`contrast on ${w}`, measured(`the normal look on ${w}`, few))}
  await likes({strong: true}, 'Lagoon', true);await run('high contrast on a white photo', measured('high contrast on a white photo', tour));
  await likes({strong: true, from: 1, soft: 'lot'}, 'Lagoon', true);await run('high contrast in the evening', measured('high contrast in the evening', few));
  await resize(SIZES[1]);await likes({});await run('Comfort', comfortPage);await run('screen reader', reader);
  for (const s of SIZES) {await resize(s);await load('?welcome');await run('German', german)}
  await resize(SIZES[1]);await load('?welcome', false);await must('Language');await go('English', true);await press('Enter');await goHome();await load('', false); // from here on with every animation, as on the TV
  await run('opening an app', opening);await run('search', search);await run('long names', longNames);await run('moving and hiding', editing);await run('screensaver', screensaver);await run('random presses', random);

  const bad = [];
  for (const [text, where] of problems) {
    const id = known(text), all = [...where], line = `${text}\n    seen in: ${all.slice(0, 4).join('; ')}${all.length > 4 ? `; and ${all.length - 4} more` : ''}`;
    if (id) {used.add(id);console.log(`\nKNOWN BUG  ${KNOWN[id]}\n    ${line}`)} else bad.push(line);
  }
  for (const k in KNOWN) if (!used.has(k)) console.log(`\nLooks fixed, so take it out of KNOWN: ${KNOWN[k]}`);
  for (const b of bad) console.log(`\nPROBLEM  ${b}`);
  for (const [look, l] of Object.entries(lowest)) console.log(`Lowest contrast with ${look}: ${Object.entries(l).map(([k, v]) => `${v.ratio.toFixed(2)} for ${k} text ('${v.text}' on ${v.what})`).join(', ')}`);
  if (untranslated.size) console.log(`\nStill English in German: ${[...untranslated].join(' | ')}`);
  console.log(`\n${checks} checks in ${Math.round((Date.now() - began) / 1000)} s: ${bad.length} new problems, ${used.size} known bugs`);
  code = bad.length ? 1 : 0;
} catch (e) {for (const [text, where] of problems) console.log(`PROBLEM  ${text} (${[...where][0]})`);console.error(`The test could not run: ${e.stack}`)}
await stop();process.exit(code);
