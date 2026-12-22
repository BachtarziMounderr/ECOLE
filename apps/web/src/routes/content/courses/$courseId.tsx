import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { createFileRoute, Link, useNavigate } from '@tanstack/react-router'
import { Archive, ArrowDown, ArrowLeft, ArrowUp, Copy, Pencil, Plus, Send, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { PageHeader, Section, Table } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { LevelBadge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/ui/dialog'
import { SelectField } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import type { Me } from '@/features/auth/session'
import { PublicationBadge, ScopeBadge } from '@/features/content/badges'
import { CourseDialog } from '@/features/content/course-dialog'
import { LessonDialog } from '@/features/content/lesson-dialog'
import { courseQueryKey, fieldErrors, isStaff, moved, refreshContent, type CourseDetail } from '@/features/content/model'
import { className, languageName, useClassOptions, type ClassOut } from '@/features/school/shared'
import { canInvite, CreateCourseDialog, InviteDialog } from '@/features/teach/invite'
import { api, ApiError, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'
import { formatDate } from '@/lib/format'

export const Route = createFileRoute('/content/courses/$courseId')({ component: CoursePage })

function CoursePage() {
  const { t } = useTranslation()
  const { courseId } = Route.useParams()
  const { me } = Route.useRouteContext()
  const course = useQuery({
    queryKey: courseQueryKey(courseId),
    queryFn: () => unwrap(api.GET('/api/v1/content/courses/{course_id}', { params: { path: { course_id: courseId } } })),
    retry: (count, err) => !(err instanceof ApiError && err.status === 404) && count < 1,
  })
  const back = (
    <Link to="/content/courses" className="text-primary inline-flex items-center gap-1 text-sm font-medium underline-offset-4 hover:underline">
      <ArrowLeft className="size-4" aria-hidden="true" /> {me.role === 'super_admin' ? t('content.list.libraryTitle') : t('content.list.title')}
    </Link>
  )
  if (course.isPending) return <Skeleton className="h-64" />
  if (course.isError) {
    return (
      <div className="flex flex-col gap-4">
        {back}
        <Alert tone="error">{course.error instanceof ApiError && course.error.status === 404 ? t('content.course.notFound') : t('common.loadError')}</Alert>
      </div>
    )
  }
  const c = course.data
  return (
    <div className="flex flex-col gap-8">
      <div className="flex flex-col gap-3">
        {back}
        <CourseHeader me={me} course={c} />
      </div>
      <Lessons course={c} />
      {isStaff(me) && c.status !== 'archived' ? <Assignments me={me} course={c} /> : null}
    </div>
  )
}

function CourseHeader({ me, course }: { me: Me; course: CourseDetail }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const [editing, setEditing] = useState(false)
  const [archiving, setArchiving] = useState(false)
  const path = { params: { path: { course_id: course.id } } }
  const publish = useMutation({
    mutationFn: () => unwrap(api.POST('/api/v1/content/courses/{course_id}/publish', path)),
    onSuccess: async () => {
      toast.success(t('content.course.published'))
      await refreshContent(queryClient)
    },
  })
  const archive = useMutation({
    mutationFn: () => unwrap(api.DELETE('/api/v1/content/courses/{course_id}', path)),
    onSuccess: async () => {
      toast.success(t('content.course.archived'))
      setArchiving(false)
      await refreshContent(queryClient)
    },
    onError: (err) => toast.error(errorMessage(err, t)),
  })
  const copy = useMutation({
    mutationFn: () => unwrap(api.POST('/api/v1/content/courses/{course_id}/copy-to-school', path)),
    onSuccess: async (copied) => {
      toast.success(t('content.course.copied'))
      await refreshContent(queryClient)
      await navigate({ to: '/content/courses/$courseId', params: { courseId: copied.id } })
    },
    onError: (err) => toast.error(errorMessage(err, t)),
  })
  const editable = course.can_edit && course.status !== 'archived'
  return (
    <>
      <PageHeader
        title={course.title}
        description={
          <span className="flex flex-wrap items-center gap-2">
            <LevelBadge level={course.cefr_level} />
            <span>{languageName(course.language_code)}</span>
            <ScopeBadge scope={course.scope} />
            <PublicationBadge status={course.status} />
            {course.owner_name ? <span>{t('content.course.by', { name: course.owner_name })}</span> : null}
          </span>
        }
        actions={
          <>
            {course.scope === 'global' && isStaff(me) ? (
              <Button variant="secondary" loading={copy.isPending} onClick={() => copy.mutate()}>
                <Copy /> {t('content.course.copy')}
              </Button>
            ) : null}
            {editable ? (
              <>
                <Button variant="secondary" onClick={() => setEditing(true)}>
                  <Pencil /> {t('content.course.edit')}
                </Button>
                <Button variant="secondary" onClick={() => setArchiving(true)}>
                  <Archive /> {t('content.course.archive')}
                </Button>
                <Button loading={publish.isPending} onClick={() => publish.mutate()}>
                  <Send /> {course.status === 'published' ? t('content.course.republish') : t('content.course.publish')}
                </Button>
              </>
            ) : null}
          </>
        }
      />
      {course.description ? <p className="text-muted max-w-prose">{course.description}</p> : null}
      {course.status === 'archived' ? <Alert tone="info">{t('content.course.archivedNotice')}</Alert> : null}
      {!course.can_edit && course.status !== 'archived' ? <Alert tone="info">{t('content.course.readOnly')}</Alert> : null}
      {publish.isError ? (
        <Alert tone="error" title={errorMessage(publish.error, t)}>
          {fieldErrors(publish.error).length ? (
            <ul className="list-disc ps-5">
              {fieldErrors(publish.error).map((m) => (
                <li key={m}>{m}</li>
              ))}
            </ul>
          ) : null}
        </Alert>
      ) : null}
      {editing ? <CourseDialog me={me} course={course} open={editing} onOpenChange={setEditing} /> : null}
      <ConfirmDialog
        open={archiving}
        onOpenChange={setArchiving}
        title={t('content.course.archiveTitle')}
        description={t('content.course.archiveHelp')}
        confirmLabel={t('content.course.archive')}
        tone="danger"
        loading={archive.isPending}
        onConfirm={() => archive.mutate()}
      />
    </>
  )
}

function Lessons({ course }: { course: CourseDetail }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [adding, setAdding] = useState(false)
  const [deleting, setDeleting] = useState<{ id: string; title: string; published: boolean } | null>(null)
  const editable = course.can_edit && course.status !== 'archived'
  const visible = course.lessons.filter((l) => l.status !== 'archived')
  const reorder = useMutation({
    mutationFn: (ids: string[]) =>
      unwrap(api.PUT('/api/v1/content/courses/{course_id}/lessons/order', { params: { path: { course_id: course.id } }, body: { ids } })),
    onSuccess: () => refreshContent(queryClient),
    onError: (err) => toast.error(errorMessage(err, t)),
  })
  const remove = useMutation({
    mutationFn: (id: string) => unwrap(api.DELETE('/api/v1/content/lessons/{lesson_id}', { params: { path: { lesson_id: id } } })),
    onSuccess: async () => {
      toast.success(deleting?.published ? t('content.lesson.archived') : t('content.lesson.deleted'))
      setDeleting(null)
      await refreshContent(queryClient)
    },
    onError: (err) => toast.error(errorMessage(err, t)),
  })
  function move(index: number, delta: number) {
    reorder.mutate(moved(visible.map((l) => l.id), index, delta))
  }
  return (
    <Section
      title={t('content.lesson.listTitle', { count: visible.length })}
      description={t('content.lesson.listHelp')}
      actions={
        editable ? (
          <Button onClick={() => setAdding(true)}>
            <Plus /> {t('content.lesson.add')}
          </Button>
        ) : null
      }
    >
      {visible.length === 0 ? (
        <p className="border-line-strong text-muted rounded-[var(--radius-md)] border border-dashed p-6">{t('content.lesson.empty')}</p>
      ) : (
        <ol className="border-line bg-surface divide-line flex flex-col divide-y rounded-[var(--radius-lg)] border">
          {visible.map((lesson, index) => (
            <li key={lesson.id} className="flex flex-wrap items-center gap-4 p-4">
              <span className="bg-sunken text-muted grid size-9 shrink-0 place-items-center rounded-full font-mono text-sm" aria-hidden="true">
                {index + 1}
              </span>
              <div className="flex min-w-0 flex-1 flex-col gap-1">
                <Link
                  to="/content/lessons/$lessonId"
                  params={{ lessonId: lesson.id }}
                  className="text-primary font-medium underline-offset-4 hover:underline"
                >
                  {lesson.title}
                </Link>
                <span className="text-muted text-sm">{lesson.objective}</span>
                <span className="text-muted text-xs">
                  {t('content.lesson.counts', {
                    blocks: lesson.block_count,
                    exercises: lesson.exercise_count,
                    assessments: lesson.published_assessment_count,
                  })}
                </span>
              </div>
              <PublicationBadge status={lesson.status} />
              {editable ? (
                <div className="flex gap-1">
                  <Button
                    variant="ghost"
                    size="icon"
                    disabled={index === 0 || reorder.isPending}
                    aria-label={t('content.lesson.moveUp', { title: lesson.title })}
                    onClick={() => move(index, -1)}
                  >
                    <ArrowUp />
                  </Button>
                  <Button
                    variant="ghost"
                    size="icon"
                    disabled={index === visible.length - 1 || reorder.isPending}
                    aria-label={t('content.lesson.moveDown', { title: lesson.title })}
                    onClick={() => move(index, 1)}
                  >
                    <ArrowDown />
                  </Button>
                  <Button
                    variant="ghost"
                    size="icon"
                    aria-label={t('content.lesson.deleteN', { title: lesson.title })}
                    onClick={() => setDeleting({ id: lesson.id, title: lesson.title, published: lesson.status === 'published' })}
                  >
                    <Trash2 />
                  </Button>
                </div>
              ) : null}
            </li>
          ))}
        </ol>
      )}
      {adding ? <LessonDialog courseId={course.id} open={adding} onOpenChange={setAdding} /> : null}
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => !open && setDeleting(null)}
        title={t('content.lesson.deleteTitle', { title: deleting?.title ?? '' })}
        description={deleting?.published ? t('content.lesson.archiveHelp') : t('content.lesson.deleteHelp')}
        confirmLabel={deleting?.published ? t('content.lesson.archiveConfirm') : t('common.delete')}
        tone="danger"
        loading={remove.isPending}
        onConfirm={() => deleting && remove.mutate(deleting.id)}
      />
    </Section>
  )
}

function Assignments({ me, course }: { me: Me; course: CourseDetail }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const classes = useClassOptions(me)
  const [classId, setClassId] = useState('')
  const [groupId, setGroupId] = useState('')
  const [openingClass, setOpeningClass] = useState(false)
  const [inviting, setInviting] = useState<ClassOut | null>(null)
  const classById = new Map((classes.data ?? []).map((c) => [c.id, c]))
  // A teacher opens a class for this course and gets its link (DEC-084); a class course only.
  const canOpenClass = me.role === 'teacher' && course.scope === 'class'
  const key = ['content', 'assignments', course.id]
  const assignments = useQuery({
    queryKey: key,
    queryFn: () => unwrap(api.GET('/api/v1/content/courses/{course_id}/assignments', { params: { path: { course_id: course.id } } })),
  })
  const sameLanguage = (classes.data ?? []).filter((c) => c.language_code === course.language_code && c.status === 'active')
  const chosen = sameLanguage.find((c) => c.id === classId)
  const assign = useMutation({
    mutationFn: () =>
      unwrap(
        api.POST('/api/v1/content/courses/{course_id}/assignments', {
          params: { path: { course_id: course.id } },
          body: { class_id: classId, group_id: groupId || null },
        }),
      ),
    onSuccess: async () => {
      toast.success(t('content.assign.done'))
      setClassId('')
      setGroupId('')
      await refreshContent(queryClient)
    },
  })
  const remove = useMutation({
    mutationFn: (id: string) => unwrap(api.DELETE('/api/v1/content/assignments/{assignment_id}', { params: { path: { assignment_id: id } } })),
    onSuccess: async () => {
      toast.success(t('content.assign.removed'))
      await refreshContent(queryClient)
    },
    onError: (err) => toast.error(errorMessage(err, t)),
  })
  return (
    <Section title={t('content.assign.title')} description={t('content.assign.help')}>
      {course.status !== 'published' ? <Alert tone="info">{t('content.assign.draftNotice')}</Alert> : null}
      {assignments.data?.length ? (
        <Table label={t('content.assign.title')}>
          <thead>
            <tr>
              <th scope="col">{t('content.assign.class')}</th>
              <th scope="col">{t('content.assign.group')}</th>
              <th scope="col">{t('content.assign.since')}</th>
              <th scope="col">
                <span className="sr-only">{t('school.common.actions')}</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {assignments.data.map((a) => (
              <tr key={a.id}>
                <td className="font-medium">{a.class_name}</td>
                <td>{a.group_name ?? t('content.assign.wholeClass')}</td>
                <td>{formatDate(a.assigned_at)}</td>
                <td className="text-end">
                  <div className="flex flex-wrap justify-end gap-2">
                    {(() => {
                      const cls = classById.get(a.class_id)
                      return cls && cls.status === 'active' && canInvite(me, cls) ? (
                        <Button variant="secondary" size="sm" onClick={() => setInviting(cls)} aria-label={t('teach.invite.of', { name: cls.name })}>
                          {t('teach.invite.short')}
                        </Button>
                      ) : null
                    })()}
                    <Button variant="ghost" size="sm" loading={remove.isPending && remove.variables === a.id} onClick={() => remove.mutate(a.id)}>
                      {t('content.assign.remove')}
                    </Button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </Table>
      ) : (
        <p className="text-muted text-sm">{t('content.assign.none')}</p>
      )}
      {sameLanguage.length ? (
        <form
          className="flex flex-wrap items-end gap-3"
          onSubmit={(e) => {
            e.preventDefault()
            assign.mutate()
          }}
        >
          <SelectField label={t('content.assign.class')} value={classId} onChange={(e) => (setClassId(e.target.value), setGroupId(''))} className="w-64">
            <option value="">{t('content.assign.chooseClass')}</option>
            {sameLanguage.map((c) => (
              <option key={c.id} value={c.id}>
                {className(c)}
              </option>
            ))}
          </SelectField>
          {chosen?.groups.length ? (
            <SelectField label={t('content.assign.group')} value={groupId} onChange={(e) => setGroupId(e.target.value)} className="w-56">
              <option value="">{t('content.assign.wholeClass')}</option>
              {chosen.groups.map((g) => (
                <option key={g.id} value={g.id}>
                  {g.name}
                </option>
              ))}
            </SelectField>
          ) : null}
          <Button type="submit" disabled={!classId} loading={assign.isPending}>
            {t('content.assign.submit')}
          </Button>
        </form>
      ) : (
        <p className="text-muted text-sm">{t('content.assign.noClass', { language: languageName(course.language_code) })}</p>
      )}
      {assign.isError ? <Alert tone="error">{errorMessage(assign.error, t)}</Alert> : null}
      {canOpenClass ? (
        <div className="border-line flex flex-col items-start gap-2 border-t pt-4">
          <p className="text-muted text-sm">{t('teach.create.forCourseLead')}</p>
          <Button variant="secondary" onClick={() => setOpeningClass(true)}>
            {t('teach.create.forCourseCta')}
          </Button>
        </div>
      ) : null}
      {openingClass ? <CreateCourseDialog me={me} course={course} onClose={() => setOpeningClass(false)} /> : null}
      {inviting ? <InviteDialog cls={inviting} onClose={() => setInviting(null)} /> : null}
    </Section>
  )
}
