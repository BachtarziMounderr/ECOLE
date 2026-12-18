import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { createFileRoute, Link } from '@tanstack/react-router'
import { ArrowLeft, UserPlus } from 'lucide-react'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { z } from 'zod'
import { Figure, PageHeader, Section, Table } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { StatusBadge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { ConfirmDialog, Dialog } from '@/components/ui/dialog'
import { TextField } from '@/components/ui/field'
import { Skeleton } from '@/components/ui/skeleton'
import { LibraryGrants } from '@/features/content/library-grants'
import { api, ApiError, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'
import { formatDateTime, formatNumber } from '@/lib/format'

export const Route = createFileRoute('/platform/schools/$schoolId')({ component: SchoolPage })

type SchoolStatus = 'active' | 'suspended' | 'archived'

function SchoolPage() {
  const { t } = useTranslation()
  const { schoolId } = Route.useParams()
  const school = useQuery({
    queryKey: ['platform', 'school', schoolId],
    queryFn: () => unwrap(api.GET('/api/v1/platform/schools/{school_id}', { params: { path: { school_id: schoolId } } })),
    retry: (count, err) => !(err instanceof ApiError && err.status === 404) && count < 1,
  })

  const back = (
    <Link to="/platform/schools" className="text-primary inline-flex items-center gap-1 text-sm font-medium underline-offset-4 hover:underline">
      <ArrowLeft className="size-4" aria-hidden="true" /> {t('platform.schools.title')}
    </Link>
  )
  if (school.isPending) return <Skeleton className="h-64" />
  if (school.isError) {
    return (
      <div className="flex flex-col gap-4">
        {back}
        <Alert tone="error">
          {school.error instanceof ApiError && school.error.status === 404 ? t('platform.school.notFound') : t('common.loadError')}
        </Alert>
      </div>
    )
  }
  const s = school.data
  return (
    <div className="flex flex-col gap-8">
      <div className="flex flex-col gap-3">
        {back}
        <PageHeader
          title={s.name}
          description={
            <span className="flex flex-wrap items-center gap-2">
              <StatusBadge status={s.status} label={t(`status.${s.status}`)} />
              <span className="font-mono text-sm">{s.slug}</span>
              <span>· {s.languages.map((l) => l.toUpperCase()).join(', ')}</span>
            </span>
          }
        />
      </div>
      <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Figure label={t('platform.schools.students')} value={formatNumber(s.students_count)} />
        <Figure label={t('platform.schools.teachers')} value={formatNumber(s.teachers_count)} />
        <Figure label={t('platform.school.admins')} value={formatNumber(s.admins_count)} />
        <Figure label={t('platform.school.classes')} value={formatNumber(s.classes_count)} />
      </dl>
      <Admins schoolId={s.id} schoolActive={s.status === 'active'} />
      <div className="grid gap-8 lg:grid-cols-2">
        <SchoolInfo schoolId={s.id} name={s.name} contactEmail={s.contact_email ?? ''} />
        <SchoolStatusPanel schoolId={s.id} status={s.status as SchoolStatus} />
      </div>
      <LibraryGrants schoolId={s.id} />
    </div>
  )
}

function useSchoolPatch(schoolId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: { name?: string; contact_email?: string | null; status?: SchoolStatus }) =>
      unwrap(api.PATCH('/api/v1/platform/schools/{school_id}', { params: { path: { school_id: schoolId } }, body })),
    onSuccess: async (data) => {
      queryClient.setQueryData(['platform', 'school', schoolId], data)
      await queryClient.invalidateQueries({ queryKey: ['platform', 'schools'] })
      await queryClient.invalidateQueries({ queryKey: ['platform', 'dashboard'] })
    },
  })
}

const infoSchema = z.object({
  name: z.string().trim().min(2, 'form.required').max(150),
  contact_email: z.union([z.email('form.invalidEmail'), z.literal('')]),
})

function SchoolInfo({ schoolId, name, contactEmail }: { schoolId: string; name: string; contactEmail: string }) {
  const { t } = useTranslation()
  const patch = useSchoolPatch(schoolId)
  const form = useForm<z.infer<typeof infoSchema>>({
    resolver: zodResolver(infoSchema),
    values: { name, contact_email: contactEmail },
  })
  const { errors, isDirty } = form.formState
  return (
    <Section title={t('platform.school.info')}>
      <form
        noValidate
        className="border-line bg-surface flex flex-col gap-4 rounded-[var(--radius-md)] border p-5"
        onSubmit={form.handleSubmit((v) =>
          patch.mutate(
            { name: v.name, contact_email: v.contact_email || null },
            { onSuccess: () => toast.success(t('common.saved')) },
          ),
        )}
      >
        {patch.isError ? <Alert tone="error">{errorMessage(patch.error, t)}</Alert> : null}
        <TextField label={t('platform.schools.name')} error={errors.name && t(errors.name.message ?? 'form.required')} {...form.register('name')} />
        <TextField
          label={t('platform.schools.contact')}
          optional
          type="email"
          error={errors.contact_email && t(errors.contact_email.message ?? 'form.required')}
          {...form.register('contact_email')}
        />
        <Button type="submit" className="self-start" disabled={!isDirty} loading={patch.isPending}>
          {t('common.save')}
        </Button>
      </form>
    </Section>
  )
}

