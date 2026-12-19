import { useQuery } from '@tanstack/react-query'
import { createFileRoute, Link } from '@tanstack/react-router'
import { Layers, ListChecks, Play } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Figure, PageHeader, Section } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { buttonVariants } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { LanguageTabs } from '@/features/memory/language-tabs'
import { MemoryCurve, UpcomingBars } from '@/features/memory/memory-curve'
import { MEMORY_KEY, useDue, useMemoryLanguages, validateLangSearch } from '@/features/memory/memory'
import { api, unwrap } from '@/lib/api'

export const Route = createFileRoute('/app/review/')({ component: Review, validateSearch: validateLangSearch })

/** "Réviser" (§16-§18, §36): today's reviews per language, the memory curve and what comes next. */
function Review() {
  const { t, i18n } = useTranslation()
  const { lang } = Route.useSearch()
  const { languages, active, current } = useMemoryLanguages(lang)
  const code = current?.language_code
  const due = useDue(code)
  const curve = useQuery({
    queryKey: [...MEMORY_KEY, code, 'curve'],
    enabled: Boolean(code),
    queryFn: () => unwrap(api.GET('/api/v1/memory/{lang}/forgetting-curve', { params: { path: { lang: code ?? '' } } })),
  })
  const d = due.data
  const toDo = d ? d.due_count + d.new_count : 0
  return (
    <div className="flex max-w-5xl flex-col gap-8">
      <PageHeader title={t('memory.title')} description={t('memory.description')} />
      {languages.isPending ? <Skeleton className="h-40" /> : null}
      {languages.isError || due.isError ? <Alert tone="error">{t('common.loadError')}</Alert> : null}
      {languages.data && !current ? <Alert tone="info">{t('memory.noLanguage')}</Alert> : null}
      {current && code ? (
        <>
          <LanguageTabs languages={active} current={code} to="/app/review" />
          {d ? (
            <section aria-labelledby="today-title" className="bg-sidebar text-sidebar-fg relative overflow-hidden rounded-[var(--radius-lg)] p-6 sm:p-8">
              <div className="flex flex-wrap items-end justify-between gap-6">
                <div className="flex max-w-xl flex-col gap-2">
                  <h2 id="today-title" className="text-sidebar-muted text-sm font-medium">
                    {t('memory.today', { language: current.name_fr })}
                  </h2>
                  <p className="font-display text-4xl leading-tight font-semibold sm:text-5xl">
                    {toDo ? t('memory.toReview', { count: toDo }) : t('memory.allDone')}
                  </p>
                  <p className="text-sidebar-muted">
                    {toDo
                      ? t('memory.split', { due: d.due_count, fresh: d.new_count })
                      : d.next_due_at
                        ? t('memory.nextDue', {
                            date: new Date(d.next_due_at).toLocaleDateString(i18n.language, { weekday: 'long', day: 'numeric', month: 'long' }),
                          })
                        : d.total
                          ? t('memory.nothingScheduled')
                          : t('memory.empty')}
                  </p>
                </div>
                {toDo ? (
                  <Link to="/app/review/session" search={{ lang: code }} className={buttonVariants({ variant: 'highlight', size: 'lg' })}>
                    <Play /> {t('memory.start')}
                  </Link>
                ) : (
                  <Link to="/app/learn" className={buttonVariants({ variant: 'secondary', size: 'lg' })}>
                    <Layers /> {t('memory.goLearn')}
                  </Link>
                )}
              </div>
            </section>
          ) : (
            <Skeleton className="h-44" />
          )}
          {d ? (
            <dl className="grid grid-cols-2 gap-3 md:grid-cols-4">
              <Figure label={t('memory.status.learning')} value={d.counts.learning + d.counts.review} hint={t('memory.figure.learningHint')} />
              <Figure label={t('memory.status.mastered')} value={d.counts.mastered} hint={t('memory.figure.masteredHint')} />
              <Figure label={t('memory.status.fragile')} value={d.counts.fragile} hint={t('memory.figure.fragileHint')} />
              <Figure label={t('memory.status.new')} value={d.counts.new} hint={t('memory.figure.newHint')} />
            </dl>
          ) : null}
          <div className="grid gap-8 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
            <Section title={t('memory.curve.section')} description={t('memory.curve.description')}>
              <div className="border-line bg-surface rounded-[var(--radius-lg)] border p-4 sm:p-5">
                {curve.isPending ? <Skeleton className="h-56" /> : null}
                {curve.data && curve.data.tracked ? <MemoryCurve curve={curve.data} /> : null}
                {curve.data && !curve.data.tracked ? <p className="text-muted p-4">{t('memory.curve.none')}</p> : null}
              </div>
            </Section>
            <Section title={t('memory.upcoming.title')} description={t('memory.upcoming.description')}>
              <div className="border-line bg-surface rounded-[var(--radius-lg)] border p-4 sm:p-5">
                {curve.data ? <UpcomingBars days={curve.data.upcoming} /> : <Skeleton className="h-36" />}
              </div>
            </Section>
          </div>
          <Link to="/app/review/notions" search={{ lang: code }} className={`${buttonVariants({ variant: 'secondary' })} self-start`}>
            <ListChecks /> {t('memory.allNotions', { count: d?.total ?? 0 })}
          </Link>
        </>
      ) : null}
    </div>
  )
}
