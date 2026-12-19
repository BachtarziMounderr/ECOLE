import { useInfiniteQuery, useQuery } from '@tanstack/react-query'
import { createFileRoute, Link } from '@tanstack/react-router'
import type { components } from '@lingua/api-client'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { PageHeader } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { SelectField } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { api, unwrap } from '@/lib/api'
import { cn } from '@/lib/cn'

type Entry = components['schemas']['HistoryEntry']
type EntryType = Entry['type']
type Page = components['schemas']['HistoryPage']

export const Route = createFileRoute('/app/history')({ component: HistoryPage })

const TYPES: EntryType[] = [
  'lesson',
  'exercise',
  'assessment',
  'review',
  'error',
  'notion_learned',
  'notion_forgotten',
  'correction',
  'conversation',
  'level_change',
]

/** "Historique" (§29): everything the learner did, newest first, filtered by type and language. */
function HistoryPage() {
  const { t, i18n } = useTranslation()
  const [language, setLanguage] = useState('')
  const [types, setTypes] = useState<EntryType[]>([])
  const languages = useQuery({ queryKey: ['progress', 'overview'], queryFn: () => unwrap(api.GET('/api/v1/progress/overview')) })
  const history = useInfiniteQuery({
    queryKey: ['history', language, types],
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (last: Page) => last.next_cursor ?? undefined,
    queryFn: ({ pageParam }): Promise<Page> =>
      unwrap(
        api.GET('/api/v1/history', {
          params: { query: { language: language || undefined, type: types.length ? types : undefined, cursor: pageParam, limit: 30 } },
        }),
      ),
  })
  const items = history.data?.pages.flatMap((p) => p.items) ?? []
  const names = new Map((languages.data?.languages ?? []).map((l) => [l.language_code, l.name_fr]))

  function toggle(type: EntryType) {
    setTypes((current) => (current.includes(type) ? current.filter((x) => x !== type) : [...current, type]))
  }

  // Group by local day: a long list reads better under dated headings.
  const days: { day: string; entries: Entry[] }[] = []
  for (const entry of items) {
    const day = new Date(entry.occurred_at).toLocaleDateString(i18n.language, { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })
    const last = days[days.length - 1]
    if (last && last.day === day) last.entries.push(entry)
    else days.push({ day, entries: [entry] })
  }

  return (
    <div className="flex max-w-4xl flex-col gap-6">
      <PageHeader title={t('history.title')} description={t('history.description')} />
      <div className="flex flex-col gap-4">
        {(languages.data?.languages.length ?? 0) > 1 ? (
          <SelectField label={t('history.language')} value={language} onChange={(e) => setLanguage(e.target.value)} className="max-w-xs">
            <option value="">{t('history.allLanguages')}</option>
            {languages.data?.languages.map((l) => (
              <option key={l.language_code} value={l.language_code}>
                {l.name_fr}
              </option>
            ))}
          </SelectField>
        ) : null}
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-2 text-sm font-medium">{t('history.types')}</legend>
          <div className="flex flex-wrap gap-2">
            {TYPES.map((type) => {
              const on = types.includes(type)
              return (
                <button
                  key={type}
                  type="button"
                  aria-pressed={on}
                  onClick={() => toggle(type)}
                  className={cn(
                    'rounded-full border px-3 py-1.5 text-sm font-medium transition-colors',
                    on ? 'border-primary bg-primary text-primary-fg' : 'border-line-strong bg-surface hover:bg-sunken',
                  )}
                >
                  {t(`history.type.${type}`)}
                </button>
              )
            })}
            {types.length ? (
              <Button variant="ghost" size="sm" onClick={() => setTypes([])}>
                {t('history.clear')}
              </Button>
            ) : null}
          </div>
        </fieldset>
      </div>
      {history.isError ? <Alert tone="error">{t('common.loadError')}</Alert> : null}
      {history.isPending ? <Skeleton className="h-64" /> : null}
      {history.isSuccess && items.length === 0 ? (
        <p className="border-line-strong text-muted rounded-[var(--radius-lg)] border border-dashed p-6">
          {types.length || language ? t('history.emptyFiltered') : t('history.empty')}
        </p>
      ) : null}
      {days.map(({ day, entries }) => (
        <section key={day} className="flex flex-col gap-2">
          <h2 className="text-muted text-sm font-medium first-letter:uppercase">{day}</h2>
          <ul className="border-line bg-surface divide-line divide-y rounded-[var(--radius-lg)] border">
            {entries.map((e) => (
              <li key={e.id} className="flex flex-wrap items-start justify-between gap-3 px-5 py-3">
                <div className="flex min-w-0 flex-col gap-0.5">
                  <span className="text-muted text-xs font-medium">
                    {t(`history.type.${e.type}`)}
                    {names.size > 1 ? `, ${names.get(e.language_code) ?? e.language_code}` : ''}
                  </span>
                  <EntryTitle entry={e} />
                  <EntryDetail entry={e} />
                </div>
                <span className="flex items-center gap-3 text-sm">
                  {e.score !== null && e.score !== undefined ? <span className="font-semibold tabular-nums">{Math.round(e.score)} %</span> : null}
                  <time dateTime={e.occurred_at} className="text-muted tabular-nums">
                    {new Date(e.occurred_at).toLocaleTimeString(i18n.language, { hour: '2-digit', minute: '2-digit' })}
                  </time>
                </span>
              </li>
            ))}
          </ul>
        </section>
      ))}
      {history.hasNextPage ? (
        <Button variant="secondary" className="self-center" loading={history.isFetchingNextPage} onClick={() => void history.fetchNextPage()}>
          {t('history.more')}
        </Button>
      ) : null}
    </div>
  )
}

