import type { Metadata } from 'next';
import { Suspense } from 'react';

import { LPlate } from '@/components/brand';
import { FieldSeparator } from '@/components/ui/field';
import { GOOGLE_ENABLED } from '@/config/auth';
import { GoogleSignInButton } from '@/features/auth/components/google-sign-in-button';
import { PasswordAuthForm } from '@/features/auth/components/password-auth-form';

export const metadata: Metadata = { title: 'Sign in' };

const POINTS = [
  'Practise 356 questions from the VID tests, with the road-sign pictures',
  'Timed 25-question mock tests marked like the real test',
  'An AI tutor that answers from Zimbabwe’s highway code'
];

export default function SignInPage() {
  return (
    <main className='grid min-h-dvh lg:grid-cols-2'>
      <section className='bg-primary text-primary-foreground relative hidden flex-col justify-between overflow-hidden p-10 lg:flex'>
        <div className='flex items-center gap-3 text-lg font-semibold'>
          <LPlate className='size-9 text-2xl' />
          Learner Licence Tutor
        </div>
        <div className='max-w-md space-y-6'>
          <h1 className='text-4xl leading-tight font-bold text-balance'>Pass your learner&apos;s licence test first time.</h1>
          <ul className='space-y-3 text-base opacity-95'>
            {POINTS.map((p) => (
              <li key={p} className='flex gap-3'>
                <span aria-hidden className='bg-primary-foreground/90 mt-2 size-2 shrink-0 rotate-45' />
                {p}
              </li>
            ))}
          </ul>
        </div>
        <p className='text-sm opacity-80'>Questions from the VID practice tests and Zimbabwe&apos;s Highway Code.</p>
        <LPlate aria-hidden className='absolute -right-16 -bottom-16 size-72 rotate-12 text-[12rem] opacity-15' />
      </section>

      <section className='flex flex-col items-center justify-center gap-8 p-6'>
        <div className='flex items-center gap-3 lg:hidden'>
          <LPlate className='size-10 text-3xl' />
          <span className='text-xl font-semibold'>Learner Licence Tutor</span>
        </div>
        <div className='w-full max-w-sm space-y-2 text-center'>
          <h2 className='text-2xl font-semibold tracking-tight'>Start studying</h2>
          <p className='text-muted-foreground text-sm'>
            New here? Create a free account. Your progress is saved to it.
          </p>
        </div>
        <div className='w-full max-w-sm space-y-6'>
          <Suspense>
            <PasswordAuthForm />
          </Suspense>
          {GOOGLE_ENABLED && (
            <>
              <FieldSeparator>or</FieldSeparator>
              <div className='flex justify-center'>
                <Suspense>
                  <GoogleSignInButton />
                </Suspense>
              </div>
            </>
          )}
        </div>
      </section>
    </main>
  );
}
