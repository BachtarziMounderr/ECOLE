import type { ReactNode } from 'react'
import { cn } from '@/lib/cn'

export function PageHeader({
  title,
  description,
  actions,
}: {
  title: string
  description?: ReactNode
  actions?: ReactNode
}) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4">
      <div className="flex max-w-2xl flex-col gap-1">
        <h1 className="font-display text-3xl font-semibold tracking-tight">{title}</h1>
        {description ? <p className="text-muted">{description}</p> : null}
      </div>
      {actions ? <div className="flex flex-wrap gap-3">{actions}</div> : null}
    </div>
  )
}

export function Section({
  title,
  description,
  actions,
  children,
  className,
}: {
  title: string
  description?: ReactNode
  actions?: ReactNode
  children: ReactNode
  className?: string
}) {
  return (
    <section className={cn('flex flex-col gap-4', className)}>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="flex flex-col gap-0.5">
          <h2 className="font-display text-xl font-semibold">{title}</h2>
          {description ? <p className="text-muted text-sm">{description}</p> : null}
        </div>
        {actions}
      </div>
      {children}
    </section>
  )
}

/** A key figure: the number carries the weight, the label explains it in plain words. */
export function Figure({ value, label, hint }: { value: number | string; label: string; hint?: string }) {
  return (
    <div className="border-line bg-surface flex flex-col gap-1 rounded-[var(--radius-md)] border p-4">
      {/* Inside a <dl>: label (dt) then value (dd). */}
      <dt className="text-sm font-medium">{label}</dt>
      <dd className="font-display text-3xl font-semibold tabular-nums">{value}</dd>
      {hint ? <dd className="text-muted text-xs">{hint}</dd> : null}
    </div>
  )
}

export function Table({ children, label }: { children: ReactNode; label: string }) {
  return (
    // Focusable so a table wider than the screen can be scrolled from the keyboard (WCAG 2.1.1).
    <div
      role="region"
      aria-label={label}
      tabIndex={0}
      className="border-line bg-surface focus-visible:outline-primary overflow-x-auto rounded-[var(--radius-md)] border focus-visible:outline-2 focus-visible:outline-offset-2"
    >
      <table
        aria-label={label}
        className="w-full border-collapse text-sm [&_td]:px-4 [&_td]:py-3 [&_th]:px-4 [&_th]:py-2.5 [&_th]:text-start [&_th]:font-medium [&_thead]:bg-sunken [&_thead]:text-muted [&_tr+tr]:border-line [&_tr+tr]:border-t"
      >
        {children}
      </table>
    </div>
  )
}
