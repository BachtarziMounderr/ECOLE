import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useNavigate } from '@tanstack/react-router'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Dialog } from '@/components/ui/dialog'
import { Checkbox, TextField } from '@/components/ui/field'
import { SelectField } from '@/components/ui/select'
import type { Me } from '@/features/auth/session'
import { languageName, LEVELS } from '@/features/school/shared'
import { api, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'
import { creatableScopes, refreshContent, useLanguageOptions, type CourseDetail, type Scope } from './model'

/** Create a course, or edit its details (title, level, description, unlocking, scope). */
export function CourseDialog({
  me,
  open,
  onOpenChange,
  course,
}: {
  me: Me
  open: boolean
  onOpenChange: (open: boolean) => void
  course?: CourseDetail
}) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const languages = useLanguageOptions(me)
  const scopes = creatableScopes(me)
  const [title, setTitle] = useState(course?.title ?? '')
  const [description, setDescription] = useState(course?.description ?? '')
  const [language, setLanguage] = useState(course?.language_code ?? '')
  const [level, setLevel] = useState(course?.cefr_level ?? 'A1')
  const [scope, setScope] = useState<Scope>(course?.scope ?? scopes[0] ?? 'class')
  const [sequential, setSequential] = useState(course?.sequential_unlock ?? true)
  const chosenLanguage = language || languages.data?.[0] || ''
  // Scope moves between class and school only, with content.publish_school (DEC-063).
  const scopeEditable = course ? course.scope !== 'global' && scopes.includes('school') : scopes.length > 1

  const save = useMutation({
    mutationFn: async () => {
      if (course) {
        return unwrap(
          api.PATCH('/api/v1/content/courses/{course_id}', {
            params: { path: { course_id: course.id } },
            body: {
              title,
              description: description || null,
              cefr_level: level as (typeof LEVELS)[number],
              sequential_unlock: sequential,
              ...(scopeEditable && scope !== course.scope ? { scope: scope as 'class' | 'school' } : {}),
            },
          }),
        )
      }
      return unwrap(
        api.POST('/api/v1/content/courses', {
          body: {
            title,
            description: description || null,
            language_code: chosenLanguage,
            cefr_level: level as (typeof LEVELS)[number],
            scope,
            sequential_unlock: sequential,
          },
        }),
      )
    },
    onSuccess: async (saved) => {
      toast.success(course ? t('content.course.saved') : t('content.course.created'))
      onOpenChange(false)
      await refreshContent(queryClient)
      if (!course) await navigate({ to: '/content/courses/$courseId', params: { courseId: saved.id } })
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
      title={course ? t('content.course.edit') : t('content.course.new')}
      description={course ? undefined : t('content.course.newHelp')}
    >
      <form onSubmit={submit} className="flex flex-col gap-4" noValidate>
        {save.isError ? <Alert tone="error">{errorMessage(save.error, t)}</Alert> : null}
        <TextField label={t('content.course.title')} value={title} onChange={(e) => setTitle(e.target.value)} required maxLength={150} />
        <div className="grid gap-4 sm:grid-cols-2">
          {course ? (
            <TextField label={t('content.course.language')} value={languageName(course.language_code)} disabled />
          ) : (
            <SelectField
              label={t('content.course.language')}
              value={chosenLanguage}
              onChange={(e) => setLanguage(e.target.value)}
              hint={languages.data?.length === 0 ? t('content.course.noLanguage') : undefined}
              required
            >
              {(languages.data ?? []).map((code) => (
                <option key={code} value={code}>
                  {languageName(code)}
                </option>
              ))}
            </SelectField>
          )}
          <SelectField label={t('content.course.level')} value={level} onChange={(e) => setLevel(e.target.value)}>
            {LEVELS.map((l) => (
              <option key={l} value={l}>
                {l}
              </option>
            ))}
          </SelectField>
        </div>
        {scopeEditable ? (
          <SelectField
            label={t('content.course.scope')}
            value={scope}
            onChange={(e) => setScope(e.target.value as Scope)}
            hint={t(`content.scopeHelp.${scope}`)}
          >
            {(course ? (['class', 'school'] as Scope[]) : scopes).map((s) => (
              <option key={s} value={s}>
                {t(`content.scope.${s}`)}
              </option>
            ))}
          </SelectField>
        ) : (
          <p className="text-muted text-sm">{t(`content.scopeHelp.${scope}`)}</p>
        )}
        <div className="flex flex-col gap-1.5">
          <label htmlFor="course-description" className="text-sm font-medium">
            {t('content.course.description')} <span className="text-muted font-normal">({t('form.optional')})</span>
          </label>
          <textarea
            id="course-description"
            className="border-line-strong bg-surface min-h-24 rounded-[var(--radius-sm)] border p-3"
            value={description}
            maxLength={2000}
            onChange={(e) => setDescription(e.target.value)}
          />
        </div>
        <Checkbox label={t('content.course.sequential')} checked={sequential} onChange={(e) => setSequential(e.target.checked)} />
        <div className="flex justify-end gap-3 pt-2">
          <Button type="button" variant="secondary" onClick={() => onOpenChange(false)}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" loading={save.isPending} disabled={!title.trim() || (!course && !chosenLanguage)}>
            {course ? t('common.save') : t('content.course.create')}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
