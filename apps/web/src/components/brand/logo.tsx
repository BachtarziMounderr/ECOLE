import { cn } from '@/lib/cn'

/**
 * Monogram: an "L" that turns into a forward line, and the sun dot of a review.
 * `onAccent`: white tile for the school-coloured header; otherwise a tile in the school colour.
 */
export function LogoMark({ className, onAccent = false }: { className?: string; onAccent?: boolean }) {
  return (
    <svg viewBox="0 0 34 34" aria-hidden="true" className={cn('size-[34px] shrink-0', className)}>
      <rect width="34" height="34" rx="10" className={onAccent ? 'fill-white' : 'fill-accent'} />
      <path
        d="M11 8v11a6 6 0 0 0 6 6h7"
        fill="none"
        strokeWidth="3.6"
        strokeLinecap="round"
        className={onAccent ? 'stroke-accent' : 'stroke-white'}
      />
      <circle cx="23.5" cy="12.5" r="3.2" className="fill-highlight" />
    </svg>
  )
}

export function Logo({ className, onAccent = false }: { className?: string; onAccent?: boolean }) {
  return (
    <span className={cn('inline-flex items-center gap-3', className)}>
      <LogoMark onAccent={onAccent} />
      <span className="font-display text-[1.375rem] font-bold tracking-tight">Lingua AI</span>
    </span>
  )
}
