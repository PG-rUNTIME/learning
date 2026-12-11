import Link from 'next/link';

import PageContainer from '@/components/layout/page-container';
import { Badge } from '@/components/ui/badge';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { StartQuizButton } from '@/features/study/components/start-quiz-button';
import { backendFetch } from '@/lib/server/session';
import type { QuizListItem } from '@/lib/types';

export const metadata = { title: 'Mock test' };

const RULES = [
  ['25 questions', 'drawn from all topics, like the VID test'],
  ['8 minutes', 'the test ends when time runs out'],
  ['22 to pass', 'unanswered questions count as wrong'],
  ['Answers at the end', 'no feedback until you finish']
];

export default async function MockPage() {
  const quizzes = await backendFetch<QuizListItem[]>('/quizzes?limit=50');
  const mocks = quizzes.filter((q) => q.mode === 'mock' && q.finished_at);

  return (
    <PageContainer pageTitle='Mock test' pageDescription='Practise under real test conditions.'>
      <div className='flex flex-col gap-6'>
        <Card>
          <CardHeader>
            <CardTitle className='text-xl'>How it works</CardTitle>
          </CardHeader>
          <CardContent className='flex flex-col gap-6'>
            <dl className='grid gap-4 sm:grid-cols-2 lg:grid-cols-4'>
              {RULES.map(([title, text]) => (
                <div key={title} className='border-primary border-l-4 pl-3'>
                  <dt className='font-semibold'>{title}</dt>
                  <dd className='text-muted-foreground text-sm'>{text}</dd>
                </div>
              ))}
            </dl>
            <StartQuizButton mode='mock' size='lg' className='self-start'>
              Start mock test
            </StartQuizButton>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Your mock tests</CardTitle>
            <CardDescription>
              {mocks.length ? `${mocks.filter((m) => m.passed).length} of ${mocks.length} passed` : 'None yet'}
            </CardDescription>
          </CardHeader>
          <CardContent>
            {mocks.length ? (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Date</TableHead>
                    <TableHead className='text-right'>Score</TableHead>
                    <TableHead>Result</TableHead>
                    <TableHead />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {mocks.map((m) => (
                    <TableRow key={m.id}>
                      <TableCell>{new Date(m.finished_at!).toLocaleString()}</TableCell>
                      <TableCell className='text-right font-semibold tabular-nums'>
                        {m.score}/{m.total}
                      </TableCell>
                      <TableCell>
                        <Badge variant={m.passed ? 'secondary' : 'destructive'}>{m.passed ? 'Pass' : 'Fail'}</Badge>
                      </TableCell>
                      <TableCell className='text-right'>
                        <Link href={`/dashboard/results/${m.id}`} className='text-primary text-sm font-medium hover:underline'>
                          See answers
                        </Link>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            ) : (
              <p className='text-muted-foreground text-sm'>Take your first mock test to see your score here.</p>
            )}
          </CardContent>
        </Card>
      </div>
    </PageContainer>
  );
}
