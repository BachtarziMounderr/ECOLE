import { useMutation, useQuery } from '@tanstack/react-query'
import { createFileRoute, Link } from '@tanstack/react-router'
import { ArrowLeft, FileText, ListChecks } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { PageHeader, Section } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { BlockView } from '@/features/content/blocks'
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

/** Parcours 1 lesson: objective, then the content in order. Exercises are answered in Phase 8. */
function LessonReader() {
  const { t } = useTranslation()
  const { lessonId } = Route.useParams()
  const lesson = useQuery({
    queryKey: ['learn', 'lesson', lessonId],
    queryFn: () => unwrap(api.GET('/api/v1/learning/lessons/{lesson_id}', { params: { path: { lesson_id: lessonId } } })),
    retry: (count, err) => !(err instanceof ApiError && (err.status === 404 || err.status === 423)) && count < 1,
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
      <Section title={t('learn.practiceTitle')} description={t('learn.exercises', { count: l.exercises.length })}>
        <div className="border-line bg-surface flex flex-wrap items-center gap-4 rounded-[var(--radius-lg)] border p-5">
          <ListChecks className="text-primary size-6" aria-hidden="true" />
          <p className="flex-1 text-sm">{t('learn.practiceSoon')}</p>
          <Button disabled aria-describedby="practice-soon">
            {t('learn.start')}
          </Button>
          <span id="practice-soon" className="sr-only">
            {t('nav.soonLong')}
          </span>
        </div>
      </Section>
      {l.next_lesson_id ? (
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
