import 'server-only';

import { cookies } from 'next/headers';
import { redirect } from 'next/navigation';

import type { Me } from '@/lib/types';

/**
 * Server-side session helpers.
 *
 * Our backend issues an access token (short-lived) and a refresh token after Google sign-in.
 * Both live in httpOnly cookies, so browser JavaScript can never read them. The browser talks
 * only to this Next.js app; route handlers and server components attach the token when they
 * call the backend. `src/proxy.ts` refreshes the access token before it expires.
 */
export const ACCESS_COOKIE = 'llt_access';
export const REFRESH_COOKIE = 'llt_refresh';

export const BACKEND_URL = (process.env.BACKEND_URL ?? 'http://localhost:8000').replace(/\/$/, '');

export type TokenResponse = {
  access_token: string;
  refresh_token: string;
  expires_in: number;
  user: Me;
};

export function cookieOptions(maxAgeSeconds: number) {
  return {
    httpOnly: true,
    secure: process.env.NODE_ENV === 'production',
    sameSite: 'lax' as const,
    path: '/',
    maxAge: maxAgeSeconds
  };
}

export const REFRESH_MAX_AGE = 60 * 60 * 24 * 30;

export class BackendError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string
  ) {
    super(message);
  }
}

/** Call the backend's /v1 API from the server with the signed-in user's token. */
export async function backendFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = (await cookies()).get(ACCESS_COOKIE)?.value;
  const res = await fetch(`${BACKEND_URL}/v1${path}`, {
    ...init,
    headers: {
      'content-type': 'application/json',
      ...(token ? { authorization: `Bearer ${token}` } : {}),
      ...init.headers
    },
    cache: 'no-store'
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = body?.error ?? {};
    throw new BackendError(res.status, err.code ?? 'error', err.message ?? `Backend error ${res.status}`);
  }
  return body as T;
}

/** The signed-in user, or a redirect to the sign-in page. For server components. */
export async function requireUser(): Promise<Me> {
  try {
    return await backendFetch<Me>('/me');
  } catch (e) {
    if (e instanceof BackendError && e.status === 401) redirect('/auth/sign-in');
    throw e;
  }
}

/**
 * Tells the API which learner's IP a request came from, so its per-IP limits apply per learner instead of
 * to this web server as a whole. The API only believes X-Client-IP alongside the shared WEB_PROXY_SECRET.
 *
 * Run the web app behind a reverse proxy (Caddy, nginx, a load balancer) that sets X-Forwarded-For; we take
 * its nearest hop. Behind Cloudflare set CLIENT_IP_HEADER=cf-connecting-ip. If browsers reach Next.js
 * directly, they can choose this value, which only weakens the per-IP limits (per-account limits still hold).
 */
export function clientIpHeaders(req: Request): Record<string, string> {
  const secret = process.env.WEB_PROXY_SECRET;
  if (!secret) return {};
  const custom = process.env.CLIENT_IP_HEADER?.toLowerCase();
  let ip = custom ? (req.headers.get(custom) ?? '') : '';
  if (!ip) {
    const hops = (req.headers.get('x-forwarded-for') ?? '').split(',').map((h) => h.trim()).filter(Boolean);
    ip = hops.at(-1) ?? req.headers.get('x-real-ip') ?? '';
  }
  ip = ip.trim();
  return ip ? { 'x-web-proxy-secret': secret, 'x-client-ip': ip.slice(0, 64) } : {};
}
