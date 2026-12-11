import { notFound } from 'next/navigation';

import PageContainer from '@/components/layout/page-container';
import { LessonExperience } from '@/features/learn/components/lesson-experience';
import { LockedNotice } from '@/features/learn/components/locked-notice';
import { BackendError, backendFetch } from '@/lib/server/session';
import type { Course, LessonFull } from '@/lib/types';

export const metadata = { title: 'Learn' };

export default async function LessonPage({
  params,
  searchParams
}: {
  params: Promise<{ lessonId: string }>;
  searchParams: Promise<{ autoplay?: string }>;
}) {
  const [{ lessonId }, { autoplay }] = await Promise.all([params, searchParams]);
  const course = await backendFetch<Course>('/course');
  let lesson: LessonFull;
  try {
    lesson = await backendFetch<LessonFull>(`/lessons/${encodeURIComponent(lessonId)}`);
  } catch (e) {
    if (e instanceof BackendError && e.status === 404) notFound();
    if (e instanceof BackendError && e.status === 402) {
      return (
        <PageContainer pageTitle='Full course'>
          <LockedNotice message={e.message} />
        </PageContainer>
      );
    }
    throw e;
  }
  return (
    <PageContainer pageTitle={lesson.title} pageDescription={`${lesson.module.title} · ${course.completed} of ${course.total} lessons done`}>
      <LessonExperience key={lesson.id} lesson={lesson} course={course} autoplay={autoplay === '1'} />
    </PageContainer>
  );
}
