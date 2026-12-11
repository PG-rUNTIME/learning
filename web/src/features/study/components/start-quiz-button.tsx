'use client';

import { useRouter } from 'next/navigation';
import { useState } from 'react';
import { toast } from 'sonner';

import { Button } from '@/components/ui/button';
import { Spinner } from '@/components/ui/spinner';
import { ApiRequestError, post } from '@/lib/api-client';
import type { QuizMode, QuizSession } from '@/lib/types';

/** Starts a practice round, mock test or review on the backend, then opens it. */
export function StartQuizButton({
  mode,
  topic,
  count,
  format,
  lessonId,
  moduleId,
  children,
  variant,
  size,
  className
}: {
  mode: QuizMode;
  topic?: string;
  count?: number;
  format?: 'sign' | 'scenario' | 'text';
  lessonId?: string;
  moduleId?: string;
  children: React.ReactNode;
  variant?: 'default' | 'outline' | 'secondary' | 'ghost';
  size?: 'default' | 'sm' | 'lg';
  className?: string;
}) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const start = async () => {
    setBusy(true);
    try {
      const s = await post<QuizSession>('quizzes', {
        mode,
        topic,
        count,
        format,
        lesson_id: lessonId,
        module_id: moduleId,
        channel: 'web'
      });
      router.push(`/dashboard/quiz/${s.id}`);
    } catch (e) {
      const err = e as ApiRequestError;
      if (err.status === 402) toast.warning(err.message, { description: 'Get a pass to unlock it.' });
      else toast.error(err.message ?? 'Could not start the quiz.');
      setBusy(false);
    }
  };
  return (
    <Button onClick={start} disabled={busy} variant={variant} size={size} className={className}>
      {busy && <Spinner />}
      {children}
    </Button>
  );
}
