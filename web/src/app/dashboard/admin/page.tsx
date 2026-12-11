import PageContainer from '@/components/layout/page-container';
import { Badge } from '@/components/ui/badge';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { backendFetch, requireUser } from '@/lib/server/session';
import type { AdminStats } from '@/lib/types';

export const metadata = { title: 'Platform' };

type ModelStatus = Record<string, { alias: string; model: string | null; available: boolean; reason: string | null }[]>;

const ROLE_HELP: Record<string, string> = {
  tutor: 'Answers learners’ questions',
  explain: 'Explains quiz answers',
  query_rewrite: 'Rewrites follow-up questions',
  guard: 'Keeps the tutor on driving topics',
  ocr: 'Reads scanned PDFs',
  embedding: 'Searches the highway code'
};

export default async function AdminPage() {
  const me = await requireUser();
  if (!me.is_admin) return <PageContainer access={false}>{null}</PageContainer>;
  const [stats, models] = await Promise.all([
    backendFetch<AdminStats>('/admin/stats'),
    backendFetch<ModelStatus>('/admin/models')
  ]);
  const cards = [
    ['Learners', stats.users],
    ['With a pass', stats.users_with_pass],
    ['Quizzes taken', stats.quizzes],
    ['Tutor questions', stats.tutor_messages],
    ['Live questions', stats.questions_active],
    ['Questions to review', stats.questions_draft],
    ['Highway code sections', stats.knowledge_chunks],
    ['AI cost so far', `$${stats.ai_cost_usd.toFixed(2)}`]
  ] as const;

  return (
    <PageContainer pageTitle='Platform' pageDescription='Usage, content and which AI models are active.'>
      <div className='flex flex-col gap-6'>
        <div className='grid gap-4 sm:grid-cols-2 xl:grid-cols-4'>
          {cards.map(([label, value]) => (
            <Card key={label}>
              <CardHeader>
                <CardDescription>{label}</CardDescription>
                <CardTitle className='text-3xl tabular-nums'>{value}</CardTitle>
              </CardHeader>
            </Card>
          ))}
        </div>
        <Card>
          <CardHeader>
            <CardTitle>AI models</CardTitle>
            <CardDescription>
              Set in the backend&apos;s config/models.yml. Each job tries its models in order; models without an API
              key are skipped.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Job</TableHead>
                  <TableHead>Models, in order</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {Object.entries(models).map(([role, list]) => (
                  <TableRow key={role}>
                    <TableCell className='align-top'>
                      <div className='font-medium'>{role}</div>
                      <div className='text-muted-foreground text-xs'>{ROLE_HELP[role] ?? ''}</div>
                    </TableCell>
                    <TableCell className='flex flex-wrap gap-1.5'>
                      {list.map((m) => (
                        <Badge key={m.alias} variant={m.available ? 'secondary' : 'outline'} title={m.reason ?? m.model ?? ''}>
                          {m.available ? '●' : '○'} {m.alias}
                        </Badge>
                      ))}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      </div>
    </PageContainer>
  );
}
