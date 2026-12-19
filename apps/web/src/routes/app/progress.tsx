import { useQuery } from '@tanstack/react-query'
import { createFileRoute, Link } from '@tanstack/react-router'
import { History, Layers } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Figure, PageHeader, Section } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { LevelBadge } from '@/components/ui/badge'
import { buttonVariants } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { validateLangSearch } from '@/features/memory/memory'
import { LevelProposals } from '@/features/progress/level'
import { WeeklyCounts, WeeklyScores } from '@/features/progress/weekly-chart'
import { api, unwrap } from '@/lib/api'
import type { components } from '@lingua/api-client'
import { cn } from '@/lib/cn'
import { formatDate, formatNumber } from '@/lib/format'

type Detail = components['schemas']['LanguageDetailOut']
type NotionItem = components['schemas']['NotionItem']

export const Route = createFileRoute('/app/progress')({ component: Progress, validateSearch: validateLangSearch })

const pct = (v: number | null | undefined) => (v === null || v === undefined ? '–' : `${Math.round(v)} %`)

/** "Progrès" (§29): the two paths side by side, per language, with the evidence behind them. */
function Progress() {
  const { t } = useTranslation()
  const { lang } = Route.useSearch()
  const overview = useQuery({ queryKey: ['progress', 'overview'], queryFn: () => unwrap(api.GET('/api/v1/progress/overview')) })
  const languages = overview.data?.languages ?? []
  const current = languages.find((l) => l.language_code === lang) ?? languages[0]
  const code = current?.language_code
  const detail = useQuery({
    queryKey: ['progress', 'detail', code],
    enabled: Boolean(code),
    queryFn: () => unwrap(api.GET('/api/v1/progress/{lang}', { params: { path: { lang: code ?? '' } } })),
  })
  const o = overview.data
  return (
    <div className="flex max-w-5xl flex-col gap-8">
      <PageHeader
        title={t('progress.title')}
        description={t('progress.description')}
        actions={
          <Link to="/app/history" className={buttonVariants({ variant: 'secondary' })}>
            <History /> {t('progress.seeHistory')}
          </Link>
        }
      />
      {overview.isError || detail.isError ? <Alert tone="error">{t('common.loadError')}</Alert> : null}
      {overview.isPending ? <Skeleton className="h-28" /> : null}
      {o ? (
        <dl className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Figure label={t('progress.figures.lessons')} value={formatNumber(o.lessons_validated)} hint={t('progress.figures.lessonsHint')} />
          <Figure label={t('progress.figures.conversations')} value={formatNumber(o.conversations)} hint={t('progress.figures.conversationsHint')} />
          <Figure label={t('progress.figures.mastered')} value={formatNumber(o.notions_mastered)} hint={t('progress.figures.masteredHint')} />
          <Figure label={t('progress.figures.activeDays')} value={formatNumber(o.active_days_30d)} hint={t('progress.figures.activeDaysHint')} />
        </dl>
      ) : null}
      {o && !current ? <Alert tone="info">{t('progress.noLanguage')}</Alert> : null}
      {current && code ? (
        <>
          {languages.length > 1 ? (
            <nav aria-label={t('memory.languages')} className="flex flex-wrap gap-2">
              {languages.map((l) => (
                <Link
                  key={l.language_code}
                  to="/app/progress"
                  search={{ lang: l.language_code }}
                  aria-current={l.language_code === code ? 'page' : undefined}
                  className={cn(
                    'rounded-full border px-4 py-1.5 text-sm font-medium transition-colors',
                    l.language_code === code ? 'border-primary bg-primary text-primary-fg' : 'border-line-strong bg-surface hover:bg-sunken',
                  )}
                >
                  {l.name_fr}
                </Link>
              ))}
            </nav>
          ) : null}
          <LevelProposals lang={code} />
          <section aria-labelledby="paths-title" className="flex flex-col gap-4">
            <div className="flex flex-wrap items-center gap-3">
              <h2 id="paths-title" className="font-display text-xl font-semibold">
                {t('progress.language', { language: current.name_fr })}
              </h2>
              {current.level ? <LevelBadge level={current.level} /> : null}
              {current.reinforcement_level ? (
                <span className="text-muted text-sm">{t('progress.reinforcing', { level: current.reinforcement_level })}</span>
              ) : null}
            </div>
            <div className="grid gap-4 md:grid-cols-3">
              <PathCard
                title={t('progress.p1.title')}
                body={t('progress.p1.body', { validated: current.p1.lessons_validated, attempted: current.p1.lessons_attempted })}
                value={pct(current.p1.avg_score)}
                valueLabel={t('progress.avgScore')}
              />
              <PathCard
                title={t('progress.p2.title')}
                body={t('progress.p2.body', { count: current.p2.conversations })}
                value={pct(current.p2.avg_score)}
                valueLabel={t('progress.avgScore')}
              />
              <PathCard
                title={t('progress.regularity.title')}
                body={t('progress.regularity.body', {
                  days: current.regularity.review_days_30d,
                  reviews: current.regularity.reviews_done_30d,
                  overdue: current.regularity.overdue,
                })}
                value={pct(current.regularity.regularity_pct)}
                valueLabel={t('progress.regularity.label')}
              />
            </div>
          </section>
          {detail.isPending ? <Skeleton className="h-64" /> : null}
          {detail.data ? <LanguageDetail detail={detail.data} code={code} /> : null}
        </>
      ) : null}
    </div>
  )
}

