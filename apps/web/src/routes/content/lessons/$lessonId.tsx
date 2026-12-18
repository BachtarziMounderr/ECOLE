import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { createFileRoute, Link, useNavigate } from '@tanstack/react-router'
import { ArrowDown, ArrowLeft, ArrowUp, Pencil, Plus, Send, Tags, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { PageHeader, Section } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { ConfirmDialog, Dialog } from '@/components/ui/dialog'
import { Skeleton } from '@/components/ui/skeleton'
import { AIDrafts } from '@/features/content/ai-drafts'
import { PublicationBadge } from '@/features/content/badges'
import { BlockDialog, BlockView } from '@/features/content/blocks'
import { ExerciseDialog } from '@/features/content/exercise-dialog'
import { ExercisePreview } from '@/features/content/exercise-view'
import { LessonDialog } from '@/features/content/lesson-dialog'
import { courseQueryKey, fieldErrors, lessonQueryKey, moved, refreshContent, type BlockOut, type ExerciseOut, type LessonDetail, type NotionRef } from '@/features/content/model'
import { NotionPicker } from '@/features/content/notion-picker'
import { api, ApiError, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'

export const Route = createFileRoute('/content/lessons/$lessonId')({ component: LessonPage })

function LessonPage() {
  const { t } = useTranslation()
  const { lessonId } = Route.useParams()
  const lesson = useQuery({
    queryKey: lessonQueryKey(lessonId),
    queryFn: () => unwrap(api.GET('/api/v1/content/lessons/{lesson_id}', { params: { path: { lesson_id: lessonId } } })),
    retry: (count, err) => !(err instanceof ApiError && err.status === 404) && count < 1,
  })
  const courseId = lesson.data?.course_id
  const course = useQuery({
    queryKey: courseQueryKey(courseId ?? ''),
    queryFn: () => unwrap(api.GET('/api/v1/content/courses/{course_id}', { params: { path: { course_id: courseId ?? '' } } })),
    enabled: Boolean(courseId),
  })
  const documents = useQuery({
    queryKey: ['content', 'documents'],
    queryFn: () => unwrap(api.GET('/api/v1/content/documents')),
    enabled: Boolean(lesson.data?.can_edit),
  })
  if (lesson.isPending || (courseId && course.isPending)) return <Skeleton className="h-64" />
  if (lesson.isError || course.isError || !course.data) {
    const missing = lesson.error instanceof ApiError && lesson.error.status === 404
    return (
      <div className="flex flex-col gap-4">
        <Link to="/content/courses" className="text-primary inline-flex items-center gap-1 text-sm font-medium underline-offset-4 hover:underline">
          <ArrowLeft className="size-4" aria-hidden="true" /> {t('content.list.title')}
        </Link>
        <Alert tone="error">{missing ? t('content.lesson.notFound') : t('common.loadError')}</Alert>
      </div>
    )
  }
  const l = lesson.data
  const language = course.data.language_code
  const editable = l.can_edit && l.status !== 'archived' && course.data.status !== 'archived'
  return (
    <div className="flex flex-col gap-10">
      <div className="flex flex-col gap-3">
        <Link
          to="/content/courses/$courseId"
          params={{ courseId: l.course_id }}
          className="text-primary inline-flex items-center gap-1 text-sm font-medium underline-offset-4 hover:underline"
        >
          <ArrowLeft className="size-4" aria-hidden="true" /> {course.data.title}
        </Link>
        <LessonHeader lesson={l} editable={editable} />
      </div>
      <Blocks lesson={l} language={language} editable={editable} />
      <Exercises lesson={l} language={language} editable={editable} />
      {editable ? <AIDrafts lesson={l} documents={documents.data?.filter((d) => d.extraction_status === 'done') ?? []} /> : null}
    </div>
  )
}

function LessonHeader({ lesson, editable }: { lesson: LessonDetail; editable: boolean }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const [editing, setEditing] = useState(false)
  const [removing, setRemoving] = useState(false)
  const published = lesson.status === 'published'
  const remove = useMutation({
    mutationFn: () => unwrap(api.DELETE('/api/v1/content/lessons/{lesson_id}', { params: { path: { lesson_id: lesson.id } } })),
    onSuccess: async () => {
      toast.success(published ? t('content.lesson.archived') : t('content.lesson.deleted'))
      setRemoving(false)
      await refreshContent(queryClient)
      await navigate({ to: '/content/courses/$courseId', params: { courseId: lesson.course_id } })
    },
    onError: (err) => toast.error(errorMessage(err, t)),
  })
  return (
    <>
      <PageHeader
        title={lesson.title}
        description={
          <span className="flex flex-wrap items-center gap-2">
            <PublicationBadge status={lesson.status} />
            {lesson.estimated_minutes ? <span>{t('content.lesson.duration', { count: lesson.estimated_minutes })}</span> : null}
          </span>
        }
        actions={
          editable ? (
            <>
              <Button variant="secondary" onClick={() => setEditing(true)}>
                <Pencil /> {t('content.lesson.edit')}
              </Button>
              <Button variant="secondary" onClick={() => setRemoving(true)}>
                <Trash2 /> {published ? t('content.lesson.archive') : t('content.lesson.delete')}
              </Button>
            </>
          ) : null
        }
      />
      <p className="max-w-prose">
        <span className="font-medium">{t('content.lesson.objective')}&nbsp;: </span>
        {lesson.objective}
      </p>
      {!lesson.can_edit ? <Alert tone="info">{t('content.lesson.readOnly')}</Alert> : null}
      {editing ? <LessonDialog courseId={lesson.course_id} lesson={lesson} open={editing} onOpenChange={setEditing} /> : null}
      <ConfirmDialog
        open={removing}
        onOpenChange={setRemoving}
        title={published ? t('content.lesson.archiveTitle') : t('content.lesson.deleteTitle', { title: lesson.title })}
        description={published ? t('content.lesson.archiveHelp') : t('content.lesson.deleteHelp')}
        confirmLabel={published ? t('content.lesson.archive') : t('content.lesson.delete')}
        tone="danger"
        loading={remove.isPending}
        onConfirm={() => remove.mutate()}
      />
    </>
  )
}

function Blocks({ lesson, language, editable }: { lesson: LessonDetail; language: string; editable: boolean }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [adding, setAdding] = useState(false)
  const [editing, setEditing] = useState<BlockOut | null>(null)
  const [deleting, setDeleting] = useState<BlockOut | null>(null)
  const reorder = useMutation({
    mutationFn: (ids: string[]) => unwrap(api.PUT('/api/v1/content/lessons/{lesson_id}/blocks/order', { params: { path: { lesson_id: lesson.id } }, body: { ids } })),
    onSuccess: () => refreshContent(queryClient),
    onError: (err) => toast.error(errorMessage(err, t)),
  })
  const remove = useMutation({
    mutationFn: (id: string) => unwrap(api.DELETE('/api/v1/content/blocks/{block_id}', { params: { path: { block_id: id } } })),
    onSuccess: async () => {
      toast.success(t('content.block.deleted'))
      setDeleting(null)
      await refreshContent(queryClient)
    },
    onError: (err) => toast.error(errorMessage(err, t)),
  })
  function move(index: number, delta: number) {
    reorder.mutate(moved(lesson.blocks.map((b) => b.id), index, delta))
  }
  return (
    <Section
      title={t('content.block.listTitle')}
      description={t('content.block.listHelp')}
      actions={
        editable ? (
          <Button onClick={() => setAdding(true)}>
            <Plus /> {t('content.block.add')}
          </Button>
        ) : null
      }
    >
      {lesson.blocks.length === 0 ? (
        <p className="border-line-strong text-muted rounded-[var(--radius-md)] border border-dashed p-6">{editable ? t('content.block.emptyEditable') : t('content.block.empty')}</p>
      ) : (
        <ol className="flex flex-col gap-4">
          {lesson.blocks.map((block, i) => (
            <li key={block.id} className="border-line bg-surface flex flex-col gap-3 rounded-[var(--radius-md)] border p-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <Badge>{t(`content.blockKind.${block.kind}`)}</Badge>
                {editable ? (
                  <div className="flex gap-1">
                    <Button variant="ghost" size="icon" disabled={i === 0 || reorder.isPending} aria-label={t('content.block.moveUp', { n: i + 1 })} onClick={() => move(i, -1)}>
                      <ArrowUp />
                    </Button>
                    <Button
                      variant="ghost"
                      size="icon"
                      disabled={i === lesson.blocks.length - 1 || reorder.isPending}
                      aria-label={t('content.block.moveDown', { n: i + 1 })}
                      onClick={() => move(i, 1)}
                    >
                      <ArrowDown />
                    </Button>
                    <Button variant="ghost" size="icon" aria-label={t('content.block.editN', { n: i + 1 })} onClick={() => setEditing(block)}>
                      <Pencil />
                    </Button>
                    <Button variant="ghost" size="icon" aria-label={t('content.block.deleteN', { n: i + 1 })} onClick={() => setDeleting(block)}>
                      <Trash2 />
                    </Button>
                  </div>
                ) : null}
              </div>
              <BlockView block={block} language={language} />
            </li>
          ))}
        </ol>
      )}
      {adding ? <BlockDialog lessonId={lesson.id} open={adding} onOpenChange={setAdding} /> : null}
      {editing ? <BlockDialog lessonId={lesson.id} block={editing} open onOpenChange={(o) => !o && setEditing(null)} /> : null}
      <ConfirmDialog
        open={Boolean(deleting)}
        onOpenChange={(o) => !o && setDeleting(null)}
        title={t('content.block.deleteTitle')}
        description={t('content.block.deleteHelp')}
        confirmLabel={t('content.block.delete')}
        tone="danger"
        loading={remove.isPending}
        onConfirm={() => deleting && remove.mutate(deleting.id)}
      />
    </Section>
  )
}

function Exercises({ lesson, language, editable }: { lesson: LessonDetail; language: string; editable: boolean }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [adding, setAdding] = useState(false)
  const [editing, setEditing] = useState<ExerciseOut | null>(null)
  const [tagging, setTagging] = useState<ExerciseOut | null>(null)
  const [deleting, setDeleting] = useState<ExerciseOut | null>(null)
  const [selected, setSelected] = useState<Set<string>>(new Set())
  const visible = lesson.exercises.filter((e) => e.review_status !== 'archived')
  const drafts = visible.filter((e) => e.review_status === 'draft')
  const publishOne = useMutation({
    mutationFn: (id: string) => unwrap(api.POST('/api/v1/content/exercises/{exercise_id}/publish', { params: { path: { exercise_id: id } } })),
    onSuccess: async () => {
      toast.success(t('content.exercise.published'))
      await refreshContent(queryClient)
    },
  })
  const publishMany = useMutation({
    mutationFn: (ids: string[]) =>
      unwrap(api.POST('/api/v1/content/lessons/{lesson_id}/exercises/publish', { params: { path: { lesson_id: lesson.id } }, body: { exercise_ids: ids } })),
    onSuccess: async (done) => {
      toast.success(t('content.exercise.publishedMany', { count: done.length }))
      setSelected(new Set())
      await refreshContent(queryClient)
    },
  })
  const remove = useMutation({
    mutationFn: (id: string) => unwrap(api.DELETE('/api/v1/content/exercises/{exercise_id}', { params: { path: { exercise_id: id } } })),
    onSuccess: async () => {
      toast.success(deleting?.review_status === 'published' ? t('content.exercise.archived') : t('content.exercise.deleted'))
      setDeleting(null)
      await refreshContent(queryClient)
    },
    onError: (err) => toast.error(errorMessage(err, t)),
  })
  const publishError = publishOne.error ?? publishMany.error
  const toggle = (id: string, on: boolean) =>
    setSelected((s) => {
      const next = new Set(s)
      if (on) next.add(id)
      else next.delete(id)
      return next
    })
  return (
    <Section
      title={t('content.exercise.listTitle', { count: visible.length })}
      description={t('content.exercise.listHelp', { count: lesson.published_assessment_count })}
      actions={
        editable ? (
          <div className="flex flex-wrap gap-2">
            {drafts.length ? (
              <Button
                variant="secondary"
                loading={publishMany.isPending}
                onClick={() => publishMany.mutate(selected.size ? [...selected] : drafts.map((d) => d.id))}
              >
                <Send /> {selected.size ? t('content.exercise.publishSelected', { count: selected.size }) : t('content.exercise.publishAll', { count: drafts.length })}
              </Button>
            ) : null}
            <Button onClick={() => setAdding(true)}>
              <Plus /> {t('content.exercise.add')}
            </Button>
          </div>
        ) : null
      }
    >
      {publishError ? (
        <Alert tone="error" title={errorMessage(publishError, t)}>
          {fieldErrors(publishError).length ? (
            <ul className="list-disc ps-5">
              {fieldErrors(publishError).map((m) => (
                <li key={m}>{m}</li>
              ))}
            </ul>
          ) : null}
        </Alert>
      ) : null}
      {visible.length === 0 ? (
        <p className="border-line-strong text-muted rounded-[var(--radius-md)] border border-dashed p-6">{editable ? t('content.exercise.emptyEditable') : t('content.exercise.empty')}</p>
      ) : (
        <ol className="flex flex-col gap-3">
          {visible.map((ex, i) => (
            <li key={ex.id} className="border-line bg-surface flex flex-col gap-3 rounded-[var(--radius-md)] border p-5">
              <div className="flex flex-wrap items-center gap-2">
                {editable && ex.review_status === 'draft' ? (
                  <input
                    type="checkbox"
                    className="accent-primary size-5"
                    checked={selected.has(ex.id)}
                    onChange={(e) => toggle(ex.id, e.target.checked)}
                    aria-label={t('content.exercise.select', { n: i + 1 })}
                  />
                ) : null}
                <span className="font-display font-semibold">{t('content.exercise.number', { n: i + 1 })}</span>
                <Badge>{t(`content.exerciseType.${ex.type}`)}</Badge>
                <Badge>{t(`content.usage.${ex.usage}`)}</Badge>
                <PublicationBadge status={ex.review_status} />
                {ex.origin === 'ai_generated' ? <Badge className="border-highlight/60 bg-highlight/15">{t('content.exercise.aiDraft')}</Badge> : null}
              </div>
              <ExercisePreview exercise={ex} />
              <p className="text-muted text-sm">
                {ex.notions.length ? t('content.exercise.trains', { notions: ex.notions.map((n) => n.front).join(', ') }) : t('content.exercise.noNotion')}
              </p>
              {editable ? (
                <div className="flex flex-wrap gap-2">
                  {ex.review_status === 'draft' ? (
                    <Button size="sm" loading={publishOne.isPending && publishOne.variables === ex.id} onClick={() => publishOne.mutate(ex.id)}>
                      <Send /> {t('content.exercise.publish')}
                    </Button>
                  ) : null}
                  <Button size="sm" variant="secondary" onClick={() => setEditing(ex)}>
                    <Pencil /> {t('content.exercise.editShort')}
                  </Button>
                  <Button size="sm" variant="secondary" onClick={() => setTagging(ex)}>
                    <Tags /> {t('content.notions.edit')}
                  </Button>
                  <Button size="sm" variant="ghost" onClick={() => setDeleting(ex)}>
                    <Trash2 /> {ex.review_status === 'published' ? t('content.exercise.archive') : t('content.exercise.delete')}
                  </Button>
                </div>
              ) : null}
            </li>
          ))}
        </ol>
      )}
      {adding ? <ExerciseDialog lessonId={lesson.id} language={language} open={adding} onOpenChange={setAdding} /> : null}
      {editing ? <ExerciseDialog lessonId={lesson.id} language={language} exercise={editing} open onOpenChange={(o) => !o && setEditing(null)} /> : null}
      {tagging ? <NotionsDialog exercise={tagging} language={language} onClose={() => setTagging(null)} /> : null}
      <ConfirmDialog
        open={Boolean(deleting)}
        onOpenChange={(o) => !o && setDeleting(null)}
        title={deleting?.review_status === 'published' ? t('content.exercise.archiveTitle') : t('content.exercise.deleteTitle')}
        description={deleting?.review_status === 'published' ? t('content.exercise.archiveHelp') : t('content.exercise.deleteHelp')}
        confirmLabel={deleting?.review_status === 'published' ? t('content.exercise.archive') : t('content.exercise.delete')}
        tone="danger"
        loading={remove.isPending}
        onConfirm={() => deleting && remove.mutate(deleting.id)}
      />
    </Section>
  )
}

function NotionsDialog({ exercise, language, onClose }: { exercise: ExerciseOut; language: string; onClose: () => void }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [notions, setNotions] = useState<NotionRef[]>(exercise.notions)
  const save = useMutation({
    mutationFn: () =>
      unwrap(
        api.PUT('/api/v1/content/exercises/{exercise_id}/notions', {
          params: { path: { exercise_id: exercise.id } },
          body: { notion_ids: notions.map((n) => n.id) },
        }),
      ),
    onSuccess: async () => {
      toast.success(t('content.notions.saved'))
      onClose()
      await refreshContent(queryClient)
    },
  })
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title={t('content.notions.edit')} wide>
      <div className="flex flex-col gap-4">
        {save.isError ? <Alert tone="error">{errorMessage(save.error, t)}</Alert> : null}
        <NotionPicker language={language} value={notions} onChange={setNotions} />
        <div className="flex justify-end gap-3">
          <Button type="button" variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button loading={save.isPending} disabled={notions.length > 10} onClick={() => save.mutate()}>
            {t('common.save')}
          </Button>
        </div>
      </div>
    </Dialog>
  )
}
