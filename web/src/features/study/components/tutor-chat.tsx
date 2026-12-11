'use client';

import { useEffect, useRef, useState } from 'react';

import { LPlate } from '@/components/brand';
import { useUser } from '@/components/layout/user-provider';
import { Avatar, AvatarFallback, AvatarImage } from '@/components/ui/avatar';
import { Button } from '@/components/ui/button';
import { Spinner } from '@/components/ui/spinner';
import { Textarea } from '@/components/ui/textarea';
import { ApiRequestError, post } from '@/lib/api-client';
import type { TutorReply } from '@/lib/types';
import { cn } from '@/lib/utils';

type Msg = { id: number; role: 'user' | 'tutor'; text: string; reply?: TutorReply; error?: boolean };

const SUGGESTIONS = [
  'Who has right of way at a traffic circle?',
  'What should I do when the robot is amber?',
  'Where am I not allowed to overtake?',
  'When must I stop at a railway level crossing?'
];

export function TutorChat() {
  const user = useUser();
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [input, setInput] = useState('');
  const [busy, setBusy] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);
  const nextId = useRef(1);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [msgs, busy]);

  const history = () => {
    const pairs: [string, string][] = [];
    for (let i = 0; i < msgs.length - 1; i++) {
      const a = msgs[i];
      const b = msgs[i + 1];
      if (a.role === 'user' && b.role === 'tutor' && b.reply?.status === 'answered') pairs.push([a.text, b.text]);
    }
    return pairs.slice(-3);
  };

  const send = async (text = input) => {
    const q = text.trim();
    if (!q || busy) return;
    setInput('');
    setMsgs((m) => [...m, { id: nextId.current++, role: 'user', text: q }]);
    setBusy(true);
    try {
      const reply = await post<TutorReply>('tutor/ask', { question: q, history: history() });
      setMsgs((m) => [...m, { id: nextId.current++, role: 'tutor', text: reply.answer, reply }]);
    } catch (e) {
      const err = e as ApiRequestError;
      setMsgs((m) => [...m, { id: nextId.current++, role: 'tutor', text: err.message, error: true }]);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className='mx-auto flex min-h-0 w-full max-w-3xl flex-1 flex-col'>
      <div className='flex-1 space-y-4 overflow-y-auto p-4 md:p-6'>
        {msgs.length === 0 && (
          <div className='flex flex-col items-center gap-6 py-10 text-center'>
            <LPlate className='size-14 text-4xl' />
            <div className='space-y-1'>
              <h1 className='text-2xl font-semibold'>Ask the tutor</h1>
              <p className='text-muted-foreground max-w-md text-sm'>
                Ask anything about the road rules. Answers come from Zimbabwe&apos;s highway code, with the section
                they came from.
              </p>
            </div>
            <div className='grid w-full gap-2 sm:grid-cols-2'>
              {SUGGESTIONS.map((s) => (
                <button
                  key={s}
                  type='button'
                  onClick={() => send(s)}
                  className='hover:bg-muted rounded-xl border p-3 text-left text-sm transition-colors'
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}

        {msgs.map((m) =>
          m.role === 'user' ? (
            <div key={m.id} className='flex items-end justify-end gap-2'>
              <div className='bg-primary text-primary-foreground max-w-[85%] rounded-2xl rounded-br-sm px-4 py-2.5 whitespace-pre-wrap'>
                {m.text}
              </div>
              <Avatar className='size-7'>
                {user.avatar_url && <AvatarImage src={user.avatar_url} alt='' referrerPolicy='no-referrer' />}
                <AvatarFallback>{(user.name ?? user.email ?? '?')[0]}</AvatarFallback>
              </Avatar>
            </div>
          ) : (
            <div key={m.id} className='flex items-end gap-2'>
              <LPlate className='size-7 text-base' />
              <div
                className={cn(
                  'bg-muted max-w-[85%] rounded-2xl rounded-bl-sm px-4 py-2.5',
                  m.error && 'bg-destructive/10 text-destructive'
                )}
              >
                <p className='leading-relaxed whitespace-pre-wrap'>{m.text}</p>
                {m.reply?.sources.length ? (
                  <div className='mt-2 space-y-1 border-t pt-2'>
                    {m.reply.sources.map((s, i) => (
                      <details key={i} className='text-xs'>
                        <summary className='text-primary cursor-pointer font-medium'>
                          Highway code: {s.section ?? 'section'}
                          {s.page ? ` (page ${s.page})` : ''}
                        </summary>
                        <p className='text-muted-foreground mt-1 whitespace-pre-wrap'>{s.excerpt}…</p>
                      </details>
                    ))}
                    <p className='text-muted-foreground text-[11px]'>AI answer. Check the highway code text above.</p>
                  </div>
                ) : null}
              </div>
            </div>
          )
        )}
        {busy && (
          <div className='text-muted-foreground flex items-center gap-2 text-sm'>
            <Spinner /> The tutor is reading the highway code…
          </div>
        )}
        <div ref={endRef} />
      </div>

      <form
        className='bg-background sticky bottom-0 flex items-end gap-2 border-t p-3 md:p-4'
        onSubmit={(e) => {
          e.preventDefault();
          void send();
        }}
      >
        <Textarea
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault();
              void send();
            }
          }}
          placeholder='Ask about road rules, signs or the test…'
          aria-label='Your question'
          maxLength={1000}
          rows={1}
          className='max-h-40 min-h-11 resize-none'
        />
        <Button type='submit' disabled={busy || !input.trim()} className='h-11'>
          Ask
        </Button>
      </form>
    </div>
  );
}
