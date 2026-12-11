import Link from 'next/link';

import PageContainer from '@/components/layout/page-container';
import { Badge } from '@/components/ui/badge';
import { buttonVariants } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Progress } from '@/components/ui/progress';
import { StartQuizButton } from '@/features/study/components/start-quiz-button';
import { TopicAccuracyChart } from '@/features/study/components/topic-accuracy-chart';
import { backendFetch, requireUser } from '@/lib/server/session';
import type { Course, Plan, Progress as ProgressData, Usage } from '@/lib/types';
import { cn } from '@/lib/utils';

export const metadata = { title: 'Overview' };

const pct = (x: number | null | undefined) => (x == null ? '–' : `${Math.round(x * 100)}%`);

export default async function OverviewPage() {
  const [me, progress, usage, course, plan] = await Promise.all([
    requireUser(),
    backendFetch<ProgressData>('/me/progress'),
    backendFetch<Usage>('/me/usage'),
    backendFetch<Course>('/course'),
    backendFetch<Plan>('/me/plan')
  ]);
  const coursePct = course.total ? Math.round((course.completed / course.total) * 100) : 0;
  const first = me.name?.split(' ')[0];
  const toFix = progress.questions_seen - progress.currently_correct;
  const passedMocks = progress.mock_tests.filter((m) => m.passed).length;
  const weakest = progress.by_topic.find((t) => t.topic === progress.weakest_topic);
  const isNew = progress.answered === 0;

  return (
    <PageContainer
      pageTitle={first ? `Hi ${first}` : 'Your progress'}
      pageDescription={
        isNew
          ? 'Start with the first lesson, then practise the test questions. Your progress is saved to your account.'
          : `You've answered ${progress.answered} questions so far.`
      }
      pageHeaderAction={
        <div className='flex flex-wrap gap-2'>
          <StartQuizButton mode='practice'>Practice now</StartQuizButton>
          <StartQuizButton mode='mock' variant='outline'>
            Mock test
          </StartQuizButton>
        </div>
      }
    >
      <div className='flex flex-col gap-4'>
        <div className='grid gap-4 lg:grid-cols-2'>
          <Card>
            <CardHeader>
              <CardDescription>Course · {course.completed} of {course.total} lessons</CardDescription>
              <CardTitle className='text-xl'>{course.next_lesson ? course.next_lesson.title : 'Every lesson done!'}</CardTitle>
              {course.next_lesson && <CardDescription>{course.next_lesson.module}</CardDescription>}
            </CardHeader>
            <CardContent className='flex flex-col gap-3'>
              <Progress value={coursePct} />
              <Link
                href={course.next_lesson ? `/dashboard/learn/${course.next_lesson.id}` : '/dashboard/exam'}
                className={cn(buttonVariants(), 'w-fit')}
              >
                {course.next_lesson ? (course.completed ? 'Continue learning' : 'Start the course') : 'Final exam'}
              </Link>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardDescription>
                {plan.has_plan ? `${plan.days_left} days to your VID test` : 'Study plan'}
              </CardDescription>
              <CardTitle className='text-xl'>
                {plan.has_plan ? (plan.today ? `Today: about ${plan.today.minutes} minutes` : 'Nothing planned today') : 'When is your test?'}
              </CardTitle>
            </CardHeader>
            <CardContent className='flex flex-col gap-2'>
              {plan.has_plan ? (
                <>
                  {plan.today?.items.slice(0, 3).map((it, i) => (
                    <p key={i} className='text-sm'>
                      <span className='text-primary font-medium'>•</span> {it.title}
                      <span className='text-muted-foreground'> · {it.minutes} min</span>
                    </p>
                  ))}
                  <Link href='/dashboard/plan' className={cn(buttonVariants({ variant: 'outline' }), 'mt-1 w-fit')}>
                    Open my plan
                  </Link>
                </>
              ) : (
                <>
                  <p className='text-muted-foreground text-sm'>
                    Add your test date and we&apos;ll plan your lessons, mock tests and final exam day by day.
                  </p>
                  <Link href='/dashboard/plan' className={cn(buttonVariants({ variant: 'outline' }), 'w-fit')}>
                    Make a study plan
                  </Link>
                </>
              )}
            </CardContent>
          </Card>
        </div>

        {progress.ready_for_test && (
          <Card className='border-success/40 bg-success/5'>
            <CardContent className='font-medium'>
              You passed your last 3 mock tests. You look ready for the real VID test!
            </CardContent>
          </Card>
        )}

        <div className='grid gap-4 sm:grid-cols-2 xl:grid-cols-4'>
          <Stat label='Correct answers' value={pct(progress.accuracy)} hint={`${progress.correct} of ${progress.answered}`} />
          <Stat
            label='Questions mastered'
            value={`${progress.currently_correct}`}
            hint={`of ${progress.questions_available} in the bank`}
            progress={progress.currently_correct / Math.max(1, progress.questions_available)}
          />
          <Stat
            label='Mock tests passed'
            value={`${passedMocks}/${progress.mock_tests.length}`}
            hint='22 of 25 needed to pass'
          />
          <Stat label='To fix' value={`${toFix}`} hint='Questions your last answer got wrong'>
            {toFix > 0 && (
              <StartQuizButton mode='review' size='sm' variant='secondary' className='mt-2'>
                Review mistakes
              </StartQuizButton>
            )}
          </Stat>
        </div>

        <div className='grid gap-4 lg:grid-cols-5'>
          <Card className='lg:col-span-3'>
            <CardHeader>
              <CardTitle>Correct answers by topic</CardTitle>
              <CardDescription>
                {weakest
                  ? `Weakest topic: ${weakest.label}. Practise it next.`
                  : progress.by_topic.length
                    ? 'Your weakest topic appears after 5 answers in a topic.'
                    : 'Answer some questions to see your topics.'}
              </CardDescription>
            </CardHeader>
            <CardContent>
              {progress.by_topic.length ? (
                <TopicAccuracyChart
                  data={progress.by_topic.map((t) => ({ label: t.label, accuracy: t.accuracy ?? 0, answered: t.answered }))}
                />
              ) : (
                <p className='text-muted-foreground py-16 text-center text-sm'>No answers yet.</p>
              )}
            </CardContent>
          </Card>

          <Card className='lg:col-span-2'>
            <CardHeader>
              <CardTitle>Recent mock tests</CardTitle>
              <CardDescription>The real test: 25 questions, 22 to pass.</CardDescription>
            </CardHeader>
            <CardContent className='flex flex-col gap-2'>
              {progress.mock_tests.length ? (
                progress.mock_tests.slice(0, 6).map((m) => (
                  <Link
                    key={m.id}
                    href={`/dashboard/results/${m.id}`}
                    className='hover:bg-muted flex items-center justify-between rounded-lg border px-3 py-2 text-sm'
                  >
                    <span className='text-muted-foreground'>
                      {new Date(m.finished_at).toLocaleDateString(undefined, { day: 'numeric', month: 'short' })}
                    </span>
                    <span className='font-semibold tabular-nums'>
                      {m.score}/{m.total}
                    </span>
                    <Badge variant={m.passed ? 'secondary' : 'destructive'}>{m.passed ? 'Pass' : 'Fail'}</Badge>
                  </Link>
                ))
              ) : (
                <div className='flex flex-col items-start gap-3 py-6'>
                  <p className='text-muted-foreground text-sm'>No mock tests yet.</p>
                  <Link href='/dashboard/mock' className={buttonVariants({ variant: 'outline', size: 'sm' })}>
                    About the mock test
                  </Link>
                </div>
              )}
            </CardContent>
          </Card>
        </div>

        {!usage.has_pass && (
          <Card>
            <CardHeader>
              <CardTitle>Free plan</CardTitle>
              <CardDescription>Limits reset every day.</CardDescription>
            </CardHeader>
            <CardContent className='grid gap-4 sm:grid-cols-3'>
              <Meter label='Questions today' used={usage.questions_today} limit={usage.questions_limit} />
              <Meter label='Tutor questions today' used={usage.tutor_today} limit={usage.tutor_limit} />
              <Meter label='Mock tests' used={usage.mock_tests_used} limit={usage.mock_tests_limit} />
            </CardContent>
          </Card>
        )}
      </div>
    </PageContainer>
  );
}

function Stat({
  label,
  value,
  hint,
  progress,
  children
}: {
  label: string;
  value: string;
  hint: string;
  progress?: number;
  children?: React.ReactNode;
}) {
  return (
    <Card>
      <CardHeader>
        <CardDescription>{label}</CardDescription>
        <CardTitle className='text-3xl tabular-nums'>{value}</CardTitle>
      </CardHeader>
      <CardContent className='text-muted-foreground flex flex-col items-start gap-2 text-sm'>
        {progress != null && <Progress value={Math.round(progress * 100)} className='w-full' />}
        {hint}
        {children}
      </CardContent>
    </Card>
  );
}

function Meter({ label, used, limit }: { label: string; used: number; limit: number | null }) {
  return (
    <div className='flex flex-col gap-2 text-sm'>
      <div className='flex justify-between'>
        <span>{label}</span>
        <span className='text-muted-foreground tabular-nums'>
          {used}
          {limit != null && ` / ${limit}`}
        </span>
      </div>
      {limit != null && <Progress value={Math.min(100, Math.round((used / limit) * 100))} />}
    </div>
  );
}