function PathCard({ title, body, value, valueLabel }: { title: string; body: string; value: string; valueLabel: string }) {
  return (
    <div className="border-line bg-surface flex flex-col gap-2 rounded-[var(--radius-lg)] border p-5">
      <h3 className="font-medium">{title}</h3>
      <p className="flex items-baseline gap-2">
        <span className="font-display text-3xl font-semibold tabular-nums">{value}</span>
        <span className="text-muted text-sm">{valueLabel}</span>
      </p>
      <p className="text-muted text-sm">{body}</p>
    </div>
  )
}

function LanguageDetail({ detail, code }: { detail: Detail; code: string }) {
  const { t, i18n } = useTranslation()
  const weeks = detail.weekly.map((w) => w.week)
  return (
    <>
      <div className="grid gap-8 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <Section title={t('progress.weekly.title')} description={t('progress.weekly.description')}>
          <div className="border-line bg-surface rounded-[var(--radius-lg)] border p-4 sm:p-5">
            <WeeklyScores
              title={t('progress.weekly.scores')}
              weeks={weeks}
              series={[
                { label: t('progress.p1.short'), values: detail.weekly.map((w) => w.p1_avg), slot: 1 },
                { label: t('progress.p2.short'), values: detail.weekly.map((w) => w.p2_avg), slot: 2, dashed: true },
              ]}
            />
          </div>
        </Section>
        <Section title={t('progress.weekly.reviews')} description={t('progress.weekly.reviewsDescription')}>
          <div className="border-line bg-surface rounded-[var(--radius-lg)] border p-4 sm:p-5">
            <WeeklyCounts
              weeks={weeks}
              values={detail.weekly.map((w) => w.reviews)}
              label={t('progress.weekly.reviews')}
              bar={(count, date) => t('progress.weekly.reviewsBar', { count, date })}
            />
          </div>
        </Section>
      </div>

      <Section title={t('progress.skills.title')} description={t('progress.skills.description')}>
        <ul className="border-line bg-surface flex flex-col gap-4 rounded-[var(--radius-lg)] border p-5">
          {detail.by_skill.map((s) => (
            <li key={s.skill} className="grid grid-cols-[10rem_minmax(0,1fr)_5rem] items-center gap-3 text-sm max-sm:grid-cols-[minmax(0,1fr)_4.5rem]">
              <span className="font-medium">{t(`content.skill.${s.skill}`)}</span>
              <span className="bg-sunken h-2.5 overflow-hidden rounded-full max-sm:col-span-2 max-sm:row-start-2" aria-hidden="true">
                <span className="bg-chart-1 block h-full rounded-full" style={{ inlineSize: `${s.success_pct ?? 0}%` }} />
              </span>
              <span className="text-end tabular-nums">
                {s.attempts ? (
                  <>
                    {pct(s.success_pct)}
                    <span className="sr-only"> {t('progress.skills.attempts', { count: s.attempts })}</span>
                  </>
                ) : (
                  <span className="text-muted">{t('progress.skills.none')}</span>
                )}
              </span>
            </li>
          ))}
        </ul>
      </Section>

      <div className="grid gap-8 md:grid-cols-2">
        <NotionList title={t('progress.mastered.title')} empty={t('progress.mastered.empty')} items={detail.mastered} />
        <NotionList
          title={t('progress.toReview.title')}
          empty={t('progress.toReview.empty')}
          items={detail.to_review}
          action={
            detail.to_review.length ? (
              <Link to="/app/review" search={{ lang: code }} className={buttonVariants({ variant: 'secondary', size: 'sm' })}>
                <Layers /> {t('progress.toReview.cta')}
              </Link>
            ) : undefined
          }
        />
      </div>

      <Section title={t('progress.results.title')} description={t('progress.results.description')}>
        {detail.results.length ? (
          <ul className="border-line bg-surface divide-line divide-y rounded-[var(--radius-lg)] border">
            {detail.results.map((r) => (
              <li key={`${r.type}-${r.link_id}-${r.at}`} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3">
                <div className="flex flex-col">
                  {r.type === 'conversation' ? (
                    <Link to="/app/speak/$conversationId" params={{ conversationId: r.link_id }} className="text-primary font-medium underline-offset-4 hover:underline">
                      {r.title}
                    </Link>
                  ) : (
                    <Link to="/app/learn/lessons/$lessonId" params={{ lessonId: r.link_id }} className="text-primary font-medium underline-offset-4 hover:underline">
                      {r.title}
                    </Link>
                  )}
                  <span className="text-muted text-sm">
                    {t(`progress.results.${r.type}`)}, {formatDate(r.at)}
                  </span>
                </div>
                <span className="flex items-center gap-2 text-sm tabular-nums">
                  <span className="font-semibold">{pct(r.score)}</span>
                  {r.passed === true ? <span className="text-success">{t('progress.results.passed')}</span> : null}
                  {r.passed === false ? <span className="text-muted">{t('progress.results.failed')}</span> : null}
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="border-line-strong text-muted rounded-[var(--radius-lg)] border border-dashed p-6">{t('progress.results.empty')}</p>
        )}
      </Section>

      <Section title={t('progress.levels.title')}>
        {detail.level_history.length ? (
          <ol className="border-line bg-surface divide-line divide-y rounded-[var(--radius-lg)] border">
            {detail.level_history.map((c) => (
              <li key={c.changed_at} className="flex flex-wrap items-center gap-3 px-5 py-3">
                <LevelBadge level={c.from_level} />
                <span aria-hidden="true">→</span>
                <span className="sr-only">{t('progress.levels.to')}</span>
                <LevelBadge level={c.to_level} />
                <span className="text-muted text-sm">
                  {t(`progress.levels.${c.reason}`)},{' '}
                  {new Date(c.changed_at).toLocaleDateString(i18n.language, { day: 'numeric', month: 'long', year: 'numeric' })}
                </span>
              </li>
            ))}
          </ol>
        ) : (
          <p className="text-muted">{t('progress.levels.empty')}</p>
        )}
      </Section>
    </>
  )
}

function NotionList({ title, empty, items, action }: { title: string; empty: string; items: NotionItem[]; action?: React.ReactNode }) {
  return (
    <Section title={title} actions={action}>
      {items.length ? (
        <ul className="border-line bg-surface divide-line max-h-80 divide-y overflow-y-auto rounded-[var(--radius-lg)] border">
          {items.map((n) => (
            <li key={n.learner_notion_id} className="px-4 py-2.5 text-sm">
              {n.front}
            </li>
          ))}
        </ul>
      ) : (
        <p className="border-line-strong text-muted rounded-[var(--radius-lg)] border border-dashed p-5 text-sm">{empty}</p>
      )}
    </Section>
  )
}

