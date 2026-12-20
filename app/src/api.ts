import { Platform } from 'react-native';
import bundled from './categories.json';
import { photoPart } from './platform/files';
import { deviceId, getAdminToken, getShopToken } from './storage';
import type { AiQuality, AppConfig, Catalog, Category, CustomRequest, Fields, InviteEvent, Order, Promo, ShopAd, ShopUser, TextStyle } from './types';

/**
 * The app's server (Vercel). On the website it is the same address; the phone app needs
 * EXPO_PUBLIC_API_URL=https://<your-site>.vercel.app at build time.
 */
export const API_URL = Platform.OS === 'web' ? '' : (process.env.EXPO_PUBLIC_API_URL ?? '').replace(/\/$/, '');

/** Occasion forms shipped with the app, used until the server's list arrives. */
export const BUNDLED_CATEGORIES = (bundled as unknown as { categories: Category[] }).categories;

async function call<T>(path: string, opts: { method?: string; body?: unknown; token?: string | null } = {}): Promise<T> {
  const headers: Record<string, string> = {};
  if (opts.body !== undefined) headers['Content-Type'] = 'application/json';
  if (opts.token) headers.Authorization = `Bearer ${opts.token}`;
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      method: opts.method ?? (opts.body !== undefined ? 'POST' : 'GET'),
      headers,
      body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
    });
  } catch {
    throw new Error('No internet connection. Check your connection and try again.');
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data?.error || `The server answered ${res.status}. Please try again.`);
  return data as T;
}

// ---------------------------------------------------------------- public
export const getConfig = () => call<AppConfig>('/api/config');

export async function getCatalog(): Promise<Catalog> {
  try {
    const c = await call<Catalog>(`/api/catalog?cb=${Date.now()}`);
    return {
      categories: c.categories?.length ? c.categories : BUNDLED_CATEGORIES,
      templates: c.templates ?? [],
      music: c.music ?? [],
    };
  } catch {
    return { categories: BUNDLED_CATEGORIES, templates: [], music: [] };
  }
}

// ---------------------------------------------------------------- shopkeeper accounts
export type AuthResult = { token: string; user: ShopUser };
export const signUp = (x: { phone: string; password: string; name: string; shop_name?: string; city?: string; kind?: 'shop' | 'customer' }) =>
  call<AuthResult>('/api/auth/signup', { body: x });
export const googleSignIn = (credential: string) => call<AuthResult>('/api/auth/google', { body: { credential } });
export const signIn = (phone: string, password: string) => call<AuthResult>('/api/auth/login', { body: { phone, password } });
/** Saves the shop's own card shown at the end of its videos. */
export async function saveShopAd(ad: ShopAd): Promise<ShopUser> {
  return (await call<{ user: ShopUser }>('/api/auth/ad', { body: ad, token: await getShopToken() })).user;
}
export async function getMe(): Promise<ShopUser | null> {
  const token = await getShopToken();
  if (!token) return null;
  return (await call<{ user: ShopUser }>('/api/auth/me', { token })).user;
}

export async function deleteMyAccount(): Promise<void> {
  const token = await getShopToken();
  if (token) await call('/api/auth/delete', { body: {}, token });
}

// ---------------------------------------------------------------- orders
/** Uploads the card photo with a one-time signature from the server (no Cloudinary keys in the app). */
export async function uploadCard(uri: string, mimeType?: string | null, kind?: 'logo'): Promise<string> {
  const sig = await call<{ cloud_name: string; api_key: string; timestamp: number; public_id: string; signature: string }>(
    '/api/upload/sign',
    { body: kind ? { kind } : {} }
  );
  const type = mimeType || 'image/jpeg';
  const p = await photoPart(uri, type.includes('png') ? 'card.png' : 'card.jpg', type);
  try {
    const form = new FormData();
    form.append('file', p.part as Blob);
    form.append('api_key', sig.api_key);
    form.append('timestamp', String(sig.timestamp));
    form.append('public_id', sig.public_id);
    form.append('signature', sig.signature);
    const res = await fetch(`https://api.cloudinary.com/v1_1/${sig.cloud_name}/image/upload`, { method: 'POST', body: form });
    const body = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(`The ${kind === 'logo' ? 'logo' : 'card photo'} could not be uploaded: ${body?.error?.message ?? res.status}`);
    return body.secure_url as string;
  } finally {
    p.cleanup();
  }
}

/** Uploads the customer's own song (any audio file) with a one-time signature from the server. */
export async function uploadSong(uri: string, name: string, mimeType?: string | null): Promise<string> {
  const sig = await call<{ cloud_name: string; api_key: string; timestamp: number; public_id: string; signature: string }>(
    '/api/upload/sign',
    { body: { kind: 'music' } }
  );
  const p = await photoPart(uri, name || 'song.mp3', mimeType || 'audio/mpeg');
  try {
    const form = new FormData();
    form.append('file', p.part as Blob);
    form.append('api_key', sig.api_key);
    form.append('timestamp', String(sig.timestamp));
    form.append('public_id', sig.public_id);
    form.append('signature', sig.signature);
    const res = await fetch(`https://api.cloudinary.com/v1_1/${sig.cloud_name}/video/upload`, { method: 'POST', body: form });
    const body = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(`Your song could not be uploaded: ${body?.error?.message ?? res.status}`);
    return body.secure_url as string;
  } finally {
    p.cleanup();
  }
}

