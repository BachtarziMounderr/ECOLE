import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { Copy, Share2 } from 'lucide-react'
import { useId, useRef, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { Alert } from '@/components/ui/alert'
import { Button, buttonVariants } from '@/components/ui/button'
import { Dialog } from '@/components/ui/dialog'
import { TextField } from '@/components/ui/field'
import { SelectField } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import type { Me } from '@/features/auth/session'
import { refreshContent, useLanguageOptions, type CourseDetail } from '@/features/content/model'
import { joinLink } from '@/features/school/invitation-codes'
import { languageName, LEVELS, refreshSchool, type ClassOut } from '@/features/school/shared'
import { api, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'
import { formatDate } from '@/lib/format'

/** A link stays valid 30 days for up to 100 learners; the code page changes both (§27). */
const LINK_DAYS = 30
const LINK_USES = 100

/** Who manages a class's invitation link (DEC-005, DEC-084): the school admin, a teacher
 * holding `students.invite`, or the teacher who opened the class. The API checks it again. */
export function canInvite(me: Me, cls: Pick<ClassOut, 'created_by'>): boolean {
  if (me.role === 'school_admin') return true
  if (me.role !== 'teacher') return false
  return me.permissions.includes('students.invite') || cls.created_by === me.id
}

export function invitableClasses(me: Me, classes: ClassOut[]): ClassOut[] {
  return classes.filter((c) => c.status === 'active' && canInvite(me, c))
}

function inDays(days: number): string {
  const d = new Date()
  d.setDate(d.getDate() + days)
  return d.toISOString()
}

async function copy(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text)
    return true
  } catch {
    return false
  }
}

async function createLink(classId: string) {
  return unwrap(
    api.POST('/api/v1/school/invitation-codes', {
      body: { class_id: classId, expires_at: inDays(LINK_DAYS), max_uses: LINK_USES },
    }),
  )
}

/** The usable invitation link of a class, ready to copy or share; created on demand. */
export function InviteLink({ classId }: { classId: string }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const fieldId = useId()
  const key = ['school', 'invite-link', classId]
  const current = useQuery({
    queryKey: key,
    queryFn: async () => {
      const page = await unwrap(
        api.GET('/api/v1/school/invitation-codes', { params: { query: { class_id: classId, active: true, limit: 1 } } }),
      )
      return page.items[0] ?? null
    },
  })
  const create = useMutation({
    mutationFn: () => createLink(classId),
    onSuccess: async () => {
      await refreshSchool(queryClient)
    },
    onError: (err) => toast.error(errorMessage(err, t)),
  })
  if (current.isPending) return <Skeleton className="h-24" />
  if (current.isError) return <Alert tone="error">{t('common.loadError')}</Alert>
  const code = current.data
  if (!code) {
    return (
      <div className="flex flex-col items-start gap-3">
        <p className="text-muted">{t('teach.invite.noLink')}</p>
        <Button onClick={() => create.mutate()} loading={create.isPending}>
          {t('teach.invite.createLink')}
        </Button>
      </div>
    )
  }
  const link = joinLink(code.code)
  const canShare = typeof navigator !== 'undefined' && typeof navigator.share === 'function'
  return (
    <div className="flex flex-col gap-3">
      <label htmlFor={fieldId} className="font-semibold">
        {t('teach.invite.linkLabel')}
      </label>
      <input
        id={fieldId}
        readOnly
        value={link}
        onFocus={(e) => e.currentTarget.select()}
        className="border-line-strong bg-sunken w-full rounded-[var(--radius-sm)] border px-3 py-2.5 font-mono text-sm"
      />
      <p className="text-muted text-sm">
        {t('teach.invite.linkFacts', {
          code: code.code,
          date: formatDate(code.expires_at),
          used: code.use_count,
          max: code.max_uses,
        })}
      </p>
      <div className="flex flex-wrap gap-2">
        <Button
          onClick={async () => ((await copy(link)) ? toast.success(t('school.codes.linkCopied')) : toast.error(t('school.codes.copyFailed')))}
        >
          <Copy /> {t('school.codes.copyLink')}
        </Button>
        {canShare ? (
          <Button
            variant="secondary"
            onClick={() => {
              navigator.share({ title: t('teach.invite.shareTitle'), url: link }).catch(() => undefined)
            }}
          >
            <Share2 /> {t('teach.invite.share')}
          </Button>
        ) : null}
      </div>
    </div>
  )
}

export function InviteDialog({ cls, onClose }: { cls: Pick<ClassOut, 'id' | 'name'>; onClose: () => void }) {
  const { t } = useTranslation()
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title={t('teach.invite.title', { name: cls.name })} description={t('teach.invite.help')}>
      <InviteLink classId={cls.id} />
    </Dialog>
  )
}

type Steps = { courseId?: string; classId?: string; assigned?: boolean; linked?: boolean }

