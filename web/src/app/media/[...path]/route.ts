import { BACKEND_URL } from '@/lib/server/session';

const ALLOWED = /\.(png|jpe?g|webp|gif|svg|mp3|wav|m4a|ogg)$/i;

/**
 * Serves question pictures, sign pictures and lesson audio from the backend through this web app, so the
 * site needs only one public address. Set the backend's MEDIA_BASE_URL=/media to use it (or point
 * MEDIA_BASE_URL at a CDN instead). Range requests are passed on, which Safari and iOS need to play audio.
 */
export async function GET(req: Request, ctx: { params: Promise<{ path: string[] }> }) {
  const { path } = await ctx.params;
  if (path.some((p) => p === '..' || p.includes('\\')) || !ALLOWED.test(path.at(-1) ?? '')) {
    return new Response('Not found', { status: 404 });
  }
  const headers: Record<string, string> = {};
  const range = req.headers.get('range');
  if (range) headers.range = range;
  const r = await fetch(`${BACKEND_URL}/media/${path.map(encodeURIComponent).join('/')}`, { headers }).catch(
    () => null
  );
  if (!r || (!r.ok && r.status !== 206) || !r.body) return new Response('Not found', { status: 404 });
  const out = new Headers({
    'content-type': r.headers.get('content-type') ?? 'application/octet-stream',
    'cache-control': 'public, max-age=86400',
    'x-content-type-options': 'nosniff',
    'accept-ranges': 'bytes'
  });
  for (const h of ['content-length', 'content-range', 'etag', 'last-modified']) {
    const v = r.headers.get(h);
    if (v) out.set(h, v);
  }
  return new Response(r.body, { status: r.status, headers: out });
}
