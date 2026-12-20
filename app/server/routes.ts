import QRCode from 'qrcode';
import { createHash } from 'node:crypto';
import { captureError } from './sentry';
import { one, q } from './db';
import {
  HttpError,
  checkPassword,
  cloudinaryUploadSignature,
  env,
  hashPassword,
  hmacHex,
  totpOk,
  randomId,
  readToken,
  safeEqual,
  signToken,
} from './security';

const PRICE_CUSTOMER = () => Number(env('PRICE_CUSTOMER', '200'));
const PRICE_SHOP = () => Number(env('PRICE_SHOP', '50'));
const MAX_OPEN_PER_DEVICE = 5;
const emailHash = (e: string) => createHash('sha256').update('qi-free:' + e.toLowerCase()).digest('hex');
/** Launch offer: a customer's first video is free until this day (inclusive, India time). */
const FREE_FIRST_UNTIL = () => env('FREE_FIRST_UNTIL', '2027-02-28');
const freeOfferOpen = () => Date.now() <= new Date(`${FREE_FIRST_UNTIL()}T23:59:59+05:30`).getTime();
/** The public web key of the Firebase project that holds Google sign-in (same one Dargah Hub's page uses). */
const FIREBASE_API_KEY = () => env('FIREBASE_API_KEY', 'AIzaSyC2DoJUQfk2NAOvBuD8ION65l7JyHfMU1g');
const STUCK_MINUTES = 20;
const MAX_OPEN_PER_USER = 3; // a signed-in account: videos being made at the same time
const MAX_QUEUE = 80; // the whole queue: beyond this the site asks people to come back a little later
const WORKER_SILENT_MINUTES = 40; // the PC checks every 15 minutes when idle; longer than this means it is off

const json = (data: unknown, status = 200, cache = 'no-store') =>
  new Response(JSON.stringify(data), {
    status,
    headers: { 'content-type': 'application/json', 'cache-control': cache },
  });

/** The PC worker reported in (called on every check for work). */
async function workerSeen() {
  await q(
    `INSERT INTO worker_seen (id, seen_at) VALUES (1, now())
     ON CONFLICT (id) DO UPDATE SET seen_at = now()`
  ).catch(() => {});
}

/** Minutes since the worker last reported, or null if it never has. */
async function workerAgeMinutes(): Promise<number | null> {
  const r = await one("SELECT extract(epoch FROM (now() - seen_at)) / 60 AS m FROM worker_seen WHERE id = 1").catch(() => null);
  return r ? Math.round(Number(r.m)) : null;
}

async function body<T = any>(req: Request): Promise<T> {
  try {
    return (await req.json()) as T;
  } catch {
    throw new HttpError(400, 'The request was not valid JSON.');
  }
}

const str = (v: unknown, max = 200) => (typeof v === 'string' ? v.trim().slice(0, max) : '');
/** One Gmail is one person: a.b+x@gmail.com, ab@gmail.com and AB@googlemail.com are the same address. */
function canonEmail(v: string) {
  const [l0, d0] = v.trim().toLowerCase().split('@');
  const d = d0 === 'googlemail.com' ? 'gmail.com' : d0;
  const l = d === 'gmail.com' ? l0.split('+')[0].replace(/\./g, '') : l0;
  return `${l}@${d}`;
}
const normPhone = (v: unknown) => str(v, 20).replace(/[^\d+]/g, '');
/** The same Indian mobile written 98765 43210, 09876543210 or +91 98765 43210 is one number. */
const canonPhone = (v: unknown) => {
  const d = normPhone(v).replace(/\D/g, '');
  return d.length > 10 && /^(91|0)/.test(d) ? d.slice(-10) : d;
};

function publicUser(u: any) {
  const customer = u.kind === 'customer';
  return {
    id: u.id, phone: u.email ? '' : u.phone, email: u.email ?? '', name: u.name, shop_name: u.shop_name, city: u.city, status: u.status, ad: u.ad ?? null,
    kind: customer ? 'customer' : 'shop',
    free_available: customer && !u.free_used && freeOfferOpen(),
  };
}

export const REQUEST_KINDS = ['Wedding', 'Nikah', 'Engagement', 'Birthday', 'Baby shower', 'Anniversary', 'Housewarming', 'Business or event', 'Other'];
const LOGO_URL = /^https:\/\/res\.cloudinary\.com\/[^/]+\/image\/upload\/.*invites\/logos\//;
const CARD_URL = /^https:\/\/res\.cloudinary\.com\//;

/** The shop's end card as saved by the shop: only these fields, trimmed; a logo only from our own uploads. */
function cleanAd(x: any) {
  const logo = str(x?.logo_url, 500);
  return {
    enabled: x?.enabled === true,
    name: str(x?.name, 60),
    tagline: str(x?.tagline, 160),
    phone: str(x?.phone, 40),
    address: str(x?.address, 160),
    logo_url: LOGO_URL.test(logo) ? logo : '',
  };
}

/** Tells the owner on Telegram when a video needs a look (held or failed). Needs TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in
 *  Vercel; without them nothing is sent. A Telegram problem never stops the order from being saved. */
async function alertOwner(text: string) {
  await Promise.all([alertTelegram(text), alertEmail(text)]);
}

/** Email to the owner through a Gmail account, the same way the Noor-ul-Hasrat app does it (nodemailer + an app password).
 *  Vercel settings: GMAIL_USER, GMAIL_APP_PASSWORD, ADMIN_EMAIL (where the alert goes; default is GMAIL_USER). */
async function alertEmail(text: string): Promise<string> {
  return sendMail(env('ADMIN_EMAIL', '') || env('GMAIL_USER', ''), text.split('\n')[0].slice(0, 120), text);
}

/** Tells a signed-in customer that their video is ready (or made again, with the owner's note) and uses the note up. */
async function mailOrderReady(id: string) {
  const o = await one('SELECT u.email, u.name, o.remake_note FROM orders o JOIN users u ON u.id = o.user_id WHERE o.id = $1', [id]).catch(() => null);
  if (!o?.email) return;
  const site = env('PUBLIC_URL', 'https://quickinvitations.vercel.app');
  const note = String(o.remake_note || '').trim();
  const where = `Open ${site} and find it under Your videos on the home screen to watch it and share it on WhatsApp.`;
  const text = note
    ? `Assalamu alaikum ${o.name || ''},\n\n${note}\n\n${where}\n\nQuick Invitations`
    : `Assalamu alaikum ${o.name || ''},\n\nYour invitation video is ready. ${where}\n\nQuick Invitations`;
  await sendMail(o.email, note ? 'Your invitation video was made again' : 'Your invitation video is ready', text).catch(() => null);
  if (note) await q('UPDATE orders SET remake_note = NULL WHERE id = $1', [id]).catch(() => null);
}

