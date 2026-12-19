import { Link } from '@tanstack/react-router'
import { useTranslation } from 'react-i18next'
import type { LearnerLanguage } from '@/features/learn/languages'
import { cn } from '@/lib/cn'

/** One memory (and one set of conversations) per language: the language shown is in the URL. */
export function LanguageTabs({
  languages,
  current,
  to,
}: {
  languages: LearnerLanguage[]
  current: string
  to: '/app/review' | '/app/review/notions' | '/app/speak'
}) {
  const { t } = useTranslation()
  if (languages.length < 2) return null
  return (
    <nav aria-label={t('memory.languages')} className="flex flex-wrap gap-2">
      {languages.map((language) => {
        const selected = language.language_code === current
        return (
          <Link
            key={language.language_code}
            to={to}
            search={{ lang: language.language_code }}
            aria-current={selected ? 'page' : undefined}
            className={cn(
              'rounded-full border px-4 py-1.5 text-sm font-medium transition-colors',
              selected ? 'border-primary bg-primary text-primary-fg' : 'border-line-strong bg-surface hover:bg-sunken',
            )}
          >
            {language.name_fr}
          </Link>
        )
      })}
    </nav>
  )
}
