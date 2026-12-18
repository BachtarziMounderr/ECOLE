import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { createFileRoute, Link } from '@tanstack/react-router'
import { ArrowLeft, Award, FileText, ListChecks, RotateCcw } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { PageHeader, Section } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { Button, buttonVariants } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { BlockView } from '@/features/content/blocks'
import { AIPractice } from '@/features/learn/ai-practice'
import { PracticeCard } from '@/features/learn/practice-card'
import { api, ApiError, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'

export const Route = createFileRoute('/app/learn/lessons/$lessonId')({ component: LessonReader })

function LearnerDocument({ id, name, pages }: { id: string; name: string; pages: number }) {
  const { t } = useTranslation()
  const open = useMutation({
    mutationFn: () => unwrap(api.GET('/api/v1/learning/documents/{document_id}/download-url', { params: { path: { document_id: id } } })),
    onSuccess: ({ url }) => window.open(url, '_blank', 'noopener,noreferrer'),
    onError: (err) => toast.error(errorMessage(err, t)),
  })
  return (
    <div className="flex flex-wrap items-center gap-3">
      <FileText className="text-primary size-5" aria-hidden="true" />
      <span className="font-medium">{name}</span>
      <span className="text-muted text-sm">{t('content.documents.pages', { count: pages })}</span>
      <Button type="button" variant="secondary" size="sm" loading={open.isPending} onClick={() => open.mutate()}>
        {t('content.documents.open')}
      </Button>
    </div>
  )
}

function Reinforcement({ lessonId, language }: { lessonId: string; language: string }) {
  const { t } = useTranslation()
  const data = useQuery({
    queryKey: ['learn', 'reinforcement', lessonId],
    queryFn: () => unwrap(api.GET('/api/v1/learning/lessons/{lesson_id}/reinforcement', { params: { path: { lesson_id: lessonId } } })),
  })
  if (data.isPending) return <Skeleton className="h-32" />
  if (data.isError) return <Alert tone="error">{t('common.loadError')}</Alert>
  const r = data.data
  return (
    <div className="flex flex-col gap-4">
      {r.failed_notions.length ? (
        <div className="border-highlight bg-highlight/10 rounded-[var(--radius-md)] border-s-4 px-4 py-3">
          <p className="font-medium">{t('practice.failedNotions')}</p>
          <ul className="mt-1 flex flex-col gap-1 text-sm">
            {r.failed_notions.map((n) => (
              <li key={n.id}>
                <span className="font-medium" lang={language}>
                  {n.front}
                </span>{' '}
                — {n.back}
                {n.explanation ? <span className="text-muted"> ({n.explanation})</span> : null}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      {r.exercises.map((exercise, i) => (
        <PracticeCard key={exercise.id} exercise={exercise} index={i} language={language} source="lesson" context="reinforcement" />
      ))}
    </div>
  )
}

/** Parcours 1 lesson: objective, content, practice with immediate correction, the assessment that
 * validates the lesson (threshold from the platform settings), reinforcement and AI practice. */
function LessonReader() {
  const { t } = useTranslation()
  const { lessonId } = Route.useParams()
  const lesson = useQuery({
    queryKey: ['learn', 'lesson', lessonId],
    queryFn: () => unwrap(api.GET('/api/v1/learning/lessons/{lesson_id}', { params: { path: { lesson_id: lessonId } } })),
    retry: (count, err) => !(err instanceof ApiError && (err.status === 404 || err.status === 423)) && count < 1,
  })
  const queryClient = useQueryClient()
  const complete = useMutation({
    mutationFn: () => unwrap(api.POST('/api/v1/learning/lessons/{lesson_id}/complete', { params: { path: { lesson_id: lessonId } } })),
    onSuccess: () => {
      toast.success(t('practice.doneToast'))
      void queryClient.invalidateQueries({ queryKey: ['learn'] })
    },
    onError: (err) => toast.error(errorMessage(err, t)),
  })
  if (lesson.isPending) return <Skeleton className="h-64" />
  if (lesson.isError) {
    const locked = lesson.error instanceof ApiError && lesson.error.code === 'lesson_locked'
    const missing = lesson.error instanceof ApiError && lesson.error.status === 404
    return (
      <div className="flex flex-col gap-4">
        <Link to="/app/learn" className="text-primary inline-flex items-center gap-1 text-sm font-medium underline-offset-4 hover:underline">
          <ArrowLeft className="size-4" aria-hidden="true" /> {t('learn.title')}
        </Link>
        <Alert tone={locked ? 'info' : 'error'}>
          {locked ? errorMessage(lesson.error, t) : missing ? t('learn.lessonNotFound') : t('common.loadError')}
        </Alert>
      </div>
    )
  }
  const l = lesson.data
  const docs = new Map(l.documents.map((d) => [d.id, d]))
  const validated = l.progress.status === 'validated'
  const reinforce = l.progress.status === 'needs_reinforcement'
  return (
    <article className="flex flex-col gap-8">
      <div className="flex flex-col gap-3">
        <Link
          to="/app/learn/courses/$courseId"
          params={{ courseId: l.course_id }}
          className="text-primary inline-flex items-center gap-1 text-sm font-medium underline-offset-4 hover:underline"
        >
          <ArrowLeft className="size-4" aria-hidden="true" /> {l.course_title}
        </Link>
        <PageHeader
          title={l.title}
          description={l.estimated_minutes ? t('content.lesson.duration', { count: l.estimated_minutes }) : undefined}
        />
        <p className="border-highlight bg-highlight/10 max-w-prose rounded-[var(--radius-md)] border-s-4 px-4 py-3">
          <span className="font-medium">{t('learn.goal')}&nbsp;: </span>
          {l.objective}
        </p>
      </div>
      {l.blocks.length ? (
        <div className="flex flex-col gap-8" lang={l.language_code}>
          {l.blocks.map((block) => (
            <BlockView
              key={block.id}
              block={block}
              language={l.language_code}
              renderDocument={(id) => {
                const doc = docs.get(id)
                return doc ? <LearnerDocument id={doc.id} name={doc.original_filename} pages={doc.page_count} /> : null
              }}
            />
          ))}
        </div>
      ) : (
        <p className="text-muted">{t('learn.noContent')}</p>
      )}
      <Section title={t('learn.practiceTitle')} description={t('practice.lead')}>
        {l.exercises.length ? (
          <div className="flex flex-col gap-4">
            {l.exercises.map((exercise, i) => (
              <PracticeCard key={exercise.id} exercise={exercise} index={i} language={l.language_code} source="lesson" />
            ))}
          </div>
        ) : (
          <p className="text-muted">{t('practice.none')}</p>
        )}
      </Section>
      <Section title={t('practice.assessmentTitle')}>
        <div className="border-line bg-surface flex flex-wrap items-center gap-4 rounded-[var(--radius-lg)] border p-5">
          {validated ? (
            <Award className="text-success size-7" aria-hidden="true" />
          ) : (
            <ListChecks className="text-primary size-7" aria-hidden="true" />
          )}
          <div className="min-w-60 flex-1 text-sm">
            <p className="font-medium">
              {validated
                ? t('practice.validated')
                : reinforce
                  ? t('practice.needsReinforcement')
                  : l.assessment.mode === 'none'
                    ? t('practice.readToComplete')
                    : t('practice.assessmentLead', { count: l.assessment.exercise_count, threshold: l.assessment.pass_threshold })}
            </p>
            {l.progress.attempts ? (
              <p className="text-muted">
                {t('practice.scores', { best: l.progress.best_score ?? 0, last: l.progress.last_score ?? 0, count: l.progress.attempts })}
              </p>
            ) : null}
          </div>
          {l.assessment.mode === 'none' ? (
            validated ? null : (
              <Button type="button" loading={complete.isPending} onClick={() => complete.mutate()}>
                {t('practice.markDone')}
              </Button>
            )
          ) : (
            <Link
              to="/app/learn/assessment/$lessonId"
              params={{ lessonId }}
              className={buttonVariants({ variant: validated ? 'secondary' : 'primary' })}
            >
              {l.progress.attempts ? <RotateCcw aria-hidden="true" /> : null}
              {l.progress.attempts ? t('practice.retake') : t('practice.takeAssessment')}
            </Link>
          )}
        </div>
      </Section>
      {reinforce ? (
        <Section title={t('practice.reinforcementTitle')} description={t('practice.reinforcementLead')}>
          <Reinforcement lessonId={lessonId} language={l.language_code} />
        </Section>
      ) : null}
      <Section title={t('practice.aiTitle')}>
        <AIPractice lessonId={lessonId} language={l.language_code} focusFailed={reinforce} />
      </Section>
      {l.next_lesson_id && validated ? (
        <div>
          <Link
            to="/app/learn/lessons/$lessonId"
            params={{ lessonId: l.next_lesson_id }}
            className="text-primary font-medium underline-offset-4 hover:underline"
          >
            {t('learn.next')}
          </Link>
        </div>
      ) : null}
    </article>
  )
}
