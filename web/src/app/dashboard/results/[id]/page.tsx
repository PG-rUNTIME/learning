import Link from 'next/link';
import { notFound, redirect } from 'next/navigation';

import PageContainer from '@/components/layout/page-container';
import { Badge } from '@/components/ui/badge';
import { buttonVariants } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Progress } from '@/components/ui/progress';
import { RuleQuote } from '@/features/study/components/rule-quote';
import { StartQuizButton } from '@/features/study/components/start-quiz-button';
import { BackendError, backendFetch } from '@/lib/server/session';
import type { QuizResults } from '@/lib/types';
import { cn } from '@/lib/utils';

export const metadata = { title: 'Results' };
const LETTERS = 'ABCD';

export default async function ResultsPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  let r: QuizResults;
  try {
    r = await backendFetch<QuizResults>(`/quizzes/${id}/results`);
  } catch (e) {
    if (e instanceof BackendError && e.status === 404) notFound();
    if (e instanceof BackendError && e.code === 'quiz_in_progress') redirect(`/dashboard/quiz/${id}`);
    throw e;
  }
  const isMock = r.pass_mark != null;
  const isFinal = r.mode === 'final';
  const examName = isFinal ? 'final exam' : 'mock test';
  const missed = r.questions.filter((q) => !q.correct);

  return (
    <PageContainer pageTitle={isFinal ? 'Final exam results' : 'Results'}>
      <div className='flex flex-col gap-6'>
        <Card className={cn(isMock && (r.passed ? 'border-success/50' : 'border-primary/50'))}>
          <CardContent className='flex flex-wrap items-center justify-between gap-6'>
            <div>
              <p className='text-5xl font-bold tabular-nums'>
                {r.score}/{r.total}
              </p>
              <p className='text-muted-foreground mt-1'>
                {isMock
                  ? r.passed
                    ? isFinal
                      ? 'You passed the final exam. You are ready for the VID test!'
                      : 'You passed the mock test.'
                    : `Not a pass yet: you need ${r.pass_mark} of 25 to pass the ${examName}.`
                  : `${Math.round((r.score / Math.max(1, r.total)) * 100)}% correct`}
              </p>
            </div>
            {isMock && (
              <Badge variant={r.passed ? 'secondary' : 'destructive'} className='h-8 px-4 text-base'>
                {r.passed ? 'PASS' : 'FAIL'}
              </Badge>
            )}
            <div className='flex flex-wrap gap-2'>
              {missed.length > 0 && <StartQuizButton mode='review'>Review mistakes</StartQuizButton>}
              {!isFinal && (
                <StartQuizButton mode={isMock ? 'mock' : 'practice'} variant='outline'>
                  {isMock ? 'Another mock test' : 'Practise more'}
                </StartQuizButton>
              )}
              {isFinal && (
                <Link href='/dashboard/exam' className={buttonVariants({ variant: 'outline' })}>
                  Final exam page
                </Link>
              )}
              <Link href='/dashboard/overview' className={buttonVariants({ variant: 'ghost' })}>
                Overview
              </Link>
            </div>
          </CardContent>
        </Card>

        {r.by_topic.length > 1 && (
          <Card>
            <CardHeader>
              <CardTitle>By topic</CardTitle>
            </CardHeader>
            <CardContent className='grid gap-4 sm:grid-cols-2'>
              {r.by_topic.map((t) => (
                <div key={t.topic} className='flex flex-col gap-1.5 text-sm'>
                  <div className='flex justify-between'>
                    <span>{t.label}</span>
                    <span className='text-muted-foreground tabular-nums'>
                      {t.correct}/{t.total}
                    </span>
                  </div>
                  <Progress value={Math.round((t.correct / t.total) * 100)} />
                </div>
              ))}
            </CardContent>
          </Card>
        )}

        <section className='flex flex-col gap-3'>
          <h2 className='text-lg font-semibold'>
            {missed.length ? `Questions to learn (${missed.length})` : 'Every answer was right. Well done!'}
          </h2>
          {missed.map((q) => (
            <Card key={q.id}>
              <CardHeader>
                <CardTitle className='text-base leading-snug'>{q.text}</CardTitle>
                <CardDescription>
                  {q.chosen_index == null ? 'Not answered' : `You answered ${LETTERS[q.chosen_index]}: ${q.options[q.chosen_index]}`}
                </CardDescription>
              </CardHeader>
              <CardContent className='flex flex-col gap-3 sm:flex-row sm:items-start'>
                {q.image_url && (
                  // eslint-disable-next-line @next/next/no-img-element -- pictures come from the backend's media server
                  <img
                    src={q.image_url}
                    alt='Diagram for this question'
                    className='h-32 w-auto rounded-md border bg-white object-contain p-1'
                  />
                )}
                <div className='flex flex-col gap-1'>
                  <p className='font-medium text-success'>
                    Answer: {LETTERS[q.correct_index]}. {q.options[q.correct_index]}
                  </p>
                  {q.explanation && <p className='text-muted-foreground text-sm'>{q.explanation}</p>}
                  {q.rule && <RuleQuote quote={q.rule.quote} section={q.rule.section} />}
                  {q.lesson_id && (
                    <Link href={`/dashboard/learn/${q.lesson_id}`} className='text-primary text-sm font-medium hover:underline'>
                      Revise this in the lesson →
                    </Link>
                  )}
                </div>
              </CardContent>
            </Card>
          ))}
        </section>
      </div>
    </PageContainer>
  );
}
