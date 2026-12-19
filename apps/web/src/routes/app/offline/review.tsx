import { createFileRoute, Link } from '@tanstack/react-router'
import { ArrowLeft } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { PageHeader } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { FlashcardSession } from '@/features/memory/flashcard-session'
import { validateLangSearch, type Card } from '@/features/memory/memory'
import { offlineQueue, useDoneCards, useStoredPackage } from '@/features/offline/offline'

export const Route = createFileRoute('/app/offline/review')({ component: OfflineReview, validateSearch: validateLangSearch })

/** Reviews from the downloaded package: ratings wait in the local queue (OFFLINE_SYNC §4). */
function OfflineReview() {
  const { t } = useTranslation()
  const { lang } = Route.useSearch()
  const stored = useStoredPackage(lang)
  const done = useDoneCards(lang)
  // Snapshot of the queue: the session keeps its order while cards are marked done.
  const [snapshot, setSnapshot] = useState<Card[] | null>(null)
  if (stored && snapshot === null) setSnapshot(offlineQueue(stored.data, done))
  return (
    <div className="flex max-w-3xl flex-col gap-6">
      <Link to="/app/offline" className="text-primary inline-flex items-center gap-1 text-sm font-medium underline-offset-4 hover:underline">
        <ArrowLeft className="size-4" /> {t('offline.title')}
      </Link>
      <PageHeader title={t('offline.reviewTitle', { language: stored?.name ?? '' })} description={t('offline.reviewDescription')} />
      {!lang || (stored === undefined && snapshot === null) ? <Alert>{t('offline.noPackage')}</Alert> : null}
      {snapshot && lang ? (
        snapshot.length ? (
          <FlashcardSession cards={snapshot} language={lang} offline />
        ) : (
          <Alert tone="success">{t('memory.allDone')}</Alert>
        )
      ) : null}
    </div>
  )
}
