import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { createFileRoute, Link } from '@tanstack/react-router'
import { ArrowLeft } from 'lucide-react'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { z } from 'zod'
import { PageHeader, Section } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { LevelBadge, StatusBadge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/ui/dialog'
import { TextField } from '@/components/ui/field'
import { Skeleton } from '@/components/ui/skeleton'
import { refreshSchool, type StudentOut } from '@/features/school/shared'
import { api, ApiError, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'
import { formatDate } from '@/lib/format'

export const Route = createFileRoute('/school/students/$studentId')({ component: StudentPage })

function StudentPage() {
  const { t } = useTranslation()
  const { studentId } = Route.useParams()
  const student = useQuery({
    queryKey: ['school', 'student', studentId],
    queryFn: () => unwrap(api.GET('/api/v1/school/students/{user_id}', { params: { path: { user_id: studentId } } })),
    retry: (count, err) => !(err instanceof ApiError && err.status === 404) && count < 1,
  })
  const back = (
    <Link to="/school/students" className="text-primary inline-flex items-center gap-1 text-sm font-medium underline-offset-4 hover:underline">
      <ArrowLeft className="size-4" aria-hidden="true" /> {t('school.students.title')}
    </Link>
  )
  if (student.isPending) return <Skeleton className="h-64" />
  if (student.isError) {
    return (
      <div className="flex flex-col gap-4">
        {back}
        <Alert tone="error">{student.error instanceof ApiError && student.error.status === 404 ? t('school.students.notFound') : t('common.loadError')}</Alert>
      </div>
    )
  }
  const s = student.data
  const left = s.membership_status === 'left'
  return (
    <div className="flex flex-col gap-8">
      <div className="flex flex-col gap-3">
        {back}
        <PageHeader
          title={`${s.first_name} ${s.last_name}`}
          description={
            <span className="flex flex-wrap items-center gap-2">
              {left ? (
                <StatusBadge status="archived" label={t('school.students.membershipLeft')} />
              ) : s.membership_status === 'suspended' ? (
                <StatusBadge status="suspended" label={t('school.students.membershipSuspended')} />
              ) : (
                <StatusBadge status={s.status} label={t(`status.user_${s.status}`)} />
              )}
              <span>{s.email}</span>
            </span>
          }
        />
      </div>
      <dl className="border-line bg-surface grid gap-4 rounded-[var(--radius-md)] border p-5 sm:grid-cols-3">
        <div>
          <dt className="text-muted text-sm">{t('school.students.joined')}</dt>
          <dd>{formatDate(s.joined_at)}</dd>
        </div>
        <div>
          <dt className="text-muted text-sm">{t('school.students.lastActivity')}</dt>
          <dd>{s.last_activity_at ? formatDate(s.last_activity_at) : t('common.never')}</dd>
        </div>
      </dl>
      <Section title={t('school.students.classes')}>
        {s.classes.length ? (
          <ul className="border-line bg-surface divide-line divide-y rounded-[var(--radius-md)] border">
            {s.classes.map((c) => (
              <li key={c.id} className="flex items-center gap-2 px-4 py-3">
                <LevelBadge level={c.cefr_level} />
                <Link to="/school/classes/$classId" params={{ classId: c.id }} className="text-primary underline-offset-4 hover:underline">
                  {c.name}
                </Link>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-muted">{t('school.students.noClass')}</p>
        )}
      </Section>
      {left ? null : (
        <div className="grid gap-8 lg:grid-cols-2">
          <Identity student={s} />
          <AccountActions student={s} />
        </div>
      )}
    </div>
  )
}

const schema = z.object({
  first_name: z.string().trim().min(1, 'form.required').max(100),
  last_name: z.string().trim().min(1, 'form.required').max(100),
  email: z.email('form.invalidEmail'),
  student_number: z.string().trim().max(50),
})
type Values = z.infer<typeof schema>

function Identity({ student }: { student: StudentOut }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  // DEC-006: once the account is activated, the learner owns their identity.
  const editable = student.status === 'pending_activation'
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    values: {
      first_name: student.first_name,
      last_name: student.last_name,
      email: student.email,
      student_number: student.student_number ?? '',
    },
  })
  const patch = useMutation({
    mutationFn: (v: Values) =>
      unwrap(
        api.PATCH('/api/v1/school/students/{user_id}', {
          params: { path: { user_id: student.id } },
          body: editable
            ? { first_name: v.first_name, last_name: v.last_name, email: v.email, student_number: v.student_number || null }
            : { student_number: v.student_number || null },
        }),
      ),
    onSuccess: async () => {
      toast.success(t('common.saved'))
      await refreshSchool(queryClient)
    },
  })
  const { errors, isDirty } = form.formState
  const err = (e?: { message?: string }) => (e ? t(e.message ?? 'form.required') : undefined)
  return (
    <Section title={t('school.students.identity')} description={editable ? t('school.students.identityPending') : t('school.students.identityOwned')}>
      <form noValidate onSubmit={form.handleSubmit((v) => patch.mutate(v))} className="border-line bg-surface flex flex-col gap-4 rounded-[var(--radius-md)] border p-5">
        {patch.isError ? <Alert tone="error">{errorMessage(patch.error, t)}</Alert> : null}
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label={t('school.person.firstName')} readOnly={!editable} error={err(errors.first_name)} {...form.register('first_name')} />
          <TextField label={t('school.person.lastName')} readOnly={!editable} error={err(errors.last_name)} {...form.register('last_name')} />
        </div>
        <TextField label={t('school.person.email')} type="email" readOnly={!editable} error={err(errors.email)} {...form.register('email')} />
        <TextField label={t('school.students.number')} optional {...form.register('student_number')} />
        <Button type="submit" className="self-start" disabled={!isDirty} loading={patch.isPending}>
          {t('common.save')}
        </Button>
      </form>
    </Section>
  )
}

type Act = 'welcome' | 'reset' | 'suspend' | 'reactivate' | 'leave'

function AccountActions({ student }: { student: StudentOut }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [act, setAct] = useState<Act | null>(null)
  const name = `${student.first_name} ${student.last_name}`
  const run = useMutation({
    mutationFn: async (a: Act) => {
      const params = { path: { user_id: student.id } }
      if (a === 'welcome') await unwrap(api.POST('/api/v1/school/students/{user_id}/resend-welcome', { params }))
      else if (a === 'reset') await unwrap(api.POST('/api/v1/school/students/{user_id}/send-password-reset', { params }))
      else if (a === 'suspend') await unwrap(api.POST('/api/v1/school/students/{user_id}/suspend', { params }))
      else if (a === 'reactivate') await unwrap(api.POST('/api/v1/school/students/{user_id}/reactivate', { params }))
      else await unwrap(api.POST('/api/v1/school/students/{user_id}/leave', { params, body: {} }))
    },
    onSuccess: async (_, a) => {
      toast.success(t(`school.students.done.${a}`, { email: student.email, name }))
      setAct(null)
      await refreshSchool(queryClient)
    },
    onError: (err) => toast.error(errorMessage(err, t)),
  })
  const pending = student.status === 'pending_activation'
  return (
    <Section title={t('school.students.accountTitle')}>
      <div className="border-line bg-surface flex flex-col gap-4 rounded-[var(--radius-md)] border p-5">
        {pending ? (
          <div className="flex flex-col gap-2">
            <p className="text-sm">{t('school.students.welcomeHelp')}</p>
            <Button variant="secondary" className="self-start" onClick={() => setAct('welcome')}>
              {t('school.students.welcome')}
            </Button>
          </div>
        ) : null}
        {student.status === 'active' ? (
          <div className="flex flex-col gap-2">
            <p className="text-sm">{t('school.students.resetHelp')}</p>
            <Button variant="secondary" className="self-start" onClick={() => setAct('reset')}>
              {t('school.students.reset')}
            </Button>
          </div>
        ) : null}
        <div className="border-line flex flex-col gap-2 border-t pt-4">
          {student.membership_status === 'suspended' ? (
            <>
              <p className="text-sm">{t('school.students.reactivateHelp')}</p>
              <Button variant="secondary" className="self-start" onClick={() => setAct('reactivate')}>
                {t('school.students.reactivate')}
              </Button>
            </>
          ) : (
            <>
              <p className="text-sm">{t('school.students.suspendHelp')}</p>
              <Button variant="secondary" className="self-start" onClick={() => setAct('suspend')}>
                {t('school.students.suspend')}
              </Button>
            </>
          )}
        </div>
        <div className="border-line flex flex-col gap-2 border-t pt-4">
          <p className="text-sm">{t('school.students.leaveHelp')}</p>
          <Button variant="secondary" className="self-start" onClick={() => setAct('leave')}>
            {t('school.students.leave')}
          </Button>
        </div>
      </div>
      {act ? (
        <ConfirmDialog
          open
          onOpenChange={(o) => !o && setAct(null)}
          title={t(`school.students.${act}`)}
          description={t(`school.students.confirm.${act}`, { email: student.email, name })}
          confirmLabel={t(`school.students.${act}`)}
          tone={act === 'leave' || act === 'suspend' ? 'danger' : 'primary'}
          loading={run.isPending}
          onConfirm={() => run.mutate(act)}
        />
      ) : null}
    </Section>
  )
}
