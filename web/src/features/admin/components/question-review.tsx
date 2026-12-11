'use client';

import { useEffect, useState } from 'react';
import { toast } from 'sonner';

import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select';
import { Sheet, SheetContent, SheetDescription, SheetFooter, SheetHeader, SheetTitle } from '@/components/ui/sheet';
import { Spinner } from '@/components/ui/spinner';
import { Switch } from '@/components/ui/switch';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { Textarea } from '@/components/ui/textarea';
import { ApiRequestError, api, patch, toSearchParams } from '@/lib/api-client';
import type { AdminQuestion } from '@/lib/types';
import { cn } from '@/lib/utils';
import { RuleQuote } from '@/features/study/components/rule-quote';

const LETTERS = 'ABCD';
const PAGE = 50;
const TOPICS: Record<string, string> = {
  right_of_way: 'Right of way',
  signs_signals_markings: 'Signs & markings',
  speed_limits: 'Speed limits',
  vehicle_types: 'Vehicles & loads',
  general_rules: 'Rules of the road'
};
const STATUS_VARIANT = { active: 'secondary', draft: 'default', retired: 'outline' } as const;

export function QuestionReview() {
  const [filters, setFilters] = useState({ status: 'draft', topic: '', needs_review: '' });
  const [offset, setOffset] = useState(0);
  const [rows, setRows] = useState<AdminQuestion[] | null>(null);
  const [editing, setEditing] = useState<AdminQuestion | null>(null);

  const query = toSearchParams({ ...filters, offset, limit: PAGE });
  useEffect(() => {
    let live = true;
    api<AdminQuestion[]>(`admin/questions?${query}`)
      .then((r) => live && setRows(r))
      .catch((e: ApiRequestError) => {
        if (!live) return;
        toast.error(e.message);
        setRows([]);
      });
    return () => {
      live = false;
    };
  }, [query]);

  const setFilter = (k: keyof typeof filters, v: string) => {
    setRows(null);
    setOffset(0);
    setFilters((f) => ({ ...f, [k]: v }));
  };
  const page = (o: number) => {
    setRows(null);
    setOffset(o);
  };

  return (
    <div className='flex flex-col gap-4'>
      <div className='flex flex-wrap items-end gap-3'>
        <Filter label='Status' value={filters.status} onChange={(v) => setFilter('status', v)}
          options={[['', 'All'], ['draft', 'Drafts (hidden)'], ['active', 'Live'], ['retired', 'Retired']]} />
        <Filter label='Topic' value={filters.topic} onChange={(v) => setFilter('topic', v)}
          options={[['', 'All topics'], ...Object.entries(TOPICS)]} />
        <Filter label='Flagged' value={filters.needs_review} onChange={(v) => setFilter('needs_review', v)}
          options={[['', 'Any'], ['true', 'Needs review'], ['false', 'Checked']]} />
      </div>

      <div className='rounded-xl border'>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className='w-20'>ID</TableHead>
              <TableHead>Question</TableHead>
              <TableHead className='hidden md:table-cell'>Answer</TableHead>
              <TableHead>Status</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows === null ? (
              <TableRow>
                <TableCell colSpan={4} className='py-10 text-center'>
                  <Spinner className='mx-auto' />
                </TableCell>
              </TableRow>
            ) : rows.length === 0 ? (
              <TableRow>
                <TableCell colSpan={4} className='text-muted-foreground py-10 text-center'>
                  No questions match these filters.
                </TableCell>
              </TableRow>
            ) : (
              rows.map((q) => (
                <TableRow key={q.id} className='cursor-pointer' onClick={() => setEditing(q)}>
                  <TableCell className='font-mono text-xs'>{q.id}</TableCell>
                  <TableCell className='max-w-md'>
                    <div className='truncate font-medium'>{q.text}</div>
                    {q.review_notes.length > 0 && (
                      <div className='text-primary truncate text-xs'>{q.review_notes.join('; ')}</div>
                    )}
                  </TableCell>
                  <TableCell className='text-muted-foreground hidden max-w-xs truncate md:table-cell'>
                    {q.answer_index != null ? `${LETTERS[q.answer_index]}. ${q.options[q.answer_index]}` : '—'}
                  </TableCell>
                  <TableCell>
                    <Badge variant={STATUS_VARIANT[q.status]}>{q.status === 'active' ? 'live' : q.status}</Badge>
                  </TableCell>
                </TableRow>
              ))
            )}
          </TableBody>
        </Table>
      </div>

      <div className='flex items-center justify-between'>
        <span className='text-muted-foreground text-sm'>
          {rows?.length ? `Showing ${offset + 1}–${offset + rows.length}` : ''}
        </span>
        <div className='flex gap-2'>
          <Button variant='outline' size='sm' disabled={offset === 0} onClick={() => page(Math.max(0, offset - PAGE))}>
            Previous
          </Button>
          <Button variant='outline' size='sm' disabled={(rows?.length ?? 0) < PAGE} onClick={() => page(offset + PAGE)}>
            Next
          </Button>
        </div>
      </div>

      <QuestionEditor
        key={editing?.id ?? 'none'}
        question={editing}
        onClose={() => setEditing(null)}
        onSaved={(q) => {
          setRows((r) => r?.map((x) => (x.id === q.id ? q : x)) ?? null);
          setEditing(null);
        }}
      />
    </div>
  );
}

