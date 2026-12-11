import PageContainer from '@/components/layout/page-container';
import { StudyPlan } from '@/features/learn/components/study-plan';
import { backendFetch } from '@/lib/server/session';
import type { Plan } from '@/lib/types';

export const metadata = { title: 'Study plan' };

export default async function PlanPage() {
  const plan = await backendFetch<Plan>('/me/plan');
  return (
    <PageContainer
      pageTitle='Study plan'
      pageDescription='Tell us when your VID test is and how long you can study each day. We spread the lessons over the days you have, then leave time for mock tests and the final exam.'
    >
      <StudyPlan initial={plan} />
    </PageContainer>
  );
}
