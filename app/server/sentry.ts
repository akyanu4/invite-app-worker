import { randomBytes } from 'node:crypto';

/** Sends an error to Sentry when SENTRY_DSN is set (no SDK: one small request). Never throws. */
export async function captureError(e: unknown, where = '') {
  const dsn = process.env.SENTRY_DSN?.trim();
  if (!dsn) return;
  try {
    const m = dsn.match(/^https:\/\/([^@]+)@([^/]+)\/(\d+)$/);
    if (!m) return;
    const [, key, host, project] = m;
    const err = e instanceof Error ? e : new Error(String(e));
    const id = randomBytes(16).toString('hex');
    const event = {
      event_id: id,
      timestamp: Date.now() / 1000,
      platform: 'node',
      level: 'error',
      environment: process.env.VERCEL_ENV || 'production',
      message: where ? `${where}: ${err.message}` : err.message,
      exception: { values: [{ type: err.name, value: err.message, stacktrace: { frames: String(err.stack || '').split('\n').slice(1, 12).map((l) => ({ filename: l.trim() })) } }] },
    };
    const body = `${JSON.stringify({ event_id: id, sent_at: new Date().toISOString() })}\n${JSON.stringify({ type: 'event' })}\n${JSON.stringify(event)}\n`;
    await fetch(`https://${host}/api/${project}/envelope/?sentry_key=${key}&sentry_version=7`, {
      method: 'POST',
      headers: { 'content-type': 'application/x-sentry-envelope' },
      body,
      signal: AbortSignal.timeout(4000),
    });
  } catch {
    /* never let reporting break a request */
  }
}
