import type { LucideIcon } from 'lucide-react'
import { useTranslation } from 'react-i18next'

/** Features announced in the navigation but not delivered yet: said plainly, never clickable. */
export function Upcoming({ title, items }: { title: string; items: { icon: LucideIcon; label: string; body: string }[] }) {
  const { t } = useTranslation()
  return (
    <section aria-labelledby="upcoming-title" className="flex flex-col gap-3">
      <h2 id="upcoming-title" className="font-display text-lg font-semibold">
        {title}
      </h2>
      <ul className="border-line divide-line bg-surface flex flex-col divide-y rounded-[var(--radius-lg)] border">
        {items.map(({ icon: Icon, label, body }) => (
          <li key={label} className="flex gap-3 p-4">
            <Icon aria-hidden="true" className="text-muted mt-0.5 size-5 shrink-0" />
            <div className="flex min-w-0 flex-1 flex-col gap-0.5">
              <p className="flex flex-wrap items-center gap-2 font-medium">
                {label}
                <span className="bg-sunken text-muted rounded-full px-2 py-0.5 text-xs font-normal">{t('nav.soon')}</span>
              </p>
              <p className="text-muted text-sm">{body}</p>
            </div>
          </li>
        ))}
      </ul>
    </section>
  )
}