function Filter({ label, value, onChange, options }: {
  label: string; value: string; onChange: (v: string) => void; options: [string, string][];
}) {
  return (
    <div className='flex flex-col gap-1.5'>
      <Label className='text-muted-foreground text-xs'>{label}</Label>
      <NativeSelect value={value} onChange={(e) => onChange(e.target.value)} aria-label={label}>
        {options.map(([v, l]) => (
          <NativeSelectOption key={v} value={v}>{l}</NativeSelectOption>
        ))}
      </NativeSelect>
    </div>
  );
}

function QuestionEditor({ question, onClose, onSaved }: {
  question: AdminQuestion | null; onClose: () => void; onSaved: (q: AdminQuestion) => void;
}) {
  const [draft, setDraft] = useState<AdminQuestion | null>(question);
  const [saving, setSaving] = useState(false);

  const save = async (publish?: boolean) => {
    if (!draft) return;
    setSaving(true);
    try {
      const options = draft.options.map((o) => o.trim()).filter(Boolean);
      const saved = await patch<AdminQuestion>(`admin/questions/${draft.id}`, {
        text: draft.text.trim(),
        options,
        answer_index: draft.answer_index,
        topic: draft.topic,
        explanation: draft.explanation?.trim() || null,
        status: publish ? 'active' : draft.status,
        needs_review: publish ? false : draft.needs_review
      });
      toast.success(publish ? `${saved.id} is now live` : `${saved.id} saved`);
      onSaved(saved);
    } catch (e) {
      toast.error((e as ApiRequestError).message);
    } finally {
      setSaving(false);
    }
  };

  const set = <K extends keyof AdminQuestion>(k: K, v: AdminQuestion[K]) => setDraft((d) => (d ? { ...d, [k]: v } : d));

  return (
    <Sheet open={!!question} onOpenChange={(open) => !open && onClose()}>
      <SheetContent className='w-full overflow-y-auto sm:max-w-xl'>
        {draft && (
          <>
            <SheetHeader>
              <SheetTitle>Question {draft.id}</SheetTitle>
              <SheetDescription>
                {draft.test_number ? `From practice test ${draft.test_number}. ` : ''}
                {draft.duplicate_of ? `Repeat of ${draft.duplicate_of} (hidden from learners). ` : ''}
              </SheetDescription>
            </SheetHeader>
            <div className='flex flex-col gap-5 px-4'>
              {draft.review_notes.length > 0 && (
                <div className='bg-primary/10 text-primary rounded-lg p-3 text-sm'>
                  <p className='font-medium'>Flagged when the PDF was extracted:</p>
                  <ul className='list-disc pl-5'>
                    {draft.review_notes.map((n) => <li key={n}>{n}</li>)}
                  </ul>
                </div>
              )}
              {draft.image_url && (
                // eslint-disable-next-line @next/next/no-img-element -- pictures come from the backend's media server
                <img src={draft.image_url} alt='Diagram for this question' className='max-h-56 w-auto self-start rounded-md border bg-white object-contain p-1' />
              )}
              <div className='flex flex-col gap-1.5'>
                <Label htmlFor='q-text'>Question</Label>
                <Textarea id='q-text' value={draft.text} onChange={(e) => set('text', e.target.value)} rows={3} />
              </div>
              <fieldset className='flex flex-col gap-2'>
                <legend className='mb-1.5 text-sm font-medium'>Options (tick the correct one)</legend>
                {[0, 1, 2, 3].map((i) => (
                  <div key={i} className='flex items-center gap-2'>
                    <input
                      type='radio'
                      name='answer'
                      aria-label={`Option ${LETTERS[i]} is correct`}
                      checked={draft.answer_index === i}
                      disabled={!draft.options[i]?.trim()}
                      onChange={() => set('answer_index', i)}
                      className='accent-primary size-4'
                    />
                    <span className='w-4 font-mono text-sm'>{LETTERS[i]}</span>
                    <Input
                      value={draft.options[i] ?? ''}
                      placeholder={i === 3 ? 'Optional 4th option' : ''}
                      onChange={(e) => {
                        const opts = [...draft.options];
                        opts[i] = e.target.value;
                        set('options', opts.slice(0, Math.max(3, opts.findLastIndex((o) => o?.trim()) + 1)));
                      }}
                      className={cn(draft.answer_index === i && 'border-success')}
                    />
                  </div>
                ))}
              </fieldset>
              <div className='flex flex-col gap-1.5'>
                <Label htmlFor='q-topic'>Topic</Label>
                <NativeSelect id='q-topic' value={draft.topic} onChange={(e) => set('topic', e.target.value)}>
                  {Object.entries(TOPICS).map(([v, l]) => <NativeSelectOption key={v} value={v}>{l}</NativeSelectOption>)}
                </NativeSelect>
              </div>
              <div className='flex flex-col gap-1.5'>
                {draft.grounded_explanation && (
                  <div className='bg-muted/50 mb-2 flex flex-col gap-2 rounded-lg p-3 text-sm'>
                    <p className='font-medium'>Explanation from the highway code (shown unless you write your own)</p>
                    <p>{draft.grounded_explanation}</p>
                    {draft.grounded_quote && <RuleQuote quote={draft.grounded_quote} section={draft.grounded_section ?? null} />}
                    <Button
                      type='button'
                      variant='outline'
                      size='sm'
                      className='self-start'
                      onClick={() => set('explanation', draft.grounded_explanation ?? null)}
                    >
                      Copy into the editor to adjust it
                    </Button>
                  </div>
                )}
                <Label htmlFor='q-exp'>Your explanation (optional)</Label>
                <Textarea
                  id='q-exp'
                  value={draft.explanation ?? ''}
                  onChange={(e) => set('explanation', e.target.value)}
                  rows={4}
                  placeholder='Leave empty to use the highway code explanation above.'
                />
              </div>
              <div className='flex items-center justify-between gap-4'>
                <div className='flex flex-col gap-1.5'>
                  <Label htmlFor='q-status'>Status</Label>
                  <NativeSelect id='q-status' value={draft.status} onChange={(e) => set('status', e.target.value as AdminQuestion['status'])}>
                    <NativeSelectOption value='active'>Live</NativeSelectOption>
                    <NativeSelectOption value='draft'>Draft (hidden)</NativeSelectOption>
                    <NativeSelectOption value='retired'>Retired</NativeSelectOption>
                  </NativeSelect>
                </div>
                <div className='flex items-center gap-2'>
                  <Switch id='q-flag' checked={draft.needs_review} onCheckedChange={(v) => set('needs_review', v)} />
                  <Label htmlFor='q-flag'>Needs review</Label>
                </div>
              </div>
            </div>
            <SheetFooter className='flex-row flex-wrap gap-2'>
              <Button onClick={() => save(true)} disabled={saving || draft.answer_index == null}>
                {saving && <Spinner />}
                Save and publish
              </Button>
              <Button variant='outline' onClick={() => save()} disabled={saving}>
                Save
              </Button>
            </SheetFooter>
          </>
        )}
      </SheetContent>
    </Sheet>
  );
}
