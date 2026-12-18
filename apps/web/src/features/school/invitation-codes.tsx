import { zodResolver } from '@hookform/resolvers/zod'
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Copy, Plus, RefreshCw } from 'lucide-react'
import { useState } from 'react'
import { useForm, useWatch } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { z } from 'zod'
import { Table } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { ConfirmDialog, Dialog } from '@/components/ui/dialog'
import { TextField } from '@/components/ui/field'
import { SelectField } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { api, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'
import { formatDate, formatDateTime } from '@/lib/format'
import { className, refreshSchool, type ClassOut, type InvitationOut } from './shared'

const STATUS_STYLE: Record<InvitationOut['status'], string> = {
  active: 'border-success/50 bg-success/10',
  expired: 'border-line-strong bg-sunken',
  exhausted: 'border-warning/50 bg-warning/10',
  inactive: 'border-line-strong bg-sunken',
}

function inDays(days: number): string {
  const d = new Date()
  d.setDate(d.getDate() + days)
  return d.toISOString().slice(0, 10)
}

/** Link a learner opens to join; the code alone also works from « Rejoindre une classe ». */
export function joinLink(code: string): string {
  return `${window.location.origin}/join?code=${encodeURIComponent(code)}`
}

async function copy(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text)
    return true
  } catch {
    return false
  }
}

