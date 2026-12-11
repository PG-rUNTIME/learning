'use client';

import {
  IconArrowLeft,
  IconArrowRight,
  IconCards,
  IconCircleCheckFilled,
  IconPlayerPlayFilled,
  IconRotate
} from '@tabler/icons-react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useCallback, useEffect, useState } from 'react';

import { Badge } from '@/components/ui/badge';
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from '@/components/ui/collapsible';
import { Button, buttonVariants } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { CourseContents } from '@/features/learn/components/course-contents';
import { LessonPlayer } from '@/features/learn/components/lesson-player';
import { StartQuizButton } from '@/features/study/components/start-quiz-button';
import { post } from '@/lib/api-client';
import type { Check, Course, Flashcard, LessonFull } from '@/lib/types';
import { cn } from '@/lib/utils';

type Step = 'watch' | 'check' | 'cards' | 'practise';

/** Watch the lesson, answer the quick check, review flashcards, then practise real test questions. */
export function LessonExperience({
  lesson,
  course,
  autoplay
}: {
  lesson: LessonFull;
  course: Course;
  autoplay?: boolean;
}) {
  const router = useRouter();
  const [step, setStep] = useState<Step>('watch');
  const [done, setDone] = useState(lesson.completed);
  const [ended, setEnded] = useState(false);
  const [countdown, setCountdown] = useState<number | null>(null);
  const [replayKey, setReplayKey] = useState(0);

  const finishChecks = useCallback(
    async (score: number, total: number) => {
      await post(`lessons/${lesson.id}/complete`, { check_score: score, check_total: total }).catch(() => undefined);
      setDone(true);
    },
    [lesson.id]
  );

  // Watching to the end completes the lesson (the quick check adds a score), then offers the next one.
  const onVideoEnd = useCallback(() => {
    setEnded(true);
    if (!done) {
      post(`lessons/${lesson.id}/complete`, {}).catch(() => undefined);
      setDone(true);
      router.refresh();
    }
    if (lesson.next) setCountdown(10);
  }, [done, lesson.id, lesson.next, router]);

  useEffect(() => {
    if (countdown === null) return;
    if (countdown <= 0) {
      router.push(`/dashboard/learn/${lesson.next?.id}?autoplay=1`);
      return;
    }
    const t = setTimeout(() => setCountdown(countdown - 1), 1000);
    return () => clearTimeout(t);
  }, [countdown, lesson.next, router]);

  const nextLocked = lesson.next
    ? course.modules.find((m) => m.lessons.some((l) => l.id === lesson.next?.id))?.locked
    : false;

  const endScreen = ended ? (
    <div className='absolute inset-0 z-10 flex flex-col items-center justify-center gap-3 bg-black/80 p-6 text-center text-white sm:gap-4'>
      <IconCircleCheckFilled className='text-success size-8 sm:size-10' />
      <p className='text-lg font-semibold sm:text-2xl'>Lesson complete</p>
      {lesson.next ? (
        <>
          <p className='text-sm opacity-80'>Up next</p>
          <p className='max-w-md text-base font-medium sm:text-xl'>{lesson.next.title}</p>
          <div className='flex flex-wrap justify-center gap-2'>
            <Button size='lg' onClick={() => router.push(`/dashboard/learn/${lesson.next?.id}?autoplay=1`)}>
              <IconPlayerPlayFilled /> {countdown !== null ? `Play next in ${countdown}s` : 'Play next lesson'}
            </Button>
            {countdown !== null && (
              <Button size='lg' variant='secondary' onClick={() => setCountdown(null)}>
                Stay here
              </Button>
            )}
          </div>
          {nextLocked && <p className='text-xs opacity-70'>The next module is part of the full course.</p>}
        </>
      ) : (
        <Link href='/dashboard/exam' className={buttonVariants({ size: 'lg' })}>
          You finished the course. Go to the final exam
        </Link>
      )}
      <div className='flex flex-wrap justify-center gap-2'>
        <Button
          variant='ghost'
          className='text-white hover:bg-white/10 hover:text-white'
          onClick={() => {
            setEnded(false);
            setCountdown(null);
            setReplayKey((k) => k + 1);
          }}
        >
          <IconRotate /> Replay
        </Button>
        <Button
          variant='ghost'
          className='text-white hover:bg-white/10 hover:text-white'
          onClick={() => {
            setCountdown(null);
            setStep('check');
            document.getElementById('lesson-tabs')?.scrollIntoView({ behavior: 'smooth' });
          }}
        >
          Take the quick check
        </Button>
      </div>
    </div>
  ) : null;

  return (
    <div className='grid gap-6 lg:grid-cols-[minmax(0,1fr)_360px]'>
      <div className='flex min-w-0 flex-col gap-4'>
        <LessonPlayer
          key={replayKey}
          scenes={lesson.scenes}
          pause={lesson.question_pause}
          autoPlay={autoplay || replayKey > 0}
          overlay={endScreen}
          onFinished={onVideoEnd}
        />
        <div className='flex items-center justify-between gap-2'>
          {lesson.previous ? (
            <Link href={`/dashboard/learn/${lesson.previous.id}`} className={buttonVariants({ variant: 'outline' })} title={lesson.previous.title}>
              <IconArrowLeft /> Previous
            </Link>
          ) : (
            <span />
          )}
          <p className='text-muted-foreground hidden truncate text-sm sm:block'>
            {Math.max(1, Math.round(lesson.seconds / 60))} min lesson
            {done && <span className='text-success ml-2 font-medium'>✓ Done</span>}
          </p>
          {lesson.next ? (
            <Link href={`/dashboard/learn/${lesson.next.id}`} className={buttonVariants()} title={lesson.next.title}>
              Next <IconArrowRight />
            </Link>
          ) : (
            <Link href='/dashboard/exam' className={buttonVariants()}>
              Final exam <IconArrowRight />
            </Link>
          )}
        </div>
        <Collapsible className='lg:hidden'>
          <CollapsibleTrigger className={cn(buttonVariants({ variant: 'outline' }), 'w-full justify-between')}>
            <span>Course content</span>
            <span className='text-muted-foreground text-xs'>
              {course.completed}/{course.total} done · tap to open
            </span>
          </CollapsibleTrigger>
          <CollapsibleContent className='pt-2'>
            <CourseContents course={course} currentId={lesson.id} />
          </CollapsibleContent>
        </Collapsible>
        <div id='lesson-tabs'>
        <Tabs value={step} onValueChange={(v) => setStep(v as Step)}>
          <TabsList className='w-full'>
            <TabsTrigger value='watch'>About</TabsTrigger>
            <TabsTrigger value='check'>Quick check</TabsTrigger>
            <TabsTrigger value='cards'>Flashcards</TabsTrigger>
            <TabsTrigger value='practise'>Practise</TabsTrigger>
          </TabsList>
          <TabsContent value='watch' className='pt-3'>
            <Card>
              <CardHeader>
                <CardTitle>In this lesson</CardTitle>
                <CardDescription>{lesson.summary}</CardDescription>
              </CardHeader>
              <CardContent className='flex flex-col gap-3 text-sm'>
                <p className='text-muted-foreground'>
                  Everything here comes from Zimbabwe&apos;s Highway Code. Sections covered:
                </p>
                <div className='flex flex-wrap gap-1.5'>
                  {lesson.sections.slice(0, 12).map((s) => (
                    <Badge key={s} variant='outline' className='font-normal'>
                      {s.split(' › ').at(-1)}
                    </Badge>
                  ))}
                </div>
                <p className='text-muted-foreground'>
                  Tip: press <kbd className='rounded border px-1'>Space</kbd> to play or pause,{' '}
                  <kbd className='rounded border px-1'>←</kbd> <kbd className='rounded border px-1'>→</kbd> to move between scenes and{' '}
                  <kbd className='rounded border px-1'>C</kbd> for captions.
                </p>
              </CardContent>
            </Card>
          </TabsContent>
          <TabsContent value='check' className='pt-3'>
            <QuickCheck checks={lesson.checks} onDone={finishChecks} onNext={() => setStep('cards')} />
          </TabsContent>
          <TabsContent value='cards' className='pt-3'>
            <Flashcards cards={lesson.flashcards} />
            <div className='mt-4 flex justify-end'>
              <Button variant='outline' onClick={() => setStep('practise')}>
                Practise test questions <IconArrowRight />
              </Button>
            </div>
          </TabsContent>
          <TabsContent value='practise' className='pt-3'>
            <Card>
              <CardHeader>
                <CardTitle>Practise real test questions</CardTitle>
                <CardDescription>
                  {lesson.questions > 0
                    ? `${lesson.questions} VID test questions are about this lesson. Each answer is explained from the highway code.`
                    : 'There are no test questions for this lesson yet. Try the whole module instead.'}
                </CardDescription>
              </CardHeader>
              <CardContent className='flex flex-wrap gap-2'>
                {lesson.questions > 0 && (
                  <StartQuizButton mode='section' lessonId={lesson.id} count={Math.min(10, lesson.questions)}>
                    Practise this lesson
                  </StartQuizButton>
                )}
                <StartQuizButton mode='section' moduleId={lesson.module.id} variant='outline'>
                  Practise the whole module
                </StartQuizButton>
              </CardContent>
            </Card>
          </TabsContent>
        </Tabs>
        </div>
      </div>

      <aside className='hidden lg:sticky lg:top-4 lg:block lg:self-start'>
        <CourseContents course={course} currentId={lesson.id} />
      </aside>
    </div>
  );
}

