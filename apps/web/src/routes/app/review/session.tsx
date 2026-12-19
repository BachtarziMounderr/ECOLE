import { createFileRoute, Link } from '@tanstack/react-router'
import { ArrowLeft } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { PageHeader } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { Skeleton } from '@/components/ui/skeleton'
import { FlashcardSession } from '@/features/memory/flashcard-session'
import { useDue, useMemoryLanguages, validateLangSearch, type Card } from '@/features/memory/memory'

export const Route = createFileRoute('/app/review/session')({ component: Session, validateSearch: validateLangSearch })

function Session() {
  const { t } = useTranslation()
  const { lang } = Route.useSearch()
  const { current } = useMemoryLanguages(lang)
  const code = current?.language_code
  // A snapshot of today's queue: the session keeps its order while reviews are recorded.
  const due = useDue(code, 200)
  const [snapshot, setSnapshot] = useState<{ code: string; cards: Card[] } | null>(null)
  if (due.data && code && snapshot?.code !== code) setSnapshot({ code, cards: due.data.cards })
  return (
    <div className="flex max-w-3xl flex-col gap-6">
      <Link to="/app/review" search={code ? { lang: code } : {}} className="text-primary inline-flex items-center gap-1 text-sm font-medium underline-offset-4 hover:underline">
        <ArrowLeft className="size-4" /> {t('memory.title')}
      </Link>
      <PageHeader title={t('memory.session.title', { language: current?.name_fr ?? '' })} description={t('memory.session.description')} />
      {due.isPending ? <Skeleton className="h-80" /> : null}
      {due.isError ? <Alert tone="error">{t('common.loadError')}</Alert> : null}
      {snapshot ? (
        snapshot.cards.length ? (
          <FlashcardSession key={snapshot.code} cards={snapshot.cards} language={snapshot.code} />
        ) : (
          <Alert tone="success">{t('memory.allDone')}</Alert>
        )
      ) : null}
    </div>
  )
}