async function sendMail(to: string, subject: string, text: string): Promise<string> {
  const user = env('GMAIL_USER', '');
  const pass = env('GMAIL_APP_PASSWORD', '').replace(/\s+/g, '');
  if (!user || !pass) return `GMAIL_USER and GMAIL_APP_PASSWORD are not set on the server (${user ? 'password missing' : 'user missing'}).`;
  try {
    const nodemailer = (await import('nodemailer')).default;
    const transport = nodemailer.createTransport({ host: 'smtp.gmail.com', port: 465, secure: true, auth: { user, pass } });
    await Promise.race([
      transport.sendMail({
        from: `"Quick Invitations" <${user}>`,
        to,
        subject,
        text: text.slice(0, 4000),
      }),
      new Promise((_, no) => setTimeout(() => no(new Error('mail timeout')), 8000)),
    ]);
    return '';
  } catch (e: any) {
    return `Gmail refused: ${String(e?.message || e).slice(0, 200)}`;
  }
}

async function alertTelegram(text: string) {
  const token = env('TELEGRAM_BOT_TOKEN', '');
  const chat = env('TELEGRAM_CHAT_ID', '');
  if (!token || !chat) return;
  try {
    await fetch(`https://api.telegram.org/bot${token}/sendMessage`, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ chat_id: chat, text: text.slice(0, 900), disable_web_page_preview: true }),
      signal: AbortSignal.timeout(6000),
    });
  } catch {
    /* ignore */
  }
}

async function alertOrder(kind: 'held' | 'failed', id: string, note: string) {
  const o = await one('SELECT template, category FROM orders WHERE id = $1', [id]).catch(() => null);
  const site = env('PUBLIC_URL', 'https://quickinvitations.vercel.app');
  const head = kind === 'held' ? 'Video held for a look' : 'Video failed';
  await alertOwner(
    `${head}\nOrder ${id.slice(-8)}${o ? ` · ${o.template} (${o.category})` : ''}\n${note || '-'}\n\nOpen ${site} > Account > Admin > ${kind === 'held' ? 'Held videos' : 'Orders'}`
  );
}

/** What the app may see about an order. The clean video link appears only after payment. */
function publicOrder(o: any, admin = false) {
  const paid = o.pay_status === 'paid';
  // a video held for a quality look ('review') is still "being made" to the customer until it is released
  const held = o.status === 'review' && !admin;
  return {
    id: o.id,
    category: o.category,
    template: o.template,
    status: held ? 'rendering' : o.status,
    error: held ? null : o.error,
    preview_url: held ? null : o.preview_url,
    final_url: held ? null : paid ? o.final_url : null,
    extracted: o.extracted,
    price: o.price,
    pay_status: o.pay_status,
    pay_note: o.pay_note,
    utr: o.utr,
    promo_code: o.promo_code,
    created_at: o.created_at,
  };
}

async function currentShop(req: Request) {
  const t = readToken(req);
  if (!t || t.role !== 'shop') return null;
  return one('SELECT * FROM users WHERE id = $1', [t.sub]);
}

function requireAdmin(req: Request) {
  const t = readToken(req);
  if (!t || t.role !== 'admin') throw new HttpError(401, 'Admin sign-in required.');
}

function requireWorker(req: Request) {
  const h = req.headers.get('authorization') || '';
  if (!h.startsWith('Bearer ') || !safeEqual(h.slice(7), env('WORKER_SECRET'))) throw new HttpError(401, 'Not the rendering PC.');
}

async function getOrder(id: string) {
  const o = await one('SELECT * FROM orders WHERE id = $1', [id]);
  if (!o) throw new HttpError(404, 'Order not found.');
  return o;
}

/** Which optional features are switched on: shown to the admin as a setup checklist. Each turns on by itself once its settings exist. */
function setupStatus() {
  const has = (...k: string[]) => k.every((n) => !!process.env[n]?.trim());
  return [
    { key: 'email', label: 'Email alerts (held and failed videos, ready notices)', on: has('GMAIL_USER', 'GMAIL_APP_PASSWORD'), needs: 'GMAIL_USER, GMAIL_APP_PASSWORD (optional ADMIN_EMAIL)' },
    { key: 'telegram', label: 'Telegram alerts', on: has('TELEGRAM_BOT_TOKEN', 'TELEGRAM_CHAT_ID'), needs: 'TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID' },
    { key: 'admin2fa', label: 'Admin two-step verification', on: has('ADMIN_TOTP_SECRET'), needs: 'ADMIN_TOTP_SECRET (a base32 secret from an authenticator app)' },
    { key: 'razorpay', label: 'Online payments (Razorpay)', on: has('RAZORPAY_KEY_ID', 'RAZORPAY_KEY_SECRET'), needs: 'RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET, RAZORPAY_WEBHOOK_SECRET' },
    { key: 'payments', label: 'Payments open to customers', on: env('PAYMENTS_OPEN', '0') === '1', needs: 'PAYMENTS_OPEN=1' },
    { key: 'sentry', label: 'Error tracking (Sentry)', on: has('SENTRY_DSN'), needs: 'SENTRY_DSN' },
    { key: 'whatsapp', label: '"Message us" button', on: has('CONTACT_WHATSAPP'), needs: 'CONTACT_WHATSAPP (digits only)' },
    { key: 'google', label: 'Google sign-in', on: true, needs: 'built in (shared Firebase project)' },
    { key: 'publicurl', label: 'Site address in emails', on: has('PUBLIC_URL'), needs: 'PUBLIC_URL (optional)' },
  ];
}

// ------------------------------------------------------------------------------------------ routes
export async function handle(req: Request): Promise<Response> {
  try {
    return await route(req);
  } catch (e) {
    if (e instanceof HttpError) return json({ error: e.message }, e.status);
    console.error(e);
    await captureError(e, `${req.method} ${new URL(req.url).pathname}`);
    return json({ error: 'Something went wrong on the server. Please try again.' }, 500);
  }
}

