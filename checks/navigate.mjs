// Tries controller/navigate.js in a real, invisible Chrome:  node checks/navigate.mjs [another navigate.js] [part of a test's name]
// The pages are in checks/pages. Nothing is fetched from the internet, and Chrome gets a profile of its own that is deleted afterwards.
import {spawn} from 'node:child_process';
import {createServer} from 'node:http';
import {existsSync, mkdtempSync, readFileSync, rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {basename, join} from 'node:path';
import {inflateSync} from 'node:zlib';

const here = import.meta.dirname, args = process.argv.slice(2);
const script = readFileSync(args.find(a => a.endsWith('.js')) || join(here, '../controller/navigate.js'), 'utf8');
const only = args.find(a => !a.endsWith('.js')) || '';
const CHROME = [process.env.CHROME, '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/usr/bin/google-chrome-stable', '/usr/bin/google-chrome'].find(p => p && existsSync(p));
if (!CHROME) { console.error('Google Chrome is not installed'); process.exit(1); }
const sleep = ms => new Promise(r => setTimeout(r, ms));

// ---------- the pages, Chrome, and a line to it ----------
const asked = [];
const server = createServer((req, res) => {
  const file = join(here, 'pages', basename(new URL(req.url, 'http://x').pathname));
  asked.push(req.url);
  if (!existsSync(file)) return void res.writeHead(404).end();
  res.writeHead(200, {'content-type': file.endsWith('.css') ? 'text/css' : 'text/html; charset=utf-8'}).end(readFileSync(file));
});
await new Promise(r => server.listen(0, r));
const base = `http://127.0.0.1:${server.address().port}/`;
const profile = mkdtempSync(join(tmpdir(), 'duskbox-navigate-'));
const chrome = spawn(CHROME, ['--headless=new', '--remote-debugging-port=0', `--user-data-dir=${profile}`, '--no-first-run', '--no-default-browser-check', '--disable-background-networking',
  '--disable-component-update', '--disable-sync', '--use-mock-keychain', '--password-store=basic', '--mute-audio', '--autoplay-policy=no-user-gesture-required', '--hide-scrollbars',
  '--disable-features=IsolateOrigins,site-per-process', '--disable-site-isolation-trials', ...(process.env.CI ? ['--no-sandbox'] : []), 'about:blank'], {stdio: ['ignore', 'ignore', 'pipe']});
const gone = new Promise(r => chrome.once('exit', r));
async function finish(code) {
  chrome.kill(); // only the one started above
  await Promise.race([gone, sleep(3000).then(() => chrome.kill('SIGKILL'))]);
  try { rmSync(profile, {recursive: true, force: true, maxRetries: 5, retryDelay: 200}); } catch {}
  process.exit(code);
}
setTimeout(() => { console.error('Took more than a minute, so something is stuck'); finish(1); }, 60000);
const address = await new Promise((found, failed) => {
  let log = '';
  chrome.stderr.on('data', d => { const m = (log += d).match(/DevTools listening on (\S+)/); if (m) found(m[1]); });
  chrome.once('exit', () => failed(new Error('Chrome stopped:\n' + log)));
}).catch(e => { console.error(e.message); return finish(1); });

const socket = new WebSocket(address), waiting = new Map(), listeners = new Set();
await new Promise(r => socket.onopen = r);
let count = 0;
socket.onmessage = ({data}) => {
  const m = JSON.parse(data), w = waiting.get(m.id);
  if (!w) return listeners.forEach(f => f(m));
  waiting.delete(m.id); m.error ? w[1](new Error(m.error.message)) : w[0](m.result);
};
const send = (method, params = {}, sessionId) => new Promise((ok, no) => { waiting.set(++count, [ok, no]); socket.send(JSON.stringify({id: count, method, params, sessionId})); });

const {userAgent} = await send('Browser.getVersion');

// ---------- a page ----------
// As in the real extension, the script has a world of its own that the page can't see. Keeping hold of the highlight is only for these tests.
const PREPARE = `window.duskboxTest = true;
  { const attach = Element.prototype.attachShadow; Element.prototype.attachShadow = function (o) { const s = attach.call(this, o); if (this.localName === 'duskbox-ui') window.ui = s; return s; }; }
  window.at = () => { // the id of whatever the highlight is around
    const ring = window.ui?.querySelector('.ring'); if (!ring || getComputedStyle(ring).display === 'none') return null;
    const s = ring.style, px = n => parseFloat(s[n]), x = px('left') + px('width') / 2, y = px('top') + px('height') / 2, all = [];
    (function look(root) { for (const el of root.querySelectorAll('*')) { if (el.id) all.push(el); if (el.shadowRoot) look(el.shadowRoot); } })(document);
    const hit = all.map(el => [el, el.getBoundingClientRect()]).filter(([, r]) => r.width && Math.abs(r.left + r.width / 2 - x) < 9 && Math.abs(r.top + r.height / 2 - y) < 9 && Math.abs(r.width - px('width')) < 50);
    return hit.length ? hit.at(-1)[0].id : 'nothing';
  };`;
class Page {
  async open(name, {width = 1280, height = 720, language = 'en-US'} = {}) {
    this.target = (await send('Target.createTarget', {url: 'about:blank'})).targetId;
    this.session = (await send('Target.attachToTarget', {targetId: this.target, flatten: true})).sessionId;
    this.worlds = new Map(); this.errors = [];
    listeners.add(this.listen = m => {
      if (m.sessionId !== this.session) return;
      const p = m.params;
      if (m.method === 'Runtime.executionContextCreated') this.worlds.set(p.context.id, {...p.context.auxData, name: p.context.name});
      if (m.method === 'Runtime.executionContextDestroyed') this.worlds.delete(p.executionContextId);
      if (m.method === 'Runtime.executionContextsCleared') this.worlds.clear();
      if (m.method === 'Runtime.exceptionThrown') this.errors.push(p.exceptionDetails.exception?.description || p.exceptionDetails.text);
    });
    await this.send('Page.enable'); await this.send('Runtime.enable');
    await this.send('Emulation.setDeviceMetricsOverride', {width, height, deviceScaleFactor: 1, mobile: false});
    await this.send('Emulation.setUserAgentOverride', {userAgent, acceptLanguage: language});
    await this.send('Emulation.setFocusEmulationEnabled', {enabled: true});
    await this.send('Page.addScriptToEvaluateOnNewDocument', {source: PREPARE + script, worldName: 'duskbox'});
    this.frame = (await this.send('Page.navigate', {url: base + name})).frameId;
    await this.until(() => this.page('document.readyState === "complete"'), 'the page to load', 8000);
    await sleep(80);
  }
  send(method, params) { return send(method, params, this.session); }
  async run(expression, world, frame) {
    for (const [contextId, w] of this.worlds) if (w.frameId === frame && (w.name === 'duskbox') === world) {
      const r = await this.send('Runtime.evaluate', {expression, contextId, returnByValue: true, awaitPromise: true});
      if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
      return r.result.value;
    }
  }
  page(expression) { return this.run(expression, false, this.frame); }
  ours(expression) { return this.run(expression, true, this.frame); }
  // What is highlighted, in the page or in one of its frames
  async at() {
    const found = [];
    for (const f of new Set([...this.worlds.values()].map(w => w.frameId))) { const id = await this.run('window.at?.()', true, f).catch(() => null); if (id) found.push(id); }
    return found.join('+') || null;
  }
  async key(name, times = 1) {
    const code = {Left: 37, Up: 38, Right: 39, Down: 40, Enter: 13, Escape: 27, ContextMenu: 93, PageUp: 33, PageDown: 34}[name], key = code > 36 && code < 41 ? 'Arrow' + name : name;
    while (times--) {
      const k = {key, code: key, windowsVirtualKeyCode: code, ...(name === 'Enter' && {text: '\r'})};
      await this.send('Input.dispatchKeyEvent', {type: name === 'Enter' ? 'keyDown' : 'rawKeyDown', ...k});
      await this.send('Input.dispatchKeyEvent', {type: 'keyUp', ...k});
      await sleep(60);
    }
  }
  async until(test, what, ms = 2500) {
    for (const end = Date.now() + ms; ;) {
      if (await Promise.resolve(test()).catch(() => false)) return;
      if (Date.now() > end) throw new Error('gave up waiting for ' + what);
      await sleep(40);
    }
  }
  async on(id, ms = 2500) { // the highlight gets there and stays there
    let now;
    const good = async () => (now = await this.at()) === id;
    await this.until(async () => await good() && (await sleep(200), await good()), id, ms).catch(() => { throw new Error(`the highlight is on ${now}, not on ${id}`); });
  }
  async press(name, id) { await this.key(name); await this.on(id); }
  // Goes to a key of the keyboard on screen and presses it
  async pick(name) {
    await this.ours(`(() => { const all = [...ui.querySelectorAll('.k')], n = all.findIndex(k => k.textContent === '${name}'); window.want = n; })()`);
    for (let i = 0; i < 40; i++) {
      const [now, want] = await this.ours('[[...ui.querySelectorAll(".k")].findIndex(k => k.classList.contains("on")), want]'); if (now === want) return this.key('Enter');
      const at = n => n < 40 ? [Math.floor(n / 10), n % 10] : [4 + Math.floor((n - 40) / 5), (n - 40) % 5 * 2], [r, c] = at(now), [R, C] = at(want); await this.key(r < R ? 'Down' : r > R ? 'Up' : c < C ? 'Right' : 'Left');
    }
    throw new Error('can not get to the key ' + name);
  }
  // Colour of one dot on the screen, which shows what is really on top
  async dot(x, y) {
    const png = Buffer.from((await this.send('Page.captureScreenshot', {format: 'png', clip: {x, y, width: 1, height: 1, scale: 1}})).data, 'base64'), parts = [];
    for (let i = 8; i < png.length; i += 12 + png.readUInt32BE(i)) if (png.toString('latin1', i + 4, i + 8) === 'IDAT') parts.push(png.subarray(i + 8, i + 8 + png.readUInt32BE(i)));
    return [...inflateSync(Buffer.concat(parts)).subarray(1, 4)];
  }
  async close() { listeners.delete(this.listen); await send('Target.closeTarget', {targetId: this.target}).catch(() => {}); }
}
const same = (a, b, what) => { if (JSON.stringify(a) !== JSON.stringify(b)) throw new Error(`${what}: ${JSON.stringify(a)}, expected ${JSON.stringify(b)}`); };
const ok = (yes, what) => { if (!yes) throw new Error(what); };

// ---------- tests ----------
const tests = {
  'a redraw keeps the highlight where it was': ['rerender.html', async p => {
    await p.press('Down', 'home0'); await p.key('Right', 2); await p.on('home2');
    await p.page('draw("home")'); await p.on('home2'); await p.press('Right', 'home3');
  }],
  'a redraw between two presses loses nothing': ['rerender.html', async p => {
    await p.press('Down', 'home0'); await p.press('Right', 'home1');
    await p.page('draw("home")'); await p.key('Right'); await p.on('home2');
  }],
  'when the highlighted thing is removed, its neighbour is next': ['rerender.html', async p => {
    await p.press('Down', 'home0'); await p.key('Right', 3); await p.on('home3'); await p.page('home3.remove()'); await sleep(900);
    ok(/home[24]/.test(await p.at()), `the highlight is on ${await p.at()}`);
  }],
  'a new page without loading gets a highlight, and Back returns to the same card': ['rerender.html', async p => {
    await p.press('Down', 'home0'); await p.key('Right', 2); await p.on('home2');
    await p.key('Enter'); await p.on('title0', 3500); await p.key('Escape'); await p.on('home2', 3500);
  }],
  'a labelled pop-up takes the highlight, keeps it, and gives it back': ['modal.html', async p => {
    await p.press('Down', 'labelled'); await p.key('Enter'); await p.on('a1');
    for (const k of ['Down', 'Up', 'Left']) await p.press(k, 'a1');
    await p.press('Right', 'a2'); await p.key('Enter'); await p.on('labelled');
  }],
  'so does one that is not labelled': ['modal.html', async p => {
    await p.press('Down', 'labelled'); await p.press('Right', 'plain'); await p.key('Enter'); await p.on('p1');
    for (const k of ['Down', 'Down', 'Up', 'Left']) await p.press(k, 'p1');
    same(await p.page('scrollY'), 0, 'the page behind scrolled');
    await p.press('Right', 'p2'); await p.key('Enter'); await p.on('plain');
  }],
  'the highlight is drawn above a native pop-up': ['modal.html', async p => {
    await p.press('Down', 'labelled'); await p.key('Right', 2); await p.on('native'); await p.key('Enter'); await p.on('n1'); await sleep(250);
    const [x, y] = await p.page('(r => [r.left - 6, r.top + r.height / 2])(n1.getBoundingClientRect())'), dot = await p.dot(Math.round(x), Math.round(y));
    ok(dot.every(c => c > 240), `the dot beside the button is ${dot}, not white`);
    await p.press('Right', 'n2'); await p.key('Enter'); await p.on('native');
  }],
  'a banner does not lock the rest of the page': ['modal.html', async p => {
    await p.press('Down', 'labelled'); await p.key('Right', 3); await p.on('cookies'); await p.key('Enter'); await sleep(300);
    await p.press('Left', 'native'); await p.press('Down', 'c1');
  }],
  'a scrolling row loads more at its end': ['rows.html', async p => {
    await p.press('Down', 'l0'); for (let i = 1; i < 11; i++) await p.press('Right', 'l' + i);
    const r = await p.page('(r => [r.left, r.right])(l10.getBoundingClientRect())'); ok(r[0] >= 0 && r[1] <= 1280, `the card is at ${r}`);
    await p.key('Left', 10); await p.on('l0');
  }],
  'a row that moves with arrow buttons turns its own pages': ['rows.html', async p => {
    await p.press('Down', 'l0'); await p.press('Down', 't0');
    for (let i = 1; i < 12; i++) await p.press('Right', 't' + i);
    same(await p.page('paged.scrollLeft'), 0, 'the row was scrolled out of place');
    for (let i = 10; i > 3; i--) await p.press('Left', 't' + i);
  }],
  'Y shows controls that CSS hides until a pointer comes, B hides them': ['hover.html', async p => {
    await p.press('Down', 'one'); await p.key('ContextMenu'); await p.on('add'); ok(await p.page('add.checkVisibility()'), 'the button is hidden');
    await p.key('Escape'); await p.on('one'); ok(!await p.page('add.checkVisibility()'), 'the button is still there');
  }],
  'Y shows controls that a script adds for a pointer, moving on removes them': ['hover.html', async p => {
    await p.press('Down', 'one'); await p.press('Right', 'two'); await p.key('ContextMenu'); await p.on('late'); await p.press('Right', 'three');
    ok(!await p.page('!!document.getElementById("late")'), 'the button is still there');
  }],
  'a see-through control becomes visible while highlighted': ['hover.html', async p => {
    await p.press('Down', 'one'); await p.key('Right', 2); await p.on('three'); await p.press('Down', 'faint'); await sleep(400);
    same(await p.page('getComputedStyle(faint).opacity'), '1', 'opacity'); await p.press('Up', 'three'); await sleep(100); same(await p.page('getComputedStyle(faint).opacity'), '0', 'opacity afterwards');
  }],
  'open shadow roots, on custom and ordinary elements': ['shadow.html', async p => { await p.press('Down', 'plain'); await p.press('Right', 'inner'); await p.press('Right', 'div'); await p.press('Left', 'inner'); }],
  'into, through and out of frames': ['frames.html', async p => {
    await p.press('Down', 'top'); await p.press('Down', 'f1'); await p.press('Right', 'f2'); await p.press('Down', 'mid');
    await p.press('Down', 'other'); await p.press('Down', 'end'); // a frame of another site is passed by...
    await p.press('Up', 'other'); await p.key('Enter'); await p.on('f1'); await p.press('Up', 'mid'); // ...until A opens it
    await p.press('Up', 'f1'); await p.press('Up', 'top');
  }],
  'A plays and pauses, left and right skip': ['player.html', async p => {
    await p.until(() => p.page('film.readyState > 2'), 'the film'); await sleep(1100);
    await p.key('Enter'); await p.until(() => p.page('!film.paused'), 'it to play'); await p.key('Enter'); await p.until(() => p.page('film.paused'), 'it to pause');
    const t = await p.page('film.currentTime'); await p.key('Right'); await sleep(600); same(Math.round(await p.page('film.currentTime') - t), 10, 'skipped');
    await p.key('Left', 2); await sleep(600); same(Math.round(await p.page('film.currentTime') - t), -10, 'skipped back');
  }],
  "a site's own skipping is left alone": ['player.html?keys=seek', async p => {
    await p.until(() => p.page('film.readyState > 2'), 'the film'); await p.key('Right'); await sleep(600);
    same([await p.page('film.currentTime'), await p.page('keys')], [130, 1], 'position and keys');
  }],
  'a site that refuses to skip, or shows an ad, is obeyed': ['player.html?keys=refuse', async p => {
    await p.until(() => p.page('film.readyState > 2'), 'the film'); await p.key('Right'); await sleep(600); same(await p.page('film.currentTime'), 100, 'position');
    await p.send('Page.navigate', {url: base + 'player.html?ad'}); await sleep(300);
    await p.until(() => p.page('film.readyState > 2'), 'the film'); await p.key('Right'); await sleep(600); same(await p.page('film.currentTime'), 100, 'position in an ad');
  }],
  "the player's buttons come back after they hid, and stay while in use": ['player.html', async p => {
    await p.until(() => p.page('film.readyState > 2'), 'the film'); await p.key('Enter'); await p.key('Enter'); await sleep(1300);
    ok(await p.page('stage.className === "idle"'), 'the buttons should be hidden by now');
    await p.press('Down', 'play'); await sleep(1500); same(await p.at(), 'play', 'highlight later'); ok(await p.page('play.checkVisibility()'), 'the button hid while highlighted');
    await p.press('Right', 'full'); await p.key('Escape'); await sleep(200); same(await p.at(), null, 'highlight after B');
    await p.key('Enter'); await p.until(() => p.page('!film.paused'), 'it to play');
  }],
  'text without buttons scrolls, all the way to the next button': ['scroll.html', async p => {
    await p.press('Down', 'first'); await p.key('Down'); await sleep(500); const y = await p.page('pane.scrollTop'); ok(y > 200, `scrolled ${y}`);
    for (let i = 0; i < 40 && await p.at() !== 'last'; i++) { await p.key('Down'); await sleep(350); }
    await p.on('last'); for (let i = 0; i < 40 && await p.at() !== 'first'; i++) { await p.key('Up'); await sleep(350); }
    await p.on('first');
  }],
  'a page with 30,000 links stays quick': ['big.html', async p => {
    await p.press('Down', 'r0c0'); await p.key('Down', 3); await p.on('r3c0');
    const ms = await p.ours(`(() => { const t = performance.now(); for (let i = 0; i < 10; i++) dispatchEvent(new KeyboardEvent('keydown', {key: i % 2 ? 'ArrowLeft' : 'ArrowRight', cancelable: true})); return (performance.now() - t) / 10; })()`);
    console.log(`       ${ms.toFixed(1)} ms for each press`); ok(ms < (process.env.CI ? 600 : 150), `${ms} ms for each press`);
  }],
  'sign-in fields are left alone, except through the keyboard on screen': ['signin.html', async p => {
    await p.press('Down', 'user'); await p.key('Down'); await p.on('pass'); await p.key('Up'); await p.on('user');
    same([await p.page('user.value'), await p.page('pass.value'), await p.page('changes')], ['abc', '', 0], 'fields'); same(await p.page('user.style.length + user.attributes.length'), 2, 'attributes');
    await p.page('user.setSelectionRange(3, 3)'); await p.key('Left'); same(await p.page('document.activeElement.id + user.selectionStart'), 'user2', 'cursor');
    await p.key('ContextMenu'); await p.key('Enter'); await p.key('Escape'); same(await p.page('user.value.length'), 4, 'typed');
  }],
  'the keyboard on screen: cursor, showing a password, next field': ['signin.html', async p => {
    const text = () => p.ours('ui.querySelector(".text").textContent'), pick = name => p.pick(name);
    await p.press('Down', 'user'); await p.page('user.setSelectionRange(0, 0)'); await p.key('ContextMenu'); same(await text(), 'abc▏', 'text');
    await pick('d'); same(await p.page('user.value'), 'abcd', 'typed at the end'); await pick('◀'); await pick('◀'); same(await text(), 'ab▏cd', 'cursor'); await pick('@'); await pick('.com');
    same([await p.page('user.value'), await text()], ['ab@.comcd', 'ab@.com▏cd'], 'typed in the middle');
    await pick('Next'); await pick('q'); same(await text(), '•▏', 'hidden'); await pick('Show'); same([await text(), await p.page('pass.type + pass.value')], ['q▏', 'passwordq'], 'shown');
    await pick('Next'); await p.on('go'); same(await p.page('user.value'), 'ab@.comcd', 'the first field');
  }],
  'holding A too long on Done does not send the form, and the keyboard is large at 4K': ['signin.html', async p => {
    await p.page('window.sent = 0; document.forms[0].addEventListener("submit", () => window.sent++)');
    await p.press('Down', 'user'); await p.key('ContextMenu'); await p.key('Up', 2); await p.key('Left');
    const at = () => p.ours('ui.querySelector(".on")?.textContent'); for (let i = 0; i < 9 && await at() !== 'Done'; i++) await p.key('Left');
    same(await at(), 'Done', 'key'); const r = await p.ours('ui.querySelector(".board").getBoundingClientRect().width'); ok(r > 1500, `the keyboard is ${r} wide`);
    for (const autoRepeat of [false, true, true, true]) await p.send('Input.dispatchKeyEvent', {type: 'keyDown', key: 'Enter', code: 'Enter', windowsVirtualKeyCode: 13, text: '\r', autoRepeat});
    await sleep(100); same([await p.page('window.sent'), await p.page('user.value')], [0, 'abc'], 'sent');
  }, {width: 3840, height: 2160}],
  'the keyboard fits in a small frame': ['signin.html', async p => {
    await p.press('Down', 'user'); await p.key('ContextMenu'); const r = await p.ours('(r => [r.top, r.bottom, r.left, r.right])(ui.querySelector(".board").getBoundingClientRect())');
    ok(r[0] >= 0 && r[1] <= 300 && r[2] >= 0 && r[3] <= 420, `the keyboard is at ${r}`);
  }, {width: 420, height: 300}],
  'a German browser gets German keys, and every word fits on its key': ['signin.html', async p => {
    const words = () => p.ours('[...ui.querySelectorAll(".k.w")].map(k => k.textContent)');
    const fits = async () => { for (const [width, height] of [[1280, 720], [420, 300], [400, 800], [3840, 2160]]) {
      await p.send('Emulation.setDeviceMetricsOverride', {width, height, deviceScaleFactor: 1, mobile: false}); await sleep(350);
      same(await p.ours(`(() => { const b = ui.querySelector('.board').getBoundingClientRect(), range = document.createRange(), out = (a, r) => a.left < r.left - 1 || a.right > r.right + 1;
        return [...ui.querySelectorAll('.k')].filter(k => { const r = k.getBoundingClientRect(); range.selectNodeContents(k); return out(range.getBoundingClientRect(), r) && k.textContent || out(r, b); }).map(k => k.textContent); })()`), [], `too wide at ${width}x${height}`);
      ok(await p.ours('(r => r.left >= 0 && r.right <= innerWidth)(ui.querySelector(".board").getBoundingClientRect())'), `the keyboard falls off at ${width}x${height}`);
    } };
    await p.press('Down', 'user'); await sleep(200); same(await p.ours('ui.querySelector(".tip span").textContent'), 'Tastatur', 'hint');
    await p.key('ContextMenu'); same(await words(), ['◀', '▶', '.com', 'Leeren', 'Weiter', 'ABC', 'Zeichen', 'Leertaste', 'Löschen', 'Fertig'], 'keys'); await fits();
    await p.pick('Zeichen'); ok((await words()).includes('Buchstaben'), 'no way back to the letters'); await fits();
    await p.pick('Weiter'); ok((await words()).includes('Zeigen'), 'no "Zeigen" for a password'); await p.pick('Zeigen'); ok((await words()).includes('Verbergen'), 'no "Verbergen"'); await fits();
  }, {language: 'de-DE'}],
  'code boxes that jump ahead by themselves, and email fields': ['code.html', async p => {
    await p.press('Down', 'mail'); await p.key('ContextMenu'); await p.key('Enter'); await p.key('Right'); await p.key('Enter'); await p.key('PageUp'); await p.key('Enter');
    same([await p.page('mail.value'), await p.ours('ui.querySelector(".text").textContent')], ['qww', 'qw▏w'], 'email');
    await p.key('Escape'); await p.press('Down', 'd0'); await p.key('ContextMenu'); await p.key('Enter', 3);
    same(await p.page('d0.value + d1.value + d2.value'), 'qqq', 'code');
  }],
  'rows under a bar that stays put are not passed over': ['sticky.html', async p => {
    await p.press('Down', 's0');
    for (const k of ['Down', 'Up']) for (let i = k === 'Down' ? 1 : 4; i >= 0 && i < 6; i += k === 'Down' ? 1 : -1) {
      await p.press(k, 's' + i); await sleep(350);
      const r = await p.page(`(r => [r.top, r.bottom])(s${i}.getBoundingClientRect())`); ok(r[0] >= 168 && r[1] <= 602, `row ${i} is at ${r}`);
    }
    await p.press('Up', 'menu');
  }],
  '"Skip intro" is highlighted by itself, and A presses it': ['player.html?skip', async p => {
    await p.until(() => p.page('film.readyState > 2'), 'the film'); await p.page('film.play()'); await p.on('skip'); await p.key('Enter');
    same([await p.page('window.chose'), await p.page('film.paused')], ['skip', false], 'pressed'); await sleep(900); same(await p.at(), null, 'highlight afterwards');
    await p.key('Enter'); await p.until(() => p.page('film.paused'), 'A to pause again');
  }],
  'a question over a film can be answered straight away': ['player.html?still', async p => {
    await p.until(() => p.page('film.readyState > 2'), 'the film'); await p.on('yes'); await p.press('Right', 'no'); await p.press('Left', 'yes'); await p.key('Enter');
    same(await p.page('window.chose'), 'yes', 'pressed'); await sleep(900); same(await p.at(), null, 'highlight afterwards');
  }],
  'the highlight is thick and whole at 4K, even at the edge of the screen': ['edge.html', async p => {
    await p.press('Down', 'full'); await sleep(300);
    const white = async (x, y, dx, dy) => { let n = 0; for (let i = 0; i < 24; i++) if ((await p.dot(x + i * dx, y + i * dy)).every(c => c > 240)) n++; return n; };
    const sides = [await white(0, 400, 1, 0), await white(3839, 400, -1, 0), await white(1900, 0, 0, 1)]; ok(sides.every(n => n >= 8), `white dots on the left, right and top: ${sides}`);
  }, {width: 3840, height: 2160}],
};
let bad = 0;
const again = new Set(), second = []; // slow machines miss a moment now and then, so a real failure has to fail twice
const todo = Object.entries(tests).filter(([name]) => name.includes(only)), ran = todo.length;
async function work(todo) {
  for (let next; next = todo.shift();) {
    const [name, [page, test, size]] = next, p = new Page();
    try {
      await p.open(page, size); await test(p);
      if (p.errors.length) throw new Error('error on the page: ' + p.errors[0]);
      console.log('  ok   ' + name);
    } catch (e) {
      if (again.has(name)) { bad++; console.log(`FAILED ${name}\n       ${e.message}`); }
      else { again.add(name); second.push(next); console.log(`  slow? ${name}: ${e.message}. It gets one more try, by itself`); }
    }
    await p.close();
  }
}
const timed = todo.filter(([name]) => name.includes('quick')), rest = todo.filter(t => !timed.includes(t));
await Promise.all([1, 2, 3, 4].map(() => work(rest))); // four at a time
await work(timed); // speed is measured with nothing else going on
await work(second);
const odd = asked.filter(u => !/^\/([a-z]+\.(html|css)(\?.*)?|favicon\.ico)$/.test(u));
if (odd.length) { bad++; console.log('FAILED something else was requested: ' + odd); }
console.log(`${ran - Math.min(bad, ran)} of ${ran} passed`);
await finish(bad ? 1 : 0);
