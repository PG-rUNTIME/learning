import { NextResponse } from 'next/server';

import { exchangeForSession, readJson } from '@/lib/server/token-exchange';

/** Receives the credential from "Sign in with Google" and exchanges it with the backend. */
export async function POST(req: Request) {
  const { credential } = await readJson(req);
  if (typeof credential !== 'string' || credential.length < 20) {
    return NextResponse.json({ error: { code: 'bad_request', message: 'Missing Google credential.' } }, { status: 400 });
  }
  return exchangeForSession(req, '/auth/google', { id_token: credential });
}
