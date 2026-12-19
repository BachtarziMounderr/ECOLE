import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { createFileRoute, Link } from '@tanstack/react-router'
import { ArrowLeft, Pause, Play } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import type { components } from '@lingua/api-client'
import { PageHeader } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Dialog } from '@/components/ui/dialog'
import { TextField } from '@/components/ui/field'
import { SelectField } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { LanguageTabs } from '@/features/memory/language-tabs'
import { MEMORY_KEY, useMemoryLanguages, validateLangSearch, type Card } from '@/features/memory/memory'
import { api, unwrap } from '@/lib/api'
import { cn } from '@/lib/cn'
import { errorMessage } from '@/lib/errors'

type Status = components['schemas']['NotionStatus']
type Kind = components['schemas']['NotionKind']

const STATUSES: Status[] = ['new', 'learning', 'review', 'fragile', 'mastered', 'suspended']
const KINDS: Kind[] = ['vocabulary', 'expression', 'grammar_rule', 'concept', 'sentence_structure', 'natural_phrasing', 'error_pattern']

const STATUS_STYLE: Record<Status, string> = {
  new: 'border-highlight/60 bg-highlight/15',
  learning: 'border-info/50 bg-info/10',
  review: 'border-info/50 bg-info/10',
  mastered: 'border-success/50 bg-success/10',
  fragile: 'border-danger/50 bg-danger/10',
  suspended: 'border-line-strong bg-sunken',
}

export const Route = createFileRoute('/app/review/notions')({ component: Notions, validateSearch: validateLangSearch })

/** Every notion the learner met (§18), with where it comes from (DEC-024) and its state. A notion
 * can be paused ("je connais déjà", REQ-SRS-017). */
function Notions() {
  const { t } = useTranslation()
  const { lang } = Route.useSearch()
  const { active, current } = useMemoryLanguages(lang)
  const code = current?.language_code
  const [status, setStatus] = useState<Status | ''>('')
  const [kind, setKind] = useState<Kind | ''>('')
  const [q, setQ] = useState('')
  const [open, setOpen] = useState<Card | null>(null)
  const query = useInfiniteQuery({
    queryKey: [...MEMORY_KEY, code, 'notions', { status, kind, q }],
    enabled: Boolean(code),
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) =>
      unwrap(
        api.GET('/api/v1/memory/{lang}/notions', {
          params: {
            path: { lang: code ?? '' },
            query: { limit: 30, cursor: pageParam, status: status || undefined, kind: kind || undefined, q: q.trim() || undefined },
          },
        }),
      ),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  })
  const items = query.data?.pages.flatMap((p) => p.items) ?? []
  return (
    <div className="flex max-w-5xl flex-col gap-6">
      <Link to="/app/review" search={code ? { lang: code } : {}} className="text-primary inline-flex items-center gap-1 text-sm font-medium underline-offset-4 hover:underline">
        <ArrowLeft className="size-4" /> {t('memory.title')}
      </Link>
      <PageHeader title={t('memory.notions.title')} description={t('memory.notions.description')} />
      {code ? <LanguageTabs languages={active} current={code} to="/app/review/notions" /> : null}
      <form className="grid gap-3 sm:grid-cols-3" role="search" onSubmit={(e) => e.preventDefault()}>
        <TextField label={t('memory.notions.search')} value={q} onChange={(e) => setQ(e.target.value)} maxLength={100} type="search" />
        <SelectField label={t('memory.notions.status')} value={status} onChange={(e) => setStatus(e.target.value as Status | '')}>
          <option value="">{t('memory.notions.all')}</option>
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {t(`memory.status.${s}`)}
            </option>
          ))}
        </SelectField>
        <SelectField label={t('memory.notions.kind')} value={kind} onChange={(e) => setKind(e.target.value as Kind | '')}>
          <option value="">{t('memory.notions.all')}</option>
          {KINDS.map((k) => (
            <option key={k} value={k}>
              {t(`memory.kind.${k}`)}
            </option>
          ))}
        </SelectField>
      </form>
      {query.isPending ? <Skeleton className="h-64" /> : null}
      {query.isError ? <Alert tone="error">{t('common.loadError')}</Alert> : null}
      {query.data && !items.length ? (
        <p className="border-line-strong text-muted rounded-[var(--radius-lg)] border border-dashed p-6">{t('memory.notions.none')}</p>
      ) : null}
      {items.length ? (
        <ul className="border-line bg-surface divide-line divide-y rounded-[var(--radius-lg)] border">
          {items.map((card) => (
            <li key={card.learner_notion_id} className="flex flex-wrap items-center gap-x-4 gap-y-2 p-4">
              <div className="flex min-w-0 flex-1 flex-col gap-1">
                <button type="button" onClick={() => setOpen(card)} className="text-start font-semibold underline-offset-4 hover:underline">
                  <span lang={code}>{card.front}</span>
                </button>
                <span className="text-muted truncate text-sm">{card.back}</span>
                <span className="text-muted text-xs">
                  {t(`memory.kind.${card.kind}`)} · {card.sources.map((s) => s.label ?? t(`memory.source.${s.source_type}`)).filter((v, i, a) => a.indexOf(v) === i).join(', ')}
                </span>
              </div>
              <Badge className={STATUS_STYLE[card.status]}>{t(`memory.status.${card.status}`)}</Badge>
            </li>
          ))}
        </ul>
      ) : null}
      {query.hasNextPage ? (
        <Button variant="secondary" className="self-start" onClick={() => void query.fetchNextPage()} loading={query.isFetchingNextPage}>
          {t('common.loadMore')}
        </Button>
      ) : null}
      {open && code ? <NotionDialog card={open} language={code} onClose={() => setOpen(null)} /> : null}
    </div>
  )
}