export function InvitationCodes({ classes, classId }: { classes: ClassOut[]; classId?: string }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [creating, setCreating] = useState(false)
  const [usesOf, setUsesOf] = useState<InvitationOut | null>(null)
  const [confirm, setConfirm] = useState<{ kind: 'deactivate' | 'regenerate'; code: InvitationOut } | null>(null)
  const [onlyActive, setOnlyActive] = useState(true)
  const query = useInfiniteQuery({
    queryKey: ['school', 'invitation-codes', { classId, onlyActive }],
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) =>
      unwrap(
        api.GET('/api/v1/school/invitation-codes', {
          params: { query: { limit: 25, cursor: pageParam, class_id: classId, active: onlyActive ? true : undefined } },
        }),
      ),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  })
  const codes = query.data?.pages.flatMap((p) => p.items) ?? []
  const act = useMutation({
    mutationFn: async (a: { kind: 'deactivate' | 'regenerate'; code: InvitationOut }) => {
      const params = { path: { code_id: a.code.id } }
      if (a.kind === 'deactivate') return unwrap(api.POST('/api/v1/school/invitation-codes/{code_id}/deactivate', { params }))
      return unwrap(api.POST('/api/v1/school/invitation-codes/{code_id}/regenerate', { params, body: {} }))
    },
    onSuccess: async (data, a) => {
      toast.success(a.kind === 'deactivate' ? t('school.codes.deactivated') : t('school.codes.regenerated', { code: data.code }))
      setConfirm(null)
      await refreshSchool(queryClient)
    },
    onError: (err) => toast.error(errorMessage(err, t)),
  })

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" className="accent-primary size-5" checked={onlyActive} onChange={(e) => setOnlyActive(e.target.checked)} />
          {t('school.codes.onlyActive')}
        </label>
        <Button onClick={() => setCreating(true)} disabled={!classes.length}>
          <Plus /> {t('school.codes.create')}
        </Button>
      </div>
      {query.isError ? <Alert tone="error">{t('common.loadError')}</Alert> : null}
      {query.isPending ? <Skeleton className="h-32" /> : null}
      {query.isSuccess && codes.length === 0 ? (
        <p className="border-line-strong text-muted rounded-[var(--radius-md)] border border-dashed p-6">{t('school.codes.empty')}</p>
      ) : null}
      {codes.length ? (
        <Table label={t('school.codes.title')}>
          <thead>
            <tr>
              <th scope="col">{t('school.codes.code')}</th>
              {classId ? null : <th scope="col">{t('school.students.class')}</th>}
              <th scope="col">{t('school.codes.uses')}</th>
              <th scope="col">{t('school.codes.expires')}</th>
              <th scope="col">{t('school.codes.status')}</th>
              <th scope="col">
                <span className="sr-only">{t('school.common.actions')}</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {codes.map((c) => (
              <tr key={c.id}>
                <td>
                  <span className="font-mono text-base font-semibold tracking-wider">{c.code}</span>
                  {c.group_name ? <div className="text-muted text-xs">{t('school.codes.group', { name: c.group_name })}</div> : null}
                </td>
                {classId ? null : <td>{className(c.class)}</td>}
                <td className="tabular-nums">
                  {c.use_count > 0 ? (
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => setUsesOf(c)}
                      aria-label={t('school.codes.usesOf', { code: c.code, count: c.use_count })}
                    >
                      {c.use_count} / {c.max_uses}
                    </Button>
                  ) : (
                    <>
                      {c.use_count} / {c.max_uses}
                    </>
                  )}
                </td>
                <td>{formatDate(c.expires_at)}</td>
                <td>
                  <Badge className={STATUS_STYLE[c.status]}>{t(`school.codes.state.${c.status}`)}</Badge>
                </td>
                <td>
                  <div className="flex flex-wrap justify-end gap-2">
                    {c.status === 'active' ? (
                      <>
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={async () =>
                            (await copy(c.code)) ? toast.success(t('school.codes.copied')) : toast.error(t('school.codes.copyFailed'))
                          }
                          aria-label={t('school.codes.copyCode', { code: c.code })}
                        >
                          <Copy /> {t('school.codes.copy')}
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={async () =>
                            (await copy(joinLink(c.code))) ? toast.success(t('school.codes.linkCopied')) : toast.error(t('school.codes.copyFailed'))
                          }
                        >
                          {t('school.codes.copyLink')}
                        </Button>
                        <Button size="sm" variant="secondary" onClick={() => setConfirm({ kind: 'deactivate', code: c })}>
                          {t('school.codes.deactivate')}
                        </Button>
                      </>
                    ) : null}
                    <Button size="sm" variant="secondary" onClick={() => setConfirm({ kind: 'regenerate', code: c })}>
                      <RefreshCw /> {t('school.codes.regenerate')}
                    </Button>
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
      {usesOf ? <UsesDialog code={usesOf} onClose={() => setUsesOf(null)} /> : null}
      {creating ? <CreateCodeDialog classes={classes} classId={classId} onClose={() => setCreating(false)} /> : null}
      {confirm ? (
        <ConfirmDialog
          open
          onOpenChange={(o) => !o && setConfirm(null)}
          title={confirm.kind === 'deactivate' ? t('school.codes.deactivate') : t('school.codes.regenerate')}
          description={
            confirm.kind === 'deactivate'
              ? t('school.codes.deactivateConfirm', { code: confirm.code.code })
              : t('school.codes.regenerateConfirm', { code: confirm.code.code })
          }
          confirmLabel={confirm.kind === 'deactivate' ? t('school.codes.deactivate') : t('school.codes.regenerate')}
          tone={confirm.kind === 'deactivate' ? 'danger' : 'primary'}
          loading={act.isPending}
          onConfirm={() => act.mutate(confirm)}
        />
      ) : null}
    </div>
  )
}

function UsesDialog({ code, onClose }: { code: InvitationOut; onClose: () => void }) {
  const { t } = useTranslation()
  const uses = useQuery({
    queryKey: ['school', 'codes', code.id, 'uses'],
    queryFn: () => unwrap(api.GET('/api/v1/school/invitation-codes/{code_id}/uses', { params: { path: { code_id: code.id } } })),
  })
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title={t('school.codes.usesTitle', { code: code.code })} description={t('school.codes.usesHelp')}>
      {uses.isPending ? <Skeleton className="h-24" /> : null}
      {uses.isError ? <Alert tone="error">{t('common.loadError')}</Alert> : null}
      {uses.data ? (
        uses.data.length === 0 ? (
          <p className="text-muted text-sm">{t('school.codes.usesEmpty')}</p>
        ) : (
          <ul className="divide-line flex flex-col divide-y">
            {uses.data.map((u) => (
              <li key={u.user_id} className="flex flex-wrap items-baseline justify-between gap-2 py-2">
                <span className="font-medium">
                  {u.first_name} {u.last_name}
                </span>
                <span className="text-muted text-sm tabular-nums">{formatDateTime(u.used_at)}</span>
              </li>
            ))}
          </ul>
        )
      ) : null}
    </Dialog>
  )
}

const schema = z.object({
  class_id: z.string().min(1, 'form.required'),
  group_id: z.string(),
  expires_on: z.string().min(1, 'form.required'),
  max_uses: z.coerce.number<string>().int('school.codes.maxUsesRange').min(1, 'school.codes.maxUsesRange').max(500, 'school.codes.maxUsesRange'),
})
type Values = z.input<typeof schema>

function CreateCodeDialog({ classes, classId, onClose }: { classes: ClassOut[]; classId?: string; onClose: () => void }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const form = useForm<Values, unknown, z.output<typeof schema>>({
    resolver: zodResolver(schema),
    defaultValues: { class_id: classId ?? classes[0]?.id ?? '', group_id: '', expires_on: inDays(30), max_uses: '35' },
  })
  const selectedId = useWatch({ control: form.control, name: 'class_id' })
  const selected = classes.find((c) => c.id === selectedId)
  const create = useMutation({
    mutationFn: (v: z.output<typeof schema>) =>
      unwrap(
        api.POST('/api/v1/school/invitation-codes', {
          body: {
            class_id: v.class_id,
            group_id: v.group_id || null,
            // End of the chosen day in Algeria (UTC+1).
            expires_at: `${v.expires_on}T23:59:00+01:00`,
            max_uses: v.max_uses,
          },
        }),
      ),
    onSuccess: async (data) => {
      toast.success(t('school.codes.created', { code: data.code }))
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
      title={t('school.codes.create')}
      description={t('school.codes.createHelp')}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" form="create-code" loading={create.isPending}>
            {t('school.codes.create')}
          </Button>
        </>
      }
    >
      <form id="create-code" noValidate onSubmit={form.handleSubmit((v) => create.mutate(v))} className="flex flex-col gap-4">
        {create.isError ? <Alert tone="error">{errorMessage(create.error, t)}</Alert> : null}
        <SelectField label={t('school.students.class')} disabled={Boolean(classId)} error={err(errors.class_id)} {...form.register('class_id')}>
          {classes.map((c) => (
            <option key={c.id} value={c.id}>
              {className(c)}
            </option>
          ))}
        </SelectField>
        <SelectField label={t('school.students.group')} disabled={!selected?.groups.length} {...form.register('group_id')}>
          <option value="">{t('school.students.noGroup')}</option>
          {selected?.groups.map((g) => (
            <option key={g.id} value={g.id}>
              {g.name}
            </option>
          ))}
        </SelectField>
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField
            label={t('school.codes.expires')}
            type="date"
            min={inDays(1)}
            max={inDays(90)}
            hint={t('school.codes.expiresHint')}
            error={err(errors.expires_on)}
            {...form.register('expires_on')}
          />
          <TextField label={t('school.codes.maxUses')} type="number" inputMode="numeric" min={1} max={500} error={err(errors.max_uses)} {...form.register('max_uses')} />
        </div>
      </form>
    </Dialog>
  )
}