async function route(req: Request): Promise<Response> {
  const url = new URL(req.url);
  const parts = url.pathname.replace(/^\/api\/?/, '').split('/').filter(Boolean);
  const m = req.method;
  const [a, b, c, d] = parts;

  // ---- public
  if (m === 'GET' && a === 'config') {
    return json({
      prices: { customer: PRICE_CUSTOMER(), shop: PRICE_SHOP() },
      free_first: { until: FREE_FIRST_UNTIL(), open: freeOfferOpen() },
      upi: { vpa: env('UPI_VPA', ''), name: env('UPI_NAME', 'Quick Invitations') },
      // UPI is off until PAYMENTS_OPEN=1: people sign up for the free first video or send us a message instead
      google_signin: true,
      payments_open: env('PAYMENTS_OPEN', '0') === '1',
      admin_2fa: !!process.env.ADMIN_TOTP_SECRET?.trim(),
      razorpay_key: process.env.RAZORPAY_KEY_ID?.trim() && process.env.RAZORPAY_KEY_SECRET?.trim() ? process.env.RAZORPAY_KEY_ID.trim() : '',
      contact_whatsapp: env('CONTACT_WHATSAPP', '').replace(/\D/g, ''),
    });
  }
  if (m === 'GET' && a === 'health') {
    // for an uptime monitor: ?strict=1 answers 503 when videos are waiting and the PC has gone quiet
    const age = await workerAgeMinutes();
    const waiting = (await one("SELECT count(*)::int AS n FROM orders WHERE status = 'queued'"))?.n ?? 0;
    const silent = age === null || age > WORKER_SILENT_MINUTES;
    const bad = silent && waiting > 0;
    return json({ ok: !bad, worker_silent_minutes: age, waiting }, bad && new URL(req.url).searchParams.get('strict') ? 503 : 200);
  }
  if (m === 'GET' && a === 'catalog') {
    const row = await one('SELECT data, updated_at FROM catalog WHERE id = 1');
    // the design list changes rarely: let the network keep it for a few minutes instead of sending it again every visit
    return json(
      row ? { music: [], ...row.data, updated: row.updated_at } : { categories: [], templates: [], music: [] },
      200,
      'public, max-age=60, s-maxage=300, stale-while-revalidate=900'
    );
  }

  // ---- "Make me a special invitation": the contact form (no sign-in needed)
  if (m === 'POST' && a === 'requests' && !b) {
    const x = await body(req);
    if (str(x.website, 100)) return json({ ok: true }); // a hidden box only robots fill in: pretend it worked
    const kind = REQUEST_KINDS.includes(str(x.kind, 40)) ? str(x.kind, 40) : '';
    const name = str(x.name, 80);
    const phone = str(x.phone, 30);
    const email = str(x.email, 120);
    const details = str(x.details, 2000);
    if (!kind) throw new HttpError(400, 'Choose the type of invitation.');
    if (!name) throw new HttpError(400, 'Enter your name.');
    const digits = phone.replace(/\D/g, '');
    if (digits.length < 10 && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) throw new HttpError(400, 'Enter a mobile number or an email address so we can reach you.');
    if (email && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) throw new HttpError(400, 'That email address does not look right.');
    if (details.length < 15) throw new HttpError(400, 'Tell us a little more about what you want (names, place, style, anything special).');
    // not a mailbox flood: a few per contact per day and a ceiling for the whole site
    const mine = await one("SELECT count(*)::int AS n FROM custom_requests WHERE created_at > now() - interval '1 day' AND ((phone <> '' AND phone = $1) OR (email <> '' AND lower(email) = lower($2)))", [phone, email]);
    if ((mine?.n ?? 0) >= 3) throw new HttpError(429, 'We already have your requests. We will contact you soon.');
    const all = await one("SELECT count(*)::int AS n FROM custom_requests WHERE created_at > now() - interval '1 hour'");
    if ((all?.n ?? 0) >= 40) throw new HttpError(429, 'Many requests are coming in right now. Please try again in a little while.');
    const u = await currentShop(req).catch(() => null);
    const id = randomId('rq', 6);
    const pref = ['WhatsApp', 'Call', 'Email'].includes(str(x.contact_pref, 20)) ? str(x.contact_pref, 20) : '';
    await q(
      'INSERT INTO custom_requests (id, kind, name, phone, email, contact_pref, event_date, city, language, details, budget, user_id) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12)',
      [id, kind, name, phone, email, pref, str(x.event_date, 60), str(x.city, 80), str(x.language, 40), details, str(x.budget, 60), u?.id ?? null]
    );
    await alertOwner(
      `New custom invitation request: ${kind}\nFrom: ${name}${phone ? `, ${phone}` : ''}${email ? `, ${email}` : ''}${pref ? ` (prefers ${pref})` : ''}\n` +
        `${x.event_date ? `Date: ${str(x.event_date, 60)}\n` : ''}${x.city ? `City: ${str(x.city, 80)}\n` : ''}${x.language ? `Language: ${str(x.language, 40)}\n` : ''}${x.budget ? `Budget: ${str(x.budget, 60)}\n` : ''}\n${details}`
    ).catch(() => {});
    return json({ ok: true });
  }

  // ---- simple counts for the funnel (no personal data: a random device id and a short name)
  if (m === 'POST' && a === 'event') {
    const x = await body(req);
    const name = str(x.name, 24);
    if (['visit', 'design_open', 'preview_play', 'share'].includes(name)) {
      await q('INSERT INTO events (name, device) VALUES ($1, $2)', [name, str(x.device_id, 64)]).catch(() => {});
    }
    return json({ ok: true });
  }

  // ---- online payments (Razorpay): the order is marked paid only after the signature checks out
  if (m === 'POST' && a === 'orders' && b && c === 'razorpay' && !d) {
    const keyId = process.env.RAZORPAY_KEY_ID?.trim();
    const secret = process.env.RAZORPAY_KEY_SECRET?.trim();
    if (!keyId || !secret) throw new HttpError(404, 'Online payment is not switched on.');
    const o = await getOrder(b);
    if (o.pay_status === 'paid') throw new HttpError(400, 'This video is already paid.');
    if (!(o.price > 0)) throw new HttpError(400, 'Nothing to pay for this video.');
    const r = await fetch('https://api.razorpay.com/v1/orders', {
      method: 'POST',
      headers: { 'content-type': 'application/json', authorization: `Basic ${Buffer.from(`${keyId}:${secret}`).toString('base64')}` },
      body: JSON.stringify({ amount: Math.round(o.price * 100), currency: 'INR', receipt: o.id, notes: { order_id: o.id } }),
      signal: AbortSignal.timeout(10000),
    }).catch(() => null);
    const j: any = r && r.ok ? await r.json().catch(() => null) : null;
    if (!j?.id) throw new HttpError(502, 'The payment service did not answer. Try again in a moment.');
    return json({ key_id: keyId, razorpay_order_id: j.id, amount: j.amount, name: env('UPI_NAME', 'Quick Invitations') });
  }
  if (m === 'POST' && a === 'orders' && b && c === 'razorpay' && d === 'verify') {
    const secret = process.env.RAZORPAY_KEY_SECRET?.trim();
    if (!secret) throw new HttpError(404, 'Online payment is not switched on.');
    const x = await body(req);
    const orderId = str(x.razorpay_order_id, 60);
    const payId = str(x.razorpay_payment_id, 60);
    const sig = str(x.razorpay_signature, 128);
    if (!safeEqual(hmacHex(secret, `${orderId}|${payId}`), sig)) throw new HttpError(400, 'The payment could not be confirmed.');
    await q("UPDATE orders SET pay_status = 'paid', utr = $2, pay_note = 'Razorpay', updated_at = now() WHERE id = $1", [b, payId]);
    return json({ order: publicOrder(await getOrder(b)) });
  }
  if (m === 'POST' && a === 'pay' && b === 'razorpay') {
    // Razorpay tells us itself when a payment is captured (covers the customer closing the page early)
    const whs = process.env.RAZORPAY_WEBHOOK_SECRET?.trim();
    if (!whs) throw new HttpError(404, 'Not switched on.');
    const raw = await req.text();
    if (!safeEqual(hmacHex(whs, raw), req.headers.get('x-razorpay-signature') || '')) throw new HttpError(400, 'Bad signature.');
    const ev = JSON.parse(raw);
    const pay = ev?.payload?.payment?.entity;
    const oid = pay?.notes?.order_id;
    if (ev?.event === 'payment.captured' && oid && pay?.id) {
      await q("UPDATE orders SET pay_status = 'paid', utr = $2, pay_note = 'Razorpay', updated_at = now() WHERE id = $1 AND pay_status <> 'paid'", [String(oid), String(pay.id)]);
    }
    return json({ ok: true });
  }

  // ---- shopkeeper accounts
  if (m === 'POST' && a === 'auth' && b === 'signup') {
    const x = await body(req);
    const phone = normPhone(x.phone);
    const password = str(x.password, 100);
    const name = str(x.name, 80);
    const customer = x.kind === 'customer';
    if (customer) throw new HttpError(400, 'Customers sign up with their Google account. Tap "Continue with Google".');
    const shop = customer ? '' : str(x.shop_name, 120);
    if (phone.replace(/\D/g, '').length < 10) throw new HttpError(400, 'Enter a valid mobile number.');
    if (password.length < 6) throw new HttpError(400, 'Use a password of at least 6 characters.');
    if (customer ? !name : !name || !shop) throw new HttpError(400, customer ? 'Enter your name.' : 'Enter your name and shop name.');
    // customers are stored by their 10-digit number so one person cannot sign up twice for the free video
    const stored = customer ? canonPhone(phone) : phone;
    if (await one('SELECT id FROM users WHERE phone = $1 OR phone = $2', [phone, stored])) {
      throw new HttpError(409, 'This number is already registered. Sign in instead.');
    }
    const id = randomId('u');
    await q('INSERT INTO users (id, phone, name, shop_name, city, pass_hash, kind, status) VALUES ($1,$2,$3,$4,$5,$6,$7,$8)', [
      id, stored, name, shop, str(x.city, 80), hashPassword(password), customer ? 'customer' : 'shop', customer ? 'approved' : 'pending',
    ]);
    const u = await one('SELECT * FROM users WHERE id = $1', [id]);
    return json({ token: signToken({ sub: id, role: 'shop' }), user: publicUser(u) });
  }
  // a customer signs up or signs in with Google through Firebase (the same Firebase project as Noor-ul-Hasrat and Dargah Hub).
  // The browser sends the Firebase ID token; Google's own lookup confirms it and gives the verified Gmail address.
  if (m === 'POST' && a === 'auth' && b === 'google') {
    const x = await body(req);
    const r = await fetch(`https://identitytoolkit.googleapis.com/v1/accounts:lookup?key=${encodeURIComponent(FIREBASE_API_KEY())}`, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ idToken: str(x.credential, 4000) }),
      signal: AbortSignal.timeout(8000),
    }).catch(() => null);
    const t: any = r && r.ok ? (await r.json().catch(() => null))?.users?.[0] : null;
    const viaGoogle = !!t?.providerUserInfo?.some((p: any) => p.providerId === 'google.com');
    if (!t || !viaGoogle || t.emailVerified !== true || !/^[^@\s]+@[^@\s]+$/.test(String(t.email ?? ''))) {
      throw new HttpError(401, 'Google could not confirm this sign-in. Try again.');
    }
    const key = canonEmail(String(t.email));
    let u = await one('SELECT * FROM users WHERE email = $1', [key]);
    if (!u) {
      const id = randomId('u');
      // someone who deleted their account after using the free video does not get it again
      const usedBefore = await one('SELECT h FROM free_used_hashes WHERE h = $1', [emailHash(key)]);
      await q(
        "INSERT INTO users (id, phone, name, shop_name, city, pass_hash, kind, status, email, free_used) VALUES ($1,$2,$3,'','',$4,'customer','approved',$5,$6)",
        [id, `g:${key}`, str(t.displayName, 80) || key.split('@')[0], hashPassword(randomId('x')), key, !!usedBefore]
      );
      u = await one('SELECT * FROM users WHERE id = $1', [id]);
    }
    if (!u) throw new HttpError(500, 'Could not create the account.');
    return json({ token: signToken({ sub: u.id, role: 'shop' }), user: publicUser(u) });
  }
  if (m === 'POST' && a === 'auth' && b === 'login') {
    const x = await body(req);
    const u = await one('SELECT * FROM users WHERE phone = $1 OR (kind = $3 AND phone = $2) ORDER BY (phone = $1) DESC LIMIT 1',
      [normPhone(x.phone), canonPhone(x.phone), 'customer']);
    if (!u || !checkPassword(str(x.password, 100), u.pass_hash)) throw new HttpError(401, 'Mobile number or password is incorrect.');
    return json({ token: signToken({ sub: u.id, role: 'shop' }), user: publicUser(u) });
  }
  if (m === 'POST' && a === 'auth' && b === 'ad') {
    const u = await currentShop(req);
    if (!u) throw new HttpError(401, 'Not signed in.');
    if (u.kind === 'customer') throw new HttpError(403, 'Only shops can add a card at the end of videos.');
    const ad = cleanAd(await body(req));
    if (ad.enabled && !ad.name) throw new HttpError(400, 'Enter the name to show at the end of your videos.');
    await q('UPDATE users SET ad = $2 WHERE id = $1', [u.id, JSON.stringify(ad)]);
    return json({ user: publicUser(await one('SELECT * FROM users WHERE id = $1', [u.id])) });
  }
  if (m === 'POST' && a === 'auth' && b === 'delete') {
    // the person asks us to forget them: their details and everything they ordered; only a one-way hash stays,
    // so a used free video cannot be claimed again by signing up again
    const u = await currentShop(req);
    if (!u) throw new HttpError(401, 'Not signed in.');
    if (u.email && u.free_used) await q('INSERT INTO free_used_hashes (h) VALUES ($1) ON CONFLICT DO NOTHING', [emailHash(u.email)]);
    await q('DELETE FROM orders WHERE user_id = $1', [u.id]);
    await q(
      "UPDATE users SET name = 'Deleted account', phone = 'deleted:' || id, shop_name = '', city = '', ad = NULL, email = NULL, status = 'rejected', pass_hash = '' WHERE id = $1",
      [u.id]
    );
    return json({ ok: true });
  }
  if (m === 'GET' && a === 'auth' && b === 'me') {
    const u = await currentShop(req);
    if (!u) throw new HttpError(401, 'Not signed in.');
    return json({ user: publicUser(u) });
  }
  if (m === 'POST' && a === 'admin' && b === 'login') {
    const x = await body(req);
    if (!safeEqual(str(x.password, 200), env('ADMIN_PASSWORD'))) throw new HttpError(401, 'Wrong admin password.');
    const totp = process.env.ADMIN_TOTP_SECRET?.trim();
    if (totp && !totpOk(totp, str(x.code, 12))) throw new HttpError(401, 'Enter the 6-digit code from your authenticator app.');
    return json({ token: signToken({ sub: 'admin', role: 'admin' }, 14) });
  }

  // ---- card photo upload (signed by the server, so no upload preset is needed)
  if (m === 'POST' && a === 'upload' && b === 'sign') {
    const x = await body(req).catch(() => ({}) as Record<string, unknown>);
    // kind "music": a customer's own song (uploaded as a Cloudinary video/audio file)
    if (x.kind === 'music') return json(cloudinaryUploadSignature(`invites/songs/${randomId('song', 12)}`));
    // kind "logo": a shop's logo for the card at the end of its videos
    if (x.kind === 'logo') return json(cloudinaryUploadSignature(`invites/logos/${randomId('logo', 12)}`));
    return json(cloudinaryUploadSignature(`invites/cards/${randomId('card', 12)}`));
  }

  // ---- orders
  if (m === 'POST' && a === 'orders' && !b) {
    const x = await body(req);
    const device = str(x.device_id, 64);
    const category = str(x.category, 40);
    const template = str(x.template, 60);
    if (!category || !template) throw new HttpError(400, 'Choose a design first.');
    // one card photo, or several (e.g. a separate Nikah card and Valima card), read together
    const cardUrls = (Array.isArray(x.card_image_urls) ? x.card_image_urls : [x.card_image_url])
      .map((v: unknown) => str(v, 500)).filter(Boolean).slice(0, 4);
    if (cardUrls.some((u: string) => !CARD_URL.test(u))) throw new HttpError(400, 'Card photo must be uploaded through the app.');
    const cardUrl = cardUrls[0] ?? '';
    const fields = typeof x.fields === 'object' && x.fields ? x.fields : {};
    const events = Array.isArray(x.events) ? x.events.slice(0, 6) : [];
    if (!cardUrl && !Object.values(fields).some((v) => typeof v === 'string' && v.trim())) {
      throw new HttpError(400, 'Fill in the details or add a card photo.');
    }
    if (device) {
      const open = await one("SELECT count(*)::int AS n FROM orders WHERE device_id = $1 AND status IN ('queued','rendering')", [device]);
      if ((open?.n ?? 0) >= MAX_OPEN_PER_DEVICE) throw new HttpError(429, 'You already have several videos being made. Wait for them to finish.');
    }
    const shop = await currentShop(req);
    if (shop) {
      const mine = await one("SELECT count(*)::int AS n FROM orders WHERE user_id = $1 AND status IN ('queued','rendering')", [shop.id]);
      if ((mine?.n ?? 0) >= MAX_OPEN_PER_USER) throw new HttpError(429, 'You already have videos being made. Wait for them to finish, then make the next one.');
    }
    const backlog = await one("SELECT count(*)::int AS n FROM orders WHERE status IN ('queued','rendering')");
    if ((backlog?.n ?? 0) >= MAX_QUEUE) throw new HttpError(503, 'We are very busy right now. Please try again in a little while.');
    const isShop = !!shop && shop.kind !== 'customer';
    const price = isShop && shop.status === 'approved' ? PRICE_SHOP() : PRICE_CUSTOMER();
    const id = randomId('inv', 12);
    const ai = x.ai_quality === 'approximate' ? 'approximate' : 'accurate';
    // music: a track from the library (music_id), the customer's own upload (music_url), or the design's own
    const musicId = /^[a-z0-9_-]{1,40}$/.test(str(x.music_id, 40)) ? str(x.music_id, 40) : undefined;
    const musicUrl = str(x.music_url, 500);
    if (musicUrl && !/^https:\/\/res\.cloudinary\.com\/[^/]+\/video\/upload\/.*invites\/songs\//.test(musicUrl)) {
      throw new HttpError(400, 'Songs must be uploaded through the app.');
    }
    // lettering: the customer's font style (one of six), text size and position; anything else is ignored
    const ts = typeof x.text_style === 'object' && x.text_style ? x.text_style : {};
    const textStyle = {
      font: Number.isInteger(ts.font) && ts.font >= 0 && ts.font < 7 ? ts.font : undefined, // the seven lettering styles
      size: ['smaller', 'normal', 'larger'].includes(ts.size) ? ts.size : 'normal',
      position: ['higher', 'auto', 'lower'].includes(ts.position) ? ts.position : 'auto',
    };
    // the opening the customer picked (the worker knows these by name); anything else = the design's own
    const OPENINGS = ['envelope', 'velvetbox', 'haveli', 'hallcard', 'bismillah', 'curtain', 'shutters', 'scroll', 'jaali', 'petals',
      'bluepetals', 'lanterns', 'golddust', 'giftbox', 'none'];
    const opening = OPENINGS.includes(str(x.opening, 20)) ? str(x.opening, 20) : undefined;
    // a signed-in shop that turned on its end card gets it on every video it makes
    const ad = isShop && shop.status !== 'rejected' && shop.ad?.enabled && shop.ad?.name ? cleanAd(shop.ad) : undefined;
    const job = {
      id, category, template, fields, events, card_image_url: cardUrl || undefined, ai_quality: ai, opening,
      card_image_urls: cardUrls.length > 1 ? cardUrls : undefined,
      shop_ad: ad ? { name: ad.name, tagline: ad.tagline, phone: ad.phone, address: ad.address, logo_url: ad.logo_url } : undefined,
      music_id: musicUrl ? undefined : musicId, music_url: musicUrl || undefined,
      text_style: textStyle.font === undefined && textStyle.size === 'normal' && textStyle.position === 'auto'
        ? undefined : textStyle,
    };
    await q(
      'INSERT INTO orders (id, user_id, device_id, category, template, ai_quality, job, price) VALUES ($1,$2,$3,$4,$5,$6,$7,$8)',
      [id, shop?.id ?? null, device, category, template, ai, JSON.stringify(job), price]
    );
    // launch offer: a signed-in customer's first video is free (once per number, and once per phone)
    if (shop?.kind === 'customer' && !shop.free_used && freeOfferOpen()) {
      const sameDevice = device ? await one("SELECT id FROM orders WHERE device_id = $1 AND promo_code = 'FIRSTFREE' LIMIT 1", [device]) : null;
      if (!sameDevice) {
        const claimed = await one('UPDATE users SET free_used = true WHERE id = $1 AND free_used = false RETURNING id', [shop.id]);
        if (claimed) {
          await q("UPDATE orders SET price = 0, pay_status = 'paid', promo_code = 'FIRSTFREE', updated_at = now() WHERE id = $1", [id]);
        }
      }
    }
    // the PC that makes the videos has gone quiet: tell the owner (at most once an hour)
    workerAgeMinutes()
      .then(async (age) => {
        if (age !== null && age <= WORKER_SILENT_MINUTES) return;
        const fresh = await one(
          `INSERT INTO worker_seen (id, seen_at, alerted_at) VALUES (1, now() - interval '1 day', now())
           ON CONFLICT (id) DO UPDATE SET alerted_at = now()
           WHERE worker_seen.alerted_at IS NULL OR worker_seen.alerted_at < now() - interval '1 hour' RETURNING id`
        );
        if (fresh) await alertOwner(`The video PC looks off\nA new order came in but the worker has not reported for ${age === null ? 'a long time' : age + ' minutes'}.\nTurn the PC on and open the worker.`);
      })
      .catch(() => {});
    return json({ order: publicOrder(await getOrder(id)) });
  }
  if (m === 'GET' && a === 'orders' && b && !c) {
    const o = await getOrder(b);
    const out: Record<string, unknown> = publicOrder(o);
    if (o.status === 'queued') {
      const r = await one(
        "SELECT count(*) AS n FROM orders WHERE status IN ('queued', 'rendering') AND created_at <= $1",
        [o.created_at]
      );
      out.queue_position = Number(r?.n ?? 1);
    }
    return json({ order: out });
  }
  if (m === 'POST' && a === 'orders' && b && c === 'promo') {
    const x = await body(req);
    const o = await getOrder(b);
    if (o.pay_status === 'paid') return json({ order: publicOrder(o) });
    const code = str(x.code, 40).toUpperCase();
    const p = await one('SELECT * FROM promo_codes WHERE code = $1', [code]);
    const valid =
      p && p.active && (!p.expires_at || new Date(p.expires_at) > new Date()) && (p.max_uses == null || p.used < p.max_uses);
    if (!valid) throw new HttpError(400, 'This promo code is not valid or has expired.');
    // claim one use atomically so a limited code can't be over-used
    const claimed = await one(
      'UPDATE promo_codes SET used = used + 1 WHERE code = $1 AND (max_uses IS NULL OR used < max_uses) RETURNING discount_pct',
      [code]
    );
    if (!claimed) throw new HttpError(400, 'This promo code has been fully used.');
    const newPrice = Math.max(0, Math.round((o.price * (100 - claimed.discount_pct)) / 100));
    await q(
      "UPDATE orders SET price = $2, promo_code = $3, pay_status = CASE WHEN $2 = 0 THEN 'paid' ELSE pay_status END, pay_note = NULL, updated_at = now() WHERE id = $1",
      [b, newPrice, code]
    );
    return json({ order: publicOrder(await getOrder(b)) });
  }
  if (m === 'POST' && a === 'orders' && b && c === 'utr') {
    const x = await body(req);
    const utr = str(x.utr, 30).replace(/\s/g, '');
    if (!/^[A-Za-z0-9]{8,22}$/.test(utr)) throw new HttpError(400, 'Enter the UPI transaction ID (UTR) from your payment app, usually 12 digits.');
    const o = await getOrder(b);
    if (o.pay_status === 'paid') return json({ order: publicOrder(o) });
    const dup = await one("SELECT id FROM orders WHERE utr = $1 AND id <> $2 AND pay_status IN ('submitted','paid')", [utr, b]);
    if (dup) throw new HttpError(409, 'This transaction ID was already used for another video.');
    await q("UPDATE orders SET utr = $2, pay_status = 'submitted', pay_note = NULL, updated_at = now() WHERE id = $1", [b, utr]);
    return json({ order: publicOrder(await getOrder(b)) });
  }
  if (m === 'GET' && a === 'orders' && b && c === 'qr') {
    const o = await getOrder(b);
    const vpa = env('UPI_VPA');
    const upi = `upi://pay?pa=${encodeURIComponent(vpa)}&pn=${encodeURIComponent(env('UPI_NAME', 'Quick Invitations'))}&am=${o.price}.00&cu=INR&tn=${encodeURIComponent('Invitation ' + o.id.slice(-8))}`;
    const png = await QRCode.toBuffer(upi, { width: 480, margin: 1, color: { dark: '#24191B', light: '#FFFFFF' } });
    return new Response(new Uint8Array(png), { headers: { 'content-type': 'image/png', 'cache-control': 'no-store' } });
  }

  // ---- admin
  if (a === 'admin') {
    requireAdmin(req);
    if (m === 'GET' && b === 'setup') {
      return json({ items: setupStatus() });
    }
    if (m === 'GET' && b === 'funnel') {
      const ev = await q("SELECT name, count(*)::int AS n, count(DISTINCT device)::int AS people FROM events WHERE at > now() - interval '30 days' GROUP BY name");
      const o = await one("SELECT count(*)::int AS orders, count(*) FILTER (WHERE pay_status = 'paid')::int AS paid, count(*) FILTER (WHERE status = 'ready')::int AS ready FROM orders WHERE created_at > now() - interval '30 days'");
      const by = (n: string) => ev.find((r: any) => r.name === n) ?? { n: 0, people: 0 };
      return json({
        days: 30,
        visits: by('visit').people,
        designs_opened: by('design_open').people,
        previews_played: by('preview_play').people,
        shared: by('share').people,
        orders: o?.orders ?? 0,
        paid_or_free: o?.paid ?? 0,
        videos_ready: o?.ready ?? 0,
      });
    }
    if (m === 'POST' && b === 'test-alert') {
      const mail = await alertEmail('Test from Quick Invitations\nIf you read this, alerts for held videos reach this inbox.');
      await alertTelegram('Test from Quick Invitations: alerts for held videos reach this chat.');
      return json({ email: mail || 'sent', to: env('ADMIN_EMAIL', '') || env('GMAIL_USER', '') || '(none)' });
    }
    if (m === 'GET' && b === 'requests') {
      return json({ items: await q('SELECT * FROM custom_requests ORDER BY CASE status WHEN \'new\' THEN 0 ELSE 1 END, created_at DESC LIMIT 200') });
    }
    if (m === 'POST' && b === 'requests' && c) {
      const x = await body(req);
      const st = ['new', 'contacted', 'done'].includes(str(x.status, 12)) ? str(x.status, 12) : 'new';
      await q('UPDATE custom_requests SET status = $2, note = COALESCE($3, note) WHERE id = $1', [c, st, typeof x.note === 'string' ? x.note.slice(0, 500) : null]);
      return json({ ok: true });
    }
    if (m === 'GET' && b === 'summary') {
      const [held, payments, shops, promos, orders] = await Promise.all([
        q("SELECT * FROM orders WHERE status = 'review' ORDER BY updated_at"),
        q("SELECT * FROM orders WHERE pay_status = 'submitted' ORDER BY updated_at"),
        q("SELECT * FROM users WHERE kind = 'shop' ORDER BY CASE status WHEN 'pending' THEN 0 ELSE 1 END, created_at DESC LIMIT 200"),
        q('SELECT * FROM promo_codes ORDER BY created_at DESC LIMIT 200'),
        q('SELECT * FROM orders ORDER BY created_at DESC LIMIT 50'),
      ]);
      const view = (o: any) => ({ ...publicOrder({ ...o, pay_status: 'paid' }, true), pay_status: o.pay_status, user_id: o.user_id });
      return json({
        worker_silent_minutes: await workerAgeMinutes(),
        requests_new: (await one("SELECT count(*)::int AS n FROM custom_requests WHERE status = 'new'"))?.n ?? 0,
        held: held.map(view),
        payments: payments.map(view),
        shops: shops.map(publicUser),
        promos,
        orders: orders.map(view),
      });
    }
    if (m === 'POST' && b === 'payments' && c) {
      const x = await body(req);
      if (x.approve) await q("UPDATE orders SET pay_status = 'paid', pay_note = NULL, updated_at = now() WHERE id = $1", [c]);
      else
        await q("UPDATE orders SET pay_status = 'rejected', pay_note = $2, updated_at = now() WHERE id = $1", [
          c,
          str(x.note, 200) || 'Payment not found. Check the transaction ID and try again.',
        ]);
      return json({ ok: true });
    }
    if (m === 'POST' && b === 'orders' && c && (d === 'release' || d === 'remake')) {
      // a held video: send it to the customer as it is, or make it again (e.g. after a fix on the PC)
      if (d === 'release') {
        const r = await q("UPDATE orders SET status = 'ready', error = NULL, updated_at = now() WHERE id = $1 AND status = 'review' RETURNING id", [c]);
        if (r.length) await mailOrderReady(c);
      } else {
        const x = await body(req).catch(() => ({} as any));
        const note = str(x?.note, 400).trim();
        // the shop's end card as it is saved now (a corrected tagline, a new logo), not as it was when the order was placed
        const row = await one('SELECT o.job, o.extracted, u.kind, u.status, u.ad FROM orders o LEFT JOIN users u ON u.id = o.user_id WHERE o.id = $1', [c]).catch(() => null);
        let job: any = row?.job ?? null;
        if (job && row.kind && row.kind !== 'customer' && row.status !== 'rejected' && row.ad?.enabled && row.ad?.name) {
          const ad = cleanAd(row.ad);
          job = { ...job, shop_ad: { name: ad.name, tagline: ad.tagline, phone: ad.phone, address: ad.address, logo_url: ad.logo_url } };
        }
        // details corrected by the admin: used as they are, the card photo is not read again
        if (job && x?.fields && typeof x.fields === 'object') {
          const fields: Record<string, string> = {};
          for (const [k, v] of Object.entries(x.fields as Record<string, unknown>)) if (typeof v === 'string' && /^[a-z0-9_]{1,40}$/.test(k)) fields[k] = str(v, 400);
          const events = Array.isArray(x.events)
            ? (x.events as any[]).slice(0, 8).map((e) => Object.fromEntries(Object.entries(e || {}).filter(([k, v]) => typeof v === 'string' && /^[a-z0-9_]{1,40}$/.test(k)).map(([k, v]) => [k, str(v, 200)])))
            : job.events;
          job = { ...job, fields, events, skip_card_reading: true };
        }
        // the card photo is read once: a later make (another design or song, a corrected end card) reuses what was
        // read, unless the admin asks for a new reading
        let keepExtracted: string | null = null;
        if (job && !(x?.fields && typeof x.fields === 'object') && x?.reread !== true && row?.extracted?.fields) {
          job = { ...job, fields: row.extracted.fields, events: row.extracted.events ?? job.events, skip_card_reading: true };
        } else if (job && x?.fields && typeof x.fields === 'object') {
          keepExtracted = JSON.stringify({ fields: job.fields, events: job.events }); // the corrected details are the details from now on
        }
        // another design or song for the same details
        let template: string | null = null;
        if (job && /^[a-z0-9_]{1,60}$/.test(str(x?.template, 60))) {
          template = str(x.template, 60);
          job = { ...job, template };
        }
        if (job && typeof x?.music_url === 'string' && x.music_url) {
          const u = str(x.music_url, 500);
          if (!/^https:\/\/res\.cloudinary\.com\/[^/]+\/video\/upload\/.*invites\/songs\//.test(u)) throw new HttpError(400, 'Songs must be uploaded through the app.');
          job = { ...job, music_url: u, music_id: undefined };
        } else if (job && typeof x?.music_id === 'string') {
          const m = str(x.music_id, 40);
          // '' = the design's own music; an uploaded song of the customer is dropped when another track is chosen
          job = { ...job, music_id: /^[a-z0-9_-]{1,40}$/.test(m) ? m : undefined, music_url: undefined };
        }
        const freshJob: string | null = job ? JSON.stringify(job) : null;
        await q(
          "UPDATE orders SET status = 'queued', preview_url = NULL, final_url = NULL, error = NULL, remake_note = $2, job = COALESCE($3::jsonb, job), template = COALESCE($4, template), extracted = COALESCE($5::jsonb, extracted), created_at = now(), updated_at = now() WHERE id = $1 AND status IN ('review', 'failed', 'ready')",
          [c, note || null, freshJob, template, keepExtracted]
        );
      }
      return json({ ok: true });
    }
    if (m === 'POST' && b === 'orders' && c && d === 'move') {
      // an order placed under the wrong account: give it to the right shop (its end card follows on Make again)
      const x = await body(req);
      const shop = await one('SELECT id, kind FROM users WHERE id = $1', [str(x?.shop_id, 40)]);
      if (!shop || shop.kind === 'customer') throw new HttpError(404, 'Shop not found.');
      await q('UPDATE orders SET user_id = $2, updated_at = now() WHERE id = $1', [c, shop.id]);
      return json({ ok: true });
    }
    if (m === 'POST' && b === 'shops' && c && d === 'delete') {
      // remove a shop we do not need, with its finished orders; never while one of its orders is being made or waits for release
      const u = await one('SELECT id, kind FROM users WHERE id = $1', [c]);
      if (!u || u.kind === 'customer') throw new HttpError(404, 'Shop not found.');
      const busy = await one("SELECT count(*)::int AS n FROM orders WHERE user_id = $1 AND status IN ('queued','rendering','review')", [c]);
      if (busy?.n) throw new HttpError(409, `This shop has ${busy.n} order(s) in progress or held. Wait until they are done, then delete it.`);
      await q('DELETE FROM orders WHERE user_id = $1', [c]);
      await q('UPDATE custom_requests SET user_id = NULL WHERE user_id = $1', [c]).catch(() => null);
      await q('DELETE FROM users WHERE id = $1', [c]);
      return json({ ok: true });
    }
    if (m === 'POST' && b === 'shops' && c && d === 'ad') {
      // the owner corrects a shop's end card (name, line about them, phone, address); the logo and on/off too; left out, they stay as the shop set them
      const x = await body(req);
      const u = await one('SELECT * FROM users WHERE id = $1', [c]);
      if (!u || u.kind === 'customer') throw new HttpError(404, 'Shop not found.');
      const old = u.ad || {};
      const ad = cleanAd({
        ...old,
        name: x.name ?? old.name,
        tagline: x.tagline ?? old.tagline,
        phone: x.phone ?? old.phone,
        address: x.address ?? old.address,
        enabled: typeof x.enabled === 'boolean' ? x.enabled : old.enabled,
        logo_url: typeof x.logo_url === 'string' ? x.logo_url : old.logo_url,
      });
      if (ad.enabled && !ad.name) throw new HttpError(400, 'Enter the name to show at the end of the videos.');
      await q('UPDATE users SET ad = $2 WHERE id = $1', [c, JSON.stringify(ad)]);
      return json({ ok: true });
    }
    if (m === 'POST' && b === 'shops' && c) {
      const x = await body(req);
      await q('UPDATE users SET status = $2 WHERE id = $1', [c, x.approve ? 'approved' : 'rejected']);
      return json({ ok: true });
    }
    if (m === 'POST' && b === 'promos' && !c) {
      const x = await body(req);
      const code = str(x.code, 40).toUpperCase().replace(/[^A-Z0-9_-]/g, '');
      if (code.length < 3) throw new HttpError(400, 'Use at least 3 letters or numbers for the code.');
      const pct = Math.min(100, Math.max(1, Number(x.discount_pct ?? 100) || 100));
      const maxUses = x.max_uses ? Math.max(1, Number(x.max_uses)) : null;
      const expires = str(x.expires_at, 30) || null;
      await q(
        'INSERT INTO promo_codes (code, discount_pct, max_uses, expires_at, note) VALUES ($1,$2,$3,$4,$5) ON CONFLICT (code) DO UPDATE SET discount_pct = $2, max_uses = $3, expires_at = $4, note = $5, active = true',
        [code, pct, maxUses, expires, str(x.note, 120)]
      );
      return json({ ok: true });
    }
    if (m === 'POST' && b === 'promos' && c && d === 'active') {
      const x = await body(req);
      await q('UPDATE promo_codes SET active = $2 WHERE code = $1', [c, !!x.active]);
      return json({ ok: true });
    }
  }

  // ---- rendering PC
  if (a === 'worker') {
    requireWorker(req);
    if (m === 'POST' && b === 'next') {
      await workerSeen();
      // jobs stuck "rendering" (PC turned off mid-job) go back to the queue
      await q(`UPDATE orders SET status = 'queued' WHERE status = 'rendering' AND started_at < now() - interval '${STUCK_MINUTES} minutes'`);
      const o = await one(
        `UPDATE orders SET status = 'rendering', started_at = now(), updated_at = now()
         WHERE id = (SELECT id FROM orders WHERE status = 'queued' ORDER BY created_at LIMIT 1 FOR UPDATE SKIP LOCKED)
         RETURNING id, job`
      );
      return json({ job: o ? o.job : null });
    }
    if (m === 'POST' && b === 'relink') {
      // only swaps the video addresses of an existing order (e.g. after moving the files to another storage);
      // the order's status is not touched and no e-mail is sent
      const x = await body(req);
      await q(
        'UPDATE orders SET preview_url = COALESCE($2, preview_url), final_url = COALESCE($3, final_url) WHERE id = $1',
        [str(x.id, 64), x.preview_url ? str(x.preview_url, 500) : null, x.final_url ? str(x.final_url, 500) : null]
      );
      return json({ ok: true });
    }
    if (m === 'POST' && b === 'complete') {
      const x = await body(req);
      // hold: the quality check found something it could not fix (words on flowers, overlapping lines...);
      // the video waits in the admin's "Held videos" with the reasons until it is released or made again
      await q(
        "UPDATE orders SET status = $5, preview_url = $2, final_url = $3, extracted = COALESCE($4::jsonb, extracted), error = $6, updated_at = now() WHERE id = $1",
        [
          str(x.id, 64),
          str(x.preview_url, 500),
          str(x.final_url, 500),
          x.extracted ? JSON.stringify(x.extracted) : null,
          x.hold ? 'review' : 'ready',
          x.hold ? str(x.review_note, 500) || 'Held for a quality look' : null,
        ]
      );
      if (x.hold) await alertOrder('held', str(x.id, 64), str(x.review_note, 500) || 'Held for a quality look');
      else {
        // the customer signed in with Google: tell them the video is ready (with the owner's note if it was made again)
        await mailOrderReady(str(x.id, 64));
      }
      return json({ ok: true });
    }
    if (m === 'POST' && b === 'fail') {
      const x = await body(req);
      await q("UPDATE orders SET status = 'failed', error = $2, updated_at = now() WHERE id = $1", [str(x.id, 64), str(x.error, 500)]);
      await alertOrder('failed', str(x.id, 64), str(x.error, 500));
      return json({ ok: true });
    }
    if (m === 'POST' && b === 'catalog') {
      const x = await body(req);
      await q(
        'INSERT INTO catalog (id, data, updated_at) VALUES (1, $1, now()) ON CONFLICT (id) DO UPDATE SET data = $1, updated_at = now()',
        [JSON.stringify({ categories: x.categories ?? [], templates: x.templates ?? [], music: x.music ?? [] })]
      );
      return json({ ok: true });
    }
  }

  throw new HttpError(404, 'Not found.');
}
