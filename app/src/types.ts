export type Fields = Record<string, string>;
export type InviteEvent = Record<string, string>;

export type FieldDef = { key: string; label: string; hint?: string; caps?: boolean; choices?: string[] };
export type Section = { title: string; fields: FieldDef[] };

/** An occasion (Marriage, Birthday, ...): its form and sample details. Published by the worker. */
export type Category = {
  id: string;
  title: string;
  subtitle?: string;
  icon?: string;
  sections: Section[];
  events: { title: string; help?: string; fields: FieldDef[] };
  defaults?: Fields;
  title_fields?: string[];
  sample?: { fields: Fields; events: InviteEvent[] };
};

export type TemplateInfo = {
  id: string;
  /** Theme used to mix the list and filter it, e.g. "Floral & pastel". */
  theme?: string;
  /** Functions this design suits: Nikah, Mehndi, Haldi, Sangeet, Baraat, Valima, Rukhsati. */
  events?: string[];
  /** Designs sharing a group are colour versions of one design (the group is the original's id). */
  group?: string;
  /** Colour name and swatch of this version, e.g. "Emerald", "#106048". */
  colour?: string;
  swatch?: string;
  /** Fixed style number shown with the design, e.g. QIN001. */
  code?: string;
  title: string;
  category?: string;
  tags?: string[];
  order?: number;
  description?: string;
  preview_url?: string;
  preview_video_url?: string;
  /** The whole invitation with example details (watermarked), to watch before ordering. */
  sample_video_url?: string;
  /** The animated opening before the first card, e.g. "Envelope with wax seal". */
  opening?: string;
  /** Name of the design's own music, when it is one of the library tracks. */
  music_title?: string;
  /** Day the design was added (YYYY-MM-DD); `new` is true for the last week's designs. */
  added?: string;
  new?: boolean;
  /** Chosen to show first; featured_rank orders them (0 = first). */
  featured?: boolean;
  featured_rank?: number | null;
  /** Characters or scenes that really move (filmed clips, a walking couple). */
  animated?: boolean;
};

/** A track from the free music library (published by the worker). */
export type MusicTrack = { id: string; title: string; mood?: string; url: string };

/** What plays under the video. */
export type MusicChoice =
  | { kind: 'design' }
  | { kind: 'library'; id: string }
  | { kind: 'upload'; uri: string; name: string; mimeType?: string };

export type Catalog = { categories: Category[]; templates: TemplateInfo[]; music: MusicTrack[] };

export type AiQuality = 'accurate' | 'approximate';

export type PayStatus = 'unpaid' | 'submitted' | 'paid' | 'rejected';

export type Order = {
  id: string;
  category: string;
  template: string;
  status: 'queued' | 'rendering' | 'review' | 'ready' | 'failed';  // review: held for a quality look (admin only)
  error?: string | null;
  preview_url?: string | null;
  final_url?: string | null;
  extracted?: { fields?: Fields; events?: InviteEvent[] } | null;
  price: number;
  pay_status: PayStatus;
  pay_note?: string | null;
  utr?: string | null;
  promo_code?: string | null;
  created_at: string;
  user_id?: string | null;
  /** Place in the queue while waiting (1 = next). */
  queue_position?: number;
};

/** A shop's own card at the end of its videos ("Video invitation by ..."). */
export type ShopAd = {
  enabled: boolean;
  name: string;
  tagline?: string;
  phone?: string;
  address?: string;
  logo_url?: string;
};

export type ShopUser = {
  id: string;
  phone: string;
  /** Set for customers who signed up with Google. */
  email?: string;
  name: string;
  shop_name: string;
  city?: string;
  status: 'pending' | 'approved' | 'rejected';
  created_at?: string;
  ad?: ShopAd | null;
  /** 'customer' = a person who signed up for the free first video; 'shop' = a card printer or videographer. */
  kind?: 'shop' | 'customer';
  /** A signed-in customer whose first video is still free. */
  free_available?: boolean;
};

export type Promo = {
  code: string;
  discount_pct: number;
  max_uses: number | null;
  used: number;
  expires_at: string | null;
  active: boolean;
  note?: string | null;
};

export type AppConfig = {
  prices: { customer: number; shop: number };
  upi: { vpa: string; name: string };
  /** false while UPI is switched off: the app offers the free first video and a message instead of paying. */
  /** Google sign-in for customers (through Firebase). */
  google_signin?: boolean;
  payments_open?: boolean;
  /** The admin sign-in asks for a 6-digit code. */
  admin_2fa?: boolean;
  /** Razorpay key id when online payment is switched on (empty = UPI only). */
  razorpay_key?: string;
  /** WhatsApp number (digits only) for "Message us"; empty hides the button. */
  contact_whatsapp?: string;
  /** Launch offer: the first video is free for customers who sign up, until `until` (YYYY-MM-DD). */
  free_first?: { until: string; open: boolean };
};

/** One video in "Your videos" (kept on this phone; payment state is read from the server). */
export type HistoryItem = {
  id: string; // order id
  category: string;
  template?: string;
  title: string;
  createdAt: number;
  fields: Fields;
  events: InviteEvent[];
  fromCard?: boolean;
  /** The account that made it; entries saved before this was kept have none. */
  owner?: string;
  /** Design or library music (an uploaded song is not kept on the phone). */
  music?: MusicChoice;
};

/** What the share/save helpers need. */
export type VideoFile = { id: string; title: string; videoUrl: string };

/** The customer's own lettering choices; the worker keeps text clear of the picture whatever they pick. */
export type TextStyle = {
  /** One of the seven lettering styles (0-6); left out = the design's own lettering. */
  font?: number;
  size: 'smaller' | 'normal' | 'larger';
  position: 'higher' | 'auto' | 'lower';
};
export const DEFAULT_TEXT_STYLE: TextStyle = { size: 'normal', position: 'auto' };

/** A "make me a special invitation" request from the contact form. */
export type CustomRequest = {
  id: string;
  kind: string;
  name: string;
  phone: string;
  email: string;
  contact_pref: string;
  event_date: string;
  city: string;
  language: string;
  details: string;
  budget: string;
  status: 'new' | 'contacted' | 'done';
  note: string;
  created_at: string;
};
