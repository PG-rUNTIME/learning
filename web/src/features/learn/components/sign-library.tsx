'use client';

import { useMemo, useState } from 'react';

import { Input } from '@/components/ui/input';
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group';
import { Flashcards } from '@/features/learn/components/lesson-experience';
import type { RoadSign } from '@/lib/types';

const KINDS = [
  { id: 'all', label: 'All' },
  { id: 'regulatory', label: 'Regulatory' },
  { id: 'warning', label: 'Warning' },
  { id: 'guidance', label: 'Guidance' },
  { id: 'signal', label: 'Traffic signals' }
];

export function SignLibrary({ signs }: { signs: RoadSign[] }) {
  const [kind, setKind] = useState('all');
  const [q, setQ] = useState('');
  const [mode, setMode] = useState<'browse' | 'cards'>('browse');
  const shown = useMemo(
    () =>
      signs.filter(
        (s) =>
          (kind === 'all' || s.kind === kind) &&
          (!q || `${s.name} ${s.code ?? ''}`.toLowerCase().includes(q.toLowerCase()))
      ),
    [signs, kind, q]
  );
  return (
    <div className='flex flex-col gap-4'>
      <div className='flex flex-wrap items-center gap-3'>
        <Tabs value={kind} onValueChange={(v) => setKind(String(v))}>
          <TabsList>
            {KINDS.map((k) => (
              <TabsTrigger key={k.id} value={k.id}>
                {k.label}
              </TabsTrigger>
            ))}
          </TabsList>
        </Tabs>
        <Input placeholder='Search signs' value={q} onChange={(e) => setQ(e.target.value)} className='w-48' aria-label='Search signs' />
        <ToggleGroup value={[mode]} onValueChange={(v) => v[0] && setMode(v[0] as 'browse' | 'cards')} variant='outline' className='ml-auto'>
          <ToggleGroupItem value='browse'>Browse</ToggleGroupItem>
          <ToggleGroupItem value='cards'>Flashcards</ToggleGroupItem>
        </ToggleGroup>
      </div>
      {mode === 'cards' ? (
        <Flashcards
          key={kind + q}
          cards={shown.map((s) => ({
            front: 'What does this sign mean?',
            back: `${s.name}${s.code ? ` (${s.code})` : ''}`,
            sign: { id: s.id, code: s.code, name: s.name, image_url: s.image_url }
          }))}
        />
      ) : (
        <div className='grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6'>
          {shown.map((s) => (
            <figure key={s.id} className='bg-card flex flex-col items-center gap-2 rounded-xl border p-3 text-center'>
              {s.image_url && (
                // eslint-disable-next-line @next/next/no-img-element -- pictures come from the backend
                <img src={s.image_url} alt={s.name} loading='lazy' className='h-24 w-auto object-contain' />
              )}
              <figcaption className='text-xs leading-tight font-medium'>
                {s.name}
                {s.code && <span className='text-muted-foreground block'>{s.code}</span>}
              </figcaption>
            </figure>
          ))}
          {!shown.length && <p className='text-muted-foreground col-span-full text-sm'>No signs match.</p>}
        </div>
      )}
    </div>
  );
}
