import { cookies } from 'next/headers';
import { NextResponse } from 'next/server';

import { ACCESS_COOKIE, BACKEND_URL, clientIpHeaders } from '@/lib/server/session';

/**
 * The browser's door to the backend. Adds the signed-in user's token (kept in an httpOnly
 * cookie) and forwards the request to /v1/<path>. Only app endpoints are allowed through;
 * sign-in endpoints have their own routes.
 */
const ALLOWED =
  /^(me(\/(usage|progress|plan))?|topics|question-formats|course|signs|final-exam|lessons\/[\w-]+(\/complete)?|quizzes(\/[\w-]+(\/(answers|finish|results))?)?|tutor\/(ask|explain)|plans|payments(\/[\w-]+)?|admin\/(questions(\/[\w-]+)?|stats|models))$/;

async function forward(req: Request, ctx: { params: Promise<{ path: string[] }> }) {
  const { path } = await ctx.params;
  const target = path.join('/');
  if (!ALLOWED.test(target)) {
    return NextResponse.json({ error: { code: 'not_found', message: 'Not found.' } }, { status: 404 });
  }
  const token = (await cookies()).get(ACCESS_COOKIE)?.value;
  const url = new URL(req.url);
  const init: RequestInit = {
    method: req.method,
    headers: {
      'content-type': 'application/json',
      ...clientIpHeaders(req),
      ...(token ? { authorization: `Bearer ${token}` } : {})
    },
    cache: 'no-store'
  };
  if (req.method !== 'GET' && req.method !== 'HEAD') init.body = await req.text();
  let r: Response;
  try {
    r = await fetch(`${BACKEND_URL}/v1/${target}${url.search}`, init);
  } catch {
    return NextResponse.json(
      { error: { code: 'backend_unreachable', message: 'The server is not responding. Please try again.' } },
      { status: 503 }
    );
  }
  if (r.status === 204) return new NextResponse(null, { status: 204 });
  return new NextResponse(await r.text(), {
    status: r.status,
    headers: { 'content-type': r.headers.get('content-type') ?? 'application/json' }
  });
}

export { forward as GET, forward as POST, forward as PATCH, forward as PUT };
