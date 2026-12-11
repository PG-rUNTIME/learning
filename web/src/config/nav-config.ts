import { NavGroup } from '@/types';

/**
 * Sidebar and Cmd+K navigation. Items with `access: { role: 'admin' }` are shown only to
 * admins (set with `llb make-admin`).
 */
export const navGroups: NavGroup[] = [
  {
    label: 'Study',
    items: [
      { title: 'Overview', url: '/dashboard/overview', icon: 'dashboard', shortcut: ['o', 'o'], items: [] },
      { title: 'Study plan', url: '/dashboard/plan', icon: 'calendar', items: [] },
      { title: 'Learn', url: '/dashboard/learn', icon: 'learn', shortcut: ['l', 'l'], items: [] },
      { title: 'Road signs', url: '/dashboard/signs', icon: 'signs', shortcut: ['s', 's'], items: [] },
      { title: 'Practice', url: '/dashboard/practice', icon: 'checks', shortcut: ['p', 'p'], items: [] },
      { title: 'Mock test', url: '/dashboard/mock', icon: 'clock', shortcut: ['m', 'm'], items: [] },
      { title: 'Final exam', url: '/dashboard/exam', icon: 'certificate', items: [] },
      { title: 'Tutor', url: '/dashboard/tutor', icon: 'chat', shortcut: ['t', 't'], items: [] }
    ]
  },
  {
    label: 'Admin',
    items: [
      {
        title: 'Questions',
        url: '/dashboard/admin/questions',
        icon: 'forms',
        shortcut: ['q', 'q'],
        items: [],
        access: { role: 'admin' }
      },
      {
        title: 'Platform',
        url: '/dashboard/admin',
        icon: 'trendingUp',
        items: [],
        access: { role: 'admin' }
      }
    ]
  }
];
