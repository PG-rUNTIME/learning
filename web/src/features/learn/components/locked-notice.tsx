import { IconLock } from '@tabler/icons-react';
import Link from 'next/link';

import { buttonVariants } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';

export function LockedNotice({ message }: { message: string }) {
  return (
    <Card className='max-w-xl'>
      <CardHeader>
        <CardTitle className='flex items-center gap-2'>
          <IconLock className='size-5' /> This is part of the full course
        </CardTitle>
        <CardDescription>{message}</CardDescription>
      </CardHeader>
      <CardContent className='flex gap-2'>
        <Link href='/dashboard/settings' className={buttonVariants()}>
          See passes
        </Link>
        <Link href='/dashboard/learn' className={buttonVariants({ variant: 'outline' })}>
          Back to lessons
        </Link>
      </CardContent>
    </Card>
  );
}
