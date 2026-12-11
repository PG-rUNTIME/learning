'use client';

import { createContext, useContext } from 'react';

import type { Me } from '@/lib/types';

const UserContext = createContext<Me | null>(null);

/** Makes the signed-in user (from the backend) available to client components. */
export function UserProvider({ user, children }: { user: Me; children: React.ReactNode }) {
  return <UserContext.Provider value={user}>{children}</UserContext.Provider>;
}

export function useUser(): Me {
  const user = useContext(UserContext);
  if (!user) throw new Error('useUser must be used inside the dashboard');
  return user;
}
