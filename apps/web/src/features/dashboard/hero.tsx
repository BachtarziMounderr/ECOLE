import type { ReactNode } from 'react'
import { PHOTOS, PhotoCredits, type PhotoKey } from '@/components/media/photos'

function today(timeZone = 'Africa/Algiers'): string {
  return new Intl.DateTimeFormat('fr-FR', { weekday: 'long', day: 'numeric', month: 'long', timeZone }).format(new Date())
}

/**
 * Welcome band of a space's home: a photo under an ink veil (dense where the text sits), the
 * date, the greeting, and real figures or actions underneath. The veil keeps text contrast
 * above 7:1 whatever the photo.
 */
export function Hero({
  photo,
  title,
  lead,
  children,
}: {
  photo: PhotoKey
  title: string
  lead?: ReactNode
  children?: ReactNode
}) {
  return (
    <section
      aria-labelledby="hero-title"
      className="relative isolate overflow-hidden rounded-[var(--radius-lg)] bg-[rgb(23_20_46)] text-[rgb(243_239_230)]"
    >
      <img src={PHOTOS[photo].src} alt="" className="absolute inset-0 -z-20 size-full object-cover" />
      <div
        aria-hidden="true"
        className="absolute inset-0 -z-10 bg-[linear-gradient(100deg,rgb(23_20_46/0.94)_0%,rgb(23_20_46/0.8)_45%,rgb(23_20_46/0.35)_100%)] rtl:bg-[linear-gradient(260deg,rgb(23_20_46/0.94)_0%,rgb(23_20_46/0.8)_45%,rgb(23_20_46/0.35)_100%)]"
      />
      <div className="flex min-h-56 flex-col justify-end gap-6 px-6 pt-10 pb-9 md:min-h-64 md:px-10">
        <div className="flex max-w-xl flex-col gap-2">
          <p className="text-sm text-[rgb(243_239_230/0.78)] first-letter:uppercase">{today()}</p>
          <h1 id="hero-title" className="font-display text-4xl leading-tight font-semibold tracking-tight md:text-5xl">
            {title}
          </h1>
          {lead ? <p className="text-lg text-[rgb(243_239_230/0.88)]">{lead}</p> : null}
        </div>
        {children}
      </div>
      <PhotoCredits
        keys={[photo]}
        className="absolute end-3 bottom-2 text-[rgb(243_239_230/0.7)] [&_a]:text-[rgb(243_239_230/0.85)]"
      />
    </section>
  )
}

/** Real counts shown in the hero, separated by a saffron hairline. */
export function HeroFigures({ items }: { items: { label: string; value: string }[] }) {
  return (
    <dl className="flex flex-wrap gap-x-10 gap-y-4 border-t border-[rgb(233_162_59/0.55)] pt-5">
      {items.map((item) => (
        <div key={item.label} className="flex flex-col-reverse">
          <dt className="text-sm text-[rgb(243_239_230/0.78)]">{item.label}</dt>
          <dd className="font-display text-3xl font-semibold tabular-nums">{item.value}</dd>
        </div>
      ))}
    </dl>
  )
}
