import { IconCertificate, IconCircleCheckFilled, IconCircleDashed } from '@tabler/icons-react';
import Link from 'next/link';

import PageContainer from '@/components/layout/page-container';
import { buttonVariants } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { StartQuizButton } from '@/features/study/components/start-quiz-button';
import { backendFetch } from '@/lib/server/session';
import type { FinalExamStatus } from '@/lib/types';
import { cn } from '@/lib/utils';

export const metadata = { title: 'Final exam' };

export default async function ExamPage() {
  const st = await backendFetch<FinalExamStatus>('/final-exam');
  const steps = [
    { done: st.lessons_done >= st.lessons_total, label: `Finish all lessons (${st.lessons_done} of ${st.lessons_total})`, href: '/dashboard/learn' },
    { done: st.mocks_passed > 0, label: 'Pass at least one mock test', href: '/dashboard/mock' }
  ];
  return (
    <PageContainer
      pageTitle='Final exam'
      pageDescription='A fresh paper of 25 questions from every part of the course, mixing road signs, pictures and written questions. 8 minutes, 22 correct to pass, just like the VID test.'
    >
      <div className='grid max-w-4xl gap-4 md:grid-cols-2'>
        <Card className={cn(st.passed && 'border-success/60')}>
          <CardHeader>
            <CardTitle className='flex items-center gap-2 text-xl'>
              <IconCertificate className='size-6' /> {st.passed ? 'You passed!' : st.unlocked ? 'Ready when you are' : 'Not unlocked yet'}
            </CardTitle>
            <CardDescription>
              {st.passed
                ? `Best score ${st.best?.score}/${st.best?.total}. You are ready for your VID learner's licence test. Keep practising mock tests until the day.`
                : st.unlocked
                  ? 'Find a quiet place. The timer starts as soon as you begin and answers are revealed at the end.'
                  : 'Complete the steps below to unlock it.'}
            </CardDescription>
          </CardHeader>
          <CardContent className='flex flex-wrap gap-2'>
            {st.unlocked && (
              <StartQuizButton mode='final' size='lg'>
                {st.best ? 'Take the final exam again' : 'Start the final exam'}
              </StartQuizButton>
            )}
            {st.best && (
              <Link href={`/dashboard/results/${st.best.session_id}`} className={buttonVariants({ variant: 'outline', size: 'lg' })}>
                Best result
              </Link>
            )}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Your path to the exam</CardTitle>
          </CardHeader>
          <CardContent>
            <ol className='flex flex-col gap-3'>
              {steps.map((s) => (
                <li key={s.label} className='flex items-center gap-3'>
                  {s.done ? (
                    <IconCircleCheckFilled className='text-success size-6 shrink-0' />
                  ) : (
                    <IconCircleDashed className='text-muted-foreground size-6 shrink-0' />
                  )}
                  <span className={cn('flex-1 text-sm', s.done && 'text-muted-foreground line-through')}>{s.label}</span>
                  {!s.done && (
                    <Link href={s.href} className={buttonVariants({ variant: 'ghost', size: 'sm' })}>
                      Go
                    </Link>
                  )}
                </li>
              ))}
              <li className='flex items-center gap-3'>
                {st.passed ? (
                  <IconCircleCheckFilled className='text-success size-6 shrink-0' />
                ) : (
                  <IconCircleDashed className='text-muted-foreground size-6 shrink-0' />
                )}
                <span className='flex-1 text-sm'>Pass the final exam</span>
              </li>
            </ol>
          </CardContent>
        </Card>
      </div>
    </PageContainer>
  );
}
