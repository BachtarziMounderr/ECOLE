import { cn } from '@/lib/cn'

export function Skeleton({ className }: { className?: string }) {
  return (
    <div aria-hidden="true" className={cn('bg-sunken animate-pulse rounded-[var(--radius-sm)]', className)} />
  )
}