function NotionDialog({ card, language, onClose }: { card: Card; language: string; onClose: () => void }) {
  const { t, i18n } = useTranslation()
  const queryClient = useQueryClient()
  const detail = useQuery({
    queryKey: [...MEMORY_KEY, 'notion', card.learner_notion_id],
    queryFn: () => unwrap(api.GET('/api/v1/memory/notions/{notion_id}', { params: { path: { notion_id: card.learner_notion_id } } })),
  })
  const toggle = useMutation({
    mutationFn: (status: 'suspended' | 'active') =>
      unwrap(api.PATCH('/api/v1/memory/notions/{notion_id}', { params: { path: { notion_id: card.learner_notion_id } }, body: { status } })),
    onSuccess: async (state) => {
      toast.success(state.status === 'suspended' ? t('memory.notions.paused') : t('memory.notions.resumed'))
      await queryClient.invalidateQueries({ queryKey: MEMORY_KEY })
    },
  })
  const d = detail.data
  const suspended = (d?.state.status ?? card.status) === 'suspended'
  const date = (v: string) => new Date(v).toLocaleDateString(i18n.language, { day: 'numeric', month: 'short', year: 'numeric' })
  return (
    <Dialog
      open
      onOpenChange={(o) => (o ? null : onClose())}
      title={card.front}
      description={card.back}
      footer={
        <Button variant={suspended ? 'primary' : 'secondary'} loading={toggle.isPending} onClick={() => toggle.mutate(suspended ? 'active' : 'suspended')}>
          {suspended ? <Play /> : <Pause />} {suspended ? t('memory.notions.resume') : t('memory.notions.pause')}
        </Button>
      }
    >
      {detail.isPending ? <Skeleton className="h-40" /> : null}
      {d ? (
        <div className="flex flex-col gap-4">
          {d.card.explanation ? <p>{d.card.explanation}</p> : null}
          {d.card.examples.length ? (
            <ul className="flex flex-col gap-1">
              {d.card.examples.map((example) => (
                <li key={example} lang={language} className="border-primary/40 border-s-2 ps-3 italic">
                  {example}
                </li>
              ))}
            </ul>
          ) : null}
          <dl className="grid grid-cols-2 gap-3 text-sm">
            <div>
              <dt className="text-muted">{t('memory.notions.state')}</dt>
              <dd className="font-medium">{t(`memory.status.${d.state.status}`)}</dd>
            </div>
            <div>
              <dt className="text-muted">{t('memory.notions.next')}</dt>
              <dd className="font-medium">{d.state.due_at && !suspended ? date(d.state.due_at) : '—'}</dd>
            </div>
            <div>
              <dt className="text-muted">{t('memory.notions.firstSeen')}</dt>
              <dd className="font-medium">{date(d.first_seen_at)}</dd>
            </div>
            <div>
              <dt className="text-muted">{t('memory.notions.errors')}</dt>
              <dd className="font-medium tabular-nums">{d.error_count}</dd>
            </div>
          </dl>
          <div className="flex flex-col gap-1 text-sm">
            <p className="text-muted">{t('memory.notions.sources')}</p>
            <ul className="flex flex-wrap gap-2">
              {d.card.sources.map((s, i) => (
                <li key={i}>
                  <Badge>
                    {t(`memory.source.${s.source_type}`)}
                    {s.label ? ` — ${s.label}` : ''}
                  </Badge>
                </li>
              ))}
            </ul>
          </div>
          {d.curve.length > 1 ? <Sawtooth points={d.curve} /> : null}
          {d.history.length ? (
            <div className="flex flex-col gap-1 text-sm">
              <p className="text-muted">{t('memory.notions.history')}</p>
              <ol className="flex max-h-40 flex-col gap-1 overflow-y-auto">
                {d.history.map((h, i) => (
                  <li key={i} className="flex justify-between gap-3">
                    <span>
                      {date(h.reviewed_at)} · {t(`memory.eventSource.${h.source}`)}
                    </span>
                    <span className={cn('font-medium', h.outcome === 'failure' ? 'text-danger' : h.outcome === 'success' ? 'text-success' : 'text-warning')}>
                      {t(`memory.outcome.${h.outcome}`)}
                    </span>
                  </li>
                ))}
              </ol>
            </div>
          ) : null}
          {toggle.isError ? <Alert tone="error">{errorMessage(toggle.error, t)}</Alert> : null}
        </div>
      ) : null}
    </Dialog>
  )
}

/** Per-notion sawtooth (SRS_ALGORITHM §9): retention falls between reviews and jumps back up at
 * each one. Single series, no legend; the figures are in the label. */
function Sawtooth({ points }: { points: { date: string; retention: number }[] }) {
  const { t } = useTranslation()
  const W = 400
  const H = 90
  const x = (i: number) => 4 + (i / (points.length - 1)) * (W - 8)
  const y = (v: number) => 6 + (1 - v) * (H - 12)
  const d = points.map((p, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(p.retention).toFixed(1)}`).join(' ')
  const last = points[points.length - 1]
  if (!last) return null
  return (
    <figure className="flex flex-col gap-1">
      <figcaption className="text-muted text-sm">{t('memory.notions.curve')}</figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-label={t('memory.notions.curveAria', { value: Math.round(last.retention * 100) })}>
        <line x1="4" x2={W - 4} y1={y(0.9)} y2={y(0.9)} className="stroke-line" strokeDasharray="3 3" />
        <path d={d} fill="none" className="stroke-chart-1" strokeWidth="2" strokeLinejoin="round" />
      </svg>
    </figure>
  )
}
