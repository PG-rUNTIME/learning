'use client';

import { IconCertificate, IconCircleCheckFilled, IconCircleDashed, IconLock, IconPlayerPlayFilled } from '@tabler/icons-react';
import Link from 'next/link';

import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from '@/components/ui/accordion';
import { Progress } from '@/components/ui/progress';
import type { Course } from '@/lib/types';
import { cn } from '@/lib/utils';

/** The course outline: modules open and close; each lesson shows its length and whether it's done. */
export function CourseContents({ course, currentId }: { course: Course; currentId: string }) {
  const current = course.modules.find((m) => m.lessons.some((l) => l.id === currentId));
  const pct = course.total ? Math.round((course.completed / course.total) * 100) : 0;
  return (
    <div className='bg-card flex flex-col overflow-hidden rounded-xl border'>
      <div className='flex flex-col gap-2 border-b p-4'>
        <div className='flex items-baseline justify-between'>
          <h2 className='font-semibold'>Course content</h2>
          <span className='text-muted-foreground text-xs'>
            {course.completed}/{course.total} done
          </span>
        </div>
        <Progress value={pct} aria-label={`${pct}% of the course done`} />
      </div>
      <Accordion multiple defaultValue={current ? [current.id] : []} className='max-h-[70vh] overflow-y-auto'>
        {course.modules.map((m, mi) => {
          const minutes = m.lessons.reduce((n, l) => n + l.minutes, 0);
          return (
            <AccordionItem key={m.id} value={m.id} className='border-b last:border-b-0'>
              <AccordionTrigger className='px-4 py-3 hover:no-underline'>
                <span className='flex min-w-0 flex-col items-start gap-0.5 text-left'>
                  <span className='flex items-center gap-1.5 text-sm font-semibold'>
                    {m.locked && <IconLock className='text-muted-foreground size-3.5' />}
                    {mi + 1}. {m.title}
                  </span>
                  <span className='text-muted-foreground text-xs font-normal'>
                    {m.completed}/{m.lessons.length} lessons · {minutes} min
                  </span>
                </span>
              </AccordionTrigger>
              <AccordionContent className='pb-0 [&_a]:no-underline [&_a:hover]:no-underline'>
                <ol>
                  {m.lessons.map((l, li) => {
                    const isCurrent = l.id === currentId;
                    const icon = m.locked ? (
                      <IconLock className='text-muted-foreground size-4' />
                    ) : isCurrent ? (
                      <IconPlayerPlayFilled className='text-primary size-4' />
                    ) : l.completed ? (
                      <IconCircleCheckFilled className='text-success size-4' />
                    ) : (
                      <IconCircleDashed className='text-muted-foreground size-4' />
                    );
                    return (
                      <li key={l.id}>
                        <Link
                          href={`/dashboard/learn/${l.id}`}
                          aria-current={isCurrent ? 'page' : undefined}
                          className={cn(
                            'flex items-start gap-3 px-4 py-2.5 text-sm transition',
                            isCurrent ? 'bg-primary/10' : 'hover:bg-muted/60',
                            m.locked && 'text-muted-foreground'
                          )}
                        >
                          <span className='mt-0.5 shrink-0'>{icon}</span>
                          <span className='flex min-w-0 flex-1 flex-col'>
                            <span className={cn('leading-snug', isCurrent && 'font-semibold')}>
                              {li + 1}. {l.title}
                            </span>
                            <span className='text-muted-foreground text-xs'>
                              {l.minutes} min
                              {l.check_total ? ` · quick check ${l.check_score}/${l.check_total}` : ''}
                            </span>
                          </span>
                        </Link>
                      </li>
                    );
                  })}
                </ol>
              </AccordionContent>
            </AccordionItem>
          );
        })}
      </Accordion>
      <Link href='/dashboard/exam' className='hover:bg-muted/60 flex items-center gap-3 border-t px-4 py-3 text-sm transition'>
        <IconCertificate className={cn('size-5', course.final_exam.passed ? 'text-success' : 'text-primary')} />
        <span className='flex flex-col'>
          <span className='font-semibold'>Final exam</span>
          <span className='text-muted-foreground text-xs'>
            {course.final_exam.passed ? 'Passed' : course.final_exam.unlocked ? 'Unlocked' : 'Unlocks when you finish the course'}
          </span>
        </span>
      </Link>
    </div>
  );
}