export async function createOrder(x: {
  device_id: string;
  category: string;
  template: string;
  fields?: Fields;
  events?: InviteEvent[];
  card_image_url?: string;
  /** Several card photos read together, e.g. a separate Nikah card and Valima card. */
  card_image_urls?: string[];
  ai_quality?: AiQuality;
  music_id?: string;
  music_url?: string;
  text_style?: TextStyle;
  /** The animated start chosen by the customer ("none" for no opening); left out = the design's own. */
  opening?: string;
}): Promise<Order> {
  return (await call<{ order: Order }>('/api/orders', { body: x, token: await getShopToken() })).order;
}

export const getOrder = async (id: string) => (await call<{ order: Order }>(`/api/orders/${id}`)).order;
export const applyPromo = async (id: string, code: string) =>
  (await call<{ order: Order }>(`/api/orders/${id}/promo`, { body: { code } })).order;
export const submitUtr = async (id: string, utr: string) =>
  (await call<{ order: Order }>(`/api/orders/${id}/utr`, { body: { utr } })).order;
export const qrImageUrl = (id: string) => `${API_URL}/api/orders/${id}/qr`;

export function upiLink(cfg: AppConfig, order: Order) {
  const q = `pa=${encodeURIComponent(cfg.upi.vpa)}&pn=${encodeURIComponent(cfg.upi.name)}&am=${order.price}.00&cu=INR&tn=${encodeURIComponent(
    'Invitation ' + order.id.slice(-8)
  )}`;
  return `upi://pay?${q}`;
}

// ---------------------------------------------------------------- admin
export const adminSignIn = (password: string, code?: string) =>
  call<{ token: string }>('/api/admin/login', { body: { password, code } });
export type SetupItem = { key: string; label: string; on: boolean; needs: string };
export const adminSetup = async () => call<{ items: SetupItem[] }>('/api/admin/setup', { token: await getAdminToken() });
export type Funnel = { days: number; visits: number; designs_opened: number; previews_played: number; shared: number; orders: number; paid_or_free: number; videos_ready: number };
export const adminFunnel = async () => call<Funnel>('/api/admin/funnel', { token: await getAdminToken() });
/** Counts a step for the funnel (a visit, a design opened ...). Never blocks or fails the app. */
export async function track(name: 'visit' | 'design_open' | 'preview_play' | 'share') {
  try {
    await call('/api/event', { body: { name, device_id: await deviceId() } });
  } catch {
    /* ignore */
  }
}
export const razorpayStart = (orderId: string) =>
  call<{ key_id: string; razorpay_order_id: string; amount: number; name: string }>(`/api/orders/${orderId}/razorpay`, { body: {} });
export const razorpayVerify = async (orderId: string, x: { razorpay_order_id: string; razorpay_payment_id: string; razorpay_signature: string }) =>
  (await call<{ order: Order }>(`/api/orders/${orderId}/razorpay/verify`, { body: x })).order;

export type AdminSummary = { worker_silent_minutes?: number | null; requests_new?: number; held?: Order[]; payments: Order[]; shops: ShopUser[]; promos: Promo[]; orders: Order[] };
export const adminSummary = async () => call<AdminSummary>('/api/admin/summary', { token: await getAdminToken() });
export const adminPayment = async (id: string, approve: boolean, note?: string) =>
  call(`/api/admin/payments/${id}`, { body: { approve, note }, token: await getAdminToken() });
export const adminTestAlert = async () => call<{ email: string; to: string }>('/api/admin/test-alert', { body: {}, token: await getAdminToken() });
export const adminOrder = async (id: string, action: 'release' | 'remake', note?: string, edit?: { fields?: Record<string, string>; events?: Record<string, string>[]; template?: string; music_id?: string; music_url?: string; reread?: boolean }) =>
  call(`/api/admin/orders/${id}/${action}`, { body: { ...(note ? { note } : {}), ...(edit ?? {}) }, token: await getAdminToken() });
export const adminShopCard = async (id: string, x: { name: string; tagline: string; phone: string; address: string; logo_url?: string; enabled?: boolean }) =>
  call(`/api/admin/shops/${id}/ad`, { body: x, token: await getAdminToken() });
export const adminDeleteShop = async (id: string) =>
  call(`/api/admin/shops/${id}/delete`, { body: {}, token: await getAdminToken() });
export const adminShop = async (id: string, approve: boolean) =>
  call(`/api/admin/shops/${id}`, { body: { approve }, token: await getAdminToken() });
export const adminSavePromo = async (x: { code: string; discount_pct: number; max_uses?: number | null; expires_at?: string; note?: string }) =>
  call('/api/admin/promos', { body: x, token: await getAdminToken() });
export const adminPromoActive = async (code: string, active: boolean) =>
  call(`/api/admin/promos/${encodeURIComponent(code)}/active`, { body: { active }, token: await getAdminToken() });

// ---------------------------------------------------------------- special invitation requests (contact form)
export type RequestForm = {
  kind: string;
  name: string;
  phone: string;
  email: string;
  contact_pref: string;
  event_date: string;
  city: string;
  language: string;
  budget: string;
  details: string;
  website?: string; // hidden box for robots; people leave it empty
};
export const sendRequest = async (x: RequestForm) => call<{ ok: boolean }>('/api/requests', { body: x, token: await getShopToken() });
export const adminRequests = async () => (await call<{ items: CustomRequest[] }>('/api/admin/requests', { token: await getAdminToken() })).items;
export const adminRequestStatus = async (id: string, status: CustomRequest['status']) =>
  call(`/api/admin/requests/${id}`, { body: { status }, token: await getAdminToken() });
