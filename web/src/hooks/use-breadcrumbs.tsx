'use client';

import { usePathname } from 'next/navigation';
import { useMemo } from 'react';

type BreadcrumbItem = {
  title: string;
  link: string;
};

// This allows to add custom title as well
const LABELS: Record<string, string> = {
  dashboard: 'Home',
  overview: 'Overview',
  practice: 'Practice',
  mock: 'Mock test',
  quiz: 'Quiz',
  results: 'Results',
  tutor: 'Tutor',
  admin: 'Admin',
  questions: 'Questions',
  settings: 'Settings',
  learn: 'Learn',
  signs: 'Road signs',
  plan: 'Study plan',
  exam: 'Final exam'
};

const routeMapping: Record<string, BreadcrumbItem[]> = {};

export function useBreadcrumbs() {
  const pathname = usePathname();

  const breadcrumbs = useMemo(() => {
    // Check if we have a custom mapping for this exact path
    if (routeMapping[pathname]) {
      return routeMapping[pathname];
    }

    // If no exact match, fall back to generating breadcrumbs from the path
    const segments = pathname.split('/').filter(Boolean);
    return segments.map((segment, index) => {
      const path = `/${segments.slice(0, index + 1).join('/')}`;
      return {
        title:
          LABELS[segment] ??
          (/^[0-9a-f-]{16,}$/i.test(segment) ? 'Details' : /^l\d{4}$/.test(segment) ? 'Lesson' : segment),
        link: path
      };
    });
  }, [pathname]);

  return breadcrumbs;
}
