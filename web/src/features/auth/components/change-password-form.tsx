'use client';

import { useRouter } from 'next/navigation';
import { useRef, useState } from 'react';

import { Alert, AlertDescription } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Field, FieldDescription, FieldGroup, FieldLabel } from '@/components/ui/field';
import { Input } from '@/components/ui/input';
import { Spinner } from '@/components/ui/spinner';
import { MIN_PASSWORD } from '@/config/auth';

/** Change your password, or add one to an account that so far only used Google. */
export function ChangePasswordForm({ hasPassword }: { hasPassword: boolean }) {
  const router = useRouter();
  const formRef = useRef<HTMLFormElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  async function onSubmit(e: React.SubmitEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const next = String(form.get('new_password') ?? '');
    setDone(false);
    if (next.length < MIN_PASSWORD) return setError(`Use at least ${MIN_PASSWORD} characters.`);
    if (next !== form.get('confirm')) return setError('The new passwords don’t match.');
    setBusy(true);
    setError(null);
    try {
      const r = await fetch('/api/auth/password', {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ current_password: form.get('current_password'), new_password: next })
      });
      if (!r.ok) {
        const body = await r.json().catch(() => ({}));
        throw new Error(body?.error?.message ?? 'Could not change your password.');
      }
      formRef.current?.reset();
      setDone(true);
      router.refresh();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form ref={formRef} onSubmit={onSubmit} aria-label='Change password'>
      <FieldGroup className='gap-4'>
        {hasPassword && (
          <Field>
            <FieldLabel htmlFor='current_password'>Current password</FieldLabel>
            <Input id='current_password' name='current_password' type='password' required autoComplete='current-password' />
          </Field>
        )}
        <Field>
          <FieldLabel htmlFor='new_password'>New password</FieldLabel>
          <Input
            id='new_password'
            name='new_password'
            type='password'
            required
            minLength={MIN_PASSWORD}
            maxLength={128}
            autoComplete='new-password'
          />
          <FieldDescription>At least {MIN_PASSWORD} characters. Your other devices will be signed out.</FieldDescription>
        </Field>
        <Field>
          <FieldLabel htmlFor='confirm'>Type it again</FieldLabel>
          <Input id='confirm' name='confirm' type='password' required maxLength={128} autoComplete='new-password' />
        </Field>
        {error && (
          <Alert variant='destructive'>
            <AlertDescription>{error}</AlertDescription>
          </Alert>
        )}
        {done && (
          <Alert>
            <AlertDescription>Password saved. You stay signed in here; other devices were signed out.</AlertDescription>
          </Alert>
        )}
        <Button type='submit' disabled={busy} className='w-fit'>
          {busy && <Spinner />}
          {hasPassword ? 'Change password' : 'Add password'}
        </Button>
      </FieldGroup>
    </form>
  );
}
