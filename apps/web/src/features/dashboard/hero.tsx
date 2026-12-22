import type { HTMLAttributes, ReactNode } from 'react'
import { PAGE_CONTAINER } from '@/components/layout/app-shell'
import { PhotoCredits, type PhotoKey } from '@/components/media/photos'
import { cn } from '@/lib/cn'

function today(timeZone = 'Africa/Algiers'): string {
  return new Intl.DateTimeFormat('fr-FR', { weekday: 'long', day: 'numeric', month: 'long', timeZone }).format(new Date())
}

/**
 * Welcome band of a space's home (maquettes 2026-12-22): the school's photo (--school-photo)
 * under a veil of the school's colour, dense where the text sits, sliding under the header band
 * (--band-h, set by AppShell). White text keeps at least 7:1 on the veil.
 * `credit` names the displayed photo for its attribution (CC BY / BY-SA).
 */
export function Hero({
  credit,
  eyebrow,
  title,
  lead,
  actions,
  aside,
  children,
}: {
  credit: PhotoKey
  /** Line above the title; the date by default. */
  eyebrow?: ReactNode
  title: string
  lead?: ReactNode
  actions?: ReactNode
  aside?: ReactNode
  children?: ReactNode
}) {
  return (
    <section
      aria-labelledby="hero-title"
      className="bg-accent relative isolate overflow-hidden text-white"
      style={{ marginTop: 'calc(-1 * var(--band-h, 0px))' }}
    >
      <div aria-hidden="true" className="drift absolute inset-0 -z-30 bg-cover bg-[position:100%_40%]" style={{ backgroundImage: 'var(--school-photo)' }} />
      <div
        aria-hidden="true"
        className="absolute inset-0 -z-20 bg-[linear-gradient(96deg,var(--school-accent)_24%,color-mix(in_oklab,var(--school-accent)_80%,transparent)_46%,color-mix(in_oklab,var(--school-accent)_14%,transparent)_80%)] rtl:bg-[linear-gradient(264deg,var(--school-accent)_24%,color-mix(in_oklab,var(--school-accent)_80%,transparent)_46%,color-mix(in_oklab,var(--school-accent)_14%,transparent)_80%)] max-md:bg-[color-mix(in_oklab,var(--school-accent)_82%,transparent)]"
      />
      <div
        aria-hidden="true"
        className="absolute inset-x-0 top-0 -z-10 h-[170px] bg-[linear-gradient(color-mix(in_oklab,var(--school-accent)_88%,transparent)_40%,transparent)]"
      />
      <div
        className={cn(PAGE_CONTAINER, 'flex min-h-[min(640px,88dvh)] flex-wrap items-center gap-x-16 gap-y-10 pb-36 md:pb-44')}
        style={{ paddingTop: 'calc(var(--band-h, 0px) + 2rem)' }}
      >
        <div className="rise flex flex-[1_1_480px] flex-col items-start gap-5">
          <p className="text-[1.0625rem] font-semibold first-letter:uppercase">{eyebrow ?? today()}</p>
          <h1
            id="hero-title"
            className="font-display text-[clamp(2.75rem,7vw,6.5rem)] leading-[0.95] font-semibold tracking-[-0.035em] break-words"
          >
            {title}
          </h1>
          {lead ? <div className="max-w-[30rem] text-xl leading-snug text-pretty">{lead}</div> : null}
          {actions ? <div className="flex flex-wrap gap-3 pt-2">{actions}</div> : null}
          {children}
        </div>
        {aside}
      </div>
      {/* Above the cards that overlap the band (DashboardBody: -mt-24 / md:-mt-28), so it stays visible. */}
      <PhotoCredits keys={[credit]} className="absolute end-3 bottom-[6.6rem] text-white/80 md:bottom-[7.6rem] [&_a]:text-white" />
    </section>
  )
}

/** Real counts shown in the hero: big tabular numbers over plain labels. */
export function HeroFigures({ items }: { items: { label: string; value: string }[] }) {
  return (
    <dl className="flex flex-wrap gap-x-12 gap-y-5 pt-4">
      {items.map((item) => (
        <div key={item.label} className="flex flex-col-reverse">
          <dt className="text-[0.9375rem] font-medium text-white/85">{item.label}</dt>
          <dd className="font-display text-[clamp(2.5rem,4vw,3.5rem)] leading-none font-semibold tabular-nums">{item.value}</dd>
        </div>
      ))}
    </dl>
  )
}

/** Hero call to action: sun (main) or white (second), as links styled as pill buttons. */
export const HERO_ACTION = {
  main: 'inline-flex h-[54px] items-center gap-2 rounded-full bg-highlight px-6 text-[1.0625rem] font-bold text-highlight-fg motion-safe:transition-transform motion-safe:hover:-translate-y-0.5',
  second:
    'inline-flex h-[54px] items-center gap-2 rounded-full bg-white px-6 text-[1.0625rem] font-semibold text-[rgb(18_25_29)] motion-safe:transition-transform motion-safe:hover:-translate-y-0.5',
} as const

/** The page below the hero: same container, its first cards overlapping the photo. */
export function DashboardBody({ children }: { children: ReactNode }) {
  return <div className={cn(PAGE_CONTAINER, 'relative -mt-24 flex flex-col gap-6 md:-mt-28')}>{children}</div>
}

/** A dashboard card: white surface, large radius. `delay` staggers the single entrance (s). */
export function Panel({
  children,
  className,
  delay = 0,
  as: Tag = 'section',
  ...rest
}: {
  children: ReactNode
  className?: string
  delay?: number
  as?: 'section' | 'div'
} & Omit<HTMLAttributes<HTMLElement>, 'className' | 'children'>) {
  return (
    <Tag
      {...rest}
      className={cn('rise bg-surface flex flex-col gap-5 rounded-[var(--radius-lg)] p-6 shadow-[var(--shadow-3)] md:p-8', className)}
      style={{ animationDelay: `${delay}s`, ...rest.style }}
    >
      {children}
    </Tag>
  )
}

export function PanelTitle({ id, children, className }: { id?: string; children: ReactNode; className?: string }) {
  return (
    <h2 id={id} className={cn('font-display text-[1.75rem] leading-tight font-semibold tracking-[-0.02em]', className)}>
      {children}
    </h2>
  )
}

/** A thin bar for a share (0–1): track in the school's soft colour, fill in its colour. */
export function ShareBar({ value, className }: { value: number; className?: string }) {
  const pct = Math.max(0, Math.min(1, value)) * 100
  return (
    <div aria-hidden="true" className={cn('bg-soft h-2.5 overflow-hidden rounded-full', className)}>
      <div className="grow bg-primary h-full rounded-full" style={{ width: `${pct}%` }} />
    </div>
  )
}
