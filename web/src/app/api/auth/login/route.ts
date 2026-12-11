import { exchangeForSession, readJson, str } from '@/lib/server/token-exchange';

/** Email + password sign-in. */
export async function POST(req: Request) {
  const b = await readJson(req);
  return exchangeForSession(req, '/auth/login', { email: str(b.email).trim(), password: str(b.password, 128) });
}
