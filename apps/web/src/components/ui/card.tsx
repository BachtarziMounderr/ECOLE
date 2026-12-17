import type { HTMLAttributes } from 'react'
import { cn } from '@/lib/cn'

export function Card({ className, ...props }: HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn(
        'bg-surface border-line rounded-[var(--radius-lg)] border shadow-[var(--shadow-1)]',
        className,
      )}
      {...props}
    />
  )
}
