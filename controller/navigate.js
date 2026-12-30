// TV-style navigation for ordinary websites. Duskbox turns the controller into these keys:
//   D-pad / left stick = arrows, A = Enter, B = Escape, X = Space, Y = ContextMenu (on-screen keyboard)
(() => {
  if (window.duskbox) return;
  window.duskbox = true;

  // Duskbox apps run full screen. In a normal browser window this script stays out of the way.
  const active = () => window.duskboxTest || matchMedia('(display-mode: fullscreen)').matches;
  const DIRS = {ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1]};
  const CLICKABLE = 'a[href],button,input:not([type=hidden]),select,textarea,summary,iframe,[contenteditable=""],[contenteditable=true],' +
    '[role=button],[role=link],[role=menuitem],[role=menuitemradio],[role=tab],[role=option],[role=checkbox],[role=radio],[role=switch],[role=slider],[tabindex]:not([tabindex="-1"])';
  const DIALOG = 'dialog[open],[aria-modal=true],[role=dialog],[role=alertdialog]';
  let cur = null, controlsUntil = 0;

  // ---------- finding things ----------
  const shadow = el => el.shadowRoot || (globalThis.chrome?.dom?.openOrClosedShadowRoot && el instanceof HTMLElement ? chrome.dom.openOrClosedShadowRoot(el) : null);
  function* deep(root, selector) {
    yield* root.querySelectorAll(selector);
    for (const el of root.querySelectorAll('*')) if (el.localName.includes('-')) { const s = shadow(el); if (s) yield* deep(s, selector); }
  }
  const parent = el => el.parentElement || el.getRootNode().host || null;
  const inside = (el, box) => { for (; el; el = parent(el)) if (el === box) return true; return false; };
  const isText = el => el && (el.isContentEditable || el.localName === 'textarea' ||
    (el.localName === 'input' && !/^(button|submit|reset|checkbox|radio|range|image|file|color)$/.test(el.type)));

  function visible(el) {
    const r = el.getBoundingClientRect();
    if (r.width < 8 || r.height < 8 || el.disabled || el.closest('[aria-hidden=true],[inert]')) return null;
    return el.checkVisibility({opacityProperty: false, visibilityProperty: true}) ? r : null;
  }
  // Off to the side counts only if something can actually scroll it into view
  function reachable(el, r) {
    if (r.right > 4 && r.left < innerWidth - 4) return true;
    for (let p = parent(el); p; p = parent(p))
      if (p.scrollWidth > p.clientWidth + 8 && /auto|scroll/.test(getComputedStyle(p).overflowX)) return true;
    return false;
  }
  function covered(el, r) {
    const x = (Math.max(r.left, 0) + Math.min(r.right, innerWidth)) / 2, y = (Math.max(r.top, 0) + Math.min(r.bottom, innerHeight)) / 2;
    if (x < 0 || y < 0 || x >= innerWidth || y >= innerHeight) return false; // off screen: can't tell yet
    let top = document.elementFromPoint(x, y);
    while (top && shadow(top)) { const t = shadow(top).elementFromPoint(x, y); if (!t || t === top) break; top = t; }
    return top && !inside(top, el) && !inside(el, top);
  }
  function dialog() {
    let best = null;
    for (const d of deep(document, DIALOG)) { const r = visible(d); if (r && r.width * r.height > 20000 && r.bottom > 0 && r.top < innerHeight && !covered(d, r)) best = d; }
    return best;
  }
  function candidates() {
    const scope = dialog(), out = [];
    for (const el of deep(document, CLICKABLE)) {
      if (scope && !inside(el, scope)) continue;
      const r = visible(el);
      if (!r || !reachable(el, r) || (r.width > innerWidth * .95 && r.height > innerHeight * .8 && el.localName !== 'iframe')) continue;
      out.push({el, r});
    }
    // A button inside a link (or a focusable wrapper around one) would need two presses to pass
    const set = new Set(out.map(c => c.el));
    return out.filter(({el}) => { for (let p = parent(el); p; p = parent(p)) if (set.has(p) && p.matches('a[href],button,[role=button],[role=link]')) return false; return true; });
  }

  // ---------- moving ----------
  function nearest([dx, dy], from, list) {
    const scored = [];
    for (const c of list) {
      if (c.el === cur) continue;
      const r = c.r;
      const ahead = dx ? (dx > 0 ? r.left - from.left : from.right - r.right) : (dy > 0 ? r.top - from.top : from.bottom - r.bottom);
      const gap = Math.max(0, dx ? (dx > 0 ? r.left - from.right : from.left - r.right) : (dy > 0 ? r.top - from.bottom : from.top - r.bottom));
      const size = dx ? Math.min(from.width, r.width) : Math.min(from.height, r.height);
      if (ahead < Math.max(4, size * .5) || gap > (dx ? innerWidth : innerHeight) * 1.2) continue;
      const side = dx ? Math.max(0, r.top - from.bottom, from.top - r.bottom) : Math.max(0, r.left - from.right, from.left - r.right);
      if (dx && side > from.height * .5) continue; // left and right stay in the row
      const off = dx ? Math.abs(r.top + r.height / 2 - from.top - from.height / 2) : Math.abs(r.left - from.left);
      scored.push([gap + side * 2 + off * .25, c]);
    }
    scored.sort((a, b) => a[0] - b[0]);
    return scored.map(s => s[1]).slice(0, 12).find(c => !covered(c.el, c.r));
  }
  function select(el) {
    cur = el;
    el.focus({preventScroll: true});
    if (!el.matches(':focus-within')) document.activeElement?.blur?.(); // not focusable: the highlight alone marks it
    if (typeof window.duskboxTest === 'function') window.duskboxTest(el);
    const r = el.getBoundingClientRect();
    if (r.top < innerHeight * .12 || r.bottom > innerHeight * .88 || r.left < 20 || r.right > innerWidth - 20)
      el.scrollIntoView({block: r.height > innerHeight * .7 ? 'nearest' : 'center', inline: 'nearest', behavior: 'smooth'});
    ring();
  }
  function scroller() {
    for (let p = cur; p; p = parent(p)) if (p.scrollHeight > p.clientHeight + 40 && /auto|scroll/.test(getComputedStyle(p).overflowY)) return p;
    return document.scrollingElement;
  }
  function move(dir) {
    const list = candidates();
    if (!list.length) return void scroller()?.scrollBy({top: dir[1] * innerHeight * .7, behavior: 'smooth'});
    if (!cur?.isConnected || !visible(cur)) {
      // Start at the main content rather than the menu, if there is any on screen
      const on = list.filter(c => c.r.top >= 0 && c.r.bottom <= innerHeight && !covered(c.el, c.r));
      const main = on.filter(c => !c.el.closest('header,nav,[role=navigation],[role=banner],footer'));
      const first = (main.length ? main : on.length ? on : list)[0];
      return select(first.el);
    }
    const from = cur.getBoundingClientRect(), to = nearest(dir, from, list);
    if (to) return select(to.el);
    if (dir[1]) {
      const s = scroller(), before = s?.scrollTop;
      s?.scrollBy({top: dir[1] * innerHeight * .6, behavior: 'smooth'});
      if (s && window !== top) setTimeout(() => { if (s.scrollTop === before) leave(dir); }, 250);
    } else leave(dir);
  }
  // Leaving an embedded frame, such as a player or sign-in form, hands over to the page around it
  const leave = dir => { if (window !== top) { cur = null; ring(); parentWindow().postMessage({duskboxLeave: dir}, '*'); } };
  const parentWindow = () => window.parent;
  addEventListener('message', e => {
    const dir = e.data?.duskboxLeave;
    if (!Array.isArray(dir) || !active()) return;
    for (const f of deep(document, 'iframe')) if (f.contentWindow === e.source) { cur = f; f.blur(); window.focus(); const [x, y] = dir; move([Math.sign(x) || 0, Math.sign(y) || 0]); }
  });

  // ---------- video ----------
  function player() {
    for (const v of deep(document, 'video')) {
      const r = v.getBoundingClientRect();
      if (r.width * r.height > innerWidth * innerHeight * .7 && v.readyState && !v.loop && !(v.muted && !document.fullscreenElement)) return v;
    }
    return null;
  }
  function wakeControls(v) {
    const r = v.getBoundingClientRect(), at = {bubbles: true, composed: true, clientX: r.left + r.width / 2, clientY: r.top + r.height * .8 + Math.random() * 9};
    const target = document.elementFromPoint(at.clientX, at.clientY) || v;
    for (const t of ['pointermove', 'mousemove', 'mouseover']) target.dispatchEvent(new (t[0] === 'p' ? PointerEvent : MouseEvent)(t, at));
  }

  // ---------- highlight and on-screen keyboard ----------
  let ui, ringEl, tip, board, field, keys = [], key = 0, page = 0, shift = false;
  function build() {
    const host = document.createElement('duskbox-ui');
    host.style.cssText = 'all:initial;position:fixed;inset:0;z-index:2147483647;pointer-events:none';
    ui = host.attachShadow({mode: 'closed'});
    ui.innerHTML = `<style>
      *{box-sizing:border-box;font-family:Inter,-apple-system,"Noto Sans",sans-serif}
      .ring{position:fixed;border-radius:12px;box-shadow:0 0 0 3px #fff,0 0 0 6px #0009,0 10px 34px #0009;transition:all .13s ease-out;display:none}
      .tip{position:fixed;left:50%;bottom:28px;transform:translateX(-50%);background:#1b2130f2;color:#fff;font-size:18px;font-weight:600;padding:10px 20px;border-radius:30px;display:none}
      .tip b{background:#ffffff38;border-radius:20px;padding:2px 9px;margin-right:8px}
      .board{position:fixed;left:50%;bottom:32px;transform:translateX(-50%);width:min(900px,92vw);background:#1b2130f7;border-radius:26px;padding:22px;box-shadow:0 20px 70px #000b;display:none}
      .text{color:#fff;font-size:24px;min-height:52px;padding:10px 16px;background:#0005;border-radius:12px;margin-bottom:14px;overflow:hidden;white-space:pre}
      .keys{display:grid;grid-template-columns:repeat(10,1fr);gap:8px}
      .k{height:54px;border-radius:11px;background:#ffffff1f;color:#fff;font-size:21px;font-weight:600;display:grid;place-items:center}
      .k.w{grid-column:span 2;font-size:17px}.k.on{background:#fff;color:#111;transform:scale(1.07)}
    </style><div class="ring"></div><div class="tip"><b>Y</b>Keyboard</div><div class="board"><div class="text"></div><div class="keys"></div></div>`;
    ringEl = ui.querySelector('.ring'); tip = ui.querySelector('.tip'); board = ui.querySelector('.board');
    document.documentElement.append(host);
    ui.host_ = host;
  }
  function ring() {
    if (!ui) build();
    const full = document.fullscreenElement, home = full && full.localName !== 'video' ? full : document.documentElement;
    if (ui.host_.parentNode !== home) home.append(ui.host_);
    const r = cur?.isConnected && cur.localName !== 'iframe' && cur.getBoundingClientRect();
    const on = r && r.width && !(player() && Date.now() > controlsUntil);
    ringEl.style.display = on ? 'block' : 'none';
    if (on) Object.assign(ringEl.style, {left: r.left - 4 + 'px', top: r.top - 4 + 'px', width: r.width + 8 + 'px', height: r.height + 8 + 'px'});
    tip.style.display = on && isText(cur) && !field ? 'block' : 'none';
  }
  setInterval(() => { if (cur && active()) ring(); }, 120);

  const PAGES = ['1234567890qwertyuiopasdfghjkl-zxcvbnm._@', '1234567890!@#$%^&*()-_=+[]{}/\\:;"\'<>?|~`'];
  function openBoard() {
    const el = isText(cur) ? cur : isText(document.activeElement) ? document.activeElement : null;
    if (!el) return;
    if (!ui) build();
    field = el; field.focus(); page = 0; shift = false; key = 10;
    board.style.display = 'block'; drawBoard(); ring();
  }
  function closeBoard() { field = null; board.style.display = 'none'; ring(); }
  function drawBoard() {
    const chars = [...PAGES[page]].map(c => [shift ? c.toUpperCase() : c, 1]);
    while (chars.length % 10) chars.push(['', 1]);
    keys = [...chars, [shift ? 'abc' : 'ABC', 2, 'shift'], [page ? 'Letters' : 'Symbols', 2, 'page'], ['Space', 2, 'space'], ['Delete', 2, 'delete'], ['Done', 2, 'done']];
    key = Math.min(key, keys.length - 1);
    const box = board.querySelector('.keys'); box.textContent = '';
    keys.forEach(([label, w], i) => { const k = document.createElement('div'); k.className = 'k' + (w > 1 ? ' w' : '') + (i === key ? ' on' : ''); k.textContent = label; box.append(k); });
    const v = field.value ?? field.textContent;
    board.querySelector('.text').textContent = (field.type === 'password' ? '•'.repeat(v.length) : v).slice(-52) + '▏';
  }
  function moveBoard([dx, dy]) {
    const chars = keys.length - 5, rows = chars / 10, last = key >= chars;
    let row = last ? rows : Math.floor(key / 10), col = last ? (key - chars) * 2 : key % 10;
    if (dx) { const n = last ? 5 : 10, c = last ? key - chars : col, next = (c + dx + n) % n; key = last ? chars + next : row * 10 + next; }
    else { row = (row + dy + rows + 1) % (rows + 1); key = row === rows ? chars + Math.floor(col / 2) : row * 10 + col; }
    drawBoard();
  }
  function pressKey() {
    const [label, , action] = keys[key];
    field.focus();
    if (action === 'shift') shift = !shift;
    else if (action === 'page') page = 1 - page;
    else if (action === 'done') return closeBoard();
    else if (action === 'delete') document.execCommand('delete'); // execCommand tells the page, unlike setting .value
    else if (action === 'space') document.execCommand('insertText', false, ' ');
    else if (label) document.execCommand('insertText', false, label);
    drawBoard();
  }

  // ---------- keys ----------
  addEventListener('keydown', e => {
    if (!e.isTrusted && !window.duskboxTest || !active() || e.ctrlKey || e.altKey || e.metaKey) return;
    const dir = DIRS[e.key], take = () => { e.preventDefault(); e.stopImmediatePropagation(); };
    if (field && !field.isConnected) closeBoard();
    if (field) {
      if (dir) { take(); return moveBoard(dir); }
      if (e.key === 'Enter') { take(); return pressKey(); }
      if (e.key === 'Escape' || e.key === 'ContextMenu') { take(); return closeBoard(); }
      return void setTimeout(() => field && drawBoard()); // typing on a real keyboard still works
    }
    if (e.key === 'ContextMenu') { take(); return openBoard(); }

    const v = player();
    if (v && !dialog()) {
      const browsing = Date.now() < controlsUntil;
      if (dir && (dir[1] || browsing)) { // up or down brings up the player's own buttons
        take(); wakeControls(v); controlsUntil = Date.now() + 5000;
        if (!browsing) cur = null;
        return void setTimeout(() => move(dir), browsing ? 0 : 200);
      }
      if (e.key === 'Enter' && !browsing) { take(); return void (v.paused ? v.play().catch(() => {}) : v.pause()); }
      if (dir) return; // left and right: the site's own rewind and skip
      if (e.key === 'Enter') controlsUntil = Date.now() + 5000;
    }

    if (dir) {
      if (dir[0] && (isText(cur) && cur === document.activeElement && cur.value || cur?.type === 'range' || cur?.getAttribute?.('role') === 'slider')) return;
      take(); return move(dir);
    }
    if (e.key === 'Enter' && cur?.isConnected && !isText(cur)) {
      take();
      if (cur.localName === 'iframe') return cur.focus();
      if (cur.localName === 'select') { try { return cur.showPicker(); } catch { return cur.focus(); } }
      return cur.click();
    }
    if (e.key === 'Escape') {
      if (document.fullscreenElement) return void document.exitFullscreen();
      if (dialog()) return; // let the site close its own pop-up
      take();
      if (isText(cur)) cur.blur();
      history.back();
    }
  }, true);
  addEventListener('contextmenu', e => { if (active() && e.button !== 2) e.preventDefault(); }, true);
  // Mouse, touch or Tab moved the focus: carry on from there
  addEventListener('focusin', e => { const el = e.composedPath()[0]; if (active() && el !== cur && el.matches?.(CLICKABLE)) { cur = el; ring(); } }, true);
})();
