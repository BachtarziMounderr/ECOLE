import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { createFileRoute } from '@tanstack/react-router'
import { Power, Wallet } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { Figure, PageHeader, Section, Table } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Dialog } from '@/components/ui/dialog'
import { TextField } from '@/components/ui/field'
import { SelectField } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { api, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'

export const Route = createFileRoute('/platform/ai')({ component: AIPage })

const AI_KEY = ['platform', 'ai'] as const
const usd = (value: number, lang: string) =>
  value.toLocaleString(lang, { style: 'currency', currency: 'USD', minimumFractionDigits: 2, maximumFractionDigits: value < 1 ? 4 : 2 })

/** AI control (AI_ARCHITECTURE §14, DEC-072): global switch, monthly budgets and usage.
 * Costs are estimates from the price table; no prompt or message is ever shown here. */
function AIPage() {
  const { t } = useTranslation()
  return (
    <div className="flex flex-col gap-10">
      <PageHeader title={t('platform.ai.title')} description={t('platform.ai.description')} />
      <Controls />
      <Usage />
    </div>
  )
}

function Controls() {
  const { t, i18n } = useTranslation()
  const queryClient = useQueryClient()
  const [editing, setEditing] = useState(false)
  const settings = useQuery({ queryKey: AI_KEY, queryFn: () => unwrap(api.GET('/api/v1/platform/ai')) })
  const save = useMutation({
    mutationFn: (body: { ai_enabled?: boolean; monthly_budget_usd?: number }) => unwrap(api.PATCH('/api/v1/platform/ai', { body })),
    onSuccess: async () => {
      toast.success(t('platform.ai.saved'))
      setEditing(false)
      await queryClient.invalidateQueries({ queryKey: AI_KEY })
    },
    onError: (err) => toast.error(errorMessage(err, t)),
  })
  const s = settings.data
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const value = Number(new FormData(e.currentTarget).get('budget'))
    if (Number.isFinite(value) && value >= 0) save.mutate({ monthly_budget_usd: value })
  }
  if (settings.isPending) return <Skeleton className="h-32" />
  if (!s) return <Alert tone="error">{t('common.loadError')}</Alert>
  return (
    <Section title={t('platform.ai.controls')}>
      {s.alert ? <Alert tone="error">{t('platform.ai.alert')}</Alert> : null}
      <dl className="grid gap-3 sm:grid-cols-3">
        <Figure label={t('platform.ai.status')} value={s.ai_enabled ? t('platform.ai.on') : t('platform.ai.off')} />
        <Figure label={t('platform.ai.monthSpend')} value={usd(s.month_spend_usd, i18n.language)} />
        <Figure
          label={t('platform.ai.budget')}
          value={s.monthly_budget_usd ? usd(s.monthly_budget_usd, i18n.language) : t('platform.ai.noLimit')}
          hint={t('platform.ai.budgetHint')}
        />
      </dl>
      <div className="flex flex-wrap gap-3">
        <Button variant={s.ai_enabled ? 'secondary' : 'primary'} loading={save.isPending} onClick={() => save.mutate({ ai_enabled: !s.ai_enabled })}>
          <Power /> {s.ai_enabled ? t('platform.ai.turnOff') : t('platform.ai.turnOn')}
        </Button>
        <Button variant="secondary" onClick={() => setEditing(true)}>
          <Wallet /> {t('platform.ai.editBudget')}
        </Button>
      </div>
      <Dialog
        open={editing}
        onOpenChange={setEditing}
        title={t('platform.ai.editBudget')}
        description={t('platform.ai.budgetHint')}
        footer={
          <>
            <Button variant="secondary" onClick={() => setEditing(false)}>
              {t('common.cancel')}
            </Button>
            <Button type="submit" form="ai-budget" loading={save.isPending}>
              {t('common.save')}
            </Button>
          </>
        }
      >
        <form id="ai-budget" onSubmit={submit}>
          <TextField name="budget" type="number" min={0} step="0.01" defaultValue={s.monthly_budget_usd} label={t('platform.ai.budgetUsd')} required />
        </form>
      </Dialog>
    </Section>
  )
}