function SchoolStatusPanel({ schoolId, status }: { schoolId: string; status: SchoolStatus }) {
  const { t } = useTranslation()
  const patch = useSchoolPatch(schoolId)
  const [target, setTarget] = useState<SchoolStatus | null>(null)
  const actions: { to: SchoolStatus; label: string; confirm: string; tone: 'primary' | 'danger' }[] = []
  if (status !== 'active') actions.push({ to: 'active', label: t('platform.school.reactivate'), confirm: t('platform.school.reactivateConfirm'), tone: 'primary' })
  if (status === 'active') actions.push({ to: 'suspended', label: t('platform.school.suspend'), confirm: t('platform.school.suspendConfirm'), tone: 'danger' })
  if (status !== 'archived') actions.push({ to: 'archived', label: t('platform.school.archive'), confirm: t('platform.school.archiveConfirm'), tone: 'danger' })
  const current = actions.find((a) => a.to === target)
  return (
    <Section title={t('platform.school.statusTitle')}>
      <div className="border-line bg-surface flex flex-col gap-3 rounded-[var(--radius-md)] border p-5">
        <p>
          <StatusBadge status={status} label={t(`status.${status}`)} />
        </p>
        <div className="flex flex-wrap gap-3">
          {actions.map((a) => (
            <Button key={a.to} variant={a.tone === 'danger' ? 'secondary' : 'primary'} onClick={() => setTarget(a.to)}>
              {a.label}
            </Button>
          ))}
        </div>
      </div>
      {current ? (
        <ConfirmDialog
          open
          onOpenChange={(o) => !o && setTarget(null)}
          title={current.label}
          description={current.confirm}
          confirmLabel={current.label}
          tone={current.tone}
          loading={patch.isPending}
          onConfirm={() =>
            patch.mutate(
              { status: current.to },
              {
                onSuccess: () => {
                  toast.success(t('platform.school.statusChanged'))
                  setTarget(null)
                },
                onError: (err) => toast.error(errorMessage(err, t)),
              },
            )
          }
        />
      ) : null}
    </Section>
  )
}

const adminSchema = z.object({
  first_name: z.string().trim().min(1, 'form.required').max(100),
  last_name: z.string().trim().min(1, 'form.required').max(100),
  email: z.email('form.invalidEmail'),
})

type AdminAction = { kind: 'suspend' | 'reactivate' | 'reissue'; id: string; name: string; email: string }

