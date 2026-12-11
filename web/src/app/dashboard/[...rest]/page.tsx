import { notFound } from 'next/navigation';

// Next only uses nested not-found.tsx for notFound() calls, so unknown /dashboard/* URLs
// land here and get the in-shell 404 instead of the bare root one.
export default async function CatchAllPage() {
  notFound();
}
