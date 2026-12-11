import { QuizRunner } from '@/features/study/components/quiz-runner';

export const metadata = { title: 'Quiz' };

export default async function QuizPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <QuizRunner id={id} />;
}
