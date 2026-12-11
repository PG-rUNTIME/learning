'use client';

import { useRouter, useSearchParams } from 'next/navigation';
import { useState } from 'react';

import { Alert, AlertDescription } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Field, FieldDescription, FieldGroup, FieldLabel } from '@/components/ui/field';
import { Input } from '@/components/ui/input';
import { Spinner } from '@/components/ui/spinner';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { MIN_PASSWORD } from '@/config/auth';

type Mode = 'sign-in' | 'create';

/** Email + password: sign in, or create an account. */
export function PasswordAuthForm() {
  const params = useSearchParams();
  const [mode, setMode] = useState<Mode>(params.get('mode') === 'create' ? 'create' : 'sign-in');
  return (
    <Tabs value={mode} onValueChange={(v) => setMode(v as Mode)} className='w-full'>
      <TabsList className='w-full'>
        <TabsTrigger value='sign-in'>Sign in</TabsTrigger>
        <TabsTrigger value='create'>Create account</TabsTrigger>
      </TabsList>
      <TabsContent value='sign-in' className='pt-4'>
        <CredentialsForm mode='sign-in' key='sign-in' />
      </TabsContent>
      <TabsContent value='create' className='pt-4'>
        <CredentialsForm mode='create' key='create' />
      </TabsContent>
    </Tabs>
  );
}

function CredentialsForm({ mode }: { mode: Mode }) {
  const router = useRouter();
  const params = useSearchParams();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [show, setShow] = useState(false);
  const creating = mode === 'create';

  const next = params.get('next');
  const target = next && next.startsWith('/dashboard') ? next : '/dashboard/overview';

  async function onSubmit(e: React.SubmitEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const password = String(form.get('password') ?? '');
    if (creating && password.length < MIN_PASSWORD) {
      setError(`Use at least ${MIN_PASSWORD} characters for your password.`);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const r = await fetch(creating ? '/api/auth/register' : '/api/auth/login', {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ name: form.get('name'), email: form.get('email'), password })
      });
      if (!r.ok) {
        const body = await r.json().catch(() => ({}));
        throw new Error(body?.error?.message ?? 'Something went wrong. Please try again.');
      }
      router.replace(target);
      router.refresh();
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  }

  return (
    <form onSubmit={onSubmit} aria-label={creating ? 'Create account' : 'Sign in'}>
      <FieldGroup className='gap-4'>
        {creating && (
          <Field>
            <FieldLabel htmlFor={`${mode}-name`}>Your name</FieldLabel>
            <Input id={`${mode}-name`} name='name' autoComplete='name' maxLength={120} placeholder='Rudo Chari' />
          </Field>
        )}
        <Field>
          <FieldLabel htmlFor={`${mode}-email`}>Email</FieldLabel>
          <Input
            id={`${mode}-email`}
            name='email'
            type='email'
            required
            autoComplete='email'
            inputMode='email'
            placeholder='you@example.com'
          />
        </Field>
        <Field>
          <div className='flex items-center justify-between'>
            <FieldLabel htmlFor={`${mode}-password`}>Password</FieldLabel>
            <button
              type='button'
              className='text-muted-foreground hover:text-foreground text-xs underline-offset-4 hover:underline'
              onClick={() => setShow((s) => !s)}
            >
              {show ? 'Hide' : 'Show'}
            </button>
          </div>
          <Input
            id={`${mode}-password`}
            name='password'
            type={show ? 'text' : 'password'}
            required
            minLength={creating ? MIN_PASSWORD : undefined}
            maxLength={128}
            autoComplete={creating ? 'new-password' : 'current-password'}
          />
          {creating ? (
            <FieldDescription>At least {MIN_PASSWORD} characters. A short phrase is easy to remember.</FieldDescription>
          ) : (
            <FieldDescription>Forgot it? Ask the platform admin to reset it for you.</FieldDescription>
          )}
        </Field>
        {error && (
          <Alert variant='destructive'>
            <AlertDescription>{error}</AlertDescription>
          </Alert>
        )}
        <Button type='submit' size='lg' disabled={busy} className='w-full'>
          {busy && <Spinner />}
          {creating ? (busy ? 'Creating your account…' : 'Create account') : busy ? 'Signing in…' : 'Sign in'}
        </Button>
      </FieldGroup>
    </form>
  );
}
