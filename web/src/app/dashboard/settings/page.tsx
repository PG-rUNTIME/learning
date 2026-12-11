import PageContainer from '@/components/layout/page-container';
import { Avatar, AvatarFallback, AvatarImage } from '@/components/ui/avatar';
import { Badge } from '@/components/ui/badge';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { AppearanceSettings } from '@/features/settings/components/appearance-settings';
import { ChangePasswordForm } from '@/features/auth/components/change-password-form';
import { SignOutButton } from '@/features/auth/components/sign-out-button';
import { requireUser } from '@/lib/server/session';

export const metadata = { title: 'Settings' };

export default async function SettingsPage() {
  const me = await requireUser();
  const google = me.has_google;
  const how = me.has_password && google ? 'You sign in with your email and password, or with Google.'
    : me.has_password ? 'You sign in with your email and password.'
    : 'You sign in with Google.';
  const pass = me.plan_expires_at && new Date(me.plan_expires_at) > new Date() ? new Date(me.plan_expires_at) : null;
  return (
    <PageContainer pageTitle='Settings' pageDescription='Your account and how the app looks.'>
      <div className='flex max-w-2xl flex-col gap-8'>
        <Card>
          <CardHeader>
            <CardTitle>Account</CardTitle>
            <CardDescription>{how} Your progress is saved to this account.</CardDescription>
          </CardHeader>
          <CardContent className='flex flex-wrap items-center gap-4'>
            <Avatar className='size-14'>
              {me.avatar_url && <AvatarImage src={me.avatar_url} alt='' referrerPolicy='no-referrer' />}
              <AvatarFallback>{(me.name ?? me.email ?? '?')[0]}</AvatarFallback>
            </Avatar>
            <div className='min-w-0 flex-1'>
              <p className='truncate font-medium'>{me.name ?? 'Learner'}</p>
              <p className='text-muted-foreground truncate text-sm'>{me.email}</p>
              <div className='mt-2 flex flex-wrap gap-2'>
                {me.has_password && <Badge variant='outline'>Email &amp; password</Badge>}
                {google && <Badge variant='outline'>Google</Badge>}
                {me.is_admin && <Badge>Admin</Badge>}
                <Badge variant='secondary'>
                  {pass ? `Pass until ${pass.toLocaleDateString()}` : 'Free plan'}
                </Badge>
              </div>
            </div>
            <SignOutButton />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>{me.has_password ? 'Password' : 'Add a password'}</CardTitle>
            <CardDescription>
              {me.has_password
                ? 'Change the password you use to sign in.'
                : 'Add a password so you can also sign in with your email, without Google.'}
            </CardDescription>
          </CardHeader>
          <CardContent>
            <ChangePasswordForm hasPassword={me.has_password} />
          </CardContent>
        </Card>
        <AppearanceSettings />
      </div>
    </PageContainer>
  );
}
