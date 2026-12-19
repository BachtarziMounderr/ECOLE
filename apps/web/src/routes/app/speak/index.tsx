import { useMutation, useQueryClient } from '@tanstack/react-query'
import { createFileRoute, Link, useNavigate } from '@tanstack/react-router'
import { ArrowRight, Compass, MessagesSquare, Sparkles } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { PageHeader, Section, Table } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { LevelBadge } from '@/components/ui/badge'
import { Button, buttonVariants } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { LanguageTabs } from '@/features/memory/language-tabs'
import { useMemoryLanguages, validateLangSearch } from '@/features/memory/memory'
import { LevelProposals, ReinforcementNotice } from '@/features/progress/level'
import { CATEGORIES, SPEAK_KEY, useOverview, type Overview, type Situation } from '@/features/speak/speak'
import { api, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'

export const Route = createFileRoute('/app/speak/')({ component: Speak, validateSearch: validateLangSearch })

/** "Parler" — Parcours 2 (§6, §14, §15): situations of the learner's level, the activity
 * recommended from what they learnt at school (bridge DEC-028), and their conversations. */
function Speak() {
  const { t } = useTranslation()
  const { lang } = Route.useSearch()
  const { languages, active, current } = useMemoryLanguages(lang)
  const code = current?.language_code
  const overview = useOverview(code)
  const o = overview.data
  return (
    <div className="flex max-w-5xl flex-col gap-8">
      <PageHeader title={t('speak.title')} description={t('speak.description')} />
      {languages.isPending ? <Skeleton className="h-40" /> : null}
      {languages.isError || overview.isError ? <Alert tone="error">{t('common.loadError')}</Alert> : null}
      {languages.data && !current ? <Alert tone="info">{t('memory.noLanguage')}</Alert> : null}
      {current && code ? <LanguageTabs languages={active} current={code} to="/app/speak" /> : null}
      {code && !o && overview.isPending ? <Skeleton className="h-48" /> : null}
      {code && o ? <Body overview={o} lang={code} /> : null}
    </div>
  )
}

function Body({ overview: o, lang }: { overview: Overview; lang: string }) {
  const { t } = useTranslation()
  if (!o.path_enabled) {
    return (
      <Alert tone="info" title={t('speak.disabled.title')}>
        {t('speak.disabled.body')}{' '}
        <Link to="/app/languages" className="font-medium underline">
          {t('speak.disabled.link')}
        </Link>
      </Alert>
    )
  }
  if (!o.level) {
    return (
      <Alert tone="info" title={t('speak.noLevel.title')}>
        {t('speak.noLevel.body')}{' '}
        <Link to="/app/languages" className="font-medium underline">
          {t('speak.noLevel.link')}
        </Link>
      </Alert>
    )
  }
  const blocked = !o.ai_available || o.quota.used >= o.quota.limit
  return (
    <>
      <LevelProposals lang={lang} />
      {o.reinforcement_until && o.level !== o.personal_level ? <ReinforcementNotice lang={lang} level={o.level} until={o.reinforcement_until} /> : null}
      {!o.ai_available ? (
        <Alert tone="info" title={t('speak.unavailable.title')}>
          {t(`speak.unavailable.${o.ai_unavailable_reason === 'ai_budget_exhausted' ? 'budget' : 'disabled'}`)}
        </Alert>
      ) : null}
      {o.ai_available && o.quota.used >= o.quota.limit ? (
        <Alert tone="info" title={t('speak.quota.title')}>
          {o.quota.resets_at
            ? t('speak.quota.resets', { time: new Date(o.quota.resets_at).toLocaleString(undefined, { weekday: 'long', hour: '2-digit', minute: '2-digit' }) })
            : t('speak.quota.tomorrow')}
        </Alert>
      ) : null}
      {o.active_conversation_id ? (
        <Link
          to="/app/speak/$conversationId"
          params={{ conversationId: o.active_conversation_id }}
          className={`${buttonVariants({ variant: 'secondary' })} self-start`}
        >
          <MessagesSquare /> {t('speak.resume')}
        </Link>
      ) : null}
      {o.recommendation ? <Recommended overview={o} lang={lang} disabled={blocked} /> : null}
      <p className="text-muted text-sm">
        {t('speak.quota.left', { count: Math.max(0, o.quota.limit - o.quota.used), limit: o.quota.limit })}
      </p>
      <Section title={t('speak.situations')} description={t('speak.situationsHelp', { level: o.level })}>
        <div className="flex flex-col gap-8">
          {CATEGORIES.map((category) => {
            const items = o.situations.filter((s) => s.category === category)
            if (!items.length) return null
            return (
              <div key={category} className="flex flex-col gap-3">
                <h3 className="font-display text-base font-semibold">{t(`speak.category.${category}`)}</h3>
                <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                  {items.map((s) => (
                    <li key={s.id}>
                      <SituationCard situation={s} lang={lang} disabled={blocked} />
                    </li>
                  ))}
                </ul>
              </div>
            )
          })}
          {!o.situations.length ? <p className="text-muted">{t('speak.noSituation')}</p> : null}
        </div>
      </Section>
      <History overview={o} />
    </>
  )
}

function useStart(lang: string) {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (situationId: string) =>
      unwrap(api.POST('/api/v1/communication/{lang}/conversations', { params: { path: { lang } }, body: { situation_id: situationId } })),
    onSuccess: async (conversation) => {
      await queryClient.invalidateQueries({ queryKey: SPEAK_KEY })
      await navigate({ to: '/app/speak/$conversationId', params: { conversationId: conversation.id } })
    },
  })
}