/** « Créer un cours » (DEC-084): the teacher picks a language and a level; the course, the
 * class that follows it (same name, language and level, taught by them), the assignment and
 * an invitation link are created in one go. With `course`, only the class side is added.
 * Each step is remembered, so a retry after a failure resumes where it stopped. */
export function CreateCourseDialog({ me, course, onClose }: { me: Me; course?: CourseDetail; onClose: () => void }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const languages = useLanguageOptions(me)
  const [title, setTitle] = useState(course?.title ?? '')
  const [language, setLanguage] = useState(course?.language_code ?? '')
  const [level, setLevel] = useState<string>(course?.cefr_level ?? 'A1')
  const steps = useRef<Steps>(course ? { courseId: course.id } : {})
  // Mirror of the steps already done, for rendering (refs are not read during render).
  const [done, setDone] = useState<Steps>(course ? { courseId: course.id } : {})
  const chosenLanguage = language || languages.data?.[0] || ''
  const locked = Boolean(done.classId) // the class exists: its details no longer change
  const courseFixed = Boolean(course) || Boolean(done.courseId)

  const run = useMutation({
    mutationFn: async () => {
      const s = steps.current
      const cefr = level as (typeof LEVELS)[number]
      if (!s.courseId) {
        const created = await unwrap(
          api.POST('/api/v1/content/courses', { body: { title, language_code: chosenLanguage, cefr_level: cefr, scope: 'class', sequential_unlock: true } }),
        )
        s.courseId = created.id
      }
      if (!s.classId) {
        const cls = await unwrap(api.POST('/api/v1/teach/classes', { body: { name: title, language_code: chosenLanguage, cefr_level: cefr } }))
        s.classId = cls.id
      }
      if (!s.assigned) {
        await unwrap(
          api.POST('/api/v1/content/courses/{course_id}/assignments', {
            params: { path: { course_id: s.courseId } },
            body: { class_id: s.classId },
          }),
        )
        s.assigned = true
      }
      if (!s.linked) {
        await createLink(s.classId)
        s.linked = true
      }
      return { courseId: s.courseId, classId: s.classId }
    },
    onSettled: async () => {
      setDone({ ...steps.current })
      await Promise.all([refreshSchool(queryClient), refreshContent(queryClient)])
    },
  })

  function submit(event: FormEvent) {
    event.preventDefault()
    if (!title.trim() || !chosenLanguage) return
    run.mutate()
  }

  if (run.isSuccess) {
    return (
      <Dialog open onOpenChange={(o) => !o && onClose()} title={t('teach.create.doneTitle', { name: title })} description={t('teach.create.doneHelp')}>
        <InviteLink classId={run.data.classId} />
        <div className="border-line flex flex-wrap gap-3 border-t pt-4">
          {course ? null : (
            <Link to="/content/courses/$courseId" params={{ courseId: run.data.courseId }} className={buttonVariants({ variant: 'secondary' })} onClick={onClose}>
              {t('teach.create.addLessons')}
            </Link>
          )}
          <Button variant="ghost" onClick={onClose}>
            {t('common.close')}
          </Button>
        </div>
      </Dialog>
    )
  }
  return (
    <Dialog
      open
      onOpenChange={(o) => !o && onClose()}
      title={course ? t('teach.create.forCourseTitle') : t('teach.create.title')}
      description={course ? t('teach.create.forCourseHelp') : t('teach.create.help')}
    >
      <form onSubmit={submit} noValidate className="flex flex-col gap-4">
        {run.isError ? <Alert tone="error">{errorMessage(run.error, t)}</Alert> : null}
        <TextField
          label={course ? t('teach.create.className') : t('teach.create.name')}
          hint={t('teach.create.nameHint')}
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          required
          maxLength={120}
          disabled={locked}
        />
        <div className="grid gap-4 sm:grid-cols-2">
          {course ? (
            <TextField label={t('content.course.language')} value={languageName(course.language_code)} disabled />
          ) : (
            <SelectField
              label={t('content.course.language')}
              value={chosenLanguage}
              onChange={(e) => setLanguage(e.target.value)}
              hint={languages.data?.length === 0 ? t('teach.create.noLanguage') : undefined}
              disabled={courseFixed}
              required
            >
              {(languages.data ?? []).map((code) => (
                <option key={code} value={code}>
                  {languageName(code)}
                </option>
              ))}
            </SelectField>
          )}
          <SelectField
            label={t('content.course.level')}
            value={level}
            onChange={(e) => setLevel(e.target.value)}
            disabled={courseFixed}
          >
            {LEVELS.map((l) => (
              <option key={l} value={l}>
                {l}
              </option>
            ))}
          </SelectField>
        </div>
        <p className="text-muted text-sm">{t('teach.create.what')}</p>
        <div className="flex flex-wrap justify-end gap-3">
          <Button type="button" variant="ghost" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" loading={run.isPending} disabled={!title.trim() || !chosenLanguage}>
            {run.isError ? t('teach.create.retry') : t('teach.create.submit')}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