function Admins({ schoolId, schoolActive }: { schoolId: string; schoolActive: boolean }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [adding, setAdding] = useState(false)
  const [action, setAction] = useState<AdminAction | null>(null)
  const key = ['platform', 'school', schoolId, 'admins']
  const admins = useQuery({
    queryKey: key,
    queryFn: () => unwrap(api.GET('/api/v1/platform/schools/{school_id}/admins', { params: { path: { school_id: schoolId } } })),
  })
  const refresh = async () => {
    await queryClient.invalidateQueries({ queryKey: key })
    await queryClient.invalidateQueries({ queryKey: ['platform', 'school', schoolId], exact: true })
  }
  const form = useForm<z.infer<typeof adminSchema>>({
    resolver: zodResolver(adminSchema),
    defaultValues: { first_name: '', last_name: '', email: '' },
  })
  const create = useMutation({
    mutationFn: (body: z.infer<typeof adminSchema>) =>
      unwrap(api.POST('/api/v1/platform/schools/{school_id}/admins', { params: { path: { school_id: schoolId } }, body })),
    onSuccess: async () => {
      toast.success(t('platform.school.adminCreated'))
      setAdding(false)
      form.reset()
      await refresh()
    },
  })
  const act = useMutation({
    mutationFn: async (a: AdminAction) => {
      const path = { school_id: schoolId, user_id: a.id }
      if (a.kind === 'reissue') {
        await unwrap(api.POST('/api/v1/platform/schools/{school_id}/admins/{user_id}/temporary-password', { params: { path } }))
        return
      }
      await unwrap(
        api.PATCH('/api/v1/platform/schools/{school_id}/admins/{user_id}', {
          params: { path },
          body: { status: a.kind === 'suspend' ? 'suspended' : 'active' },
        }),
      )
    },
    onSuccess: async (_, a) => {
      toast.success(a.kind === 'reissue' ? t('platform.school.reissued') : t('common.saved'))
      setAction(null)
      await refresh()
    },
    onError: (err) => toast.error(errorMessage(err, t)),
  })
  const { errors } = form.formState
  const err = (e?: { message?: string }) => (e ? t(e.message ?? 'form.required') : undefined)

  return (
    <Section
      title={t('platform.school.admins')}
      description={t('platform.school.adminsDescription')}
      actions={
        schoolActive ? (
          <Button onClick={() => setAdding(true)}>
            <UserPlus /> {t('platform.school.addAdmin')}
          </Button>
        ) : null
      }
    >
      {admins.isError ? <Alert tone="error">{t('common.loadError')}</Alert> : null}
      {admins.isPending ? <Skeleton className="h-24" /> : null}
      {admins.data?.length === 0 ? <Alert tone="info">{t('platform.school.noAdmins')}</Alert> : null}
      {admins.data?.length ? (
        <Table label={t('platform.school.admins')}>
          <thead>
            <tr>
              <th scope="col">{t('platform.school.lastName')}</th>
              <th scope="col">{t('platform.schools.statusFilter')}</th>
              <th scope="col">{t('platform.school.mfa')}</th>
              <th scope="col">{t('platform.school.lastLogin')}</th>
              <th scope="col">
                <span className="sr-only">{t('platform.audit.action')}</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {admins.data.map((a) => {
              const name = `${a.first_name} ${a.last_name}`
              return (
                <tr key={a.id}>
                  <td>
                    <div className="font-medium">{name}</div>
                    <div className="text-muted text-xs">{a.email}</div>
                  </td>
                  <td>
                    <StatusBadge status={a.status} label={t(`status.user_${a.status}`)} />
                  </td>
                  <td>{a.mfa_enabled ? t('common.yes') : t('common.no')}</td>
                  <td>{a.last_login_at ? formatDateTime(a.last_login_at) : t('common.never')}</td>
                  <td>
                    <div className="flex flex-wrap justify-end gap-2">
                      {a.status === 'pending_activation' ? (
                        <Button size="sm" variant="ghost" onClick={() => setAction({ kind: 'reissue', id: a.id, name, email: a.email })}>
                          {t('platform.school.reissue')}
                        </Button>
                      ) : null}
                      {a.status === 'suspended' ? (
                        <Button size="sm" variant="secondary" onClick={() => setAction({ kind: 'reactivate', id: a.id, name, email: a.email })}>
                          {t('platform.school.reactivateAdmin')}
                        </Button>
                      ) : (
                        <Button size="sm" variant="secondary" onClick={() => setAction({ kind: 'suspend', id: a.id, name, email: a.email })}>
                          {t('platform.school.suspendAdmin')}
                        </Button>
                      )}
                    </div>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </Table>
      ) : null}

      <Dialog
        open={adding}
        onOpenChange={setAdding}
        title={t('platform.school.addAdmin')}
        description={t('platform.school.adminsDescription')}
        footer={
          <>
            <Button variant="secondary" onClick={() => setAdding(false)}>
              {t('common.cancel')}
            </Button>
            <Button type="submit" form="add-admin" loading={create.isPending}>
              {t('platform.school.addAdmin')}
            </Button>
          </>
        }
      >
        <form id="add-admin" noValidate onSubmit={form.handleSubmit((v) => create.mutate(v))} className="flex flex-col gap-4">
          {create.isError ? <Alert tone="error">{errorMessage(create.error, t)}</Alert> : null}
          <div className="grid gap-4 sm:grid-cols-2">
            <TextField label={t('platform.school.firstName')} error={err(errors.first_name)} {...form.register('first_name')} />
            <TextField label={t('platform.school.lastName')} error={err(errors.last_name)} {...form.register('last_name')} />
          </div>
          <TextField label={t('platform.school.email')} type="email" error={err(errors.email)} {...form.register('email')} />
        </form>
      </Dialog>

      {action ? (
        <ConfirmDialog
          open
          onOpenChange={(o) => !o && setAction(null)}
          title={
            action.kind === 'reissue'
              ? t('platform.school.reissue')
              : action.kind === 'suspend'
                ? t('platform.school.suspendAdmin')
                : t('platform.school.reactivateAdmin')
          }
          description={
            action.kind === 'reissue'
              ? t('platform.school.reissueConfirm', { email: action.email })
              : action.kind === 'suspend'
                ? t('platform.school.suspendAdminConfirm', { name: action.name })
                : action.name
          }
          confirmLabel={action.kind === 'reissue' ? t('platform.school.reissue') : t(action.kind === 'suspend' ? 'platform.school.suspendAdmin' : 'platform.school.reactivateAdmin')}
          tone={action.kind === 'suspend' ? 'danger' : 'primary'}
          loading={act.isPending}
          onConfirm={() => act.mutate(action)}
        />
      ) : null}
    </Section>
  )
}
