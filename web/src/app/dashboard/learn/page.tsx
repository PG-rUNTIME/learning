import { redirect } from 'next/navigation';

import { backendFetch } from '@/lib/server/session';
import type { Course } from '@/lib/types';

export const metadata = { title: 'Learn' };

/** Learn opens the course player at the learner's next lesson (or the first one). */
export default async function LearnPage() {
  const course = await backendFetch<Course>('/course');
  const first = course.modules[0]?.lessons[0]?.id;
  const target = course.next_lesson?.id ?? first;
  if (!target) return <p className='p-6'>The course has not been loaded yet. Run llb import-course on the backend.</p>;
  redirect(`/dashboard/learn/${target}`);
}
