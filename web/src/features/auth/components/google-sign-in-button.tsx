'use client';

import Script from 'next/script';
import { useRouter, useSearchParams } from 'next/navigation';
import { useCallback, useEffect, useRef, useState } from 'react';

import { Alert, AlertDescription } from '@/components/ui/alert';
import { Spinner } from '@/components/ui/spinner';
import { GOOGLE_CLIENT_ID } from '@/config/auth';

type CredentialResponse = { credential: string };
type GoogleId = {
  initialize: (opts: {
    client_id: string;
    callback: (r: CredentialResponse) => void;
    ux_mode?: 'popup' | 'redirect';
    auto_select?: boolean;
    itp_support?: boolean;
    use_fedcm_for_prompt?: boolean;
  }) => void;
  renderButton: (el: HTMLElement, opts: Record<string, string | number>) => void;
};
declare global {
  interface Window {
    google?: { accounts: { id: GoogleId } };
  }
}


/** The official "Sign in with Google" button. Renders nothing unless NEXT_PUBLIC_GOOGLE_CLIENT_ID is set. */
export function GoogleSignInButton() {
  const router = useRouter();
  const params = useSearchParams();
  const buttonRef = useRef<HTMLDivElement>(null);
  const [loaded, setLoaded] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const next = params.get('next');
  const target = next && next.startsWith('/dashboard') ? next : '/dashboard/overview';

  const onCredential = useCallback(
    async ({ credential }: CredentialResponse) => {
      setBusy(true);
      setError(null);
      try {
        const r = await fetch('/api/auth/google', {
          method: 'POST',
          headers: { 'content-type': 'application/json' },
          body: JSON.stringify({ credential })
        });
        if (!r.ok) {
          const body = await r.json().catch(() => ({}));
          throw new Error(body?.error?.message ?? 'Sign-in failed. Please try again.');
        }
        router.replace(target);
        router.refresh();
      } catch (e) {
        setError((e as Error).message);
        setBusy(false);
      }
    },
    [router, target]
  );

  useEffect(() => {
    if (!loaded || !GOOGLE_CLIENT_ID || !buttonRef.current || !window.google) return;
    window.google.accounts.id.initialize({
      client_id: GOOGLE_CLIENT_ID,
      callback: onCredential,
      ux_mode: 'popup',
      itp_support: true,
      use_fedcm_for_prompt: true
    });
    window.google.accounts.id.renderButton(buttonRef.current, {
      type: 'standard',
      theme: 'outline',
      size: 'large',
      text: 'continue_with',
      shape: 'pill',
      logo_alignment: 'left',
      width: 320
    });
  }, [loaded, onCredential]);

  if (!GOOGLE_CLIENT_ID) return null;

  return (
    <div className='flex flex-col items-center gap-4'>
      <Script src='https://accounts.google.com/gsi/client' strategy='afterInteractive' onReady={() => setLoaded(true)} />
      <div className='relative flex min-h-11 w-[320px] items-center justify-center'>
        <div ref={buttonRef} aria-label='Sign in with Google' className={busy ? 'invisible' : undefined} />
        {(busy || !loaded) && (
          <div className='text-muted-foreground absolute inset-0 flex items-center justify-center gap-2 text-sm'>
            <Spinner /> {busy ? 'Signing you in…' : 'Loading Google sign-in…'}
          </div>
        )}
      </div>
      {error && (
        <Alert variant='destructive' className='w-[320px]'>
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}
    </div>
  );
}
