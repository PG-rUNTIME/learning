import { exchangeForSession, readJson, str } from '@/lib/server/token-exchange';

/** Changes (or adds) the signed-in user's password. Other devices are signed out; this one gets new cookies. */
export async function POST(req: Request) {
  const b = await readJson(req);
  return exchangeForSession(
    req,
    '/auth/password',
    { current_password: str(b.current_password, 128) || null, new_password: str(b.new_password, 128) },
    { withAccessToken: true }
  );
}