const linkClass = 'text-primary font-medium underline-offset-4 hover:underline break-words'

function EntryTitle({ entry: e }: { entry: Entry }) {
  if (e.link_id && (e.type === 'lesson' || e.type === 'assessment')) {
    return (
      <Link to="/app/learn/lessons/$lessonId" params={{ lessonId: e.link_id }} className={linkClass}>
        {e.title}
      </Link>
    )
  }
  if (e.link_id && (e.type === 'conversation' || (e.type === 'error' && e.detail !== 'exercise'))) {
    return (
      <Link to="/app/speak/$conversationId" params={{ conversationId: e.link_id }} className={linkClass}>
        {e.title}
      </Link>
    )
  }
  if (['review', 'notion_learned', 'notion_forgotten', 'correction'].includes(e.type)) {
    return (
      <Link to="/app/review/notions" search={{ lang: e.language_code }} className={linkClass}>
        {e.title}
      </Link>
    )
  }
  return <span className="font-medium break-words">{e.title}</span>
}

function EntryDetail({ entry: e }: { entry: Entry }) {
  const { t } = useTranslation()
  if (!e.detail) return null
  let text: string | null = null
  if (e.type === 'assessment') text = t(`history.detail.${e.detail === 'passed' ? 'passed' : 'failed'}`)
  else if (e.type === 'review') {
    const [source, outcome] = e.detail.split(':')
    text = t('history.detail.review', { source: t(`history.source.${source ?? 'flashcard'}`), outcome: t(`history.outcome.${outcome ?? 'success'}`) })
  } else if (e.type === 'error') text = e.detail === 'exercise' ? t('history.detail.exerciseError') : t('history.detail.conversationError', { title: e.detail })
  else if (e.type === 'correction') text = t(`history.detail.path.${e.detail === 'communication' ? 'communication' : 'school'}`)
  else if (e.type === 'level_change') text = t(`progress.levels.${e.detail === 'proposal_down' ? 'proposal_down' : 'proposal_up'}`)
  return text ? <span className="text-muted text-sm">{text}</span> : null
}
