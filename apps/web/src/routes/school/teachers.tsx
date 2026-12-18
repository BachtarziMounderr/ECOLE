import { zodResolver } from '@hookform/resolvers/zod'
import { useInfiniteQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { createFileRoute } from '@tanstack/react-router'
import { UserPlus } from 'lucide-react'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { z } from 'zod'
import { PageHeader, Table } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { LevelBadge, StatusBadge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { ConfirmDialog, Dialog } from '@/components/ui/dialog'
import { Checkbox, TextField } from '@/components/ui/field'
import { Skeleton } from '@/components/ui/skeleton'
import { PERMISSIONS, refreshSchool, type Permission, type TeacherOut } from '@/features/school/shared'
import { api, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'
import { formatDateTime } from '@/lib/format'

export const Route = createFileRoute('/school/teachers')({ component: TeachersPage })

type Action = { kind: 'suspend' | 'reactivate' | 'reissue'; teacher: TeacherOut }

function TeachersPage() {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [adding, setAdding] = useState(false)
  const [editing, setEditing] = useState<TeacherOut | null>(null)
  const [action, setAction] = useState<Action | null>(null)
  const query = useInfiniteQuery({
    queryKey: ['school', 'teachers'],
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) => unwrap(api.GET('/api/v1/school/teachers', { params: { query: { limit: 50, cursor: pageParam } } })),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  })
  const teachers = query.data?.pages.flatMap((p) => p.items) ?? []
  const act = useMutation({
    mutationFn: async (a: Action) => {
      const params = { path: { user_id: a.teacher.id } }
      if (a.kind === 'reissue') {
        await unwrap(api.POST('/api/v1/school/teachers/{user_id}/temporary-password', { params }))
        return
      }
      await unwrap(api.PATCH('/api/v1/school/teachers/{user_id}', { params, body: { status: a.kind === 'suspend' ? 'suspended' : 'active' } }))
    },
    onSuccess: async (_, a) => {
      toast.success(a.kind === 'reissue' ? t('school.teachers.reissued') : t('common.saved'))
      setAction(null)
      await refreshSchool(queryClient)
    },
    onError: (err) => toast.error(errorMessage(err, t)),
  })

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={t('school.teachers.title')}
        description={t('school.teachers.description')}
        actions={
          <Button onClick={() => setAdding(true)}>
            <UserPlus /> {t('school.teachers.add')}
          </Button>
        }
      />
      {query.isError ? <Alert tone="error">{t('common.loadError')}</Alert> : null}
      {query.isPending ? <Skeleton className="h-40" /> : null}
      {query.isSuccess && teachers.length === 0 ? (
        <p className="border-line-strong text-muted rounded-[var(--radius-md)] border border-dashed p-6">{t('school.teachers.empty')}</p>
      ) : null}
      {teachers.length ? (
        <Table label={t('school.teachers.title')}>
          <thead>
            <tr>
              <th scope="col">{t('school.person.name')}</th>
              <th scope="col">{t('school.teachers.classes')}</th>
              <th scope="col">{t('school.teachers.permissions')}</th>
              <th scope="col">{t('school.students.account')}</th>
              <th scope="col">
                <span className="sr-only">{t('school.common.actions')}</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {teachers.map((p) => (
              <tr key={p.id}>
                <td>
                  <div className="font-medium">
                    {p.first_name} {p.last_name}
                  </div>
                  <div className="text-muted text-xs">{p.email}</div>
                  <div className="text-muted text-xs">
                    {t('school.teachers.lastLogin')} : {p.last_login_at ? formatDateTime(p.last_login_at) : t('common.never')}
                  </div>
                </td>
                <td>
                  <ul className="flex flex-col gap-1">
                    {p.classes.map((c) => (
                      <li key={c.id} className="flex items-center gap-1.5">
                        <LevelBadge level={c.cefr_level} /> {c.name}
                      </li>
                    ))}
                    {p.classes.length === 0 ? <li className="text-muted">{t('school.teachers.noClass')}</li> : null}
                  </ul>
                </td>
                <td>
                  {p.permissions.length ? (
                    <ul className="text-sm">
                      {p.permissions.map((perm) => (
                        <li key={perm}>{t(`school.permissions.${perm}`)}</li>
                      ))}
                    </ul>
                  ) : (
                    <span className="text-muted">{t('common.none')}</span>
                  )}
                </td>
                <td>
                  <StatusBadge status={p.status} label={t(`status.user_${p.status}`)} />
                </td>
                <td>
                  <div className="flex flex-wrap justify-end gap-2">
                    <Button size="sm" variant="ghost" onClick={() => setEditing(p)}>
                      {t('school.teachers.editPermissions')}
                    </Button>
                    {p.status === 'pending_activation' ? (
                      <Button size="sm" variant="ghost" onClick={() => setAction({ kind: 'reissue', teacher: p })}>
                        {t('school.teachers.reissue')}
                      </Button>
                    ) : null}
                    {p.status === 'suspended' ? (
                      <Button size="sm" variant="secondary" onClick={() => setAction({ kind: 'reactivate', teacher: p })}>
                        {t('school.teachers.reactivate')}
                      </Button>
                    ) : (
                      <Button size="sm" variant="secondary" onClick={() => setAction({ kind: 'suspend', teacher: p })}>
                        {t('school.teachers.suspend')}
                      </Button>
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </Table>
      ) : null}
      {query.hasNextPage ? (
        <Button variant="secondary" className="self-start" loading={query.isFetchingNextPage} onClick={() => void query.fetchNextPage()}>
          {t('common.loadMore')}
        </Button>
      ) : null}
      {adding ? <AddTeacherDialog onClose={() => setAdding(false)} /> : null}
      {editing ? <PermissionsDialog teacher={editing} onClose={() => setEditing(null)} /> : null}
      {action ? (
        <ConfirmDialog
          open
          onOpenChange={(o) => !o && setAction(null)}
          title={t(`school.teachers.${action.kind}`)}
          description={t(`school.teachers.${action.kind}Confirm`, {
            name: `${action.teacher.first_name} ${action.teacher.last_name}`,
            email: action.teacher.email,
          })}
          confirmLabel={t(`school.teachers.${action.kind}`)}
          tone={action.kind === 'suspend' ? 'danger' : 'primary'}
          loading={act.isPending}
          onConfirm={() => act.mutate(action)}
        />
      ) : null}
    </div>
  )
}

const schema = z.object({
  first_name: z.string().trim().min(1, 'form.required').max(100),
  last_name: z.string().trim().min(1, 'form.required').max(100),
  email: z.email('form.invalidEmail'),
})

function AddTeacherDialog({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const form = useForm<z.infer<typeof schema>>({ resolver: zodResolver(schema), defaultValues: { first_name: '', last_name: '', email: '' } })
  const create = useMutation({
    mutationFn: (body: z.infer<typeof schema>) => unwrap(api.POST('/api/v1/school/teachers', { body })),
    onSuccess: async () => {
      toast.success(t('school.teachers.created'))
      onClose()
      await refreshSchool(queryClient)
    },
  })
  const { errors } = form.formState
  const err = (e?: { message?: string }) => (e ? t(e.message ?? 'form.required') : undefined)
  return (
    <Dialog
      open
      onOpenChange={(o) => !o && onClose()}
      title={t('school.teachers.add')}
      description={t('school.teachers.addHelp')}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" form="add-teacher" loading={create.isPending}>
            {t('school.teachers.add')}
          </Button>
        </>
      }
    >
      <form id="add-teacher" noValidate onSubmit={form.handleSubmit((v) => create.mutate(v))} className="flex flex-col gap-4">
        {create.isError ? <Alert tone="error">{errorMessage(create.error, t)}</Alert> : null}
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label={t('school.person.firstName')} error={err(errors.first_name)} {...form.register('first_name')} />
          <TextField label={t('school.person.lastName')} error={err(errors.last_name)} {...form.register('last_name')} />
        </div>
        <TextField label={t('school.person.email')} type="email" error={err(errors.email)} {...form.register('email')} />
      </form>
    </Dialog>
  )
}

function PermissionsDialog({ teacher, onClose }: { teacher: TeacherOut; onClose: () => void }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [selected, setSelected] = useState<Set<Permission>>(new Set(teacher.permissions as Permission[]))
  const save = useMutation({
    mutationFn: () =>
      unwrap(
        api.PUT('/api/v1/school/teachers/{user_id}/permissions', {
          params: { path: { user_id: teacher.id } },
          body: { permissions: PERMISSIONS.filter((p) => selected.has(p)) },
        }),
      ),
    onSuccess: async () => {
      toast.success(t('common.saved'))
      onClose()
      await refreshSchool(queryClient)
    },
  })
  const toggle = (p: Permission, on: boolean) =>
    setSelected((prev) => {
      const next = new Set(prev)
      if (on) next.add(p)
      else next.delete(p)
      return next
    })
  return (
    <Dialog
      open
      onOpenChange={(o) => !o && onClose()}
      title={t('school.teachers.permissionsOf', { name: `${teacher.first_name} ${teacher.last_name}` })}
      description={t('school.teachers.permissionsHelp')}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button loading={save.isPending} onClick={() => save.mutate()}>
            {t('common.save')}
          </Button>
        </>
      }
    >
      {save.isError ? <Alert tone="error">{errorMessage(save.error, t)}</Alert> : null}
      <fieldset className="flex flex-col gap-3">
        <legend className="sr-only">{t('school.teachers.permissions')}</legend>
        {PERMISSIONS.map((p) => (
          <Checkbox
            key={p}
            checked={selected.has(p)}
            onChange={(e) => toggle(p, e.target.checked)}
            label={
              <>
                <span className="font-medium">{t(`school.permissions.${p}`)}</span>
                <span className="text-muted block">{t(`school.permissions.help.${p}`)}</span>
              </>
            }
          />
        ))}
      </fieldset>
    </Dialog>
  )
}
