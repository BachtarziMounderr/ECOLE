import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { createFileRoute, Link } from '@tanstack/react-router'
import { ArrowLeft, Check, X } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { PageHeader } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { Button, buttonVariants } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { initialDraft, toAnswer, type Draft, type LearnerExercise, type SubmitResult } from '@/features/learn/answer'
import { AIFeedback, ExercisePlayer } from '@/features/learn/exercise-player'
import { LevelProposals, PROPOSALS_KEY } from '@/features/progress/level'
import { api, ApiError, unwrap } from '@/lib/api'
import { cn } from '@/lib/cn'
import { errorMessage } from '@/lib/errors'

export const Route = createFileRoute('/app/learn/assessment/$lessonId')({ component: Assessment })

const backLink = 'text-primary inline-flex items-center gap-1 text-sm font-medium underline-offset-4 hover:underline'

/** The lesson's assessment: every question answered, then graded together by the server. The
 * score decides whether the lesson is validated (threshold shown up front). */
function Assessment() {
  const { t } = useTranslation()
  const { lessonId } = Route.useParams()
  const lesson = useQuery({
    queryKey: ['learn', 'lesson', lessonId],
    queryFn: () => unwrap(api.GET('/api/v1/learning/lessons/{lesson_id}', { params: { path: { lesson_id: lessonId } } })),
  })
  const attempt = useQuery({
    queryKey: ['learn', 'assessment', lessonId],
    queryFn: () => unwrap(api.POST('/api/v1/learning/lessons/{lesson_id}/assessment', { params: { path: { lesson_id: lessonId } } })),
    staleTime: Infinity,
    gcTime: 0,
    retry: (count, err) => !(err instanceof ApiError && err.status < 500) && count < 1,
    refetchOnWindowFocus: false,
  })
  const [result, setResult] = useState<SubmitResult | null>(null)
  const queryClient = useQueryClient()
  const back = (
    <Link to="/app/learn/lessons/$lessonId" params={{ lessonId }} className={backLink}>
      <ArrowLeft className="size-4" aria-hidden="true" /> {lesson.data?.title ?? t('practice.backToLesson')}
    </Link>
  )
  if (attempt.isPending || lesson.isPending) return <Skeleton className="h-64" />
  if (attempt.isError || lesson.isError) {
    return (
      <div className="flex flex-col gap-4">
        {back}
        <Alert tone="error">{errorMessage(attempt.error ?? lesson.error, t)}</Alert>
      </div>
    )
  }
  return (
    <div className="flex flex-col gap-6">
      {back}
      <PageHeader
        title={t('practice.assessmentOf', { title: lesson.data.title })}
        description={t('practice.assessmentIntro', { count: attempt.data.exercises.length, threshold: attempt.data.pass_threshold })}
      />
      {result ? <LevelProposals lang={lesson.data.language_code} /> : null}
      {result ? (
        <Results
          result={result}
          exercises={attempt.data.exercises}
          lessonId={lessonId}
          language={lesson.data.language_code}
          onRetake={() => {
            setResult(null)
            void queryClient.resetQueries({ queryKey: ['learn', 'assessment', lessonId] })
          }}
        />
      ) : (
        <Questions
          key={attempt.data.attempt_id}
          attemptId={attempt.data.attempt_id} exercises={attempt.data.exercises} language={lesson.data.language_code} onDone={setResult} />
      )}
    </div>
  )
}

function Questions({
  attemptId,
  exercises,
  language,
  onDone,
}: {
  attemptId: string
  exercises: LearnerExercise[]
  language: string
  onDone: (r: SubmitResult) => void
}) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [drafts, setDrafts] = useState<Record<string, Draft>>(() => Object.fromEntries(exercises.map((e) => [e.id, initialDraft(e)])))
  const [started] = useState(() => Date.now())
  const [eventId] = useState(() => crypto.randomUUID())
  const answers = exercises.map((e) => ({ exercise: e, answer: toAnswer(e, drafts[e.id] ?? {}) }))
  const missing = answers.filter((a) => a.answer === null).length
  const submit = useMutation({
    mutationFn: () =>
      unwrap(
        api.POST('/api/v1/learning/assessment-attempts/{attempt_id}/submit', {
          params: { path: { attempt_id: attemptId } },
          body: {
            client_event_id: eventId,
            answers: answers.map(({ exercise, answer }) => ({
              exercise_id: exercise.id,
              answer,
              response_time_ms: Math.min(Date.now() - started, 3_600_000),
            })),
          },
        }),
      ),
    onSuccess: (r) => {
      onDone(r)
      window.scrollTo({ top: 0 })
      void queryClient.invalidateQueries({ queryKey: ['learn'], predicate: (q) => q.queryKey[1] !== 'assessment' })
      void queryClient.invalidateQueries({ queryKey: PROPOSALS_KEY })
    },
  })
  return (
    <form
      className="flex flex-col gap-5"
      onSubmit={(e) => {
        e.preventDefault()
        submit.mutate()
      }}
    >
      <ol className="flex flex-col gap-5">
        {exercises.map((exercise, i) => (
          <li key={exercise.id} className="border-line bg-surface flex flex-col gap-3 rounded-[var(--radius-lg)] border p-5">
            <h2 className="text-muted text-sm font-medium">{t('practice.questionN', { n: i + 1, total: exercises.length })}</h2>
            <ExercisePlayer
              exercise={exercise}
              language={language}
              draft={drafts[exercise.id] ?? {}}
              disabled={submit.isPending}
              onChange={(d) => setDrafts((all) => ({ ...all, [exercise.id]: d }))}
            />
          </li>
        ))}
      </ol>
      {submit.isError ? <Alert tone="error">{errorMessage(submit.error, t)}</Alert> : null}
      <div className="flex flex-wrap items-center gap-4">
        <Button type="submit" size="lg" loading={submit.isPending}>
          {t('practice.submitAssessment')}
        </Button>
        <p className="text-muted text-sm" aria-live="polite">
          {missing ? t('practice.unanswered', { count: missing }) : t('practice.allAnswered')}
        </p>
      </div>
    </form>
  )
}

