'use client';

import { Bar, BarChart, CartesianGrid, LabelList, XAxis, YAxis } from 'recharts';

import { type ChartConfig, ChartContainer, ChartTooltip, ChartTooltipContent } from '@/components/ui/chart';

const config = { accuracy: { label: 'Correct', color: 'var(--primary)' } } satisfies ChartConfig;

/** Horizontal bars: % correct per topic, with the pass line (88%) as the target. */
export function TopicAccuracyChart({ data }: { data: { label: string; accuracy: number; answered: number }[] }) {
  const rows = data.map((d) => ({ ...d, accuracy: Math.round(d.accuracy * 100) }));
  return (
    <ChartContainer config={config} className='aspect-auto h-[260px] w-full'>
      <BarChart data={rows} layout='vertical' margin={{ left: 8, right: 40 }}>
        <CartesianGrid horizontal={false} />
        <YAxis dataKey='label' type='category' width={150} tickLine={false} axisLine={false} />
        <XAxis type='number' domain={[0, 100]} tickFormatter={(v) => `${v}%`} tickLine={false} axisLine={false} />
        <ChartTooltip
          cursor={false}
          content={<ChartTooltipContent formatter={(v, _n, item) => `${v}% of ${item.payload.answered} answers`} />}
        />
        <Bar dataKey='accuracy' fill='var(--color-accuracy)' radius={4}>
          <LabelList dataKey='accuracy' position='right' formatter={(v) => `${v}%`} className='fill-foreground' />
        </Bar>
      </BarChart>
    </ChartContainer>
  );
}
