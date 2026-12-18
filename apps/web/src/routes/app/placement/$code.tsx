import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { createFileRoute, Link, useNavigate } from '@tanstack/react-router'
import { ArrowLeft } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { components } from '@lingua/api-client'
import { PageHeader } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { LevelBadge } from '@/components/ui/badge'
import { Button, buttonVariants } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { initialDraft, toAnswer, type Draft } from '@/features/learn/answer'
import { ExercisePlayer } from '@/features/learn/exercise-player'
import { LANGUAGES_KEY } from '@/features/learn/languages'
import { api, ApiError, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'

type Placement = components['schemas']['PlacementOut']

export const Route = createFileRoute('/app/placement/$code')({ component: PlacementTest })

const backLink = 'text-primary inline-flex items-center gap-1 text-sm font-medium underline-offset-4 hover:underline'

/** §19, §20: the adaptive placement test, one block of questions per level, graded by the server.
 * The "complete beginner" option is on the test screen itself and skips the test (A1). */
function PlacementTest() {
  const { t } = useTranslation()
  const { code } = Route.useParams()
  const queryClient = useQueryClient()
  const languages = useQuery({ queryKey: LANGUAGES_KEY, queryFn: () => unwrap(api.GET('/api/v1/learning/languages')) })
  const language = languages.data?.languages.find((l) => l.language_code === code && !l.archived)
  const start = useQuery({
    queryKey: ['learning', 'placement', code],
    queryFn: () =>
      unwrap(api.POST('/api/v1/learning/languages/{code}/placement', { params: { path: { code } }, body: { mode: 'test' } })),
    enabled: language !== undefined,
    staleTime: Infinity,
    gcTime: 0,
    retry: (count, err) => !(err instanceof ApiError && err.status < 500) && count < 1,
    refetchOnWindowFocus: false,
  })
  const [state, setState] = useState<Placement | null>(null)
  const current = state ?? start.data ?? null
  const back = (
    <Link to="/app/languages" className={backLink}>
      <ArrowLeft className="size-4" aria-hidden="true" /> {t('languages.title')}
    </Link>
  )
  if (languages.isPending || (language && start.isPending)) return <Skeleton className="h-64" />
  if (languages.isError || !language) {
    return (
      <div className="flex flex-col gap-4">
        {back}
        <Alert tone="error">{languages.isError ? t('common.loadError') : t('placement.unknownLanguage')}</Alert>
      </div>
    )
  }
  if (start.isError || !current) {
    return (
      <div className="flex flex-col gap-4">
        {back}
        <Alert tone="error">{errorMessage(start.error, t)}</Alert>
      </div>
    )
  }
  const refresh = () => queryClient.invalidateQueries({ queryKey: ['learning'], predicate: (q) => q.queryKey[1] !== 'placement' })
  return (
    <div className="flex max-w-3xl flex-col gap-6">
      {back}
      <PageHeader title={t('placement.title', { language: language.name_fr })} description={t('placement.intro')} />
      {current.status === 'completed' && current.result ? (
        <Result placement={current} languageName={language.name_fr} onChange={refresh} />
      ) : current.status === 'in_progress' ? (
        <>
          {!language.level ? <Beginner code={code} sessionId={current.id} onDone={setState} /> : null}
          <Block
            key={`${current.id}-${current.block_number}`}
            placement={current}
            language={code}
            onNext={(next) => {
              setState(next)
              window.scrollTo({ top: 0 })
              if (next.status !== 'in_progress') void refresh()
            }}
          />
        </>
      ) : (
        <Alert tone="info">{t('placement.closed')}</Alert>
      )}
    </div>
  )
}

function Beginner({ code, sessionId, onDone }: { code: string; sessionId: string | null; onDone: (p: Placement) => void }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const beginner = useMutation({
    mutationFn: async () => {
      if (sessionId) {
        await unwrap(api.POST('/api/v1/learning/placement/{session_id}/abandon', { params: { path: { session_id: sessionId } } }))
      }
      return unwrap(api.POST('/api/v1/learning/languages/{code}/placement', { params: { path: { code } }, body: { mode: 'complete_beginner' } }))
    },
    onSuccess: async (data) => {
      onDone(data)
      await queryClient.invalidateQueries({ queryKey: ['learning'], predicate: (q) => q.queryKey[1] !== 'placement' })
    },
  })
  return (
    <div className="border-highlight/50 bg-highlight/10 flex flex-wrap items-center justify-between gap-4 rounded-[var(--radius-lg)] border p-5">
      <p className="max-w-prose">{t('placement.beginnerHelp')}</p>
      <Button variant="highlight" loading={beginner.isPending} onClick={() => beginner.mutate()}>
        {t('placement.beginner')}
      </Button>
      {beginner.isError ? <Alert tone="error">{errorMessage(beginner.error, t)}</Alert> : null}
    </div>
  )
}

function Block({ placement, language, onNext }: { placement: Placement; language: string; onNext: (p: Placement) => void }) {
  const { t } = useTranslation()
  const items = placement.items.map((item) => ({ ...item, id: item.key }))
  const [drafts, setDrafts] = useState<Record<string, Draft>>(() => Object.fromEntries(items.map((i) => [i.id, initialDraft(i)])))
  const answers = items.map((item) => ({ item, answer: toAnswer(item, drafts[item.id] ?? {}) }))
  const missing = answers.filter((a) => a.answer === null).length
  const submit = useMutation({
    mutationFn: () =>
      unwrap(
        api.POST('/api/v1/learning/placement/{session_id}/answers', {
          params: { path: { session_id: placement.id ?? '' } },
          // An unanswered question counts as wrong (sent without an answer).
          body: { answers: answers.map(({ item, answer }) => ({ key: item.key, answer })) },
        }),
      ),
    onSuccess: onNext,
  })
  return (
    <form
      className="flex flex-col gap-5"
      onSubmit={(e) => {
        e.preventDefault()
        submit.mutate()
      }}
    >
      <div className="flex flex-col gap-2">
        <p className="font-medium" aria-live="polite">
          {t('placement.step', { n: placement.block_number, max: placement.max_blocks })}
        </p>
        <div className="bg-sunken h-2 overflow-hidden rounded-full" aria-hidden="true">
          <div className="bg-primary h-full" style={{ inlineSize: `${(placement.block_number / placement.max_blocks) * 100}%` }} />
        </div>
        <p className="text-muted text-sm">{t('placement.stepHelp')}</p>
      </div>
      <ol className="flex flex-col gap-5">
        {items.map((item, i) => (
          <li key={item.id} className="border-line bg-surface flex flex-col gap-3 rounded-[var(--radius-lg)] border p-5">
            <h2 className="text-muted text-sm font-medium">
              {t('practice.questionN', { n: i + 1, total: items.length })} · {t(`placement.skill.${item.skill}`)}
            </h2>
            <ExercisePlayer
              exercise={item}
              language={language}
              draft={drafts[item.id] ?? {}}
              disabled={submit.isPending}
              onChange={(d) => setDrafts((all) => ({ ...all, [item.id]: d }))}
            />
          </li>
        ))}
      </ol>
      {submit.isError ? <Alert tone="error">{errorMessage(submit.error, t)}</Alert> : null}
      <div className="flex flex-wrap items-center gap-4">
        <Button type="submit" size="lg" loading={submit.isPending}>
          {t('placement.next')}
        </Button>
        <p className="text-muted text-sm" aria-live="polite">
          {missing ? t('placement.unanswered', { count: missing }) : t('practice.allAnswered')}
        </p>
      </div>
    </form>
  )
}

function Result({ placement, languageName, onChange }: { placement: Placement; languageName: string; onChange: () => void }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const result = placement.result
  const accept = useMutation({
    mutationFn: () =>
      unwrap(api.POST('/api/v1/learning/placement/{session_id}/accept', { params: { path: { session_id: placement.id ?? '' } } })),
    onSuccess: onChange,
  })
  if (!result) return null
  const applied = result.applied || accept.isSuccess
  return (
    <section
      aria-labelledby="placement-result"
      className="border-line bg-surface flex flex-col items-start gap-4 rounded-[var(--radius-lg)] border p-6"
    >
      <h2 id="placement-result" className="font-display text-2xl font-semibold">
        {t('placement.resultTitle', { language: languageName })}
      </h2>
      <p className="flex items-center gap-3 text-lg">
        {t('placement.resultLevel')} <LevelBadge level={result.level} className="h-8 px-3 text-base" />
      </p>
      {applied ? (
        <p>{placement.id ? t('placement.applied', { level: result.level }) : t('placement.beginnerApplied')}</p>
      ) : (
        <>
          <p>{t('placement.keepOrAccept', { level: result.level, current: result.current_level ?? '' })}</p>
          <div className="flex flex-wrap gap-3">
            <Button loading={accept.isPending} onClick={() => accept.mutate()}>
              {t('placement.accept', { level: result.level })}
            </Button>
            <Button variant="secondary" onClick={() => void navigate({ to: '/app/languages' })}>
              {t('placement.keep', { level: result.current_level ?? '' })}
            </Button>
          </div>
          {accept.isError ? <Alert tone="error">{errorMessage(accept.error, t)}</Alert> : null}
        </>
      )}
      {applied ? (
        <div className="flex flex-wrap gap-3">
          <Link to="/app" className={buttonVariants({ variant: 'primary' })}>
            {t('placement.toDashboard')}
          </Link>
          <Link to="/app/languages" className={buttonVariants({ variant: 'secondary' })}>
            {t('languages.title')}
          </Link>
        </div>
      ) : null}
    </section>
  )
}
