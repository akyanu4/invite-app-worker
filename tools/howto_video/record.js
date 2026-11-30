// Records the Quick Invitations web app (served by server.py on :8790) for the how-to video.
//   node record.js [times.json]   -> rec/frames/*.jpg + rec/timeline.json
// Same method as the Noor app guide: the phone (390x844 CSS px, deviceScaleFactor 2) is filmed with the DevTools
// screencast; each narration line's taps play against the narration clock (h.at), and compose.py shows, at narration
// time t, the frame filmed at (line's wall start + t - line start). Waiting in the app is shortened (2.5 s polls).
const { chromium } = require('/opt/npm-tools/node_modules/playwright');
const fs = require('fs'), path = require('path');
const BASE = 'http://127.0.0.1:8790';
const HERE = __dirname, OUT = path.join(HERE, 'rec'), FR = path.join(OUT, 'frames');
const times = JSON.parse(fs.readFileSync(path.join(HERE, process.argv[2] || 'times.json')));
fs.rmSync(OUT, { recursive: true, force: true }); fs.mkdirSync(FR, { recursive: true });
const sleep = ms => new Promise(r => setTimeout(r, ms));

const OVERLAY = () => {
  const css = `
    ::-webkit-scrollbar{display:none!important} *{scrollbar-width:none!important}
    .__tap{position:fixed;z-index:2147483647;pointer-events:none;border-radius:50%;transform:translate(-50%,-50%)}
    .__dot{width:34px;height:34px;background:rgba(255,255,255,.55);box-shadow:0 0 0 2px rgba(201,162,75,.9),0 3px 12px rgba(0,0,0,.35);animation:__d .75s ease-out forwards}
    .__rip{width:20px;height:20px;border:3px solid rgba(201,162,75,.95);background:rgba(201,162,75,.18);animation:__r .7s ease-out forwards}
    .__ring{position:fixed;z-index:2147483647;pointer-events:none;border:3px solid rgba(201,162,75,.95);border-radius:14px;box-shadow:0 0 0 6px rgba(201,162,75,.22);animation:__g 1.8s ease-in-out forwards}
    @keyframes __d{0%{opacity:0;transform:translate(-50%,-50%) scale(1.25)}18%{opacity:1;transform:translate(-50%,-50%) scale(.92)}65%{opacity:1}100%{opacity:0;transform:translate(-50%,-50%) scale(.9)}}
    @keyframes __r{0%{opacity:0;width:20px;height:20px}15%{opacity:1}100%{opacity:0;width:96px;height:96px}}
    @keyframes __g{0%{opacity:0}20%{opacity:1}75%{opacity:1}100%{opacity:0}}`;
  const add = () => { const s = document.createElement('style'); s.textContent = css; document.head.appendChild(s); };
  if (document.head) add(); else document.addEventListener('DOMContentLoaded', add);
  window.__tap = (x, y) => {
    const d = document.createElement('div'); d.className = '__tap __dot'; d.style.left = x + 'px'; d.style.top = y + 'px';
    const r = document.createElement('div'); r.className = '__tap __rip'; r.style.left = x + 'px'; r.style.top = y + 'px';
    document.body.appendChild(d); setTimeout(() => document.body.appendChild(r), 120);
    setTimeout(() => { d.remove(); r.remove(); }, 1000);
  };
  window.__ring = (x, y, w, h) => {
    const d = document.createElement('div'); d.className = '__ring';
    Object.assign(d.style, { left: (x - 5) + 'px', top: (y - 5) + 'px', width: (w + 10) + 'px', height: (h + 10) + 'px' });
    document.body.appendChild(d); setTimeout(() => d.remove(), 1900);
  };
  // the scrolling box of the current screen: the biggest visible element that can scroll
  window.__scroller = () => {
    let best = document.scrollingElement, area = 0;
    for (const e of document.querySelectorAll('div')) {
      const cs = getComputedStyle(e);
      if (!/(auto|scroll)/.test(cs.overflowY) || e.scrollHeight <= e.clientHeight + 4 || !e.offsetParent) continue;
      const r = e.getBoundingClientRect(), a = r.width * r.height;
      if (a > area) { area = a; best = e; }
    }
    return best;
  };
  window.__scroll = (el, to, ms) => new Promise(res => {
    const from = el.scrollTop, t0 = performance.now(), d = Math.max(0, Math.min(el.scrollHeight - el.clientHeight, to)) - from;
    if (Math.abs(d) < 1) return res();
    const step = () => { const f = Math.min(1, (performance.now() - t0) / ms), e = f < .5 ? 2 * f * f : 1 - Math.pow(-2 * f + 2, 2) / 2;
      el.scrollTop = from + d * e; if (f < 1) requestAnimationFrame(step); else res(); };
    requestAnimationFrame(step);
  });
  // no price in the film: drop "₹200" wherever the app shows it
  const clean = (root) => {
    const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    let trimNext = false;
    for (let n; (n = w.nextNode());) {
      if (trimNext && n.nodeValue.trim()) { n.nodeValue = n.nodeValue.replace(/^\s+/, ''); trimNext = false; }
      if (!n.nodeValue.includes('₹')) continue;
      if (/^\s*₹\s?\d[\d,]*(\.\d+)?\s*$/.test(n.nodeValue)) { n.nodeValue = ''; trimNext = true; continue; }  // the price alone between "Pay " and " by UPI"
      n.nodeValue = n.nodeValue.replace(/,?\s*₹\s?\d[\d,]*\s*to download\.?/g, '.').replace(/Pay\s*₹\s?\d[\d,]*\s*by UPI/g, 'Pay by UPI')
        .replace(/₹\s?\d[\d,]*(\.\d+)?/g, '').replace(/\.\./g, '.').replace(/ {2,}/g, ' ');
    }
  };
  const start = () => { clean(document.body); new MutationObserver(ms => ms.forEach(m => { m.addedNodes.forEach(n => n.nodeType === 1 ? clean(n) : n.nodeType === 3 && clean(n.parentNode || document.body)); if (m.type === 'characterData') clean(m.target.parentNode || document.body); })).observe(document.body, { childList: true, subtree: true, characterData: true }); };
  if (document.body) start(); else document.addEventListener('DOMContentLoaded', start);
  // waiting is shortened for the film: the app asks the server every 2.5 s instead of 15 s
  const st = window.setTimeout, si = window.setInterval;
  window.setTimeout = (f, ms, ...a) => st(f, ms === 15000 ? 2500 : ms, ...a);
  window.setInterval = (f, ms, ...a) => si(f, ms === 15000 ? 2500 : ms, ...a);
};

