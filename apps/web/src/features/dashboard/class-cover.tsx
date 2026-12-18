import type { ReactNode } from 'react'
import { PHOTOS, coverFor } from '@/components/media/photos'
import { LevelBadge } from '@/components/ui/badge'
import { languageName } from '@/features/school/shared'

/** A class as a school platform shows it: a cover by language, the level, the name, then meta. */
export function ClassCover({
  id,
  name,
  languageCode,
  level,
  meta,
  footer,
}: {
  id: string
  name: string
  languageCode: string
  level: string
  meta?: ReactNode
  footer?: ReactNode
}) {
  const cover = PHOTOS[coverFor(languageCode, id)]
  return (
    <li className="border-line bg-surface flex flex-col overflow-hidden rounded-[var(--radius-lg)] border shadow-[var(--shadow-1)]">
      <div className="relative h-32 bg-[rgb(23_20_46)]">
        <img
          src={cover.src}
          alt=""
          loading="lazy"
          className="size-full object-cover"
          style={{ objectPosition: cover.focus ?? 'center 35%' }}
        />
        <div
          aria-hidden="true"
          className="absolute inset-0 bg-[linear-gradient(0deg,rgb(23_20_46/0.85)_0%,rgb(23_20_46/0.1)_70%)]"
        />
        <div className="absolute start-4 bottom-3 flex items-center gap-2 text-[rgb(243_239_230)]">
          <LevelBadge level={level} />
          <span className="text-sm font-medium">{languageName(languageCode)}</span>
        </div>
      </div>
      <div className="flex flex-1 flex-col gap-1 p-4">
        <h3 className="font-display text-lg leading-snug font-semibold">{name}</h3>
        {meta ? <div className="text-muted text-sm">{meta}</div> : null}
        {footer ? <div className="mt-auto pt-3">{footer}</div> : null}
      </div>
    </li>
  )
}
