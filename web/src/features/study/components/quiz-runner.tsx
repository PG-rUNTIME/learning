'use client';

import { useRouter } from 'next/navigation';
import { useCallback, useEffect, useRef, useState } from 'react';
import { toast } from 'sonner';

import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger
} from '@/components/ui/alert-dialog';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';
import { Progress } from '@/components/ui/progress';
import { Spinner } from '@/components/ui/spinner';
import { ApiRequestError, api, post } from '@/lib/api-client';
import type { AnswerResult, Question, QuizSession, TutorReply } from '@/lib/types';
import { cn } from '@/lib/utils';
import { RuleQuote } from '@/features/study/components/rule-quote';

const LETTERS = 'ABCD';
const MODE_LABEL = {
  practice: 'Practice',
  mock: 'Mock test',
  review: 'Review mistakes',
  section: 'Section quiz',
  final: 'Final exam'
} as const;
const TIMED = (m: string) => m === 'mock' || m === 'final';

export function QuizRunner({ id }: { id: string }) {
  const router = useRouter();
  const [session, setSession] = useState<QuizSession | null>(null);
  const [question, setQuestion] = useState<Question | null>(null);
  const [answered, setAnswered] = useState(0);
  const [result, setResult] = useState<(AnswerResult & { chosen: number }) | null>(null);
  const [explanation, setExplanation] = useState<TutorReply | null>(null);
  const [explaining, setExplaining] = useState(false);
  const [busy, setBusy] = useState(false);
  const [now, setNow] = useState(() => Date.now());
  const finishing = useRef(false);

  const toResults = useCallback(() => router.replace(`/dashboard/results/${id}`), [router, id]);

  useEffect(() => {
    let live = true;
    api<QuizSession>(`quizzes/${id}`)
      .then((s) => {
        if (!live) return;
        if (s.finished_at || !s.current_question) return toResults();
        setSession(s);
        setQuestion(s.current_question);
        setAnswered(s.answered);
      })
      .catch((e: ApiRequestError) => toast.error(e.message));
    return () => {
      live = false;
    };
  }, [id, toResults]);

  const finish = useCallback(async () => {
    if (finishing.current) return;
    finishing.current = true;
    try {
      await post(`quizzes/${id}/finish`);
    } finally {
      toResults();
    }
  }, [id, toResults]);

  // Mock-test countdown; the backend also ends the test at the deadline
  const expiresAt = session?.expires_at ? new Date(session.expires_at).getTime() : null;
  useEffect(() => {
    if (!expiresAt) return;
    const t = setInterval(() => {
      setNow(Date.now());
      if (Date.now() >= expiresAt) {
        clearInterval(t);
        toast.info('Time is up!');
        void finish();
      }
    }, 1000);
    return () => clearInterval(t);
  }, [expiresAt, finish]);

  const choose = useCallback(
    async (i: number) => {
      if (!session || !question || result || busy) return;
      setBusy(true);
      try {
        const r = await post<AnswerResult>(`quizzes/${id}/answers`, { question_id: question.id, chosen_index: i });
        setAnswered((n) => n + 1);
        if (TIMED(session.mode)) {
          if (r.finished || !r.next_question) return toResults();
          setQuestion(r.next_question);
        } else {
          setResult({ ...r, chosen: i });
        }
      } catch (e) {
        const err = e as ApiRequestError;
        if (err.code === 'quiz_finished') return toResults();
        toast.error(err.message);
      } finally {
        setBusy(false);
      }
    },
    [busy, id, question, result, session, toResults]
  );

  const next = useCallback(() => {
    if (!result) return;
    if (result.finished || !result.next_question) return toResults();
    setQuestion(result.next_question);
    setResult(null);
    setExplanation(null);
  }, [result, toResults]);

  const explain = async () => {
    if (!question || !result) return;
    setExplaining(true);
    try {
      setExplanation(await post<TutorReply>('tutor/explain', { question_id: question.id, chosen_index: result.chosen }));
    } catch (e) {
      toast.error((e as ApiRequestError).message);
    } finally {
      setExplaining(false);
    }
  };

  // Keyboard: A/B/C or 1/2/3 to answer, Enter or N for the next question
  useEffect(() => {
    const onKey = (ev: KeyboardEvent) => {
      if (ev.target instanceof HTMLInputElement || ev.target instanceof HTMLTextAreaElement) return;
      const k = ev.key.toUpperCase();
      if (!result && question) {
        const idx = LETTERS.indexOf(k) >= 0 ? LETTERS.indexOf(k) : Number(k) - 1;
        if (idx >= 0 && idx < question.options.length) void choose(idx);
      } else if (result && (ev.key === 'Enter' || k === 'N')) next();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [choose, next, question, result]);

  if (!session || !question) {
    return (
      <div className='flex flex-1 items-center justify-center p-8'>
        <Spinner className='size-6' />
      </div>
    );
  }

  const number = Math.min(answered + (result ? 0 : 1), session.total);
  const remaining = expiresAt ? Math.max(0, Math.round((expiresAt - now) / 1000)) : null;

  return (
    <div className='mx-auto flex w-full max-w-3xl flex-1 flex-col gap-5 p-4 md:p-6'>
      <div className='flex flex-wrap items-center justify-between gap-3'>
        <div className='flex items-center gap-2'>
          <Badge variant='secondary'>{MODE_LABEL[session.mode]}</Badge>
          <span className='text-muted-foreground text-sm tabular-nums'>
            Question {number} of {session.total}
          </span>
        </div>
        <div className='flex items-center gap-3'>
          {remaining != null && (
            <span
              aria-live='polite'
              className={cn('font-mono text-sm font-semibold tabular-nums', remaining < 60 && 'text-primary')}
            >
              {Math.floor(remaining / 60)}:{String(remaining % 60).padStart(2, '0')}
            </span>
          )}
          <AlertDialog>
            <AlertDialogTrigger render={<Button variant='ghost' size='sm' />}>End quiz</AlertDialogTrigger>
            <AlertDialogContent>
              <AlertDialogHeader>
                <AlertDialogTitle>End this {TIMED(session.mode) ? MODE_LABEL[session.mode].toLowerCase() : 'quiz'}?</AlertDialogTitle>
                <AlertDialogDescription>
                  {TIMED(session.mode)
                    ? 'Unanswered questions count as wrong.'
                    : 'Your answers so far are saved.'}
                </AlertDialogDescription>
              </AlertDialogHeader>
              <AlertDialogFooter>
                <AlertDialogCancel>Keep going</AlertDialogCancel>
                <AlertDialogAction onClick={finish}>End and see results</AlertDialogAction>
              </AlertDialogFooter>
            </AlertDialogContent>
          </AlertDialog>
        </div>
      </div>
      <Progress value={Math.round((answered / session.total) * 100)} />

      <h1 className='text-xl leading-snug font-semibold text-balance md:text-2xl'>{question.text}</h1>
      {question.image_url && (
        // eslint-disable-next-line @next/next/no-img-element -- pictures come from the backend's media server
        <img
          src={question.image_url}
          alt='Diagram for this question'
          className='mx-auto max-h-72 w-auto max-w-full rounded-lg border bg-white object-contain p-2'
        />
      )}

      <div className='flex flex-col gap-2.5' role='group' aria-label='Answers'>
        {question.options.map((opt, i) => {
          const isAnswer = result && i === result.correct_index;
          const isWrongPick = result && i === result.chosen && !result.correct;
          return (
            <button
              key={i}
              type='button'
              onClick={() => choose(i)}
              disabled={!!result || busy}
              className={cn(
                'flex min-h-14 items-center gap-3 rounded-xl border-2 px-4 py-3 text-left text-base transition-colors',
                'hover:border-primary/60 hover:bg-muted focus-visible:ring-ring/50 outline-none focus-visible:ring-3',
                'disabled:cursor-default disabled:hover:bg-transparent',
                isAnswer && 'border-success bg-success/10 disabled:hover:bg-success/10',
                isWrongPick && 'border-primary bg-primary/10 disabled:hover:bg-primary/10'
              )}
            >
              <span className='text-muted-foreground w-5 font-mono text-sm font-bold'>{LETTERS[i]}</span>
              <span className='flex-1'>{opt}</span>
              {isAnswer && <span className='font-bold text-success'>✓</span>}
              {isWrongPick && <span className='text-primary font-bold'>✗</span>}
            </button>
          );
        })}
      </div>

      {result && (
        <div className='flex flex-col gap-4'>
          <p className={cn('font-semibold', result.correct ? 'text-success' : 'text-primary')}>
            {result.correct ? 'Correct!' : `Not quite. The answer is ${LETTERS[result.correct_index!]}.`}
          </p>
          {result.explanation && (
            <Card>
              <CardContent className='flex flex-col gap-3'>
                <p className='font-medium'>Why?</p>
                <p className='leading-relaxed'>{result.explanation}</p>
                {result.rule && <RuleQuote quote={result.rule.quote} section={result.rule.section} />}
              </CardContent>
            </Card>
          )}
          {explanation && (
            <Card>
              <CardContent className='flex flex-col gap-2'>
                <p className='font-medium'>{result.explanation ? 'About your answer' : 'Why?'}</p>
                <p className='leading-relaxed'>{explanation.answer}</p>
                <p className='text-muted-foreground text-xs'>AI explanation based on the highway code. It can make mistakes.</p>
              </CardContent>
            </Card>
          )}
          {!explanation && (!result.explanation || !result.correct) && (
            <Button variant='outline' onClick={explain} disabled={explaining} className='self-start'>
              {explaining && <Spinner />}
              {result.explanation ? 'Why was my answer wrong?' : 'Explain the answer'}
            </Button>
          )}
          <Button size='lg' onClick={next} className='self-start'>
            {result.finished || !result.next_question ? 'See results' : 'Next question'}
          </Button>
        </div>
      )}
      <p className='text-muted-foreground hidden text-xs md:block'>
        Tip: press A, B or C to answer and Enter for the next question.
      </p>
    </div>
  );
}
