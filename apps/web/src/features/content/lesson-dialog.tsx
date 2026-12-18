import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useNavigate } from '@tanstack/react-router'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Dialog } from '@/components/ui/dialog'
import { TextField } from '@/components/ui/field'
import { api, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'
import { refreshContent, type LessonDetail } from './model'

/** Create a lesson in a course (then open it), or edit an existing lesson's header. */
export function LessonDialog({
  courseId,
  lesson,
  open,
  onOpenChange,
}: {
  courseId: string
  lesson?: LessonDetail
  open: boolean
  onOpenChange: (o: boolean) => void
}) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const [title, setTitle] = useState(lesson?.title ?? '')
  const [objective, setObjective] = useState(lesson?.objective ?? '')
  const [minutes, setMinutes] = useState(lesson?.estimated_minutes ? String(lesson.estimated_minutes) : '')
  const save = useMutation({
    mutationFn: () => {
      const body = { title, objective, estimated_minutes: minutes ? Number(minutes) : null }
      return lesson
        ? unwrap(api.PATCH('/api/v1/content/lessons/{lesson_id}', { params: { path: { lesson_id: lesson.id } }, body }))
        : unwrap(api.POST('/api/v1/content/courses/{course_id}/lessons', { params: { path: { course_id: courseId } }, body }))
    },
    onSuccess: async (saved) => {
      toast.success(lesson ? t('content.lesson.saved') : t('content.lesson.created'))
      onOpenChange(false)
      await refreshContent(queryClient)
      if (!lesson) await navigate({ to: '/content/lessons/$lessonId', params: { lessonId: saved.id } })
    },
  })
  function submit(event: FormEvent) {
    event.preventDefault()
    save.mutate()
  }
  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title={lesson ? t('content.lesson.edit') : t('content.lesson.add')}
      description={lesson ? undefined : t('content.lesson.addHelp')}
    >
      <form onSubmit={submit} className="flex flex-col gap-4" noValidate>
        {save.isError ? <Alert tone="error">{errorMessage(save.error, t)}</Alert> : null}
        <TextField label={t('content.lesson.title')} value={title} onChange={(e) => setTitle(e.target.value)} maxLength={150} required />
        <TextField
          label={t('content.lesson.objective')}
          hint={t('content.lesson.objectiveHint')}
          value={objective}
          onChange={(e) => setObjective(e.target.value)}
          maxLength={1000}
          required
        />
        <TextField label={t('content.lesson.minutes')} type="number" min={1} max={240} optional value={minutes} onChange={(e) => setMinutes(e.target.value)} />
        <div className="flex justify-end gap-3 pt-2">
          <Button type="button" variant="secondary" onClick={() => onOpenChange(false)}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" loading={save.isPending} disabled={!title.trim() || !objective.trim()}>
            {lesson ? t('common.save') : t('content.lesson.create')}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
