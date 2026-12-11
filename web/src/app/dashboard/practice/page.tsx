import PageContainer from '@/components/layout/page-container';
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from '@/components/ui/card';
import { Progress } from '@/components/ui/progress';
import { StartQuizButton } from '@/features/study/components/start-quiz-button';
import { backendFetch } from '@/lib/server/session';
import type { Progress as ProgressData, QuestionFormat, Topic } from '@/lib/types';

export const metadata = { title: 'Practice' };

const BLURBS: Record<string, string> = {
  right_of_way: 'Junctions, traffic circles and who goes first',
  signs_signals_markings: 'Road signs, robots and lines on the road',
  speed_limits: 'Limits for cars, buses and heavy vehicles',
  vehicle_types: 'Motorcycles, trailers, towing and loads',
  general_rules: 'Overtaking, parking, lights and safety'
};

const FORMAT_BLURBS: Record<string, string> = {
  sign: 'What does this sign, marking or signal mean?',
  scenario: 'Pictures of junctions and traffic: who goes first?',
  text: 'Written questions about the rules of the road'
};

export default async function PracticePage() {
  const [topics, progress, formats] = await Promise.all([
    backendFetch<Topic[]>('/topics'),
    backendFetch<ProgressData>('/me/progress'),
    backendFetch<QuestionFormat[]>('/question-formats')
  ]);
  const acc = new Map(progress.by_topic.map((t) => [t.topic, t]));
  const mistakes = progress.questions_seen - progress.currently_correct;

  return (
    <PageContainer
      pageTitle='Practice'
      pageDescription='10 questions at a time with instant feedback. Questions you have not seen come first, then your mistakes.'
    >
      <div className='flex flex-col gap-6'>
        <div className='grid gap-4 md:grid-cols-2'>
          <Card className='bg-primary text-primary-foreground'>
            <CardHeader>
              <CardTitle className='text-xl'>Mixed practice</CardTitle>
              <CardDescription className='text-primary-foreground/80'>A bit of every topic.</CardDescription>
            </CardHeader>
            <CardContent>
              <StartQuizButton mode='practice' variant='secondary'>
                Start 10 questions
              </StartQuizButton>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle className='text-xl'>Review mistakes</CardTitle>
              <CardDescription>
                {mistakes > 0 ? `${mistakes} questions to get right.` : 'No mistakes to review yet.'}
              </CardDescription>
            </CardHeader>
            <CardFooter>
              {mistakes > 0 ? (
                <StartQuizButton mode='review' variant='outline'>
                  Review mistakes
                </StartQuizButton>
              ) : (
                <p className='text-muted-foreground text-sm'>Questions you get wrong will appear here.</p>
              )}
            </CardFooter>
          </Card>
        </div>

        <section className='flex flex-col gap-3'>
          <h2 className='text-lg font-semibold'>Practise by question type</h2>
          <div className='grid gap-4 sm:grid-cols-3'>
            {formats.map((f) => (
              <Card key={f.id}>
                <CardHeader>
                  <CardTitle>{f.label}</CardTitle>
                  <CardDescription>{FORMAT_BLURBS[f.id]}</CardDescription>
                </CardHeader>
                <CardContent className='text-muted-foreground text-sm'>{f.questions} questions</CardContent>
                <CardFooter>
                  <StartQuizButton mode='practice' format={f.id} variant='outline' size='sm'>
                    Practise {f.label.toLowerCase()}
                  </StartQuizButton>
                </CardFooter>
              </Card>
            ))}
          </div>
        </section>

        <section className='flex flex-col gap-3'>
          <h2 className='text-lg font-semibold'>Practise by topic</h2>
          <div className='grid gap-4 sm:grid-cols-2 xl:grid-cols-3'>
            {topics.map((t) => {
              const stat = acc.get(t.id);
              return (
                <Card key={t.id}>
                  <CardHeader>
                    <CardTitle>{t.label}</CardTitle>
                    <CardDescription>{BLURBS[t.id] ?? ''}</CardDescription>
                  </CardHeader>
                  <CardContent className='text-muted-foreground flex flex-col gap-2 text-sm'>
                    <span>{t.questions} questions</span>
                    {stat ? (
                      <>
                        <Progress value={Math.round((stat.accuracy ?? 0) * 100)} />
                        <span>
                          {Math.round((stat.accuracy ?? 0) * 100)}% correct over {stat.answered} answers
                        </span>
                      </>
                    ) : (
                      <span>Not started</span>
                    )}
                  </CardContent>
                  <CardFooter>
                    <StartQuizButton mode='practice' topic={t.id} variant='outline' size='sm' className='w-full'>
                      Practise {t.label.toLowerCase()}
                    </StartQuizButton>
                  </CardFooter>
                </Card>
              );
            })}
          </div>
        </section>
      </div>
    </PageContainer>
  );
}
