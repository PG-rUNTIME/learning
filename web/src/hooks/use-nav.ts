'use client';

import { useMemo } from 'react';

import { useUser } from '@/components/layout/user-provider';
import type { NavGroup, NavItem } from '@/types';

function allowed(item: NavItem, isAdmin: boolean) {
  return item.access?.role !== 'admin' || isAdmin;
}

/** Hides admin-only menu items from learners (the backend also refuses their requests). */
export function useFilteredNavItems(items: NavItem[]) {
  const { is_admin } = useUser();
  return useMemo(() => items.filter((i) => allowed(i, is_admin)), [items, is_admin]);
}

export function useFilteredNavGroups(groups: NavGroup[]) {
  const { is_admin } = useUser();
  return useMemo(
    () =>
      groups
        .map((g) => ({ ...g, items: g.items.filter((i) => allowed(i, is_admin)) }))
        .filter((g) => g.items.length > 0),
    [groups, is_admin]
  );
}
