// Database access. Production: Neon Postgres (DATABASE_URL). Local tests: PGlite (PGLITE_DIR).
type Row = Record<string, any>;
type Runner = (text: string, params?: unknown[]) => Promise<Row[]>;

let runner: Runner | null = null;
let migrated: Promise<void> | null = null;

async function getRunner(): Promise<Runner> {
  if (runner) return runner;
  if (process.env.PGLITE_DIR) {
    const { PGlite } = await import('@electric-sql/pglite');
    const db = new PGlite(process.env.PGLITE_DIR);
    runner = async (text, params) => (await db.query<Row>(text, params as any[])).rows;
  } else {
    const url = process.env.DATABASE_URL || process.env.POSTGRES_URL;
    if (!url) throw new Error('DATABASE_URL is not set. Add a Neon database to the Vercel project.');
    const { neon } = await import('@neondatabase/serverless');
    const sql = neon(url);
    runner = async (text, params) => (await sql.query(text, params ?? [])) as Row[];
  }
  return runner;
}

const SCHEMA = [
  `CREATE TABLE IF NOT EXISTS users (
     id TEXT PRIMARY KEY,
     phone TEXT UNIQUE NOT NULL,
     name TEXT NOT NULL,
     shop_name TEXT NOT NULL DEFAULT '',
     city TEXT NOT NULL DEFAULT '',
     pass_hash TEXT NOT NULL,
     status TEXT NOT NULL DEFAULT 'pending',
     created_at TIMESTAMPTZ NOT NULL DEFAULT now())`,
  `CREATE TABLE IF NOT EXISTS orders (
     id TEXT PRIMARY KEY,
     user_id TEXT,
     device_id TEXT NOT NULL DEFAULT '',
     category TEXT NOT NULL,
     template TEXT NOT NULL,
     ai_quality TEXT NOT NULL DEFAULT 'accurate',
     job JSONB NOT NULL,
     status TEXT NOT NULL DEFAULT 'queued',
     error TEXT,
     preview_url TEXT,
     final_url TEXT,
     extracted JSONB,
     price INTEGER NOT NULL,
     pay_status TEXT NOT NULL DEFAULT 'unpaid',
     utr TEXT,
     promo_code TEXT,
     pay_note TEXT,
     started_at TIMESTAMPTZ,
     created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
     updated_at TIMESTAMPTZ NOT NULL DEFAULT now())`,
  `CREATE INDEX IF NOT EXISTS orders_status_idx ON orders (status, created_at)`,
  `CREATE INDEX IF NOT EXISTS orders_pay_idx ON orders (pay_status, updated_at)`,
  `CREATE TABLE IF NOT EXISTS promo_codes (
     code TEXT PRIMARY KEY,
     discount_pct INTEGER NOT NULL DEFAULT 100,
     max_uses INTEGER,
     used INTEGER NOT NULL DEFAULT 0,
     expires_at TIMESTAMPTZ,
     active BOOLEAN NOT NULL DEFAULT true,
     note TEXT NOT NULL DEFAULT '',
     created_at TIMESTAMPTZ NOT NULL DEFAULT now())`,
  // a shop's own card at the end of its videos ("Video invitation by ..."): name, line, phone, address, logo
  // a note from the owner to the customer when a video is made again; it goes out in the "ready" e-mail
  `ALTER TABLE orders ADD COLUMN IF NOT EXISTS remake_note TEXT`,
  `ALTER TABLE users ADD COLUMN IF NOT EXISTS ad JSONB`,
  // customers sign up too (kind 'customer'): their first video is free during the launch offer (free_used)
  `ALTER TABLE users ADD COLUMN IF NOT EXISTS kind TEXT NOT NULL DEFAULT 'shop'`,
  `ALTER TABLE users ADD COLUMN IF NOT EXISTS free_used BOOLEAN NOT NULL DEFAULT false`,
  // customers sign up with their Google account: one person (one Gmail, however the dots or +tags are written) = one free video
  `ALTER TABLE users ADD COLUMN IF NOT EXISTS email TEXT`,
  `CREATE UNIQUE INDEX IF NOT EXISTS users_email_idx ON users (email) WHERE email IS NOT NULL`,
  `CREATE TABLE IF NOT EXISTS events (
     id BIGSERIAL PRIMARY KEY,
     name TEXT NOT NULL,
     device TEXT NOT NULL DEFAULT '',
     at TIMESTAMPTZ NOT NULL DEFAULT now())`,
  `CREATE INDEX IF NOT EXISTS events_name_idx ON events (name, at)`,
  `CREATE TABLE IF NOT EXISTS free_used_hashes (
     h TEXT PRIMARY KEY,
     created_at TIMESTAMPTZ NOT NULL DEFAULT now())`,
  `CREATE TABLE IF NOT EXISTS worker_seen (
     id INTEGER PRIMARY KEY,
     seen_at TIMESTAMPTZ NOT NULL DEFAULT now(),
     alerted_at TIMESTAMPTZ)`,
  // "Make me a special invitation" requests from the contact form
  `CREATE TABLE IF NOT EXISTS custom_requests (
     id TEXT PRIMARY KEY,
     kind TEXT NOT NULL DEFAULT '',
     name TEXT NOT NULL DEFAULT '',
     phone TEXT NOT NULL DEFAULT '',
     email TEXT NOT NULL DEFAULT '',
     contact_pref TEXT NOT NULL DEFAULT '',
     event_date TEXT NOT NULL DEFAULT '',
     city TEXT NOT NULL DEFAULT '',
     language TEXT NOT NULL DEFAULT '',
     details TEXT NOT NULL DEFAULT '',
     budget TEXT NOT NULL DEFAULT '',
     user_id TEXT,
     status TEXT NOT NULL DEFAULT 'new',
     note TEXT NOT NULL DEFAULT '',
     created_at TIMESTAMPTZ NOT NULL DEFAULT now())`,
  `CREATE INDEX IF NOT EXISTS custom_requests_idx ON custom_requests (status, created_at)`,
  `CREATE TABLE IF NOT EXISTS catalog (
     id INTEGER PRIMARY KEY,
     data JSONB NOT NULL,
     updated_at TIMESTAMPTZ NOT NULL DEFAULT now())`,
];

/** Runs one statement with $1, $2 … placeholders and returns the rows. Creates the tables on first use. */
export async function q(text: string, params: unknown[] = []): Promise<Row[]> {
  const run = await getRunner();
  if (!migrated) {
    migrated = (async () => {
      for (const stmt of SCHEMA) await run(stmt);
    })();
  }
  await migrated;
  return run(text, params);
}

export async function one(text: string, params: unknown[] = []): Promise<Row | null> {
  return (await q(text, params))[0] ?? null;
}
