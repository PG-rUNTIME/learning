import { exchangeForSession, readJson, str } from '@/lib/server/token-exchange';

/** Creates an email + password account and signs it in. */
export async function POST(req: Request) {
  const b = await readJson(req);
  return exchangeForSession(req, '/auth/register', {
    email: str(b.email).trim(),
    password: str(b.password, 128),
    name: str(b.name, 120).trim() || null
  });
}
