import PageContainer from '@/components/layout/page-container';

export const metadata = { title: 'Plans' };

export default function BillingPage() {
  return (
    <PageContainer pageTitle='Plans' pageDescription='Plans and payments are coming soon.'>
      <p className='text-muted-foreground text-sm'>Everything is currently available on the free plan.</p>
    </PageContainer>
  );
}
