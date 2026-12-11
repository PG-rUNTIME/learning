'use client';

import { IconAlertTriangle, IconBook2, IconCertificate, IconClock, IconRotate, IconTarget } from '@tabler/icons-react';
import Link from 'next/link';
import { useState } from 'react';
import { toast } from 'sonner';

import { Alert, AlertDescription } from '@/components/ui/alert';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Field, FieldLabel } from '@/components/ui/field';
import { Input } from '@/components/ui/input';
import { Spinner } from '@/components/ui/spinner';
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group';
import { ApiRequestError, put } from '@/lib/api-client';
import type { Plan, PlanItem } from '@/lib/types';
import { cn } from '@/lib/utils';

const MINUTES = [15, 30, 45, 60, 90];

const ICON = { lesson: IconBook2, mock: IconTarget, final: IconCertificate, review: IconRotate };

function href(it: PlanItem) {
  if (it.kind === 'lesson' && it.lesson_id) return `/dashboard/learn/${it.lesson_id}`;
  if (it.kind === 'mock') return '/dashboard/mock';
  if (it.kind === 'final') return '/dashboard/exam';
  return '/dashboard/practice';
}

function niceDate(iso: string) {
  return new Date(`${iso}T00:00:00`).toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short' });
}

export function StudyPlan({ initial }: { initial: Plan }) {
  const [plan, setPlan] = useState(initial);
  const [date, setDate] = useState(initial.has_plan ? initial.test_date : '');
  const [minutes, setMinutes] = useState(initial.has_plan ? initial.daily_minutes : 30);
  const [busy, setBusy] = useState(false);
  const [tomorrow] = useState(() => new Date(Date.now() + 86_400_000).toISOString().slice(0, 10));

  const save = async (e: React.SubmitEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!date) return toast.error('Choose your test date.');
    setBusy(true);
    try {
      setPlan(await put<Plan>('me/plan', { test_date: date, daily_minutes: minutes }));
      toast.success('Your study plan is ready.');
    } catch (err) {
      toast.error((err as ApiRequestError).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className='grid gap-6 lg:grid-cols-[320px_minmax(0,1fr)]'>
      <Card className='h-fit'>
        <CardHeader>
          <CardTitle>Your test</CardTitle>
          <CardDescription>You can change these any time.</CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={save} className='flex flex-col gap-4' aria-label='Study plan settings'>
            <Field>
              <FieldLabel htmlFor='test-date'>VID test date</FieldLabel>
              <Input id='test-date' type='date' min={tomorrow} value={date} onChange={(e) => setDate(e.target.value)} required />
            </Field>
            <Field>
              <FieldLabel>Minutes a day</FieldLabel>
              <ToggleGroup
                value={[String(minutes)]}
                onValueChange={(v) => v[0] && setMinutes(Number(v[0]))}
                variant='outline'
                className='flex-wrap'
              >
                {MINUTES.map((m) => (
                  <ToggleGroupItem key={m} value={String(m)} aria-label={`${m} minutes`}>
                    {m}
                  </ToggleGroupItem>
                ))}
              </ToggleGroup>
            </Field>
            <Button type='submit' disabled={busy}>
              {busy && <Spinner />}
              {plan.has_plan ? 'Update my plan' : 'Make my plan'}
            </Button>
          </form>
        </CardContent>
      </Card>

      {plan.has_plan ? (
        <div className='flex flex-col gap-4'>
          <div className='grid gap-3 sm:grid-cols-3'>
            <Stat label='Days to your test' value={String(plan.days_left)} />
            <Stat label='Lessons left' value={String(plan.lessons_left)} />
            <Stat label='Minutes a day needed' value={String(plan.needed_minutes_per_day)} />
          </div>
          {plan.behind && (
            <Alert>
              <IconAlertTriangle />
              <AlertDescription>
                To finish in time you need about {plan.needed_minutes_per_day} minutes a day, more than the {plan.daily_minutes} you
                chose. Study a little longer, or move your test date.
              </AlertDescription>
            </Alert>
          )}
          <Card>
            <CardHeader>
              <CardTitle>Today</CardTitle>
              <CardDescription>
                {plan.today ? `About ${plan.today.minutes} minutes` : 'Nothing planned for today. Enjoy your rest day!'}
              </CardDescription>
            </CardHeader>
            {plan.today && (
              <CardContent className='flex flex-col gap-2'>
                {plan.today.items.map((it, i) => (
                  <PlanRow key={i} item={it} big />
                ))}
              </CardContent>
            )}
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Coming up</CardTitle>
            </CardHeader>
            <CardContent>
              <ol className='flex flex-col gap-4'>
                {plan.days
                  .filter((d) => !plan.today || d.date !== plan.today.date)
                  .map((d) => (
                    <li key={d.date} className='grid gap-2 sm:grid-cols-[110px_minmax(0,1fr)]'>
                      <div className='text-sm'>
                        <p className='font-semibold'>{niceDate(d.date)}</p>
                        <p className='text-muted-foreground flex items-center gap-1 text-xs'>
                          <IconClock className='size-3' /> {d.minutes} min
                        </p>
                      </div>
                      <div className='flex flex-col gap-1.5'>
                        {d.items.map((it, i) => (
                          <PlanRow key={i} item={it} />
                        ))}
                      </div>
                    </li>
                  ))}
                <li className='grid gap-2 sm:grid-cols-[110px_minmax(0,1fr)]'>
                  <p className='text-sm font-semibold'>{niceDate(plan.test_date)}</p>
                  <Badge className='w-fit'>Your VID test. Good luck!</Badge>
                </li>
              </ol>
            </CardContent>
          </Card>
        </div>
      ) : (
        <Card className='h-fit'>
          <CardHeader>
            <CardTitle>No plan yet</CardTitle>
            <CardDescription>
              Choose your test date and how many minutes you can study each day. Your plan updates itself as you finish
              lessons.
            </CardDescription>
          </CardHeader>
        </Card>
      )}
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <Card>
      <CardContent className='py-4'>
        <p className='text-3xl font-bold tabular-nums'>{value}</p>
        <p className='text-muted-foreground text-sm'>{label}</p>
      </CardContent>
    </Card>
  );
}

function PlanRow({ item, big }: { item: PlanItem; big?: boolean }) {
  const Icon = ICON[item.kind];
  return (
    <Link
      href={href(item)}
      className={cn('hover:bg-muted/50 flex items-center gap-3 rounded-lg border px-3 transition', big ? 'py-3' : 'py-2 text-sm')}
    >
      <Icon className='text-primary size-5 shrink-0' />
      <span className='flex min-w-0 flex-1 flex-col'>
        <span className='truncate font-medium'>{item.title}</span>
        {item.module && <span className='text-muted-foreground truncate text-xs'>{item.module}</span>}
      </span>
      {item.locked && <Badge variant='outline'>Full course</Badge>}
      <span className='text-muted-foreground shrink-0 text-xs'>{item.minutes} min</span>
    </Link>
  );
}
