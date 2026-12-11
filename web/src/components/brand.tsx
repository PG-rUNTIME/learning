import { cn } from '@/lib/utils';

/** The learner's "L" plate: white square, red L. Size it with className (size-* and text-*). */
export function LPlate({ className, ...rest }: React.HTMLAttributes<HTMLSpanElement>) {
  return (
    <span
      {...rest}
      className={cn(
        'inline-flex shrink-0 items-center justify-center rounded-md bg-white leading-none font-black text-[#D7261E] shadow-sm ring-1 ring-black/10',
        className
      )}
    >
      L
    </span>
  );
}