function Usage() {
  const { t, i18n } = useTranslation()
  const [days, setDays] = useState(30)
  const usage = useQuery({
    queryKey: [...AI_KEY, 'usage', days],
    queryFn: () => unwrap(api.GET('/api/v1/platform/ai/usage', { params: { query: { days } } })),
  })
  const u = usage.data
  return (
    <Section
      title={t('platform.ai.usage')}
      description={t('platform.ai.usageHelp')}
      actions={
        <SelectField label={t('platform.ai.period')} value={String(days)} onChange={(e) => setDays(Number(e.target.value))}>
          <option value="7">{t('platform.ai.days', { count: 7 })}</option>
          <option value="30">{t('platform.ai.days', { count: 30 })}</option>
          <option value="90">{t('platform.ai.days', { count: 90 })}</option>
        </SelectField>
      }
    >
      {usage.isPending ? <Skeleton className="h-40" /> : null}
      {usage.isError ? <Alert tone="error">{t('common.loadError')}</Alert> : null}
      {u ? (
        <>
          <dl className="grid gap-3 sm:grid-cols-3">
            <Figure label={t('platform.ai.calls')} value={u.total_calls} />
            <Figure label={t('platform.ai.errors')} value={u.total_errors} />
            <Figure label={t('platform.ai.cost')} value={usd(u.total_cost_usd, i18n.language)} />
          </dl>
          <Table label={t('platform.ai.byFeature')}>
            <thead>
              <tr>
                <th scope="col">{t('platform.ai.feature')}</th>
                <th scope="col">{t('platform.ai.calls')}</th>
                <th scope="col">{t('platform.ai.errors')}</th>
                <th scope="col">{t('platform.ai.tokens')}</th>
                <th scope="col">{t('platform.ai.latency')}</th>
                <th scope="col">{t('platform.ai.cost')}</th>
              </tr>
            </thead>
            <tbody>
              {u.features.map((f) => (
                <tr key={f.feature}>
                  <td>{t(`platform.ai.featureName.${f.feature}`)}</td>
                  <td>{f.calls}</td>
                  <td>{f.errors}</td>
                  <td>{(f.input_tokens + f.output_tokens).toLocaleString(i18n.language)}</td>
                  <td>{f.avg_latency_ms} ms</td>
                  <td>{usd(f.cost_usd, i18n.language)}</td>
                </tr>
              ))}
              {!u.features.length ? (
                <tr>
                  <td colSpan={6} className="text-muted">
                    {t('platform.ai.none')}
                  </td>
                </tr>
              ) : null}
            </tbody>
          </Table>
          <SchoolBudgets schools={u.schools} />
          <Table label={t('platform.ai.byDay')}>
            <thead>
              <tr>
                <th scope="col">{t('platform.ai.day')}</th>
                <th scope="col">{t('platform.ai.calls')}</th>
                <th scope="col">{t('platform.ai.errors')}</th>
                <th scope="col">{t('platform.ai.cost')}</th>
              </tr>
            </thead>
            <tbody>
              {[...u.days].reverse().map((d) => (
                <tr key={d.date}>
                  <td>{new Date(`${d.date}T12:00:00`).toLocaleDateString(i18n.language, { weekday: 'short', day: 'numeric', month: 'short' })}</td>
                  <td>{d.calls}</td>
                  <td>{d.errors}</td>
                  <td>{usd(d.cost_usd, i18n.language)}</td>
                </tr>
              ))}
            </tbody>
          </Table>
        </>
      ) : null}
    </Section>
  )
}

type SchoolUsage = { school_id: string | null; school_name: string | null; calls: number; cost_usd: number; month_spend_usd: number; monthly_budget_usd: number }

function SchoolBudgets({ schools }: { schools: SchoolUsage[] }) {
  const { t, i18n } = useTranslation()
  const queryClient = useQueryClient()
  const [editing, setEditing] = useState<SchoolUsage | null>(null)
  const save = useMutation({
    mutationFn: (v: { id: string; value: number }) =>
      unwrap(api.PUT('/api/v1/platform/schools/{school_id}/ai-budget', { params: { path: { school_id: v.id } }, body: { monthly_budget_usd: v.value } })),
    onSuccess: async () => {
      toast.success(t('platform.ai.saved'))
      setEditing(null)
      await queryClient.invalidateQueries({ queryKey: AI_KEY })
    },
  })
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const value = Number(new FormData(e.currentTarget).get('budget'))
    if (editing?.school_id && Number.isFinite(value) && value >= 0) save.mutate({ id: editing.school_id, value })
  }
  return (
    <>
      <Table label={t('platform.ai.bySchool')}>
        <thead>
          <tr>
            <th scope="col">{t('platform.ai.school')}</th>
            <th scope="col">{t('platform.ai.calls')}</th>
            <th scope="col">{t('platform.ai.cost')}</th>
            <th scope="col">{t('platform.ai.schoolBudget')}</th>
            <th scope="col">
              <span className="sr-only">{t('platform.ai.editBudget')}</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {schools.map((s) => (
            <tr key={s.school_id ?? 'platform'}>
              <td>{s.school_id ? s.school_name : t('platform.ai.platformScope')}</td>
              <td>{s.calls}</td>
              <td>{usd(s.cost_usd, i18n.language)}</td>
              <td>
                {s.school_id
                  ? s.monthly_budget_usd
                    ? t('platform.ai.spentOf', { spent: usd(s.month_spend_usd, i18n.language), budget: usd(s.monthly_budget_usd, i18n.language) })
                    : t('platform.ai.noLimit')
                  : '—'}
              </td>
              <td className="text-end">
                {s.school_id ? (
                  <Button size="sm" variant="secondary" onClick={() => setEditing(s)} aria-label={`${t('platform.ai.editBudget')} : ${s.school_name ?? ''}`}>
                    {t('platform.ai.editBudget')}
                  </Button>
                ) : null}
              </td>
            </tr>
          ))}
        </tbody>
      </Table>
      <Dialog
        open={editing !== null}
        onOpenChange={(open) => (open ? null : setEditing(null))}
        title={t('platform.ai.schoolBudgetTitle', { school: editing?.school_name ?? '' })}
        description={t('platform.ai.schoolBudgetHint')}
        footer={
          <>
            <Button variant="secondary" onClick={() => setEditing(null)}>
              {t('common.cancel')}
            </Button>
            <Button type="submit" form="school-budget" loading={save.isPending}>
              {t('common.save')}
            </Button>
          </>
        }
      >
        <form id="school-budget" onSubmit={submit} className="flex flex-col gap-3">
          {save.isError ? <Alert tone="error">{errorMessage(save.error, t)}</Alert> : null}
          <TextField name="budget" type="number" min={0} step="0.01" defaultValue={editing?.monthly_budget_usd ?? 0} label={t('platform.ai.budgetUsd')} required />
        </form>
      </Dialog>
    </>
  )
}