(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true,
    hasTouch: false, locale: 'en-IN', timezoneId: 'Asia/Kolkata',
    userAgent: 'Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Mobile Safari/537.36' });
  await ctx.addInitScript(OVERLAY);
  const page = await ctx.newPage();
  const errors = []; page.on('pageerror', e => errors.push(String(e)));
  await page.goto(BASE + '/', { waitUntil: 'networkidle' });
  await page.getByLabel(/QIN008/).first().waitFor({ timeout: 20000 });
  // the "Add to your home screen" tip was closed before (not part of the how-to)
  const tip = page.getByText(/Add to your home screen/).first();
  if (await tip.count()) { const x = page.getByLabel(/Close|Dismiss/).first(); if (await x.count()) await x.click().catch(() => {}); }
  await sleep(1500);

  const cdp = await ctx.newCDPSession(page);
  const frames = []; let n = 0;
  cdp.on('Page.screencastFrame', async f => {
    const file = String(n++).padStart(6, '0') + '.jpg';
    fs.writeFileSync(path.join(FR, file), Buffer.from(f.data, 'base64'));
    frames.push([file, f.metadata.timestamp]);
    try { await cdp.send('Page.screencastFrameAck', { sessionId: f.sessionId }); } catch (e) {}
  });
  await cdp.send('Page.startScreencast', { format: 'jpeg', quality: 92, maxWidth: 780, maxHeight: 1688, everyNthFrame: 1 });
  // keep frames coming while nothing moves: a 1 px element that changes every 100 ms
  await page.evaluate(() => { const d = document.createElement('div'); Object.assign(d.style, { position: 'fixed', left: 0, top: 0, width: '1px', height: '1px', zIndex: 2147483647, pointerEvents: 'none' }); document.body.appendChild(d); let k = 0; setInterval(() => { d.style.opacity = (k++ % 2) ? '0.011' : '0.01'; }, 100); });

  let seg = null;
  const h = {
    page, sleep,
    at: async u => { const t = seg.a + u * (seg.b - seg.a); const w = seg.wall + (t - seg.a) - Date.now() / 1000; if (w > 0) await sleep(w * 1000); else if (w < -0.3) console.warn(`  line ${seg.i + 1}: late by ${(-w).toFixed(2)}s`); },
    loc: s => typeof s === 'string' ? page.getByText(s, { exact: false }).first() : s,
    box: async s => { const l = h.loc(s); await l.waitFor({ state: 'visible', timeout: 8000 }); const b = await l.boundingBox(); if (!b) throw new Error('no box for ' + s); return b; },
    scrollTo: async (s, { off = 150, ms = 900 } = {}) => {
      const el = await h.loc(s).elementHandle();
      await page.evaluate(([el, off, ms]) => { const sc = window.__scroller(); const r = el.getBoundingClientRect();
        const top = sc === document.scrollingElement ? 0 : sc.getBoundingClientRect().top;
        return window.__scroll(sc, sc.scrollTop + r.top - top - off, ms); }, [el, off, ms]);
    },
    scrollBy: async (dy, ms = 900) => page.evaluate(([dy, ms]) => { const sc = window.__scroller(); return window.__scroll(sc, sc.scrollTop + dy, ms); }, [dy, ms]),
    reveal: async s => { const b = await h.box(s); if (b.y < 90 || b.y + b.height > 844 - 150) await h.scrollTo(s, { off: 260 }); },
    tap: async (s, { click = true, pre = 280, post = 350, reveal = true } = {}) => {
      if (reveal) await h.reveal(s);
      const b = await h.box(s), x = b.x + b.width / 2, y = b.y + b.height / 2;
      await page.evaluate(([x, y]) => window.__tap(x, y), [x, y]); await sleep(pre);
      if (click) await page.mouse.click(x, y);
      await sleep(post);
    },
    ring: async s => { const b = await h.box(s); await page.evaluate(b => window.__ring(b.x, b.y, b.width, b.height), b); },
  };

  const LINES = [
    // 1 welcome: the home screen, then down to the designs
    async () => { await h.at(0.45); await h.scrollBy(470, 1400); },
    // 2 pick a design: theme, function, or search by style number
    async () => { await h.at(0.12); await h.tap(page.getByRole('button', { name: 'Stories' }).first(), { reveal: false });
      await h.at(0.3); await h.tap(page.getByText('Nikah', { exact: true }).first(), { reveal: false });
      await h.at(0.55); await h.scrollTo(page.getByPlaceholder(/Search by style number/), { off: 220 });
      await h.tap(page.getByPlaceholder(/Search by style number/), { reveal: false });
      await page.getByPlaceholder(/Search by style number/).pressSequentially('QIN008', { delay: 140 }); },
    // 3 open it and switch colours
    async () => { await h.at(0.05); await h.tap(page.getByLabel(/QIN008 .*design/).first());
      await h.at(0.3); await h.ring(page.getByLabel(/Original version/).first());
      const dots = page.getByLabel(/ version, style QIN/);
      await h.at(0.45); await h.tap(dots.nth(1), { reveal: false });
      if (await dots.count() > 2) { await h.at(0.72); await h.tap(dots.nth(2), { reveal: false }); } },
    // 4 a story design: a picture for every function
    async () => { await h.at(0.05); await h.tap(page.getByLabel(/Original version/).first(), { reveal: false });
      await h.at(0.25); await h.scrollTo(page.getByText('Events: date, time and venue').first(), { off: 330, ms: 1200 });
      await h.at(0.5); await h.ring(page.getByText('Events: date, time and venue').first()); },
    // 5 let the AI read the printed card
    async () => { await h.at(0.05); await h.tap(page.getByText('Let AI read your printed card').first(), { reveal: false });
      await h.at(0.3); const [fc] = await Promise.all([page.waitForEvent('filechooser', { timeout: 6000 }), h.tap(page.getByText('From gallery').first())]);
      await fc.setFiles(path.join(HERE, 'media', 'card_photo.jpg'));
      await h.at(0.72); await h.ring(page.getByText('Most accurate').first()); },
    // 6 or type the details
    async () => { await h.at(0.0); await h.tap(page.getByLabel('Back').first(), { reveal: false });
      await h.at(0.1); await h.tap(page.getByText('Type the details').first(), { reveal: false });
      await h.at(0.22); await h.tap(page.getByText('Use example').first(), { reveal: false });
      await h.at(0.35); await h.scrollTo(page.getByText("Groom's short name").first(), { off: 140 });
      await h.ring(page.getByText("Groom's short name").first());
      await h.at(0.62); const ev = page.getByText('Add another event').first(); await h.scrollTo(ev, { off: 620, ms: 1300 }); },
    // 7 a dua, then the music
    async () => { await h.at(0.08); await h.scrollTo(page.getByText('Dua for the couple').first(), { off: 140 });
      await h.at(0.3); await h.tap(page.getByText('May Allah place love and mercy').first(), { reveal: false });
      await h.at(0.58); await h.scrollTo(page.getByText('Design’s own music').first(), { off: 200 });
      await h.at(0.75); await h.tap(page.getByText('Romantic', { exact: true }).first(), { reveal: false }); },
    // 8 lettering
    async () => { await h.at(0.05); await h.scrollTo(page.getByText('Lettering', { exact: true }).first(), { off: 110 });
      await h.at(0.25); await h.tap(page.getByLabel('Font style 3'), { reveal: false });
      await h.at(0.45); await h.tap(page.getByText('Larger', { exact: true }).first());
      await h.at(0.62); await h.tap(page.getByText('Higher', { exact: true }).first()); },
    // 9 the opening
    async () => { await h.at(0.05); await h.scrollTo(page.getByText('Opening', { exact: true }).last(), { off: 110 });
      await h.at(0.25); await h.tap(page.getByText('Black & gold envelope').first(), { reveal: false });
      await h.at(0.4); await h.scrollTo(page.getByText('Preview with sample names').first(), { off: 520, ms: 1100 }); },
    // 10 create the free preview
    async () => { await h.at(0.12); await h.tap(page.getByText('Create free preview').first(), { reveal: false }); },
    // 11 pay by UPI and send the transaction ID
    async () => { await page.getByText('Pay with a UPI app').first().waitFor({ timeout: 20000 });
      await h.at(0.25); await h.tap(page.getByText('Pay with a UPI app').first(), { click: false });
      await h.at(0.45); await h.tap(page.getByPlaceholder(/UTR/), { reveal: false });
      await page.getByPlaceholder(/UTR/).pressSequentially('412345678901', { delay: 70 });
      await h.at(0.7); await h.tap(page.getByText('Send for confirmation').first()); },
    // 12 download and share on WhatsApp
    async () => { await page.getByText('Share on WhatsApp').first().waitFor({ timeout: 20000 });
      await h.at(0.2); await h.tap(page.getByText('Download', { exact: true }).first(), { click: false });
      await h.at(0.6); await h.tap(page.getByText('Share on WhatsApp').first(), { click: false }); },
    // 13 closing
    async () => { await h.at(0.2); await h.ring(page.getByText('Unlocked').first()); },
  ];

  const timeline = [];
  for (let i = 0; i < times.length; i++) {
    const [a, b] = times[i];
    seg = { i, a, b, wall: Date.now() / 1000 };
    console.log(`line ${i + 1} (${(b - a).toFixed(1)} s)`);
    try { await LINES[i](h); } catch (e) { console.warn(`  line ${i + 1}: ${String(e).split('\n')[0]}`); }
    seg.u = 1; const w = seg.wall + (b - a) - Date.now() / 1000; if (w > 0) await sleep(w * 1000);
    timeline.push({ i, a, b, wall: seg.wall });
  }
  await sleep(500);
  await cdp.send('Page.stopScreencast');
  fs.writeFileSync(path.join(OUT, 'timeline.json'), JSON.stringify({ timeline, frames }, null, 1));
  if (errors.length) console.log('page errors:', errors.slice(0, 3));
  await browser.close();
})();