function Results({
  result,
  exercises,
  lessonId,
  language,
  onRetake,
}: {
  result: SubmitResult
  exercises: LearnerExercise[]
  lessonId: string
  language: string
  onRetake: () => void
}) {
  const { t } = useTranslation()
  const position = new Map(exercises.map((e, i) => [e.id, i]))
  const results = [...result.results].sort((a, b) => (position.get(a.exercise_id) ?? 0) - (position.get(b.exercise_id) ?? 0))
  return (
    <section aria-labelledby="result-title" className="flex flex-col gap-5">
      <div
        className={cn(
          'flex flex-wrap items-center gap-6 rounded-[var(--radius-lg)] border p-6',
          result.passed ? 'border-success/40 bg-success/8' : 'border-highlight/50 bg-highlight/10',
        )}
        role="status"
      >
        <p className="font-display text-5xl font-semibold tabular-nums">{Math.round(result.score)}&nbsp;%</p>
        <div className="flex-1">
          <h2 id="result-title" className="text-xl font-semibold">
            {result.passed ? t('practice.passed') : t('practice.failed')}
          </h2>
          <p className="text-muted text-sm">
            {t('practice.thresholdWas', { threshold: result.pass_threshold })}
            {result.best_score !== null && result.best_score !== undefined ? ` ${t('practice.bestScore', { best: Math.round(result.best_score) })}` : ''}
          </p>
        </div>
      </div>
      {result.failed_notions.length ? (
        <div className="border-highlight bg-highlight/10 rounded-[var(--radius-md)] border-s-4 px-4 py-3">
          <p className="font-medium">{t('practice.failedNotions')}</p>
          <ul className="mt-1 text-sm">
            {result.failed_notions.map((n) => (
              <li key={n.id}>
                <span lang={language} className="font-medium">
                  {n.front}
                </span>{' '}
                — {n.back}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      <ol className="flex flex-col gap-2">
        {results.map((r, i) => (
          <li key={r.exercise_id} className="border-line flex flex-col gap-2 rounded-[var(--radius-md)] border px-4 py-3">
            <p className="flex items-center gap-2">
              {r.is_correct ? <Check className="text-success size-5" aria-hidden="true" /> : <X className="text-danger size-5" aria-hidden="true" />}
              {t('practice.questionN', { n: i + 1, total: results.length })}&nbsp;: {r.is_correct ? t('practice.right') : t('practice.wrong')}
            </p>
            {r.feedback ? <AIFeedback feedback={r.feedback} /> : null}
          </li>
        ))}
      </ol>
      <p className="text-muted text-sm">{t('practice.noAnswersShown')}</p>
      <div className="flex flex-wrap gap-3">
        {result.next_lesson_id ? (
          <Link to="/app/learn/lessons/$lessonId" params={{ lessonId: result.next_lesson_id }} className={buttonVariants({ variant: 'primary' })}>
            {t('practice.nextLesson')}
          </Link>
        ) : null}
        <Link
          to="/app/learn/lessons/$lessonId"
          params={{ lessonId }}
          className={buttonVariants({ variant: result.next_lesson_id ? 'secondary' : 'primary' })}
        >
          {result.passed ? t('practice.backToLesson') : t('practice.goReinforce')}
        </Link>
        {!result.passed ? (
          <Button type="button" variant="secondary" onClick={onRetake}>
            {t('practice.retake')}
          </Button>
        ) : null}
      </div>
    </section>
  )
}
