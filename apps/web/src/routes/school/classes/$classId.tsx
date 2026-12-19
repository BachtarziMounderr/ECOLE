import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { createFileRoute, Link } from '@tanstack/react-router'
import { ArrowLeft, ChartLine, Plus, UserPlus } from 'lucide-react'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { z } from 'zod'
import { PageHeader, Section, Table } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { Badge, LevelBadge, StatusBadge } from '@/components/ui/badge'
import { Button, buttonVariants } from '@/components/ui/button'
import { ConfirmDialog, Dialog } from '@/components/ui/dialog'
import { TextField } from '@/components/ui/field'
import { SelectField } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { AddStudentDialog } from '@/features/school/add-student-dialog'
import { InvitationCodes } from '@/features/school/invitation-codes'
import { languageName, LEVELS, refreshSchool, type ClassOut } from '@/features/school/shared'
import { api, ApiError, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'
import { formatDate } from '@/lib/format'

export const Route = createFileRoute('/school/classes/$classId')({ component: ClassPage })

function ClassPage() {
  const { t } = useTranslation()
  const { classId } = Route.useParams()
  const cls = useQuery({
    queryKey: ['school', 'class', classId],
    queryFn: () => unwrap(api.GET('/api/v1/school/classes/{class_id}', { params: { path: { class_id: classId } } })),
    retry: (count, err) => !(err instanceof ApiError && err.status === 404) && count < 1,
  })
  const back = (
    <Link to="/school/classes" className="text-primary inline-flex items-center gap-1 text-sm font-medium underline-offset-4 hover:underline">
      <ArrowLeft className="size-4" aria-hidden="true" /> {t('school.classes.title')}
    </Link>
  )
  if (cls.isPending) return <Skeleton className="h-64" />
  if (cls.isError) {
    return (
      <div className="flex flex-col gap-4">
        {back}
        <Alert tone="error">{cls.error instanceof ApiError && cls.error.status === 404 ? t('school.classes.notFound') : t('common.loadError')}</Alert>
      </div>
    )
  }
  const c = cls.data
  const active = c.status === 'active'
  return (
    <div className="flex flex-col gap-8">
      <div className="flex flex-col gap-3">
        {back}
        <PageHeader
          title={c.name}
          description={
            <span className="flex flex-wrap items-center gap-2">
              <LevelBadge level={c.cefr_level} />
              <span>{languageName(c.language_code)}</span>
              {c.academic_year ? <span>· {c.academic_year}</span> : null}
              <StatusBadge status={c.status} label={t(`school.classes.${c.status}`)} />
            </span>
          }
          actions={
            active ? (
              <Link to="/school/follow/$classId" params={{ classId: c.id }} className={buttonVariants({ variant: 'secondary' })}>
                <ChartLine /> {t('follow.seeClass')}
              </Link>
            ) : undefined
          }
        />
      </div>
      {!active ? <Alert tone="info">{t('school.classes.archivedNotice')}</Alert> : null}
      <Students cls={c} />
      <div className="grid gap-8 lg:grid-cols-2">
        <Teachers cls={c} />
        <Groups cls={c} />
      </div>
      {active ? (
        <Section title={t('school.codes.title')} description={t('school.codes.classHelp')}>
          <InvitationCodes classes={[c]} classId={c.id} />
        </Section>
      ) : null}
      <ClassSettings cls={c} />
    </div>
  )
}

function Students({ cls }: { cls: ClassOut }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [adding, setAdding] = useState(false)
  const [removing, setRemoving] = useState<{ id: string; name: string } | null>(null)
  const students = useQuery({
    queryKey: ['school', 'class', cls.id, 'students'],
    queryFn: () => unwrap(api.GET('/api/v1/school/classes/{class_id}/students', { params: { path: { class_id: cls.id } } })),
  })
  const groupName = new Map(cls.groups.map((g) => [g.id, g.name]))
  const remove = useMutation({
    mutationFn: (userId: string) =>
      unwrap(api.DELETE('/api/v1/school/classes/{class_id}/students/{user_id}', { params: { path: { class_id: cls.id, user_id: userId } } })),
    onSuccess: async () => {
      toast.success(t('school.classes.studentRemoved'))
      setRemoving(null)
      await refreshSchool(queryClient)
    },
    onError: (err) => toast.error(errorMessage(err, t)),
  })
  return (
    <Section
      title={t('school.classes.studentsTitle', { count: cls.students_count })}
      actions={
        cls.status === 'active' ? (
          <Button onClick={() => setAdding(true)}>
            <UserPlus /> {t('school.students.add')}
          </Button>
        ) : null
      }
    >
      {students.isPending ? <Skeleton className="h-24" /> : null}
      {students.data?.length === 0 ? (
        <p className="border-line-strong text-muted rounded-[var(--radius-md)] border border-dashed p-6">{t('school.classes.noStudents')}</p>
      ) : null}
      {students.data?.length ? (
        <Table label={t('school.classes.studentsTitle', { count: cls.students_count })}>
          <thead>
            <tr>
              <th scope="col">{t('school.person.name')}</th>
              <th scope="col">{t('school.students.group')}</th>
              <th scope="col">{t('school.students.account')}</th>
              <th scope="col">{t('school.classes.enrolledOn')}</th>
              <th scope="col">
                <span className="sr-only">{t('school.common.actions')}</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {students.data.map((s) => (
              <tr key={s.id}>
                <td>
                  <Link to="/school/students/$studentId" params={{ studentId: s.id }} className="text-primary font-medium underline-offset-4 hover:underline">
                    {s.first_name} {s.last_name}
                  </Link>
                  <div className="text-muted text-xs">{s.email}</div>
                </td>
                <td>
                  {s.group_ids.map((g) => (
                    <Badge key={g} className="me-1">
                      {groupName.get(g)}
                    </Badge>
                  ))}
                </td>
                <td>
                  <StatusBadge status={s.status} label={t(`status.user_${s.status}`)} />
                </td>
                <td>{formatDate(s.enrolled_at)}</td>
                <td className="text-end">
                  <Button size="sm" variant="ghost" onClick={() => setRemoving({ id: s.id, name: `${s.first_name} ${s.last_name}` })}>
                    {t('school.classes.removeStudent')}
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </Table>
      ) : null}
      {adding ? <AddStudentDialog open onOpenChange={setAdding} classes={[cls]} defaultClassId={cls.id} /> : null}
      {removing ? (
        <ConfirmDialog
          open
          onOpenChange={(o) => !o && setRemoving(null)}
          title={t('school.classes.removeStudent')}
          description={t('school.classes.removeConfirm', { name: removing.name, class: cls.name })}
          confirmLabel={t('school.classes.removeStudent')}
          tone="danger"
          loading={remove.isPending}
          onConfirm={() => remove.mutate(removing.id)}
        />
      ) : null}
    </Section>
  )
}

function Teachers({ cls }: { cls: ClassOut }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [editing, setEditing] = useState(false)
  const [selected, setSelected] = useState<Set<string>>(new Set())
  const teachers = useQuery({
    queryKey: ['school', 'teachers', 'options'],
    enabled: editing,
    queryFn: () => unwrap(api.GET('/api/v1/school/teachers', { params: { query: { limit: 100 } } })),
  })
  const save = useMutation({
    mutationFn: () =>
      unwrap(api.PUT('/api/v1/school/classes/{class_id}/teachers', { params: { path: { class_id: cls.id } }, body: { teacher_ids: [...selected] } })),
    onSuccess: async () => {
      toast.success(t('common.saved'))
      setEditing(false)
      await refreshSchool(queryClient)
    },
  })
  return (
    <Section
      title={t('school.classes.teachers')}
      actions={
        <Button
          variant="secondary"
          onClick={() => {
            setSelected(new Set(cls.teachers.map((p) => p.id)))
            setEditing(true)
          }}
        >
          {t('school.classes.assignTeachers')}
        </Button>
      }
    >
      {cls.teachers.length ? (
        <ul className="border-line bg-surface divide-line divide-y rounded-[var(--radius-md)] border">
          {cls.teachers.map((p) => (
            <li key={p.id} className="px-4 py-3">
              {p.first_name} {p.last_name}
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-muted">{t('school.classes.noTeacher')}</p>
      )}
      <Dialog
        open={editing}
        onOpenChange={setEditing}
        title={t('school.classes.assignTeachers')}
        footer={
          <>
            <Button variant="secondary" onClick={() => setEditing(false)}>
              {t('common.cancel')}
            </Button>
            <Button loading={save.isPending} onClick={() => save.mutate()}>
              {t('common.save')}
            </Button>
          </>
        }
      >
        {save.isError ? <Alert tone="error">{errorMessage(save.error, t)}</Alert> : null}
        {teachers.isPending ? <Skeleton className="h-20" /> : null}
        <fieldset className="flex flex-col gap-2">
          <legend className="sr-only">{t('school.classes.teachers')}</legend>
          {teachers.data?.items.map((p) => (
            <label key={p.id} className="flex items-center gap-3 text-sm">
              <input
                type="checkbox"
                className="accent-primary size-5"
                checked={selected.has(p.id)}
                onChange={(e) =>
                  setSelected((prev) => {
                    const next = new Set(prev)
                    if (e.target.checked) next.add(p.id)
                    else next.delete(p.id)
                    return next
                  })
                }
              />
              {p.first_name} {p.last_name}
              {p.status === 'suspended' ? <span className="text-muted">({t('status.user_suspended')})</span> : null}
            </label>
          ))}
        </fieldset>
      </Dialog>
    </Section>
  )
}

function Groups({ cls }: { cls: ClassOut }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [name, setName] = useState('')
  const [members, setMembers] = useState<{ id: string; name: string } | null>(null)
  const [deleting, setDeleting] = useState<{ id: string; name: string } | null>(null)
  const create = useMutation({
    mutationFn: () => unwrap(api.POST('/api/v1/school/classes/{class_id}/groups', { params: { path: { class_id: cls.id } }, body: { name } })),
    onSuccess: async () => {
      setName('')
      toast.success(t('school.groups.created'))
      await refreshSchool(queryClient)
    },
    onError: (err) => toast.error(errorMessage(err, t)),
  })
  const remove = useMutation({
    mutationFn: (groupId: string) => unwrap(api.DELETE('/api/v1/school/groups/{group_id}', { params: { path: { group_id: groupId } } })),
    onSuccess: async () => {
      setDeleting(null)
      toast.success(t('school.groups.deleted'))
      await refreshSchool(queryClient)
    },
    onError: (err) => toast.error(errorMessage(err, t)),
  })
  return (
    <Section title={t('school.groups.title')} description={t('school.groups.help')}>
      {cls.groups.length ? (
        <ul className="border-line bg-surface divide-line divide-y rounded-[var(--radius-md)] border">
          {cls.groups.map((g) => (
            <li key={g.id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-2">
              <span>
                <span className="font-medium">{g.name}</span>{' '}
                <span className="text-muted text-sm">{t('school.groups.members', { count: g.members_count })}</span>
              </span>
              <span className="flex gap-2">
                <Button size="sm" variant="ghost" onClick={() => setMembers({ id: g.id, name: g.name })}>
                  {t('school.groups.editMembers')}
                </Button>
                <Button size="sm" variant="ghost" onClick={() => setDeleting({ id: g.id, name: g.name })}>
                  {t('school.groups.delete')}
                </Button>
              </span>
            </li>
          ))}
        </ul>
      ) : null}
      <form
        className="flex flex-wrap items-end gap-3"
        onSubmit={(e) => {
          e.preventDefault()
          if (name.trim()) create.mutate()
        }}
      >
        <TextField label={t('school.groups.new')} value={name} onChange={(e) => setName(e.target.value)} maxLength={120} className="w-64" />
        <Button type="submit" variant="secondary" loading={create.isPending} disabled={!name.trim()}>
          <Plus /> {t('school.groups.add')}
        </Button>
      </form>
      {members ? <GroupMembersDialog cls={cls} group={members} onClose={() => setMembers(null)} /> : null}
      {deleting ? (
        <ConfirmDialog
          open
          onOpenChange={(o) => !o && setDeleting(null)}
          title={t('school.groups.delete')}
          description={t('school.groups.deleteConfirm', { name: deleting.name })}
          confirmLabel={t('school.groups.delete')}
          tone="danger"
          loading={remove.isPending}
          onConfirm={() => remove.mutate(deleting.id)}
        />
      ) : null}
    </Section>
  )
}

function GroupMembersDialog({ cls, group, onClose }: { cls: ClassOut; group: { id: string; name: string }; onClose: () => void }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const students = useQuery({
    queryKey: ['school', 'class', cls.id, 'students'],
    queryFn: () => unwrap(api.GET('/api/v1/school/classes/{class_id}/students', { params: { path: { class_id: cls.id } } })),
  })
  const [selected, setSelected] = useState<Set<string> | null>(null)
  const current = selected ?? new Set(students.data?.filter((s) => s.group_ids.includes(group.id)).map((s) => s.id) ?? [])
  const save = useMutation({
    mutationFn: () => unwrap(api.PUT('/api/v1/school/groups/{group_id}/members', { params: { path: { group_id: group.id } }, body: { user_ids: [...current] } })),
    onSuccess: async () => {
      toast.success(t('common.saved'))
      onClose()
      await refreshSchool(queryClient)
    },
  })
  return (
    <Dialog
      open
      onOpenChange={(o) => !o && onClose()}
      title={t('school.groups.membersOf', { name: group.name })}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button loading={save.isPending} onClick={() => save.mutate()} disabled={!students.data}>
            {t('common.save')}
          </Button>
        </>
      }
    >
      {save.isError ? <Alert tone="error">{errorMessage(save.error, t)}</Alert> : null}
      {students.isPending ? <Skeleton className="h-20" /> : null}
      {students.data?.length === 0 ? <p className="text-muted">{t('school.classes.noStudents')}</p> : null}
      <fieldset className="flex flex-col gap-2">
        <legend className="sr-only">{t('school.groups.membersOf', { name: group.name })}</legend>
        {students.data?.map((s) => (
          <label key={s.id} className="flex items-center gap-3 text-sm">
            <input
              type="checkbox"
              className="accent-primary size-5"
              checked={current.has(s.id)}
              onChange={(e) => {
                const next = new Set(current)
                if (e.target.checked) next.add(s.id)
                else next.delete(s.id)
                setSelected(next)
              }}
            />
            {s.first_name} {s.last_name}
          </label>
        ))}
      </fieldset>
    </Dialog>
  )
}

const settingsSchema = z.object({
  name: z.string().trim().min(1, 'form.required').max(120),
  cefr_level: z.enum(LEVELS),
  academic_year: z.string().trim().max(20),
  description: z.string().trim().max(1000),
})

function ClassSettings({ cls }: { cls: ClassOut }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [archiving, setArchiving] = useState(false)
  const form = useForm<z.infer<typeof settingsSchema>>({
    resolver: zodResolver(settingsSchema),
    values: {
      name: cls.name,
      cefr_level: cls.cefr_level as (typeof LEVELS)[number],
      academic_year: cls.academic_year ?? '',
      description: cls.description ?? '',
    },
  })
  const patch = useMutation({
    mutationFn: (body: { name?: string; cefr_level?: (typeof LEVELS)[number]; academic_year?: string | null; description?: string | null; status?: 'active' | 'archived' }) =>
      unwrap(api.PATCH('/api/v1/school/classes/{class_id}', { params: { path: { class_id: cls.id } }, body })),
    onSuccess: async () => {
      toast.success(t('common.saved'))
      setArchiving(false)
      await refreshSchool(queryClient)
    },
    onError: (err) => toast.error(errorMessage(err, t)),
  })
  const { errors, isDirty } = form.formState
  const archive = cls.status === 'active'
  return (
    <Section title={t('school.classes.settings')}>
      <form
        noValidate
        className="border-line bg-surface flex flex-col gap-4 rounded-[var(--radius-md)] border p-5"
        onSubmit={form.handleSubmit((v) =>
          patch.mutate({ name: v.name, cefr_level: v.cefr_level, academic_year: v.academic_year || null, description: v.description || null }),
        )}
      >
        <div className="grid gap-4 sm:grid-cols-3">
          <TextField label={t('school.classes.name')} error={errors.name && t(errors.name.message ?? 'form.required')} {...form.register('name')} />
          <SelectField label={t('school.classes.level')} {...form.register('cefr_level')}>
            {LEVELS.map((l) => (
              <option key={l} value={l}>
                {l}
              </option>
            ))}
          </SelectField>
          <TextField label={t('school.classes.year')} optional {...form.register('academic_year')} />
        </div>
        <div className="flex flex-wrap gap-3">
          <Button type="submit" disabled={!isDirty} loading={patch.isPending && !archiving}>
            {t('common.save')}
          </Button>
          <Button type="button" variant="secondary" onClick={() => setArchiving(true)}>
            {archive ? t('school.classes.archive') : t('school.classes.unarchive')}
          </Button>
        </div>
      </form>
      {archiving ? (
        <ConfirmDialog
          open
          onOpenChange={setArchiving}
          title={archive ? t('school.classes.archive') : t('school.classes.unarchive')}
          description={archive ? t('school.classes.archiveConfirm') : t('school.classes.unarchiveConfirm')}
          confirmLabel={archive ? t('school.classes.archive') : t('school.classes.unarchive')}
          tone={archive ? 'danger' : 'primary'}
          loading={patch.isPending}
          onConfirm={() => patch.mutate({ status: archive ? 'archived' : 'active' })}
        />
      ) : null}
    </Section>
  )
}