function QuickCheck({
  checks,
  onDone,
  onNext
}: {
  checks: Check[];
  onDone: (score: number, total: number) => void;
  onNext: () => void;
}) {
  const [i, setI] = useState(0);
  const [chosen, setChosen] = useState<number | null>(null);
  const [score, setScore] = useState(0);
  const [finished, setFinished] = useState(false);
  if (!checks.length) return null;
  if (finished) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>
            You got {score} of {checks.length}
          </CardTitle>
          <CardDescription>
            {score === checks.length ? 'Perfect! This lesson is complete.' : 'Lesson complete. Watch the lesson again to fix any gaps.'}
          </CardDescription>
        </CardHeader>
        <CardContent className='flex gap-2'>
          <Button onClick={onNext}>
            <IconCards /> Flashcards
          </Button>
          <Button
            variant='outline'
            onClick={() => {
              setI(0);
              setChosen(null);
              setScore(0);
              setFinished(false);
            }}
          >
            <IconRotate /> Try again
          </Button>
        </CardContent>
      </Card>
    );
  }
  const c = checks[i];
  const answered = chosen !== null;
  return (
    <Card>
      <CardHeader>
        <CardDescription>
          Question {i + 1} of {checks.length}
        </CardDescription>
        <CardTitle className='text-lg leading-snug'>{c.question}</CardTitle>
      </CardHeader>
      <CardContent className='flex flex-col gap-2'>
        {c.options.map((o, k) => (
          <button
            key={k}
            type='button'
            disabled={answered}
            onClick={() => {
              setChosen(k);
              if (k === c.answer_index) setScore((s) => s + 1);
            }}
            className={cn(
              'rounded-lg border px-4 py-3 text-left text-sm transition',
              !answered && 'hover:border-primary hover:bg-primary/5',
              answered && k === c.answer_index && 'border-success bg-success/10',
              answered && k === chosen && k !== c.answer_index && 'border-destructive bg-destructive/10'
            )}
          >
            <span className='text-muted-foreground mr-2 font-semibold'>{String.fromCharCode(65 + k)}</span>
            {o}
          </button>
        ))}
        {answered && (
          <div className='bg-muted/50 mt-2 rounded-lg p-3 text-sm'>
            <p className={cn('font-semibold', chosen === c.answer_index ? 'text-success' : 'text-destructive')}>
              {chosen === c.answer_index ? 'Correct!' : 'Not quite.'}
            </p>
            <p className='mt-1'>{c.why}</p>
            <p className='text-muted-foreground mt-1 text-xs'>Highway Code · {c.section}</p>
          </div>
        )}
        {answered && (
          <Button
            className='mt-2 self-end'
            onClick={() => {
              if (i + 1 < checks.length) {
                setI(i + 1);
                setChosen(null);
              } else {
                setFinished(true);
                onDone(score, checks.length);
              }
            }}
          >
            {i + 1 < checks.length ? 'Next question' : 'Finish'} <IconArrowRight />
          </Button>
        )}
      </CardContent>
    </Card>
  );
}

