import { zodResolver } from '@hookform/resolvers/zod'
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { createFileRoute, Link, useNavigate } from '@tanstack/react-router'
import { Plus } from 'lucide-react'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { z } from 'zod'
import { PageHeader, Table } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { LevelBadge, StatusBadge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Dialog } from '@/components/ui/dialog'
import { TextField } from '@/components/ui/field'
import { SelectField } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { languageName, LEVELS, refreshSchool } from '@/features/school/shared'
import { api, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'
import { formatNumber } from '@/lib/format'

export const Route = createFileRoute('/school/classes/')({ component: ClassesPage })

type StatusFilter = 'active' | 'archived' | ''

function ClassesPage() {
  const { t } = useTranslation()
  const [creating, setCreating] = useState(false)
  const [status, setStatus] = useState<StatusFilter>('active')
  const query = useInfiniteQuery({
    queryKey: ['school', 'classes', { status }],
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) =>
      unwrap(api.GET('/api/v1/school/classes', { params: { query: { limit: 50, cursor: pageParam, status: status || undefined } } })),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  })
  const classes = query.data?.pages.flatMap((p) => p.items) ?? []

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={t('school.classes.title')}
        description={t('school.classes.description')}
        actions={
          <Button onClick={() => setCreating(true)}>
            <Plus /> {t('school.classes.create')}
          </Button>
        }
      />
      <SelectField label={t('school.codes.status')} value={status} onChange={(e) => setStatus(e.target.value as StatusFilter)} className="w-48">
        <option value="active">{t('school.classes.active')}</option>
        <option value="archived">{t('school.classes.archived')}</option>
        <option value="">{t('common.all')}</option>
      </SelectField>
      {query.isError ? <Alert tone="error">{t('common.loadError')}</Alert> : null}
      {query.isPending ? <Skeleton className="h-40" /> : null}
      {query.isSuccess && classes.length === 0 ? (
        <p className="border-line-strong text-muted rounded-[var(--radius-md)] border border-dashed p-6">{t('school.classes.empty')}</p>
      ) : null}
      {classes.length ? (
        <Table label={t('school.classes.title')}>
          <thead>
            <tr>
              <th scope="col">{t('school.classes.name')}</th>
              <th scope="col">{t('school.classes.language')}</th>
              <th scope="col">{t('school.teachers.title')}</th>
              <th scope="col" className="text-end">
                {t('school.classes.students')}
              </th>
              <th scope="col">{t('school.codes.status')}</th>
            </tr>
          </thead>
          <tbody>
            {classes.map((c) => (
              <tr key={c.id} className="hover:bg-sunken/60">
                <td>
                  <Link to="/school/classes/$classId" params={{ classId: c.id }} className="text-primary font-medium underline-offset-4 hover:underline">
                    {c.name}
                  </Link>
                  {c.groups.length ? (
                    <div className="text-muted text-xs">{t('school.classes.groupsCount', { count: c.groups.length })}</div>
                  ) : null}
                </td>
                <td>
                  <span className="flex items-center gap-2">
                    <LevelBadge level={c.cefr_level} /> {languageName(c.language_code)}
                  </span>
                </td>
                <td>{c.teachers.map((p) => `${p.first_name} ${p.last_name}`).join(', ') || <span className="text-muted">{t('common.none')}</span>}</td>
                <td className="text-end tabular-nums">{formatNumber(c.students_count)}</td>
                <td>
                  <StatusBadge status={c.status} label={t(`school.classes.${c.status}`)} />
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
      {creating ? <CreateClassDialog onClose={() => setCreating(false)} /> : null}
    </div>
  )
}

const schema = z.object({
  name: z.string().trim().min(1, 'form.required').max(120),
  language_code: z.string().min(1, 'form.required'),
  cefr_level: z.enum(LEVELS),
  academic_year: z.string().trim().max(20),
  description: z.string().trim().max(1000),
  teacher_ids: z.array(z.string()),
})
type Values = z.infer<typeof schema>

function CreateClassDialog({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const school = useQuery({ queryKey: ['school', 'profile'], queryFn: () => unwrap(api.GET('/api/v1/school')) })
  const teachers = useQuery({
    queryKey: ['school', 'teachers', 'options'],
    queryFn: () => unwrap(api.GET('/api/v1/school/teachers', { params: { query: { limit: 100 } } })),
  })
  const languages = school.data?.languages.filter((l) => l.is_active) ?? []
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    values: {
      name: '',
      language_code: languages[0]?.code ?? '',
      cefr_level: 'A1',
      academic_year: '',
      description: '',
      teacher_ids: [],
    },
    resetOptions: { keepDirtyValues: true },
  })
  const create = useMutation({
    mutationFn: (v: Values) =>
      unwrap(
        api.POST('/api/v1/school/classes', {
          body: {
            name: v.name,
            language_code: v.language_code,
            cefr_level: v.cefr_level,
            academic_year: v.academic_year || null,
            description: v.description || null,
            teacher_ids: v.teacher_ids,
          },
        }),
      ),
    onSuccess: async (data) => {
      toast.success(t('school.classes.created'))
      onClose()
      await refreshSchool(queryClient)
      await navigate({ to: '/school/classes/$classId', params: { classId: data.id } })
    },
  })
  const { errors } = form.formState
  const err = (e?: { message?: string }) => (e ? t(e.message ?? 'form.required') : undefined)
  const activeTeachers = teachers.data?.items.filter((p) => p.status !== 'suspended') ?? []
  return (
    <Dialog
      open
      onOpenChange={(o) => !o && onClose()}
      title={t('school.classes.create')}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" form="create-class" loading={create.isPending} disabled={!languages.length}>
            {t('school.classes.create')}
          </Button>
        </>
      }
    >
      {school.isSuccess && !languages.length ? <Alert tone="info">{t('school.classes.noLanguage')}</Alert> : null}
      <form id="create-class" noValidate onSubmit={form.handleSubmit((v) => create.mutate(v))} className="flex flex-col gap-4">
        {create.isError ? <Alert tone="error">{errorMessage(create.error, t)}</Alert> : null}
        <TextField label={t('school.classes.name')} hint={t('school.classes.nameHint')} error={err(errors.name)} {...form.register('name')} />
        <div className="grid gap-4 sm:grid-cols-2">
          <SelectField label={t('school.classes.language')} error={err(errors.language_code)} {...form.register('language_code')}>
            {languages.map((l) => (
              <option key={l.code} value={l.code}>
                {l.name_fr}
              </option>
            ))}
          </SelectField>
          <SelectField label={t('school.classes.level')} {...form.register('cefr_level')}>
            {LEVELS.map((l) => (
              <option key={l} value={l}>
                {l}
              </option>
            ))}
          </SelectField>
        </div>
        <TextField label={t('school.classes.year')} optional placeholder="2026-2027" {...form.register('academic_year')} />
        {activeTeachers.length ? (
          <fieldset className="flex flex-col gap-2">
            <legend className="mb-1 text-sm font-medium">{t('school.classes.teachers')}</legend>
            {activeTeachers.map((p) => (
              <label key={p.id} className="flex items-center gap-3 text-sm">
                <input type="checkbox" value={p.id} className="accent-primary size-5" {...form.register('teacher_ids')} />
                {p.first_name} {p.last_name}
              </label>
            ))}
          </fieldset>
        ) : (
          <p className="text-muted text-sm">{t('school.classes.noTeacherYet')}</p>
        )}
      </form>
    </Dialog>
  )
}
