import { useQuery } from '@tanstack/react-query'
import { createFileRoute, Link } from '@tanstack/react-router'
import { ArrowLeft, Check, Lock } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { PageHeader } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { Badge, LevelBadge } from '@/components/ui/badge'
import { Skeleton } from '@/components/ui/skeleton'
import { languageName } from '@/features/school/shared'
import { api, ApiError, unwrap } from '@/lib/api'

export const Route = createFileRoute('/app/learn/courses/$courseId')({ component: CoursePath })

/** The course as a path: lessons in order, each open or waiting for the previous one. */
function CoursePath() {
  const { t } = useTranslation()
  const { courseId } = Route.useParams()
  const course = useQuery({
    queryKey: ['learn', 'course', courseId],
    queryFn: () => unwrap(api.GET('/api/v1/learning/courses/{course_id}', { params: { path: { course_id: courseId } } })),
    retry: (count, err) => !(err instanceof ApiError && err.status === 404) && count < 1,
  })
  const back = (
    <Link to="/app/learn" className="text-primary inline-flex items-center gap-1 text-sm font-medium underline-offset-4 hover:underline">
      <ArrowLeft className="size-4" aria-hidden="true" /> {t('learn.title')}
    </Link>
  )
  if (course.isPending) return <Skeleton className="h-64" />
  if (course.isError) {
    return (
      <div className="flex flex-col gap-4">
        {back}
        <Alert tone="error">{course.error instanceof ApiError && course.error.status === 404 ? t('learn.courseNotFound') : t('common.loadError')}</Alert>
      </div>
    )
  }
  const c = course.data
  return (
    <div className="flex flex-col gap-8">
      <div className="flex flex-col gap-3">
        {back}
        <PageHeader
          title={c.title}
          description={
            <span className="flex flex-wrap items-center gap-2">
              <LevelBadge level={c.cefr_level} />
              <span>{languageName(c.language_code)}</span>
              <span>{t('learn.at', { school: c.school_name })}</span>
            </span>
          }
        />
        {c.description ? <p className="text-muted max-w-prose">{c.description}</p> : null}
        {c.lessons.length ? <CourseProgress done={c.validated_count ?? 0} total={c.lessons.length} pct={c.progress_pct ?? 0} /> : null}
      </div>
      {c.lessons.length === 0 ? (
        <p className="border-line-strong text-muted rounded-[var(--radius-lg)] border border-dashed p-6">{t('learn.noLesson')}</p>
      ) : (
        <ol className="border-line relative flex flex-col gap-3 border-s-2 ps-6" aria-label={t('learn.path')}>
          {c.lessons.map((lesson, i) => (
            <li key={lesson.id} className="relative">
              <span
                aria-hidden="true"
                className={`absolute -start-[2.15rem] top-4 grid size-7 place-items-center rounded-full text-xs font-semibold tabular-nums ${
                  lesson.status === 'validated'
                    ? 'bg-success text-white'
                    : lesson.unlocked
                      ? 'bg-primary text-[rgb(255_255_255)]'
                      : 'bg-sunken text-muted border-line-strong border'
                }`}
              >
                {lesson.status === 'validated' ? <Check className="size-4" /> : i + 1}
              </span>
              {lesson.unlocked ? (
                <Link
                  to="/app/learn/lessons/$lessonId"
                  params={{ lessonId: lesson.id }}
                  className="border-line bg-surface hover:border-primary/40 flex flex-col gap-1 rounded-[var(--radius-lg)] border p-4 transition-colors"
                >
                  <span className="flex flex-wrap items-center gap-2">
                    <span className="font-display text-lg font-semibold">{lesson.title}</span>
                    <LessonStatusBadge status={lesson.status ?? 'available'} best={lesson.best_score ?? null} />
                  </span>
                  <span className="text-muted text-sm">{lesson.objective}</span>
                  <span className="text-muted text-xs">
                    {[
                      lesson.estimated_minutes ? t('content.lesson.duration', { count: lesson.estimated_minutes }) : null,
                      t('learn.exercises', { count: lesson.exercise_count }),
                    ]
                      .filter(Boolean)
                      .join(', ')}
                  </span>
                </Link>
              ) : (
                <div className="border-line bg-sunken flex flex-col gap-1 rounded-[var(--radius-lg)] border border-dashed p-4">
                  <span className="text-muted flex items-center gap-2 font-semibold">
                    <Lock className="size-4" aria-hidden="true" />
                    {lesson.title}
                  </span>
                  <span className="text-muted text-sm">{t('learn.locked')}</span>
                </div>
              )}
            </li>
          ))}
        </ol>
      )}
    </div>
  )
}

function CourseProgress({ done, total, pct }: { done: number; total: number; pct: number }) {
  const { t } = useTranslation()
  return (
    <div className="flex max-w-md flex-col gap-1.5">
      <p className="text-sm">{t('practice.courseProgress', { done, total })}</p>
      <div
        className="bg-sunken h-2.5 overflow-hidden rounded-full"
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={pct}
        aria-label={t('practice.courseProgressLabel')}
      >
        <div className="bg-success h-full rounded-full" style={{ inlineSize: `${pct}%` }} />
      </div>
    </div>
  )
}

function LessonStatusBadge({ status, best }: { status: string; best: number | null }) {
  const { t } = useTranslation()
  if (status === 'validated')
    return <Badge className="bg-success/15 text-fg">{t('practice.status.validated', { score: Math.round(best ?? 0) })}</Badge>
  if (status === 'needs_reinforcement') return <Badge className="bg-highlight/20 text-fg">{t('practice.status.needs_reinforcement')}</Badge>
  if (status === 'in_progress') return <Badge>{t('practice.status.in_progress')}</Badge>
  return null
}