export function Flashcards({ cards }: { cards: Flashcard[] }) {
  const [i, setI] = useState(0);
  const [flipped, setFlipped] = useState(false);
  if (!cards.length) return null;
  const c = cards[i];
  const move = (d: number) => {
    setFlipped(false);
    setI((i + d + cards.length) % cards.length);
  };
  return (
    <div className='flex flex-col items-center gap-3'>
      <button
        type='button'
        onClick={() => setFlipped((f) => !f)}
        className='group h-60 w-full max-w-lg [perspective:1200px]'
        aria-label={flipped ? 'Show question' : 'Show answer'}
      >
        <div
          className={cn(
            'relative h-full w-full transition-transform duration-500 [transform-style:preserve-3d]',
            flipped && '[transform:rotateY(180deg)]'
          )}
        >
          <div className='bg-card absolute inset-0 flex flex-col items-center justify-center gap-3 rounded-xl border p-6 shadow-sm [backface-visibility:hidden]'>
            {c.sign?.image_url && (
              // eslint-disable-next-line @next/next/no-img-element -- pictures come from the backend
              <img src={c.sign.image_url} alt='Road sign' className='h-24 w-auto object-contain' />
            )}
            <p className='text-center text-lg font-semibold'>{c.front}</p>
            <p className='text-muted-foreground text-xs'>Tap to turn over</p>
          </div>
          <div className='bg-primary text-primary-foreground absolute inset-0 flex items-center justify-center rounded-xl p-6 [backface-visibility:hidden] [transform:rotateY(180deg)]'>
            <p className='text-center text-lg font-medium'>{c.back}</p>
          </div>
        </div>
      </button>
      <div className='flex items-center gap-3'>
        <Button variant='outline' size='sm' onClick={() => move(-1)}>
          Previous
        </Button>
        <span className='text-muted-foreground text-sm tabular-nums'>
          {i + 1} / {cards.length}
        </span>
        <Button variant='outline' size='sm' onClick={() => move(1)}>
          Next
        </Button>
      </div>
    </div>
  );
}
