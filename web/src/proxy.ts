import { NextResponse } from 'next/server';
import type { NextRequest } from 'next/server';

/**
 * Runs before every page and API request:
 *  - keeps the session alive by refreshing the access token shortly before it expires;
 *  - sends signed-out visitors of /dashboard to the Google sign-in page;
 *  - sends signed-in visitors of the sign-in page to their dashboard.
 * The backend still checks every token itself; this only decides where to send people.
 */
const ACCESS = 'llt_access';
const REFRESH = 'llt_refresh';
const BACKEND = (process.env.BACKEND_URL ?? 'http://localhost:8000').replace(/\/$/, '');
const REFRESH_EARLY_SECONDS = 120;

function expiresSoon(jwt: string | undefined): boolean {
  if (!jwt) return true;
  try {
    const payload = JSON.parse(atob(jwt.split('.')[1].replace(/-/g, '+').replace(/_/g, '/')));
    return typeof payload.exp !== 'number' || payload.exp * 1000 - Date.now() < REFRESH_EARLY_SECONDS * 1000;
  } catch {
    return true;
  }
}

const secure = process.env.NODE_ENV === 'production';

export async function proxy(req: NextRequest) {
  const { pathname, search } = req.nextUrl;
  let access = req.cookies.get(ACCESS)?.value;
  const refresh = req.cookies.get(REFRESH)?.value;
  let newTokens: { access_token: string; refresh_token: string; expires_in: number } | null = null;
  let clear = false;

  if (refresh && expiresSoon(access)) {
    try {
      const r = await fetch(`${BACKEND}/v1/auth/refresh`, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ refresh_token: refresh })
      });
      if (r.ok) {
        newTokens = await r.json();
        access = newTokens!.access_token;
        // Let this same request's server code see the new token
        req.cookies.set(ACCESS, newTokens!.access_token);
        req.cookies.set(REFRESH, newTokens!.refresh_token);
      } else if (r.status === 401) {
        clear = true;
        access = undefined;
      }
    } catch {
      // Backend unreachable: carry on; the page will show its own error
    }
  }

  const signedIn = !!access && !clear;
  let res: NextResponse;
  if (!signedIn && pathname.startsWith('/dashboard')) {
    const url = req.nextUrl.clone();
    url.pathname = '/auth/sign-in';
    url.search = `?next=${encodeURIComponent(pathname + search)}`;
    res = NextResponse.redirect(url);
  } else if (!signedIn && pathname.startsWith('/api/backend')) {
    res = NextResponse.json({ error: { code: 'unauthorized', message: 'Please sign in again.' } }, { status: 401 });
  } else if (signedIn && pathname === '/auth/sign-in') {
    const url = req.nextUrl.clone();
    url.pathname = '/dashboard/overview';
    url.search = '';
    res = NextResponse.redirect(url);
  } else {
    res = NextResponse.next({ request: { headers: req.headers } });
  }

  if (newTokens) {
    res.cookies.set(ACCESS, newTokens.access_token, {
      httpOnly: true, secure, sameSite: 'lax', path: '/', maxAge: newTokens.expires_in
    });
    res.cookies.set(REFRESH, newTokens.refresh_token, {
      httpOnly: true, secure, sameSite: 'lax', path: '/', maxAge: 60 * 60 * 24 * 30
    });
  } else if (clear) {
    res.cookies.delete(ACCESS);
    res.cookies.delete(REFRESH);
  }
  return res;
}

export const config = {
  matcher: ['/dashboard/:path*', '/api/backend/:path*', '/auth/sign-in']
};
