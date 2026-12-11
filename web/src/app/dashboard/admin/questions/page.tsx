import PageContainer from '@/components/layout/page-container';
import { QuestionReview } from '@/features/admin/components/question-review';
import { requireUser } from '@/lib/server/session';

export const metadata = { title: 'Questions' };

export default async function AdminQuestionsPage() {
  const me = await requireUser();
  return (
    <PageContainer
      access={me.is_admin}
      pageTitle='Questions'
      pageDescription='Review and fix the question bank. Drafts are hidden from learners until you publish them.'
    >
      <QuestionReview />
    </PageContainer>
  );
}
