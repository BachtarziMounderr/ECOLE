import { cn } from '@/lib/cn'

/** Monogram: the forgetting curve dips, then a review (saffron dot) lifts it back up. */
export function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" aria-hidden="true" className={cn('size-8', className)}>
      <rect width="32" height="32" rx="8" className="fill-primary" />
      <path
        d="M8 7v14.5c0 2 1.2 3.5 3.5 3.5H17"
        fill="none"
        strokeWidth="3"
        strokeLinecap="round"
        className="stroke-primary-fg"
      />
      <path
        d="M13 11c2.4 4.5 5 6.4 8 6.6"
        fill="none"
        strokeWidth="2"
        strokeLinecap="round"
        className="stroke-primary-fg/60"
      />
      <circle cx="23.5" cy="17.6" r="2.6" className="fill-highlight" />
    </svg>
  )
}

export function Logo({ className }: { className?: string }) {
  return (
    <span className={cn('inline-flex items-center gap-2.5', className)}>
      <LogoMark />
      <span className="font-display text-xl font-semibold tracking-tight">Lingua AI</span>
    </span>
  )
}
