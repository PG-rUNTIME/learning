import PageContainer from '@/components/layout/page-container';
import { SignLibrary } from '@/features/learn/components/sign-library';
import { backendFetch } from '@/lib/server/session';
import type { RoadSign } from '@/lib/types';

export const metadata = { title: 'Road signs' };

export default async function SignsPage() {
  const signs = await backendFetch<RoadSign[]>('/signs');
  return (
    <PageContainer
      pageTitle='Road signs'
      pageDescription={`All ${signs.length} signs and signals from Zimbabwe's Highway Code. Browse them, or test yourself with flashcards.`}
    >
      <SignLibrary signs={signs} />
    </PageContainer>
  );
}
