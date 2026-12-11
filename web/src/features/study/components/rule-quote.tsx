import { IconBook2 } from '@tabler/icons-react';

/** A rule quoted word for word from the highway code, with where it comes from. */
export function RuleQuote({ quote, section }: { quote: string; section: string | null }) {
  return (
    <figure className='border-primary bg-primary/5 rounded-r-lg border-l-4 px-4 py-3'>
      <blockquote className='text-sm leading-relaxed italic'>&ldquo;{quote}&rdquo;</blockquote>
      <figcaption className='text-muted-foreground mt-1.5 flex items-center gap-1.5 text-xs'>
        <IconBook2 className='size-3.5' /> Highway Code{section ? ` · ${section}` : ''}
      </figcaption>
    </figure>
  );
}
