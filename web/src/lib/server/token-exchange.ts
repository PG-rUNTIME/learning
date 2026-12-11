import 'server-only';

import { cookies } from 'next/headers';
import { NextResponse } from 'next/server';

import {
  ACCESS_COOKIE,
  BACKEND_URL,
  cookieOptions,
  REFRESH_COOKIE,
  REFRESH_MAX_AGE,
  clientIpHeaders,
  type TokenResponse
} from '@/lib/server/session';

const unreachable = () =>
  NextResponse.json(
    { error: { code: 'backend_unreachable', message: 'The server is not responding. Please try again.' } },
    { status: 503 }
  );

/** Turns FastAPI's validation errors into one readable message. */
function normaliseError(body: unknown, status: number) {
  const b = body as { error?: { message?: string }; detail?: Array<{ loc?: string[]; msg?: string }> };
  if (b?.error?.message) return b;
  if (Array.isArray(b?.detail) && b.detail.length) {
    const d = b.detail[0];
    const field = d.loc?.[d.loc.length - 1];
    const message = field === 'email' ? 'Enter a valid email address.' : (d.msg ?? 'Check what you entered.');
    return { error: { code: 'validation_error', message } };
  }
  return { error: { code: 'error', message: status >= 500 ? 'Something went wrong. Please try again.' : 'Request failed.' } };
}

/**
 * Calls a backend auth endpoint that returns tokens, and on success stores them in httpOnly cookies.
 * The tokens never reach browser JavaScript.
 */
export async function exchangeForSession(
  req: Request,
  path: string,
  payload: unknown,
  { withAccessToken = false } = {}
) {
  const headers: Record<string, string> = {
    'content-type': 'application/json',
    'user-agent': req.headers.get('user-agent') ?? ''
  };
  Object.assign(headers, clientIpHeaders(req));
  if (withAccessToken) {
    const token = (await cookies()).get(ACCESS_COOKIE)?.value;
    if (!token) return NextResponse.json({ error: { code: 'unauthorized', message: 'Please sign in again.' } }, { status: 401 });
    headers.authorization = `Bearer ${token}`;
  }
  let r: Response;
  try {
    r = await fetch(`${BACKEND_URL}/v1${path}`, { method: 'POST', headers, body: JSON.stringify(payload), cache: 'no-store' });
  } catch {
    return unreachable();
  }
  const body = await r.json().catch(() => ({}));
  if (!r.ok) return NextResponse.json(normaliseError(body, r.status), { status: r.status });
  const tokens = body as TokenResponse;
  const res = NextResponse.json({ user: tokens.user });
  res.cookies.set(ACCESS_COOKIE, tokens.access_token, cookieOptions(tokens.expires_in));
  res.cookies.set(REFRESH_COOKIE, tokens.refresh_token, cookieOptions(REFRESH_MAX_AGE));
  return res;
}

export async function readJson(req: Request): Promise<Record<string, unknown>> {
  const body = await req.json().catch(() => null);
  return body && typeof body === 'object' ? (body as Record<string, unknown>) : {};
}

export const str = (v: unknown, max = 200) => (typeof v === 'string' ? v.slice(0, max) : '');