function Recommended({ overview: o, lang, disabled }: { overview: Overview; lang: string; disabled: boolean }) {
  const { t } = useTranslation()
  const start = useStart(lang)
  const rec = o.recommendation
  if (!rec) return null
  return (
    <section aria-labelledby="rec-title" className="bg-sidebar text-sidebar-fg rounded-[var(--radius-lg)] p-6 sm:p-8">
      <div className="flex flex-wrap items-end justify-between gap-6">
        <div className="flex max-w-2xl flex-col gap-2">
          <p className="text-sidebar-muted flex items-center gap-2 text-sm font-medium">
            <Sparkles aria-hidden="true" className="size-4" /> {t('speak.recommended')}
          </p>
          <h2 id="rec-title" className="font-display text-3xl leading-tight font-semibold">
            {rec.situation.title_fr}
          </h2>
          <p className="text-sidebar-muted">{rec.situation.objective_fr}</p>
          <p className="text-sm">{t(`speak.reason.${rec.reason}`)}</p>
          {rec.targets.length ? (
            <ul aria-label={t('speak.targets')} className="mt-1 flex flex-wrap gap-2">
              {rec.targets.map((target) => (
                <li key={target.learner_notion_id} className="rounded-full bg-white/10 px-3 py-1 text-sm">
                  {target.front}
                </li>
              ))}
            </ul>
          ) : null}
        </div>
        <Button variant="highlight" size="lg" disabled={disabled} loading={start.isPending} onClick={() => start.mutate(rec.situation.id)}>
          <MessagesSquare /> {t('speak.start')}
        </Button>
      </div>
      {start.isError ? (
        <Alert tone="error" className="mt-4">
          {errorMessage(start.error, t)}
        </Alert>
      ) : null}
    </section>
  )
}

function SituationCard({ situation: s, lang, disabled }: { situation: Situation; lang: string; disabled: boolean }) {
  const { t } = useTranslation()
  const start = useStart(lang)
  return (
    <article className="border-line bg-surface flex h-full flex-col gap-3 rounded-[var(--radius-lg)] border p-4">
      <div className="flex items-start justify-between gap-2">
        <h4 className="font-medium">{s.title_fr}</h4>
        <span className="text-muted shrink-0 text-xs">
          <LevelBadge level={s.min_level} /> – <LevelBadge level={s.max_level} />
        </span>
      </div>
      <p className="text-muted flex-1 text-sm">{s.objective_fr}</p>
      <Button
        variant="secondary"
        size="sm"
        className="self-start"
        disabled={disabled}
        loading={start.isPending}
        onClick={() => start.mutate(s.id)}
        aria-label={t('speak.startNamed', { title: s.title_fr })}
      >
        <Compass /> {t('speak.start')}
      </Button>
      {start.isError ? <p className="text-danger text-sm" role="alert">{errorMessage(start.error, t)}</p> : null}
    </article>
  )
}

function History({ overview: o }: { overview: Overview }) {
  const { t, i18n } = useTranslation()
  return (
    <Section title={t('speak.history.title')} description={t('speak.history.description')}>
      {o.recent.length ? (
        <Table label={t('speak.history.title')}>
          <thead>
            <tr>
              <th scope="col">{t('speak.history.situation')}</th>
              <th scope="col">{t('speak.history.date')}</th>
              <th scope="col">{t('speak.history.messages')}</th>
              <th scope="col">{t('speak.history.score')}</th>
              <th scope="col">
                <span className="sr-only">{t('speak.history.open')}</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {o.recent.map((c) => (
              <tr key={c.id}>
                <td>{c.situation_title ?? t('speak.freeConversation')}</td>
                <td>{new Date(c.started_at).toLocaleDateString(i18n.language, { day: 'numeric', month: 'short' })}</td>
                <td>{c.user_turns}</td>
                <td>{c.status === 'active' ? t('speak.history.inProgress') : c.score === null ? '—' : `${Math.round(c.score)} %`}</td>
                <td>
                  <Link
                    to="/app/speak/$conversationId"
                    params={{ conversationId: c.id }}
                    className="text-primary inline-flex items-center gap-1 font-medium"
                  >
                    {c.status === 'active' ? t('speak.history.continue') : t('speak.history.see')} <ArrowRight aria-hidden="true" className="size-4" />
                  </Link>
                </td>
              </tr>
            ))}
          </tbody>
        </Table>
      ) : (
        <p className="text-muted">{t('speak.history.empty')}</p>
      )}
    </Section>
  )
}
