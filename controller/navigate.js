// TV-style navigation for ordinary websites. Duskbox turns the controller into these keys:
//   D-pad / left stick = arrows, A = Enter, B = Escape, X = Space, Y = ContextMenu (on-screen keyboard, or what a pointer would reveal)
// checks/navigate.mjs tries all of this in a real Chrome.
(() => {
  if (window.duskbox) return;
  window.duskbox = true;

  // Duskbox apps run full screen. In a normal browser window this script stays out of the way.
  const active = () => window.duskboxTest || matchMedia('(display-mode: fullscreen)').matches;
  const DIRS = {ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1]};
  const CLICKABLE = 'a[href],button,input:not([type=hidden]),select,textarea,summary,iframe,[contenteditable=""],[contenteditable=true],' +
    '[role=button],[role=link],[role=menuitem],[role=menuitemradio],[role=menuitemcheckbox],[role=tab],[role=option],[role=checkbox],[role=radio],[role=switch],[role=slider],[role=combobox],[tabindex]:not([tabindex="-1"])';
  const NATIVE = 'a[href],button,[role=button],[role=link]';
  const DIALOG = 'dialog[open],[aria-modal=true],[role=dialog],[role=alertdialog]';
  let cur = null, controlsUntil = 0;
  let mark = null, opener = null; // where the highlight was, also after the page replaced that element; and what opened the pop-up
  let lostAt = 0, under = 0, hover = null;
  const places = new Map(); // the last mark on each address, for going back

  // ---------- finding things ----------
  const shadow = el => el.shadowRoot || (el.localName.includes('-') && globalThis.chrome?.dom?.openOrClosedShadowRoot && el instanceof HTMLElement ? chrome.dom.openOrClosedShadowRoot(el) : null);
  // Finding shadow roots means looking at every element, so on huge pages the answer is kept for longer
  let known = [document], knownAt = -1e9, cost = 0;
  function roots(age) {
    const now = performance.now();
    if (now - knownAt > Math.max(age, cost * 50)) {
      known = [document];
      for (let i = 0; i < known.length; i++) for (const el of known[i].querySelectorAll('*')) { const s = shadow(el); if (s) known.push(s); }
      knownAt = performance.now(); cost = knownAt - now;
    }
    return known;
  }
  function* deep(selector, age = 200) { for (const r of roots(age)) if (r === document || r.host.isConnected) yield* r.querySelectorAll(selector); }
  const host = el => { const r = el.getRootNode(); return r instanceof ShadowRoot ? r.host : null; };
  const parent = el => el.parentElement || host(el);
  const inside = (el, box) => { for (; el; el = parent(el)) if (el === box) return true; return false; };
  const isText = el => el && (el.isContentEditable || el.localName === 'textarea' ||
    (el.localName === 'input' && !/^(button|submit|reset|checkbox|radio|range|image|file|color)$/.test(el.type)));
  const slides = el => el?.type === 'range' || el?.getAttribute?.('role') === 'slider';
  const huge = (el, r) => r.width > innerWidth * .95 && r.height > innerHeight * .8 && el.localName !== 'iframe';

  function hiddenByPage(el) {
    for (let e = el; e; e = host(e)) if (e.closest('[aria-hidden=true],[inert]')) return true;
    return false;
  }
  function visible(el, r = el.getBoundingClientRect()) {
    if (r.width < 8 || r.height < 8 || el.disabled || hiddenByPage(el)) return null;
    return el.checkVisibility({opacityProperty: false, visibilityProperty: true}) ? r : null;
  }
  const alive = el => el?.isConnected && visible(el);
  const onScreen = r => r.bottom > 4 && r.top < innerHeight - 4 && r.right > 4 && r.left < innerWidth - 4;
  const scrollsX = p => p.scrollWidth > p.clientWidth + 8 && /auto|scroll/.test(getComputedStyle(p).overflowX);
  const scrollsY = p => p.scrollHeight > p.clientHeight + 8 && /auto|scroll/.test(getComputedStyle(p).overflowY);
  // Off to the side counts only if something can actually scroll it into view
  function reachable(el, r) {
    if (r.right > 4 && r.left < innerWidth - 4) return true;
    for (let p = parent(el); p; p = parent(p)) if (scrollsX(p)) return true;
    return false;
  }
  function hit(x, y) {
    let top = document.elementFromPoint(x, y);
    while (top && shadow(top)) { const t = shadow(top).elementFromPoint(x, y); if (!t || t === top) break; top = t; }
    return top;
  }
  // What lies on top of an element, if anything
  function covered(el, r) {
    if (!onScreen(r)) return null; // can't tell yet
    const left = Math.max(r.left, 0), w = Math.min(r.right, innerWidth) - left, top = Math.max(r.top, 0), h = Math.min(r.bottom, innerHeight) - top;
    let over = null;
    for (const at of [.5, .2, .8]) {
      const t = hit(left + w * at, top + h * at);
      if (!t || inside(t, el) || inside(el, t) || [...el.labels || []].some(l => inside(t, l))) return null;
      over ||= t;
    }
    // Scrolled out of its own list, so it can come back
    const x = left + w / 2, y = top + h / 2;
    for (let p = parent(el); p; p = parent(p)) {
      const b = p.getBoundingClientRect();
      if ((x < b.left || x > b.right) && scrollsX(p) || (y < b.top || y > b.bottom) && scrollsY(p)) return null;
    }
    return over;
  }
  const free = c => !covered(c.el, c.r);
  // A bar that stays put at the top or bottom of the screen while the page scrolls under it
  function bar(el) {
    for (; el; el = parent(el)) if (/fixed|sticky/.test(getComputedStyle(el).position)) {
      const b = el.getBoundingClientRect();
      if (b.width > innerWidth * .5 && b.height < innerHeight * .4 && (b.top <= 4 || b.bottom >= innerHeight - 4)) return {el, b, top: b.top <= 4};
    }
    return null;
  }
  // Only under such a bar: scrolling brings it out, so it can still be reached
  function tucked({el, r}) {
    const over = bar(covered(el, r));
    if (!over || bar(el)) return false;
    let p = parent(el);
    while (p && p !== document.scrollingElement && !scrollsY(p)) p = parent(p);
    return !!p && (over.top ? p.scrollTop + r.top >= over.b.bottom - 4 : p.scrollHeight - p.clientHeight - p.scrollTop >= r.bottom - over.b.top - 4);
  }
  const within = c => free(c) || tucked(c);
  // A frame of this same site with nothing in it isn't worth a stop
  function empty(f) { try { return f.contentDocument && !f.contentDocument.querySelector(CLICKABLE + ',video'); } catch { return false; } }
  const sameSite = f => { try { return !!f.contentDocument; } catch { return false; } };

  // Everything that can be highlighted on this screen or within about one more in any direction
  function candidates() {
    const out = [];
    for (const el of deep(CLICKABLE)) {
      const r = el.getBoundingClientRect(); // first the quick checks, as there can be thousands
      if (r.width < 8 || r.height < 8 || r.bottom < -1.3 * innerHeight || r.top > 2.3 * innerHeight || r.right < -1.3 * innerWidth || r.left > 2.3 * innerWidth) continue;
      if (huge(el, r) || !visible(el, r) || !reachable(el, r) || el.localName === 'iframe' && empty(el)) continue;
      out.push({el, r});
    }
    // A button inside a link (or a focusable wrapper around one) would need two presses to pass
    const set = new Set(out.map(c => c.el));
    return out.filter(({el}) => {
      if (hover && inside(el, hover.box)) return true;
      for (let p = parent(el); p; p = parent(p)) if (set.has(p) && p.matches(NATIVE)) return false;
      return true;
    });
  }
  // The pop-up that is open, if it keeps people from the page behind it
  function dialog(list) {
    let best = null;
    for (const d of deep(DIALOG)) {
      let r = visible(d);
      if (!r || r.width * r.height < 20000) { // some are an empty wrapper around the box that you see
        const t = d.isConnected && !hiddenByPage(d) && hit(innerWidth / 2, innerHeight / 2);
        if (!t || !inside(t, d)) continue;
      } else if (!onScreen(r) || covered(d, r)) continue;
      if (d.matches(':modal,[aria-modal=true]') || blocks(d, list ||= candidates(), true)) best = d;
    }
    return best;
  }
  // Is everything on screen outside this box out of reach?
  function blocks(box, list, unsure) {
    const others = list.filter(c => onScreen(c.r) && !inside(c.el, box)).slice(0, 60);
    return others.length ? !others.some(free) : unsure;
  }
  function floating(el) {
    let out = null;
    for (; el; el = parent(el)) if (getComputedStyle(el).position === 'fixed') out = el;
    return out;
  }
  // What the D-pad can reach now, and the box it must stay in
  function look() {
    const all = candidates();
    let box = dialog(all);
    if (!box && alive(cur)) { const f = floating(cur); if (f && blocks(f, all, false)) box = f; } // a pop-up that doesn't say it is one
    return {box, list: box ? all.filter(c => inside(c.el, box)) : all};
  }

  // ---------- remembering ----------
  const name = el => [el.localName, el.getAttribute('href') || '', (el.getAttribute('aria-label') || el.title || el.textContent || el.querySelector('img')?.alt || el.id || '').trim().slice(0, 80)];
  const middle = (a, b) => Math.hypot(a.left + a.width / 2 - b.left - b.width / 2, a.top + a.height / 2 - b.top - b.height / 2);
  // The same thing again, after the page has replaced its elements
  function twin(m, list) {
    if (!m || !m.name[1] && !m.name[2]) return null;
    const near = list.filter(c => middle(c.r, m.r) < (m.name[1] ? innerWidth : 300)).sort((a, b) => middle(a.r, m.r) - middle(b.r, m.r));
    return near.find(c => String(name(c.el)) === String(m.name) && free(c)) || null;
  }
  function closest(m, list) { return list.filter(c => onScreen(c.r)).sort((a, b) => middle(a.r, m.r) - middle(b.r, m.r)).find(free); }
  // Start at the main content rather than the menu, if there is any on screen
  function start(list) {
    const on = list.filter(c => c.r.top >= 0 && c.r.bottom <= innerHeight && onScreen(c.r));
    return twin(places.get(location.href), list) || on.find(c => !c.el.closest('header,nav,[role=navigation],[role=banner],footer') && free(c)) || on.find(free) || list.find(free);
  }

  // ---------- moving ----------
  function nearest([dx, dy], from, list, good = within) {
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
    return scored.slice(0, 80).map(s => s[1]).find(good);
  }
  // Scroll only what is meant to scroll. scrollIntoView() also shifts carousels that hide their overflow, which breaks them.
  let bars = [], barsAt = -1e9; // asked again only now and then, as it is slow on huge pages
  function reveal(el, force) {
    let {left, right, top, bottom} = el.getBoundingClientRect();
    if (performance.now() - barsAt > 500) { bars = [2, innerHeight - 3].map(y => bar(hit(innerWidth / 2, y))); barsAt = performance.now(); }
    const [head, foot] = bars;
    for (let p = parent(el), last = getComputedStyle(el).position === 'fixed' || !!bar(el); p && !last; p = parent(p)) {
      const page = p === document.scrollingElement;
      last = page || getComputedStyle(p).position === 'fixed';
      const x = page || p === force || scrollsX(p), y = page || scrollsY(p);
      if (!x && !y) continue;
      const b = page ? {left: 0, top: head?.top ? head.b.bottom : 0, right: innerWidth, bottom: foot && !foot.top ? foot.b.top : innerHeight} : p.getBoundingClientRect(), w = b.right - b.left, h = b.bottom - b.top;
      const mx = Math.max(0, Math.min(w * .06, (w - right + left) / 2)), my = Math.max(0, Math.min(h * .12, (h - bottom + top) / 2));
      let dx = !x ? 0 : right > b.right - mx ? right - b.right + mx : left < b.left + mx ? left - b.left - mx : 0;
      let dy = !y || top >= b.top + my && bottom <= b.bottom - my ? 0 : bottom - top > h * .7 ? top - b.top - my : (top + bottom - b.top - b.bottom) / 2;
      const spare = p.scrollWidth - p.clientWidth, [lo, hi] = getComputedStyle(p).direction === 'rtl' ? [-spare, 0] : [0, spare];
      dx = Math.max(lo - p.scrollLeft, Math.min(hi - p.scrollLeft, dx));
      dy = Math.max(-p.scrollTop, Math.min(p.scrollHeight - p.clientHeight - p.scrollTop, dy));
      if (Math.abs(dx) > 1 || Math.abs(dy) > 1) p.scrollBy({left: dx, top: dy, behavior: 'smooth'});
      left -= dx; right -= dx; top -= dy; bottom -= dy;
    }
  }
  function select(el, {quiet, dir} = {}) {
    if (hover && !inside(el, hover.box) && hover.before.has(el)) unhover();
    dim(); cur = el; lostAt = under = 0;
    mark = {el, name: name(el), r: el.getBoundingClientRect(), url: location.href};
    places.delete(mark.url); places.set(mark.url, mark);
    if (places.size > 50) places.delete(places.keys().next().value);
    const frame = el.localName === 'iframe', big = frame && mark.r.width * mark.r.height > innerWidth * innerHeight * .5;
    if (frame && !big && !sameSite(el)) { document.activeElement?.blur?.(); window.focus(); } // another site's frame opens with A, so that ads and the like can be passed
    else {
      el.focus({preventScroll: true});
      if (!el.matches(':focus-within')) document.activeElement?.blur?.(); // not focusable: the highlight alone marks it
      if (frame && dir && sameSite(el)) el.contentWindow.postMessage({duskboxEnter: dir}, location.origin === 'null' ? '*' : location.origin);
    }
    if (typeof window.duskboxTest === 'function') window.duskboxTest(el);
    if (!quiet || !onScreen(mark.r)) reveal(el);
    more = !player() && !isText(el) && !frame && hasMore(el);
    setTimeout(() => cur === el && light(el), 250); // by then the page has had time to show it by itself
    follow(); ring();
  }
  // Try something again and again until it works or time is up. The next press cancels it.
  let pending = 0, trying = false;
  function until(test, ms, then) {
    const id = ++pending, end = Date.now() + ms;
    trying = true;
    (function again() {
      if (id !== pending) return;
      const found = test();
      if (!found && Date.now() < end) return void setTimeout(again, 60);
      trying = false; then(found);
    })();
  }

  // The arrow button at one end of a carousel
  function paddle(row, dx, sure) {
    const b = row.getBoundingClientRect(), edge = dx > 0 ? b.right : b.left, y = (b.top + b.bottom) / 2;
    const says = dx > 0 ? /next|right|forward/i : /prev|left|back/i;
    for (let box = row, i = 0; box && i < 4; box = parent(box), i++) {
      for (const el of box.querySelectorAll('button,[role=button],a,[tabindex]')) {
        const r = el.getBoundingClientRect(), x = (r.left + r.right) / 2;
        if (r.width < 8 || r.height < 16 || r.width > b.width * .25 || el === cur || el.disabled || el.getAttribute('aria-disabled') === 'true') continue;
        if (Math.abs(x - edge) > Math.max(80, b.width * .08) || r.bottom < b.top || r.top > b.bottom || Math.abs((r.top + r.bottom) / 2 - y) > b.height * .35) continue;
        if (parent(el)?.closest('a,li,article,[role=listitem],[role=option]')) continue; // part of a card
        const label = `${el.getAttribute('aria-label') || ''} ${el.title} ${el.getAttribute('class') || ''} ${el.getAttribute('data-testid') || ''}`;
        if (says.test(label) || sure && !inside(el, row) && el.textContent.trim().length < 2) return el;
      }
    }
    return null;
  }
  // Left and right in a row whose other cards are cut off. True if this took care of the press.
  function along(dir, from, list) {
    const dx = dir[0];
    let row = null;
    for (let p = parent(cur); p && p !== document.body && p !== document.documentElement; p = parent(p)) {
      if (getComputedStyle(p).overflowX === 'visible') continue;
      const box = p.getBoundingClientRect(), items = list.filter(c => inside(c.el, p));
      if (box.height < innerHeight * .9) for (const el of p.querySelectorAll(CLICKABLE)) { // also the ones that wait outside, marked as hidden
        const r = el.getBoundingClientRect();
        if (r.width >= 8 && r.height >= 8 && (r.right > box.right + 8 || r.left < box.left - 8) && !parent(el)?.closest(NATIVE)) items.push({el, r});
      }
      const shows = r => (r.left + r.right) / 2 > box.left && (r.left + r.right) / 2 < box.right;
      const arrow = paddle(p, dx, true);
      const to = nearest(dir, from, items, c => c.el !== arrow && (!shows(c.r) || c.r.left < box.left || c.r.right > box.right || free(c)));
      if (!row && box.height < innerHeight * .9 && items.length > 1) row = p;
      if (!to) continue;
      if (shows(to.r) && visible(to.el) || scrollsX(p)) return select(to.el), true;
      if (!arrow) return select(to.el), reveal(to.el, p), true;
      const m = {name: name(to.el), r: from};
      let was = NaN;
      press(arrow);
      until(() => { // wait until the row has moved and stands still
        const r = to.el.isConnected ? to.el.getBoundingClientRect() : null, still = r && r.left === was;
        was = r?.left;
        return still && shows(r) && visible(to.el) && to.el;
      }, 1500, el => {
        if (el) return select(el);
        const now = candidates().filter(c => inside(c.el, p) && shows(c.r)).sort((a, b) => (a.r.left - b.r.left) * dx); // rebuilt: carry on at the near end
        const next = twin(m, now) || now.find(free);
        if (next) select(next.el);
      });
      return true;
    }
    if (!row) return false;
    // The end of what is there now. The row may fetch more once it is turned or scrolled to its very end.
    const fresh = () => { const f = alive(cur); return f && nearest(dir, f, candidates().filter(c => inside(c.el, row) && c.el !== arrow)); };
    const arrow = paddle(row, dx, false), have = new Set(row.querySelectorAll(CLICKABLE));
    if (arrow && visible(arrow)) press(arrow);
    else if (dx > 0 && scrollsX(row) && !nearest(dir, from, list)) row.scrollBy({left: dx * row.clientWidth, behavior: 'smooth'});
    else return false;
    until(() => { const c = fresh(); return c && !have.has(c.el) && c; }, 1000, c => c && select(c.el));
    return true;
  }
  // The innermost thing that can still scroll that way, without leaving the pop-up
  function scroller(dy, box) {
    const can = p => dy > 0 ? p.scrollTop < p.scrollHeight - p.clientHeight - 2 : p.scrollTop > 2;
    const page = document.scrollingElement;
    for (const from of [alive(cur) ? cur : null, hit(innerWidth / 2, innerHeight / 2)])
      for (let p = from; p && p !== page; p = parent(p)) { if (scrollsY(p) && can(p) && (!box || inside(p, box))) return p; if (p === box) break; }
    return !box && page && can(page) && ![page, document.body].some(p => p && getComputedStyle(p).overflowY === 'hidden') ? page : null;
  }
  function move(dir) {
    pending++; trying = false;
    const {box, list} = look();
    let from = alive(cur);
    if (from && box && !inside(cur, box)) return enter(list);
    if (!from) { // gone: carry on from the same thing if it is back, or else from its place
      const same = mark?.url === location.href && twin(mark, list), next = same || mark?.url === location.href && closest(mark, list) || start(list);
      if (!next) return void (dir[1] && scroll(dir, box) || leave(dir));
      if (!same) return select(next.el, {dir});
      cur = next.el; from = next.r;
    }
    if (dir[1] && !onScreen(from)) { // scrolled away from it
      const above = from.bottom <= 4, far = above ? -from.bottom : from.top - innerHeight;
      if (above === dir[1] < 0 && far < innerHeight) return select(cur, {dir});
      const y = above ? 0 : innerHeight;
      from = new DOMRect(from.left, y, from.width, 0);
      const to = nearest(dir, from, list.filter(c => onScreen(c.r)));
      if (to) return select(to.el, {dir});
      return void scroll(dir, box);
    }
    if (dir[0] && along(dir, from, list)) return;
    const to = nearest(dir, from, list);
    if (to) return select(to.el, {dir});
    if (!(dir[1] && scroll(dir, box))) leave(dir);
  }
  function scroll([, dy], box) {
    const s = scroller(dy, box);
    s?.scrollBy({top: dy * Math.min(innerHeight, s.clientHeight) * .6, behavior: 'smooth'});
    return !!s;
  }
  function enter(list, quiet) {
    const to = start(list);
    if (!to) return;
    const from = mark;
    select(to.el, {quiet}); opener = from;
  }
  // Leaving an embedded frame, such as a player or sign-in form, hands over to the page around it
  const leave = dir => { if (window !== top) { forget(); window.parent.postMessage({duskboxLeave: dir}, '*'); } };
  const forget = () => { dim(); unhover(); cur = mark = null; ring(); };
  const oneWay = d => Array.isArray(d) && [Math.sign(d[0]) || 0, Math.sign(d[1]) || 0];
  addEventListener('message', e => {
    const out = oneWay(e.data?.duskboxLeave), into = oneWay(e.data?.duskboxEnter);
    if (!active()) return;
    if (out) for (const f of deep('iframe')) if (f.contentWindow === e.source) { select(f, {quiet: true}); f.blur(); window.focus(); return move(out); }
    if (into && window !== top && e.source === window.parent && !player()) {
      const {list} = look(), [dx, dy] = into, edge = {left: dx < 0 ? innerWidth : 0, top: dy < 0 ? innerHeight : 0, width: 0, height: 0};
      const to = list.filter(c => onScreen(c.r) && free(c)).sort((a, b) => dy ? (a.r.top - b.r.top) * dy || a.r.left - b.r.left : middle(a.r, edge) - middle(b.r, edge))[0];
      to ? select(to.el) : leave(into);
    }
  });
  if (window !== top) {
    addEventListener('focus', e => { if (e.target === window && active()) setTimeout(() => { // opened with A
      if (cur || player() || !document.hasFocus()) return;
      const to = start(look().list); if (to) select(to.el, {quiet: true});
    }, 60); });
    addEventListener('blur', e => { if (e.target === window && active() && !field) forget(); });
  }

  // The page changes by itself too. Keep the highlight on the same thing, and move it into and out of pop-ups.
  function heal() {
    if (!mark || field || trying || player()) return;
    const r = alive(cur);
    if (r) {
      mark.r = r; lostAt = 0;
      const over = covered(cur, r);
      if (!over) return void (under = 0);
      if (++under < 3) return;
      under = 0;
      const {box, list} = look();
      if (box && inside(cur, box)) return;
      if (box) return enter(list, true);
      if (opener?.el !== cur && alive(opener?.el) && !covered(opener.el, opener.el.getBoundingClientRect())) return back(opener.el);
      const f = floating(over), b = f?.getBoundingClientRect();
      if (b && b.width * b.height > innerWidth * innerHeight * .5) enter(list.filter(c => onScreen(c.r)), true);
      return;
    }
    lostAt ||= Date.now();
    const gone = Date.now() - lostAt;
    if (gone > 5000) return; // the next press looks again
    if (isText(document.activeElement)) return;
    const {list} = look(), here = mark.url === location.href;
    if (opener) { const o = alive(opener.el) && !covered(opener.el, opener.el.getBoundingClientRect()) ? opener.el : twin(opener, list)?.el; if (o) return back(o); }
    const to = here && twin(mark, list) || gone > 600 && (here && closest(mark, list) || start(list));
    if (to) select(to.el, {quiet: true});
  }
  function back(el) { opener = null; select(el, {quiet: true}); }

  // ---------- controls that wait for a pointer ----------
  let lit = [], more = false;
  // The card around an element: anything not much bigger than it
  function card(el) {
    const r = el.getBoundingClientRect();
    for (let p = parent(el), i = 0; p && i < 5; p = parent(p), i++) {
      const b = p.getBoundingClientRect();
      if (b.width > r.width * 1.35 + 40 || b.height > r.height * 2.2 + 40) break;
      el = p;
    }
    return el;
  }
  const hasMore = el => [...card(el).querySelectorAll(CLICKABLE)].some(e => e !== el && !inside(el, e) && (inside(e, el) || !e.checkVisibility({visibilityProperty: true})));
  // Something see-through is highlighted: show it for as long as that lasts
  function light(el) {
    if (player() || el.localName === 'input') return;
    for (let p = el, i = 0; p && i < 4; p = parent(p), i++) if (+getComputedStyle(p).opacity < .1) {
      lit.push([p, p.style.getPropertyValue('opacity'), p.style.getPropertyPriority('opacity')]);
      p.style.setProperty('opacity', '1', 'important');
    }
  }
  function dim() { for (const [p, was, how] of lit.splice(0)) was ? p.style.setProperty('opacity', was, how) : p.style.removeProperty('opacity'); }

  const HOVER = 'data-duskbox-hover';
  // The page's own :hover rules again, for elements that we mark. Scripts can't move the real pointer.
  function hoverRules(root) {
    const out = [], read = rules => {
      for (const r of rules) {
        if (r.selectorText) { if (r.selectorText.includes(':hover')) out.push(`${r.selectorText.replaceAll(':hover', `[${HOVER}]`)}{${r.style.cssText}}`); }
        else if (r.cssRules && !(r.media && !matchMedia(r.media.mediaText).matches)) read(r.cssRules);
      }
    };
    for (const s of [...root.styleSheets, ...root.adoptedStyleSheets]) try { if (!s.disabled) read(s.cssRules); } catch {} // another site's: not readable
    const sheet = new CSSStyleSheet();
    sheet.replaceSync(out.join('\n'));
    root.adoptedStyleSheets = [...root.adoptedStyleSheets, sheet];
    return () => { root.adoptedStyleSheets = [...root.adoptedStyleSheets].filter(s => s !== sheet); };
  }
  function pointer(el, types, to) {
    const r = el.getBoundingClientRect(), at = {composed: true, clientX: r.left + r.width / 2, clientY: r.top + r.height / 2, relatedTarget: to, pointerType: 'mouse'};
    for (const t of types) {
      const E = t[0] === 'p' ? PointerEvent : MouseEvent;
      if (!/enter|leave/.test(t)) el.dispatchEvent(new E(t, {...at, bubbles: true, cancelable: true}));
      else for (let p = el; p; p = parent(p)) p.dispatchEvent(new E(t, at)); // these don't bubble, so each parent gets its own
    }
  }
  function openHover() {
    const el = cur, box = card(el), path = [], undo = [];
    unhover();
    const before = new Set(candidates().map(c => c.el));
    for (let p = el; p; p = parent(p)) path.push(p);
    for (const root of new Set(path.map(p => p.getRootNode()))) undo.push(hoverRules(root));
    for (const p of path) p.setAttribute(HOVER, '');
    hover = {el, box, before, undo: () => { undo.forEach(f => f()); path.forEach(p => p.removeAttribute(HOVER)); }};
    pointer(el, ['pointerover', 'pointerenter', 'mouseover', 'mouseenter', 'pointermove', 'mousemove'], document.body);
    until(() => candidates().find(c => !before.has(c.el) && onScreen(c.r) && free(c)), 1000, c => c ? select(c.el) : unhover());
  }
  function unhover() {
    if (!hover) return;
    const h = hover; hover = null; h.undo();
    if (h.el.isConnected) pointer(h.el, ['pointerout', 'pointerleave', 'mouseout', 'mouseleave'], document.body);
  }
  // Press like a mouse does: some menus open on the way down
  function press(el) {
    let at = el;
    if (!el.matches(NATIVE + ',input,summary,[role]')) { // a plain box: what is in it may be what listens
      const r = el.getBoundingClientRect(), t = onScreen(r) && hit(r.left + r.width / 2, r.top + r.height / 2);
      if (t && inside(t, el) && t.click) at = t;
    }
    if (!slides(el)) {
      const r = el.getBoundingClientRect(), how = {bubbles: true, composed: true, cancelable: true, clientX: r.left + r.width / 2, clientY: r.top + r.height / 2, button: 0, detail: 1};
      for (const [t, buttons] of [['pointerdown', 1], ['mousedown', 1], ['pointerup', 0], ['mouseup', 0]])
        at.dispatchEvent(new (t[0] === 'p' ? PointerEvent : MouseEvent)(t, {...how, buttons, ...(t[0] === 'p' && {pointerType: 'mouse', isPrimary: true, pointerId: 1})}));
    }
    at.click();
  }

  // ---------- video ----------
  function player() {
    for (const v of deep('video', 1000)) {
      const r = v.getBoundingClientRect(), w = Math.min(r.right, innerWidth) - Math.max(r.left, 0), h = Math.min(r.bottom, innerHeight) - Math.max(r.top, 0);
      if (w <= 0 || h <= 0 || w * h < innerWidth * innerHeight * .7 || !v.readyState || v.loop || !v.checkVisibility({visibilityProperty: true})) continue;
      // Muted ones are usually a preview behind a menu, but not if there is nothing else on the page
      if (v.muted && !document.fullscreenElement && (h < innerHeight * .98 || document.scrollingElement.scrollHeight > innerHeight + 8)) continue;
      return v;
    }
    return null;
  }
  let wokeAt = 0;
  function wakeControls(v) {
    wokeAt = Date.now();
    const r = v.getBoundingClientRect(), at = {bubbles: true, composed: true, clientX: r.left + r.width / 2, clientY: r.top + r.height * .8 + Math.random() * 9};
    const target = document.elementFromPoint(at.clientX, at.clientY) || v;
    for (const t of ['pointermove', 'mousemove', 'mouseover']) target.dispatchEvent(new (t[0] === 'p' ? PointerEvent : MouseEvent)(t, at));
  }
  const shown = el => alive(el) && el.checkVisibility({opacityProperty: true, visibilityProperty: true});
  // Bring up the player's own buttons, and start in the bottom middle, where play usually is
  function browse(v) {
    controlsUntil = Date.now() + 5000;
    wakeControls(v);
    const last = cur;
    until(() => {
      const on = candidates().filter(c => onScreen(c.r) && c.el.localName !== 'iframe' && shown(c.el) && free(c)), far = c => Math.hypot(c.r.left + c.r.width / 2 - innerWidth / 2, c.r.top + c.r.height / 2 - innerHeight * .9);
      return on.find(c => c.el === last) || on.sort((a, b) => far(a) - far(b))[0];
    }, 1000, c => c && select(c.el, {quiet: true}));
  }
  // "Skip intro", or "Are you still watching?": A presses it straight away, without looking for it first
  const OFFER = /^(skip|überspringen|saltar|omitir)( ads?)?$|skip (the )?(intro|opening|recap|credits|titles)\b|(intro|vorspann|abspann|rückblick|zusammenfassung|werbung) überspringen|(saltar|omitir) (la |el )?(intro|introducción|resumen|créditos|anuncios?)|(continue|keep|still) watching\??$|still here|weiter ?(an)?schauen|(seguir|continuar) viendo/i;
  let offer = null, popup = false; // popup: one lies over the film
  function offers(v) {
    const was = offer;
    offer = null;
    if (v && Date.now() > controlsUntil) for (const el of deep('button,[role=button],a[href]', 1000)) {
      const says = (el.innerText || el.getAttribute('aria-label') || '').trim();
      if (!says || says.length > 60 || !OFFER.test(says) || !shown(el)) continue;
      const r = el.getBoundingClientRect();
      if (onScreen(r) && !covered(el, r)) { offer = el; break; }
    }
    if (offer) { if (cur !== offer) { dim(); cur = offer; more = false; } }
    else if (was && cur === was && v) cur = null;
  }
  // Left and right belong to the site. Only if it does nothing with them do we skip ourselves.
  const ours = new WeakSet();
  function seek(v, dx, e) {
    const skip = () => {
      const s = v.seekable, ad = roots(1000).some(r => /^\s*(ad|ads|advert\w*|commercial( break)?|sponsored)\b/im.test([...(r.body || r).children].map(c => c.innerText || '').join('\n')));
      // Never in ads, and not in protected films: some of their players stop with an error when the position changes without them
      if (v.mediaKeys || ad || !s.length || v.duration < 90) return browse(v);
      v.currentTime = Math.max(s.start(0), Math.min(s.end(s.length - 1) - 1, v.currentTime + dx * 10));
      wakeControls(v);
    };
    if (ours.has(v)) { e.preventDefault(); e.stopImmediatePropagation(); return skip(); }
    let unused = false, moved = false;
    const passed = x => { if (x === e) unused = !x.defaultPrevented; }, sought = () => moved = true;
    addEventListener('keydown', passed); v.addEventListener('seeking', sought);
    setTimeout(() => {
      removeEventListener('keydown', passed); v.removeEventListener('seeking', sought);
      if (!unused || moved || player() !== v) return;
      if (!v.mediaKeys) ours.add(v);
      skip();
    }, 300);
  }

  // ---------- highlight and on-screen keyboard ----------
  // In the browser's language where we have it, otherwise in English. Short, because they have to fit on the keys
  const WORDS = {
    de: {Keyboard: 'Tastatur', More: 'Mehr', Hide: 'Verbergen', Show: 'Zeigen', Clear: 'Leeren', Next: 'Weiter', Letters: 'Buchstaben', Symbols: 'Zeichen', Space: 'Leertaste', Delete: 'Löschen', Done: 'Fertig'},
    es: {Keyboard: 'Teclado', More: 'Más', Hide: 'Ocultar', Show: 'Mostrar', Clear: 'Vaciar', Next: 'Siguiente', Letters: 'Letras', Symbols: 'Símbolos', Space: 'Espacio', Delete: 'Borrar', Done: 'Listo'},
  }[(navigator.language || '').toLowerCase().split('-')[0]] || {};
  const say = word => WORDS[word] || word;
  let ui, ringEl, tip, board, field, keys = [], key = 0, page = 0, shift = false;
  function build() {
    const host = document.createElement('duskbox-ui');
    host.style.cssText = 'all:initial;position:fixed;inset:0;width:100%;height:100%;z-index:2147483647;pointer-events:none';
    host.popover = 'manual'; // can be put above the site's own pop-ups and full-screen videos
    ui = host.attachShadow({mode: 'closed'});
    ui.innerHTML = `<style>
      *{box-sizing:border-box;font-family:Inter,-apple-system,"Noto Sans",sans-serif}
      .ring{--w:max(4px,.5vh);position:fixed;border-radius:12px;box-shadow:0 0 0 var(--w) #fff,0 0 0 calc(var(--w)*1.8) #000b,inset 0 0 0 calc(var(--w)*.4) #0009,0 10px 34px #0009;transition:all .13s ease-out;display:none}
      .tip{position:fixed;left:50%;bottom:28px;transform:translateX(-50%);background:#1b2130f2;color:#fff;font-size:18px;font-weight:600;padding:10px 20px;border-radius:30px;display:none}
      .tip b{background:#ffffff38;border-radius:20px;padding:2px 9px;margin-right:8px}
      .board{position:fixed;left:50%;bottom:32px;transform:translateX(-50%);width:min(900px,92vw/var(--z,1));background:#1b2130f7;border-radius:26px;padding:22px;box-shadow:0 20px 70px #000b;display:none}
      .text{color:#fff;font-size:24px;min-height:52px;padding:10px 16px;background:#0005;border-radius:12px;margin-bottom:14px;overflow:hidden;white-space:pre}
      .keys{display:grid;grid-template-columns:repeat(10,1fr);gap:8px}
      .k{height:54px;border-radius:11px;background:#ffffff1f;color:#fff;font-size:21px;font-weight:600;display:grid;place-items:center}
      .k.w{grid-column:span 2;font-size:17px}.k.on{background:#fff;color:#111;transform:scale(1.07)}
    </style><div class="ring"></div><div class="tip"><b>Y</b><span></span></div><div class="board"><div class="text"></div><div class="keys"></div></div>`;
    ringEl = ui.querySelector('.ring'); tip = ui.querySelector('.tip'); board = ui.querySelector('.board');
    document.documentElement.append(host);
    ui.host_ = host;
  }
  let above = null;
  function ring() {
    if (!ui) { if (!cur) return; build(); }
    board.style.zoom = tip.style.zoom = Math.min(Math.max(1, innerHeight / 1080), innerHeight / 540); // readable from the couch at 4K, and whole in a small sign-in frame
    const z = Math.min(board.style.zoom, innerWidth / 760); board.style.zoom = z; board.style.setProperty('--z', Math.min(1, z)); // the words on the keys need this much width
    const own = ui.host_, full = document.fullscreenElement, home = full && full.localName !== 'video' ? full : document.documentElement;
    if (own.parentNode !== home) { home.append(own); above = null; }
    const r = cur?.isConnected && document.activeElement?.localName !== 'iframe' && cur.getBoundingClientRect();
    const on = r && r.width && onScreen(r) && !(player() && Date.now() > controlsUntil && cur !== offer && !popup);
    ringEl.style.display = on ? 'block' : 'none';
    // The browser shows these above everything else, the newest on top
    let over = full || document.documentElement;
    for (let p = cur; p; p = parent(p)) if (p.matches(':modal,:popover-open')) { over = p; break; }
    if ((on || field) && (over !== above || !own.matches(':popover-open'))) try { above = over; if (own.matches(':popover-open')) own.hidePopover(); own.showPopover(); } catch {}
    if (on) { // on the inside where it would otherwise fall off the screen
      const w = Math.max(4, innerHeight * .005), left = Math.max(r.left - 4, w), top = Math.max(r.top - 4, w);
      Object.assign(ringEl.style, {left: left + 'px', top: top + 'px', width: Math.min(r.right + 4, innerWidth - w) - left + 'px', height: Math.min(r.bottom + 4, innerHeight - w) - top + 'px'});
    }
    tip.style.display = on && !field && !hover && (isText(cur) || more) ? 'block' : 'none';
    tip.lastChild.textContent = say(isText(cur) ? 'Keyboard' : 'More');
  }
  // Stay with it while the page scrolls
  let followUntil = 0;
  function follow() {
    const going = Date.now() < followUntil;
    followUntil = Date.now() + 600;
    if (!going) requestAnimationFrame(function step() { ring(); if (Date.now() < followUntil) requestAnimationFrame(step); });
  }
  let beat = 0;
  setInterval(() => {
    if (document.hidden || !active()) return;
    if (++beat % 4 === 0 && !field && !trying) {
      const film = player(), box = film && dialog();
      popup = !!box && !inside(film, box) && shown(box);
      if (popup) { offer = null; if (!alive(cur) || !inside(cur, box)) enter(look().list, true); }
      else offers(film);
    }
    if (!mark && !cur) return;
    heal(); ring();
    const v = Date.now() < controlsUntil && Date.now() - wokeAt > 700 && player();
    if (v) wakeControls(v); // or they would hide while being used
  }, 120);

  const PAGES = ['1234567890qwertyuiopasdfghjkl-zxcvbnm._@', '1234567890!@#$%^&*()-_=+[]{}/\\:;"\'<>?|~`'];
  let seen = false, behind = 0; // password shown; how many characters are right of the cursor (email fields don't tell)
  const written = () => field.value ?? field.textContent;
  function openBoard(el = isText(cur) ? cur : isText(document.activeElement) ? document.activeElement : null) {
    if (!el) return;
    if (!ui) build();
    page = 0; shift = seen = false; key = 10; edit(el);
    board.style.display = 'block'; drawBoard(); ring();
  }
  function edit(el) { // start at the end of what is there already
    field = el; field.focus(); behind = 0;
    getSelection().modify('move', 'forward', 'documentboundary');
  }
  function closeBoard() { field = null; seen = false; board.style.display = 'none'; ring(); }
  function drawBoard() {
    const chars = [...PAGES[page]].map(c => [shift ? c.toUpperCase() : c, 1]), v = written(), secret = field.type === 'password';
    while (chars.length % 10) chars.push(['', 1]);
    keys = [...chars, ['◀', 2, 'left'], ['▶', 2, 'right'], ['.com', 2], secret ? [say(seen ? 'Hide' : 'Show'), 2, 'show'] : [say('Clear'), 2, 'clear'], [say('Next'), 2, 'next'],
      [shift ? 'abc' : 'ABC', 2, 'shift'], [say(page ? 'Letters' : 'Symbols'), 2, 'page'], [say('Space'), 2, 'space'], [say('Delete'), 2, 'delete'], [say('Done'), 2, 'done']];
    key = Math.min(key, keys.length - 1);
    const box = board.querySelector('.keys'); box.textContent = '';
    keys.forEach(([label, w], i) => { const k = document.createElement('div'); k.className = 'k' + (w > 1 ? ' w' : '') + (i === key ? ' on' : ''); k.textContent = label; box.append(k); });
    if (typeof field.selectionEnd === 'number') behind = v.length - field.selectionEnd;
    behind = Math.max(0, Math.min(behind, v.length));
    const text = secret && !seen ? '•'.repeat(v.length) : v, at = v.length - behind;
    board.querySelector('.text').textContent = text.slice(Math.max(0, at - 44), at) + '▏' + text.slice(at, at + 52);
  }
  function moveBoard([dx, dy]) {
    const chars = keys.length - 10, small = chars / 10, rows = small + 2, wide = key >= chars;
    let row = wide ? small + Math.floor((key - chars) / 5) : Math.floor(key / 10), col = wide ? (key - chars) % 5 * 2 : key % 10;
    if (dx) { const step = wide ? 2 : 1; col = (col + dx * step + 10) % 10; }
    else row = (row + dy + rows) % rows;
    key = row < small ? row * 10 + col : chars + (row - small) * 5 + Math.floor(col / 2);
    drawBoard();
  }
  function slide(dx) {
    field.focus(); getSelection().modify('move', dx > 0 ? 'forward' : 'backward', 'character');
    behind -= dx; drawBoard();
  }
  // On to the next field, or the button after the last one
  function nextField() {
    const form = field.closest('form') || field.getRootNode(), all = [...form.querySelectorAll('input,textarea,[contenteditable=true],[contenteditable=""],button,[role=button]')].filter(el => visible(el));
    const rest = all.slice(all.indexOf(field) + 1), text = rest.find(el => isText(el) && !el.readOnly);
    if (text) { select(text); edit(text); key = 10; seen = false; return drawBoard(); }
    const go = all.find(el => el.type === 'submit') || rest[0];
    closeBoard(); if (go) select(go);
  }
  function pressKey() {
    const [label, , action] = keys[key];
    field.focus();
    if (action === 'shift') shift = !shift;
    else if (action === 'page') page = 1 - page;
    else if (action === 'done') return closeBoard();
    else if (action === 'next') return nextField();
    else if (action === 'left' || action === 'right') return slide(action === 'left' ? -1 : 1);
    else if (action === 'show') seen = !seen;
    else if (action === 'clear') { document.execCommand('selectAll'); document.execCommand('delete'); behind = 0; }
    else if (action === 'delete') document.execCommand('delete'); // execCommand tells the page, unlike setting .value
    else if (action === 'space') document.execCommand('insertText', false, ' ');
    else if (label) document.execCommand('insertText', false, label);
    if (field) drawBoard();
  }

  // ---------- keys ----------
  addEventListener('keydown', e => {
    if (!e.isTrusted && !window.duskboxTest || !active() || e.ctrlKey || e.altKey || e.metaKey) return;
    const dir = DIRS[e.key], take = () => { e.preventDefault(); e.stopImmediatePropagation(); };
    if (field && !field.isConnected) closeBoard();
    if (field) {
      if (dir) { take(); return moveBoard(dir); }
      if (e.key === 'Enter') { take(); return void (e.repeat && !/delete|left|right/.test(keys[key][2]) || pressKey()); } // held: only these go on
      if (e.key === 'PageUp' || e.key === 'PageDown') { take(); return slide(e.key === 'PageUp' ? -1 : 1); } // LB and RB move the cursor
      if (e.key === 'Escape' || e.key === 'ContextMenu') { take(); return closeBoard(); }
      return void setTimeout(() => field && drawBoard()); // typing on a real keyboard still works
    }
    if (e.key === 'ContextMenu') { take(); return isText(cur) || isText(document.activeElement) || !alive(cur) || cur.localName === 'iframe' || player() ? openBoard() : hover ? unhover() : openHover(); }

    if (trying && e.repeat && dir) return take(); // the row is still turning
    const v = player(), d = v && dialog();
    if (v && (!d || inside(v, d))) {
      const browsing = Date.now() < controlsUntil, on = (browsing || cur && cur === offer) && shown(cur);
      if (dir && dir[0] && (!browsing || slides(cur))) { if (browsing) controlsUntil = Date.now() + 5000; return seek(v, dir[0], e); }
      if (dir) { // up or down brings up the player's own buttons
        take();
        if (!browsing || !on) return browse(v);
        controlsUntil = Date.now() + 5000; wakeControls(v);
        return move(dir);
      }
      if (e.key === 'Enter' && !on) { take(); return void (e.repeat || (v.paused ? v.play().catch(() => {}) : v.pause())); }
      if (e.key === 'Enter' && browsing) controlsUntil = Date.now() + 5000;
      if (e.key === 'Escape' && browsing) { take(); controlsUntil = 0; pending++; trying = false; return ring(); }
    }

    if (dir) {
      if (dir[0] && (isText(cur) && cur === document.activeElement && cur.value || slides(cur))) return;
      take(); return move(dir);
    }
    if (e.key === 'Enter' && e.repeat && isText(cur)) return take(); // still held from "Done", which must not send the form
    if (e.key === 'Enter' && cur?.isConnected && !isText(cur)) {
      take();
      if (e.repeat) return; // one press, one click
      if (cur.localName === 'iframe') return cur.focus();
      if (cur.localName === 'select') { try { return cur.showPicker(); } catch { return cur.focus(); } }
      return press(cur);
    }
    if (e.key === 'Escape') {
      if (hover) { take(); const el = hover.el; unhover(); return void (alive(el) && select(el)); }
      if (document.fullscreenElement) return void document.exitFullscreen();
      if (dialog()) return; // let the site close its own pop-up
      take();
      if (isText(cur)) cur.blur();
      history.back();
    }
  }, true);
  addEventListener('contextmenu', e => { if (active() && e.button !== 2) e.preventDefault(); }, true);
  // Mouse, touch or Tab moved the focus: carry on from there
  addEventListener('focusin', e => {
    const el = e.composedPath()[0];
    if (!active() || el === cur || !el.matches?.(CLICKABLE) || huge(el, el.getBoundingClientRect())) return;
    dim(); cur = el; more = false; lostAt = 0;
    if (field && field !== el && isText(el)) { edit(el); drawBoard(); } // code fields that jump to the next box by themselves
    mark = {el, name: name(el), r: el.getBoundingClientRect(), url: location.href};
    ring();
  }, true);
})();
