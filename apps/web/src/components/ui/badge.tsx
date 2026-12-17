import type { ReactNode } from 'react'
import { cn } from '@/lib/cn'

const CEFR_STYLES: Record<string, string> = {
  A1: 'bg-[#DCF3EC] dark:bg-[#123D36]',
  A2: 'bg-[#CDEBF5] dark:bg-[#13364A]',
  B1: 'bg-[#E1DCFB] dark:bg-[#2A2460]',
  B2: 'bg-[#F7E3C4] dark:bg-[#4A3512]',
  C1: 'bg-[#F8D9D0] dark:bg-[#4D2219]',
  C2: 'bg-[#E6E1D6] dark:bg-[#2E2B3A]',
}

/** The level code is always written: colour is never the only information. */
export function LevelBadge({ level, className }: { level: string; className?: string }) {
  return (
    <span
      className={cn(
        'text-fg inline-flex h-6 items-center rounded-[var(--radius-sm)] px-2 font-mono text-xs font-medium',
        CEFR_STYLES[level] ?? 'bg-sunken',
        className,
      )}
    >
      {level}
    </span>
  )
}

export function Badge({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <span
      className={cn(
        'border-line-strong text-fg inline-flex h-6 items-center rounded-[var(--radius-sm)] border px-2 text-xs',
        className,
      )}
    >
      {children}
    </span>
  )
}

const STATUS_STYLES: Record<string, string> = {
  active: 'border-success/50 bg-success/10',
  pending_activation: 'border-info/50 bg-info/10',
  suspended: 'border-danger/50 bg-danger/10',
  archived: 'border-line-strong bg-sunken',
}

/** Status label always spelled out (never colour alone). */
export function StatusBadge({ status, label }: { status: string; label: string }) {
  return <Badge className={STATUS_STYLES[status]}>{label}</Badge>
}
